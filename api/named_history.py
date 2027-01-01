"""Candle coverage and gap recovery for a standalone named Backtest."""

import os
import sqlite3
from bisect import bisect_left, bisect_right
from datetime import date, datetime, time, timedelta
from time import sleep

from api.history_service import block_days, fetch
from core.config.historical_source_policy import HistoricalSourcePolicy
from core.entities.candle import Candle
from core.logging.events import CANDLE_FAULTS, emit
from core.market_data import nse_calendar
from core.market_data.admission import identify, standalone_archive_rows
from core.market_data.angelone_local import candles as local_candles
from core.market_data.archive import Dataset, PriceBar, permit, provider_exchange, slots
from core.market_data.backtest_preparation import complete_preparation, evaluable
from core.market_data.historical_coverage import TimeRange
from core.market_data.history_plan import periods
from core.market_data.reference import IST, Period, Session
from core.market_data.selection import MINUTES
from core.research.activities import Conflict
from core.research.reproducibility import dataset_fingerprint
from core.runtime.dataset_context import DatasetContext
from core.strategies.saved_strategy import SavedStrategy


ASSUMPTION = "NSE cash regular hours inferred for standalone Backtesting"
# NSE sessions for which Angel One's history holds no daily candle. A daily run expects
# none on these dates; runs on minute candles are unchanged.
NO_DAILY_CANDLE = frozenset({date(2020, 11, 14)})  # Saturday Muhurat session


class MissingCandles(Conflict):
    def __init__(self, gaps, reason):
        self.gaps = gaps
        super().__init__(reason)


class CoverageBlocked(Conflict):
    pass


def day_records(book, listing, day):
    """Saved catalogue sessions for a day, completed from the exchange's calendar."""
    known = [
        s for s in book.sessions if s.instrument in (None, listing.id)
        and (s.exchange, s.segment) == (listing.exchange, listing.segment)
        and s.start.astimezone(IST).date() == day
    ]
    official = nse_calendar.records(listing, day)
    if not any(s.phase in ("Holiday", "Regular") for s in known):
        known += [s for s in official if s.phase == "Holiday"]
    if not any(s.phase in ("Special", "Muhurat") for s in known):
        known += [s for s in official if s.phase != "Holiday"]
    return known


def session_on(book, listing, day):
    known = day_records(book, listing, day)
    if any(s.phase == "Holiday" for s in known):
        special = [s for s in known if s.phase in ("Special", "Muhurat")]
        own = [s for s in special if s.instrument == listing.id]
        return sorted(own or [s for s in special if s.instrument is None], key=lambda s: s.start)
    spans = [s for s in known if s.continuous and s.instrument == listing.id]
    if not spans:
        spans = [s for s in known if s.continuous]
    if not spans:
        if day.weekday() >= 5:
            return []
        start = datetime.combine(day, time(9, 15), IST)
        spans = [Session(start=start, end=start + timedelta(minutes=375), known=start,
                         source=ASSUMPTION, exchange=listing.exchange,
                         segment=listing.segment, phase="Regular")]
    return [nse_calendar.closing_auction(listing, s)
            for s in sorted(spans, key=lambda s: s.start)]


def as_candle(row):
    bar = row["bar"]
    return Candle(bar.start, float(bar.open), float(bar.high), float(bar.low),
                  float(bar.close), float(bar.volume))


def broker_binding(book, listing):
    options = {r.token: r for r in book.bindings
               if r.instrument == listing.id and r.provider.lower() == "angelone"}
    if len(options) != 1:
        raise Conflict("Verify the Instrument Master’s Angel One token for this listing.")
    return next(iter(options.values()))


SESSION_EXPIRED = "Provider authentication required"
AUTHENTICATION_FAILURES = {
    "AngelOne login request failed", "Provider authentication required",
    "Reconnect AngelOne before using provider data.",
}


def download_blocks(spans, saved, days):
    """Join missing spans that have nothing saved between them, then cut them into
    blocks no longer than the broker allows. `saved` is the sorted saved candle times."""
    size, blocks = timedelta(days=days), []
    for start, end in sorted(spans):
        while start < end:
            stop = min(end, start + size)
            if blocks:
                first, last = blocks[-1]
                after = bisect_left(saved, last)
                if stop - first <= size and (after == len(saved) or saved[after] >= start):
                    blocks[-1], start = (first, stop), stop
                    continue
            blocks.append((start, stop))
            start = stop
    return blocks


