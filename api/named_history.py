"""Candle coverage and gap recovery for a standalone named Backtest."""

import os
from datetime import datetime, time, timedelta
from time import sleep

from api.history_service import fetch
from core.config.historical_source_policy import HistoricalSourcePolicy
from core.entities.candle import Candle
from core.market_data.admission import identify, standalone_archive_rows
from core.market_data.angelone_local import candles as local_candles
from core.market_data.archive import Dataset, PriceBar, permit, slots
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


class MissingCandles(Conflict):
    def __init__(self, gaps, reason):
        self.gaps = gaps
        super().__init__(reason)


class CoverageBlocked(Conflict):
    pass


def session_on(book, listing, day):
    known = [
        s for s in book.sessions if s.instrument in (None, listing.id)
        and (s.exchange, s.segment) == (listing.exchange, listing.segment)
        and s.start.astimezone(IST).date() == day
    ]
    holiday = any(s.phase == "Holiday" for s in known)
    if holiday:
        return sorted(
            (s for s in known if s.instrument == listing.id and s.phase in ("Special", "Muhurat")),
            key=lambda s: s.start,
        )
    spans = [s for s in known if s.continuous and s.instrument == listing.id]
    if not spans:
        spans = [s for s in known if s.continuous]
    if spans:
        return sorted(spans, key=lambda s: s.start)
    if day.weekday() >= 5:
        return []
    start = datetime.combine(day, time(9, 15), IST)
    return [Session(start=start, end=start + timedelta(minutes=375), known=start,
                    source=ASSUMPTION, exchange=listing.exchange, segment=listing.segment,
                    phase="Regular")]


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


def recover(service, book, version, listing, dataset, gaps, check):
    if service.config.historical_source_policy == HistoricalSourcePolicy.LOCAL_ONLY:
        raise Conflict("Broker recovery is disabled by the historical source policy.")
    grant = permit(dataset, "obtain", "retain", "backup", "use")
    binding = broker_binding(book, listing)
    if (grant.get("convention") != "IST open INR" or dataset.interval not in grant.get("intervals", ())
        or not grant.get("exchange", {}).get(listing.id)):
        raise Conflict("Verify the historical provider’s exchange and interval settings.")
    available_from = datetime.fromisoformat(grant["from"])
    available_through = datetime.fromisoformat(grant["through"])
    archive = service.history.archive
    failures, failed_in_a_row, stopped = [], 0, None
    outside = "Outside the permitted historical-access period."
    for gap in gaps:
        check("Downloading missing candles")
        start, end = max(available_from, gap["start"]), min(available_through, gap["end"])
        if start >= end:
            failures.append((gap["start"], gap["end"], outside))
            continue
        failures.extend((a, b, outside) for a, b in ((gap["start"], start), (end, gap["end"])) if a < b)
        if stopped:
            failures.append((start, end, stopped))
            continue
        binding_at = binding.model_copy(update={"start": min(binding.start, start),
                                                "known": min(binding.known, start)})
        requested = {a: b for a, b in slots([(gap["start"], gap["end"])], dataset.interval)
                     if start <= a and b <= end}
        spacing = max(1, service.config.historical_request_delay_sec, grant["spacing_seconds"])
        candles = None
        for attempt in range(3):
            try:
                candles = fetch(
                    listing, binding_at, dataset.interval, Period(start=start, end=end),
                    grant["exchange"][listing.id], delay=spacing,
                )
                break
            except KeyError as exc:
                raise Conflict("Check the Angel One server and historical-access settings.") from exc
            except (RuntimeError, ConnectionError, TimeoutError) as exc:
                if str(exc) in {
                    "AngelOne login request failed", "Provider authentication required",
                    "Reconnect AngelOne before using provider data.",
                }:
                    raise Conflict("Angel One authentication failed during candle recovery. Reconnect in System & Services.") from exc
                if attempt == 2:
                    break
                check("Retrying Angel One candle request")
                sleep(spacing * (attempt + 1))
        if candles is None:
            stamp = start.astimezone(IST).isoformat(sep=" ")
            reason = f"Angel One historical request failed for {listing.symbol} at {stamp} after three attempts."
            failures.append((start, end, reason))
            failed_in_a_row += 1
            if failed_in_a_row == 3:
                stopped = reason
            continue
        failed_in_a_row = 0
        accepted = []
        for c in candles:
            if c.timestamp not in requested:
                continue
            try:
                bar = PriceBar(start=c.timestamp.astimezone(IST), end=requested[c.timestamp],
                               open=c.open, high=c.high, low=c.low, close=c.close, volume=c.volume)
                bar.check_candle()
            except ValueError:
                continue
            accepted.append((dataset, bar, {"source": "angelone", "mapping": binding.id}))
        if accepted:
            with archive.connection(True) as db:
                status = archive.write(db, accepted, version, "Standalone Backtest recovery", confirm=True)
            if status["conflicts"]:
                failures.append((start, end, "Conflicting candle values. Review Market Data."))
    return failures


def prepare(service, request, binding, version, check):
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
    test = [s for offset in range((last - first).days + 1)
            for s in session_on(book, listing, first + timedelta(days=offset))]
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
        spans = session_on(book, listing, day)
        warmup[0:0] = spans
        needed -= sum(
            not silent(a, min(s.end, a + primary))
            for s in spans
            for a in (s.start + n * primary for n in range(-(-(s.end - s.start) // primary)))
        )
    excluded = [
        dict(date=s.start.astimezone(IST).date().isoformat(), reason=s.phase, source=s.source)
        for s in book.sessions
        if s.phase == "Holiday" and s.instrument in (None, listing.id)
        and (s.exchange, s.segment) == (listing.exchange, listing.segment)
        and day <= s.start.astimezone(IST).date() <= last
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

    try:
        permit(dataset, "use")
    except Conflict as exc:
        raise CoverageBlocked(
            "Set up Kanasu’s Angel One historical-access profile before checking local or broker coverage."
        ) from exc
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
    if missing:
        try:
            failures = recover(service, book, version, listing, dataset, missing, check)
        except (Conflict, ValueError, ConnectionError, TimeoutError) as exc:
            recovery_error = str(exc) if isinstance(exc, Conflict) else "Angel One recovery did not complete."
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

    def insufficient(detail):
        cause = f" {recovery_error}" if recovery_error else ""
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
                f"No usable candles on consecutive trading sessions {previous} and {trading_day}."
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
    result = {}
    for name, (market, rows, *_) in parts.items():
        market.update(gaps=gaps, no_trades=no_trades)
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
    if gaps and not evaluable(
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
        assumed_sessions=sum(s["source"] == ASSUMPTION for m in calendars for s in m["calendar"]),
    )