# 20 trading days of one-minute candles stay within one reply of the broker.
RECHECK_DAYS = 20


def neighbouring(spans, saved, limit):
    """Join spans on the same or neighbouring trading days, so that one request covers
    a run of days. `saved` holds the times of candles already kept, which show which
    other days traded. `limit` is the most trading days in one run."""
    spans = sorted(spans)
    trading = sorted({t.astimezone(IST).date() for t in saved}
                     | {a.astimezone(IST).date() for a, _ in spans})
    runs = []
    for start, end in spans:
        day = start.astimezone(IST).date()
        if runs:
            first, last = runs[-1]
            opened = first.astimezone(IST).date()
            reached = (last - timedelta(microseconds=1)).astimezone(IST).date()
            if (bisect_left(trading, day) <= bisect_right(trading, reached)
                    and bisect_right(trading, day) - bisect_left(trading, opened) <= limit):
                runs[-1] = (first, max(last, end))
                continue
        runs.append((start, end))
    return runs


def fault_code(reason):
    return next((code for code, text in CANDLE_FAULTS.items() if text == reason), "candle_values")


def request_failure(exc):
    if isinstance(exc, TimeoutError):
        return "The request timed out."
    if isinstance(exc, ConnectionError):
        return "The connection failed."
    return str(exc).rstrip(".") + "."


def recover(service, book, version, listing, dataset, gaps, check):
    """Download the missing candles block by block, then ask once more for only the
    periods still missing. Returns (start, end, reason) for what could not be obtained."""
    if service.config.historical_source_policy == HistoricalSourcePolicy.LOCAL_ONLY:
        raise Conflict("Broker recovery is disabled by the historical source policy.")
    grant = permit(dataset, "obtain", "retain", "backup", "use")
    binding = broker_binding(book, listing)
    if dataset.interval not in grant.get("intervals", ()):
        raise Conflict("Angel One has no candles of this size.")
    available_from = datetime.fromisoformat(grant["from"])
    available_through = datetime.fromisoformat(grant["through"])
    archive = service.history.archive
    spacing = max(1, service.config.historical_request_delay_sec, grant["spacing_seconds"])
    daily = dataset.interval == "1d"
    step = None if daily else timedelta(minutes=MINUTES[dataset.interval])
    days = block_days(dataset.interval)
    failures, skipped, wanted, permitted = [], {}, {}, []
    outside = "Outside the permitted historical-access period."
    for gap in gaps:
        start, end = max(available_from, gap["start"]), min(available_through, gap["end"])
        if start >= end:
            failures.append((gap["start"], gap["end"], outside))
            continue
        failures.extend((a, b, outside) for a, b in ((gap["start"], start), (end, gap["end"])) if a < b)
        permitted.append((start, end))
        wanted.update((a, b) for a, b in slots([(gap["start"], gap["end"])], dataset.interval)
                      if start <= a and b <= end)
    if not permitted:
        return failures
    with archive.connection() as db:
        saved = set(archive.read(db, dataset, min(permitted)[0], max(b for _, b in permitted)))
    held, written = frozenset(saved), set()
    wanted_days = {a.astimezone(IST).date(): a for a in wanted} if daily else {}
    failed_in_a_row, stopped = 0, None

    def ask(start, end):
        """One block with retries. Returns (candles, rejected rows, failure)."""
        binding_at = binding.model_copy(update={"start": min(binding.start, start),
                                                "known": min(binding.known, start)})
        for attempt in range(3):
            rejected = []
            try:
                candles = fetch(
                    listing, binding_at, dataset.interval, Period(start=start, end=end),
                    provider_exchange(listing), delay=spacing, rejected=rejected,
                )
                return candles, rejected, None
            except KeyError as exc:
                raise Conflict("Check the Angel One server and historical-access settings.") from exc
            except (RuntimeError, ConnectionError, TimeoutError) as exc:
                if str(exc) == SESSION_EXPIRED and attempt < 2:
                    # Angel One also refuses requests that come too quickly in the same way,
                    # so wait before the next one, which signs in again. A refused sign-in
                    # still stops below.
                    check("Waiting to ask Angel One again")
                    sleep(spacing * 10 * (attempt + 1))
                    continue
                if str(exc) in AUTHENTICATION_FAILURES:
                    raise Conflict("Angel One authentication failed during candle recovery. Reconnect in System & Services.") from exc
                if attempt == 2:
                    return None, [], f"after three attempts. {request_failure(exc)}"
                check("Retrying Angel One candle request")
                sleep(spacing * (attempt + 1))
            except ValueError as exc:
                return None, [], f"before it could be sent. {request_failure(exc)}"

    def leave_out(stamp, reason):
        emit(fault_code(reason), "WARNING", service="Historical Data", instrument=listing.id)
        if daily and stamp:
            stamp = wanted_days.get(stamp.astimezone(IST).date())
        if stamp in wanted:
            skipped[stamp] = (stamp, wanted[stamp], f"Downloaded candle left out: {reason}")

    def keep(candles, rejected):
        """Save every new valid candle, including those of special sessions."""
        for stamp, reason in rejected:
            leave_out(stamp, reason)
        accepted = []
        for c in candles:
            stamp = c.timestamp.astimezone(IST)
            if daily:
                stamp = wanted_days.get(stamp.date())
            if stamp is None or stamp in written or (stamp not in wanted and stamp in held):
                continue
            try:
                bar = PriceBar(start=stamp, end=wanted[stamp] if stamp in wanted else stamp + step,
                               open=c.open, high=c.high, low=c.low, close=c.close, volume=c.volume)
                bar.check_candle()
            except Conflict as exc:
                leave_out(c.timestamp, str(exc))
                continue
            except ValueError:
                leave_out(c.timestamp, CANDLE_FAULTS["candle_values"])
                continue
            accepted.append((dataset, bar, {"source": "angelone", "mapping": binding.id}))
        if not accepted:
            return None
        with archive.connection(True) as db:
            status = archive.write(db, accepted, version, "Standalone Backtest recovery", confirm=True)
        for _, bar, _ in accepted:
            written.add(bar.start)
            saved.add(bar.start)
        return "Conflicting candle values. Review Market Data." if status["conflicts"] else None

    def beyond(start, end, candles):
        """The parts of a block that a reply did not reach and that are still missing."""
        if not candles:
            return []
        first, last = candles[0].timestamp, candles[-1].timestamp
        if daily:
            first = first.astimezone(IST).replace(hour=0, minute=0, second=0, microsecond=0)
            last = first.replace(year=last.year, month=last.month, day=last.day) + timedelta(days=1)
        parts = []
        if any(start <= a < first and a not in written for a in wanted):
            parts.append((start, first))
        later = [a for a in wanted if last < a < end and a not in written]
        if later:
            parts.append((min(later), end))
        return parts

    def block(start, end, follow):
        """Download one block. Returns why it failed, or None."""
        if daily:  # A daily candle is stamped at the start of its day.
            start = start.astimezone(IST).replace(hour=0, minute=0, second=0, microsecond=0)
        candles, rejected, failure = ask(start, end)
        if candles is None:
            stamp = start.astimezone(IST).isoformat(sep=" ")
            return f"Angel One historical request failed for {listing.symbol} at {stamp} {failure}"
        replies, conflict = [(start, end, candles, rejected)], None
        while replies:
            a, b, candles, rejected = replies.pop()
            try:
                conflict = keep(candles, rejected) or conflict
            except (Conflict, OSError, sqlite3.Error) as exc:
                return str(exc) if isinstance(exc, Conflict) else "Downloaded candles could not be saved."
            # A broker may cap the candles in one reply: ask for what it did not reach.
            for x, y in beyond(a, b, candles) if follow else ():
                check("Downloading the rest of a candle block")
                more, refused, _ = ask(x, y)
                if more is not None:  # Otherwise it is asked for again below.
                    replies.append((x, y, more, refused))
        if conflict:
            failures.append((start, end, conflict))
        return None

    def download(spans, label, limit=None):
        """A run limited to `limit` trading days fits in one reply, so it is not followed up."""
        nonlocal failed_in_a_row, stopped
        held_times = sorted(saved)
        if limit:
            spans = neighbouring(spans, held_times, limit)
        blocks = download_blocks(spans, held_times, days)
        for number, (start, end) in enumerate(blocks, 1):
            if stopped:
                failures.append((start, end, stopped))
                continue
            check(f"{label}: {number} of {len(blocks)}")
            reason = block(start, end, limit is None)
            if reason is None:
                failed_in_a_row = 0
                continue
            failures.append((start, end, reason))
            emit("block_failed", "ERROR", service="Historical Data", instrument=listing.id)
            failed_in_a_row += 1
            if failed_in_a_row == 3:
                stopped = reason
                emit("block_stopped", "ERROR", service="Historical Data", instrument=listing.id)

    download(permitted, "Downloading candle blocks")
    # Ask again, once for each run of neighbouring days that still has missing candles.
    remaining = {}
    for a, b in wanted.items():
        if a not in written:
            day = a.astimezone(IST).date()
            first, last = remaining.get(day, (a, b))
            remaining[day] = (min(first, a), max(last, b))
    if remaining and not stopped:
        failed_in_a_row = 0
        download(remaining.values(), "Downloading missing periods again", RECHECK_DAYS)
    # A candle's own fault explains it better than the block that carried it.
    return [row for stamp, row in skipped.items() if stamp not in written] + failures


def split_at(gaps, cut):
    """The missing periods before a moment and those from it onwards."""
    earlier = [dict(start=g["start"], end=min(g["end"], cut)) for g in gaps if g["start"] < cut]
    later = [dict(start=max(g["start"], cut), end=g["end"]) for g in gaps if g["end"] > cut]
    return earlier, later


def prepare(service, request, binding, version, check, listed=None):
    book, _ = service.market.current(version)
    rules, _ = binding.definition.resolve(binding.values)
    if rules.rule or rules.execution != rules.signal:
        raise Conflict("Separate instruments require verified contract prices and settlement support.")
    candidates = [i for i in book.listings if i.id == rules.signal and i.exchange == "NSE"]
    intervals = [i for i in candidates if request.start < i.end and i.start < request.end]
    listing = max(intervals or candidates, key=lambda i: i.start, default=None)
    if not listing or listing.kind != "Equity" or listing.symbol != request.symbol:
        raise Conflict("Check historical listing identity in Market Data.")

    first = request.start.astimezone(IST).date()
    last = request.end.astimezone(IST).date()
    if request.end.astimezone(IST).time() == time():
        last -= timedelta(days=1)
    if listed and listed > last:
        raise MissingCandles([], f"Insufficient data to evaluate. Listed on {listed}, after the chosen dates.")
    def day_spans(day):
        if request.timeframe == "1d" and day in NO_DAILY_CANDLE:
            return []
        spans = session_on(book, listing, day)
        if request.timeframe == "1d" and len(spans) > 1:
            return [spans[0].model_copy(update={"end": spans[-1].end})]
        return spans

    def began(session):
        return session.start.astimezone(IST).date()

    test = [s for offset in range((last - first).days + 1)
            for s in day_spans(first + timedelta(days=offset))]
    quiet = [
        (s.start, s.end) for s in book.sessions
        if s.phase == "No trades" and s.instrument in (None, listing.id)
        and (s.exchange, s.segment) == (listing.exchange, listing.segment)
    ]

    def silent(a, b):
        """A verified no-trade period is expected to have no candle."""
        return any(x <= a and b <= y for x, y in quiet)

    needed = rules.review()["history"]
    warmup = []
    day = first
    primary = timedelta(minutes=MINUTES[rules.interval])
    while needed > 0 and first - day < timedelta(days=3660):
        day -= timedelta(days=1)
        spans = day_spans(day)
        warmup[0:0] = spans
        needed -= sum(
            not silent(a, min(s.end, a + primary))
            for s in spans
            for a in (s.start + n * primary for n in range(-(-(s.end - s.start) // primary)))
        )
    excluded = [
        dict(date=d.isoformat(), reason=s.phase, source=s.source)
        for d in (day + timedelta(days=n) for n in range((last - day).days + 1))
        for s in day_records(book, listing, d) if s.phase == "Holiday"
    ]
    if not test or needed > 0:
        raise Conflict("Choose dates with usable test and indicator preparation sessions.")
    if test[-1].end > datetime.now(IST):
        raise Conflict("Choose completed trading dates.")
    earliest = (warmup or test)[0].start
    if listing.listed and earliest.date() < listing.listed:
        raise Conflict("The requested test or warm-up starts before the instrument listing.")
    specifications = [i for i in candidates if earliest < i.end and i.start < test[-1].end]
    if any(
        (i.symbol, i.segment, i.kind) != (listing.symbol, listing.segment, listing.kind)
        for i in specifications
    ) or len({i.isin for i in [*specifications, listing] if i.isin}) > 1:
        raise Conflict("Check historical listing identity in Market Data.")
    specifications = [i.model_dump(mode="json") for i in specifications or [listing]]
    dataset = Dataset(instrument=listing.id, interval=request.timeframe, source="angelone")
    context = DatasetContext(request.symbol, request.timeframe, request.timezone)
    archive = service.history.archive
    recovery_error = None

    def gap_plan():
        values = {}
        with archive.connection() as db:
            for name, spans in (("warm-up", warmup), ("test", test)):
                if not spans:
                    continue
                start, end = spans[0].start, spans[-1].end
                market = dict(
                    version=version, source=book.source, signal=listing.id, execution=listing.id,
                    interval=request.timeframe, source_interval=request.timeframe,
                    specifications=specifications, standalone_candles=True, defer_fill_terms=True,
                    excluded_sessions=excluded,
                    calendar=[dict(start=s.start.isoformat(), end=s.end.isoformat(),
                                   opening=s.start.isoformat(), close=s.end.isoformat(),
                                   phase=s.phase, known=min(s.known, s.start).isoformat(),
                                   source=s.source) for s in spans],
                    data=[dict(source=dataset.source, basis="raw", start=start.isoformat(),
                               end=end.isoformat())],
                )
                rows = standalone_archive_rows(archive, db, book, dataset, market)
                present = {row["bar"].start for row in rows}
                expected = [
                    (a, b) for s in spans
                    for a, b in slots([(s.start, s.end)], request.timeframe)
                    if a in present or not silent(a, b)
                ]
                gaps = periods((a, b) for a, b in expected if a not in present)
                values[name] = (market, rows, gaps, expected, present)
        return values

    def missing_in(parts):
        return [g for part in parts.values() for g in part[2]]

    parts = gap_plan()
    missing = missing_in(parts)
    failures = []
    if missing and os.getenv("KANASU_ANGELONE_LOCAL_HISTORY"):
        check("Validating registered local Angel One history")
        try:
            mapping = broker_binding(book, listing)
            windows = {a: b for g in missing
                       for a, b in slots([(g["start"], g["end"])], dataset.interval)}
            registered = local_candles(dataset, listing, mapping, windows)
            if registered:
                with archive.connection(True) as db:
                    values = [(dataset, bar, {"source": "angelone", "mapping": mapping.id,
                                             "acquisition": "Registered local Angel One history"})
                              for bar in registered.values()]
                    status = archive.write(db, values, version, "Registered local Angel One history", confirm=True)
                    if status["conflicts"]:
                        raise Conflict("Registered local Angel One candles conflict with the archive. Review Market Data.")
        except ValueError as exc:
            raise CoverageBlocked(str(exc)) from exc
        parts = gap_plan()
        missing = missing_in(parts)
    if missing and listed:
        # NSE's listing date can be later than the first day a stock traded there, so
        # earlier days are asked for too, separately, and are not counted as failures.
        earlier, missing = split_at(missing, datetime.combine(listed, time(), IST))
        if earlier:
            try:
                recover(service, book, version, listing, dataset, earlier, check)
            except (Conflict, ValueError, ConnectionError, TimeoutError, OSError, sqlite3.Error):
                pass  # Anything still missing is reported or left out below.
            parts = gap_plan()
    if missing:
        try:
            failures = recover(service, book, version, listing, dataset, missing, check)
        except (Conflict, ValueError, ConnectionError, TimeoutError, OSError, sqlite3.Error) as exc:
            recovery_error = str(exc) if isinstance(exc, Conflict) else (
                f"Candle download did not complete: {type(exc).__name__}: {str(exc)[:200]}"
            )
        parts = gap_plan()

    short_history = False
    if listed:
        present = [a for part in parts.values() for a in part[4]]
        begins = min([listed, *(a.astimezone(IST).date() for a in present)])
        if begins > began((warmup or test)[0]):
            warmup = [s for s in warmup if began(s) >= begins]
            test = [s for s in test if began(s) >= begins]
            if not test:
                raise MissingCandles([], f"Insufficient data to evaluate. No trading days since listing on {listed}.")
            ready = sum(
                not silent(a, b) for s in warmup
                for a, b in slots([(s.start, s.end)], request.timeframe)
            ) * MINUTES[request.timeframe] // MINUTES[rules.interval]
            short_history = ready < rules.review()["history"]
            parts = gap_plan()

    def why(gap):
        return next(
            (text for a, b, text in failures if a < gap["end"] and b > gap["start"]),
            recovery_error or "Reason unknown",
        )

    gaps = [
        dict(period=name, interval=request.timeframe, start=g["start"].isoformat(),
             end=g["end"].isoformat(), reason=why(g))
        for name, part in parts.items() for g in part[2]
    ]

    def insufficient(detail, day=None):
        reason = recovery_error or next(
            (g["reason"] for g in gaps
             if (day is None or g["start"].startswith(day.isoformat())) and g["reason"] != "Reason unknown"),
            None,
        )
        cause = f" {reason}" if reason else ""
        return MissingCandles(gaps, f"Insufficient data to evaluate. {detail}{cause}")

    if not parts["test"][1]:
        raise insufficient("The requested test has no usable candles.")
    usable = {}
    for part in parts.values():
        for a, _ in part[3]:
            trading_day = a.astimezone(IST).date()
            usable[trading_day] = usable.get(trading_day, False) or a in part[4]
    previous = None
    for trading_day, found in sorted(usable.items()):
        if not found and previous:
            raise insufficient(
                f"No usable candles on consecutive trading sessions {previous} and {trading_day}.",
                trading_day,
            )
        previous = None if found else trading_day
    no_trades = [
        dict(start=g["start"].isoformat(), end=g["end"].isoformat())
        for g in periods(
            (a, b) for s in (*warmup, *test)
            for a, b in slots([(s.start, s.end)], request.timeframe)
            if silent(a, b) and not any(a in part[4] for part in parts.values())
        )
    ]
    special_sessions = [
        dict(start=s.start.isoformat(), end=s.end.isoformat(), source=s.source)
        for s in (*warmup, *test) if s.phase in ("Special", "Muhurat")
    ]
    uncovered = nse_calendar.uncovered_years(listing, day, last)
    result = {}
    for name, (market, rows, *_) in parts.items():
        market.update(gaps=gaps, no_trades=no_trades, special_sessions=special_sessions,
                      uncovered_years=uncovered)
        if short_history:
            market["short_history"] = True
        if not rows:
            continue  # A wholly missing warm-up session leaves nothing to prepare from.
        versions = sorted({row["revision"] for row in rows})
        market["archive"] = identify(dict(status="Complete", bars=rows, versions=versions, source=dataset.source))
        if name == "test":
            market["observed"] = dict(start=rows[0]["bar"].start.isoformat(),
                                      end=rows[-1]["bar"].end.isoformat())
        coverage, = market["data"]
        period = TimeRange(datetime.fromisoformat(coverage["start"]), datetime.fromisoformat(coverage["end"]))
        candles = tuple(map(as_candle, rows))
        result[name] = (market, period, candles, dataset_fingerprint(context, period, candles))
    market, period, candles, digest = result["test"]
    preparation = None
    earlier_candles, calendar = (), list(market["calendar"])
    if "warm-up" in result:
        earlier, window, earlier_candles, earlier_digest = result["warm-up"]
        complete_preparation(binding, market, earlier, earlier_candles)
        preparation = dict(market=earlier, start=window.start.isoformat(), end=window.end.isoformat(),
                           digest=earlier_digest)
        calendar = [*earlier["calendar"], *calendar]
    elif warmup:
        calendar = [*parts["warm-up"][0]["calendar"], *calendar]
    if (gaps or short_history) and not evaluable(
        SavedStrategy(binding, market | {"calendar": calendar}), earlier_candles, candles
    ):
        raise insufficient("The strategy cannot be evaluated anywhere in the requested period.")
    return request.model_copy(update={"start": period.start, "end": period.end}), market, preparation, digest


def coverage_record(inputs, market, preparation):
    """What was requested and observed, saved with the result and shown on reopening."""
    calendars = [market] + ([preparation["market"]] if preparation else [])
    sessions = market["calendar"]
    return dict(
        requested=dict(zip(("from", "to"), (inputs["first"], inputs["last"]))),
        observed=market.get("observed") or dict(start=sessions[0]["start"], end=sessions[-1]["end"]),
        warmup=preparation and dict(start=preparation["start"], end=preparation["end"]),
        gaps=market.get("gaps", []),
        no_trades=market.get("no_trades", []),
        excluded_sessions=market.get("excluded_sessions", []),
        special_sessions=market.get("special_sessions", []),
        uncovered_years=market.get("uncovered_years", []),
        assumed_sessions=sum(s["source"] == ASSUMPTION for m in calendars for s in m["calendar"]),
    )
