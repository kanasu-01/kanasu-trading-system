"""Server-side checks for the existing single-instrument simulators."""

import sqlite3
from contextlib import closing
from contextvars import ContextVar
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

from core.entities.candle import Candle
from core.market_data.archive import RULE, Archive, Dataset
from core.market_data.historical_coverage import TimeRange
from core.market_data.historical_retrieval import IncompleteHistoricalCoverageError
from core.market_data.history_plan import inspect
from core.market_data.market_store import read
from core.market_data.reference import IST, Catalogue, Coverage, Session, unique
from core.market_data.selection import (
    MINUTES,
    Observation,
    aggregate,
    role_status,
    sessions,
)
from core.research.activities import Conflict, encode, fingerprint

selected_market = ContextVar("selected_market", default=None)


class ResearchHistory:
    """Read the same immutable reference and prices from standalone research workers."""

    def __init__(self, research, history_path):
        self.path = research
        self.archive = Archive(history_path)

    def current(self, version=None):
        return release(self.path, version)[:2]

    def check(
        self, context, key, period, *, provider=None, native=False, original=None
    ):
        request = SimpleNamespace(
            symbol=context.symbol,
            timeframe=context.timeframe,
            start=period.start,
            end=period.end,
            instrument_id=key,
        )
        return backtest(self, request, original, provider=provider, native=native)


def release(path, version=None):
    with closing(
        sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
    ) as db:
        row = read(db, "catalogue", version)
        check = read(db, "checks")
    if not row:
        raise Conflict("Load verified market records before starting.")
    return Catalogue.model_validate(row["catalogue"]), row["revision"], check


def cash(book, symbol, at, key=None, *, defer_fill_terms=False):
    listing = unique(
        [
            r
            for r in book.listings
            if r.symbol == symbol
            and r.exchange == "NSE"
            and r.contains(at)
            and r.known <= at
            and (not key or key == r.id)
        ],
        "No unique NSE listing. Verify the symbol and effective dates.",
    )
    if (
        not listing.active(at)
        or listing.kind != "Equity"
        or listing.multiplier not in (None, 1)
        or (not defer_fill_terms and (not listing.executable(at) or listing.lot != 1))
    ):
        raise ValueError("Check trading status and supported cash specifications.")
    return listing


def history(book, version, symbol, interval, period, key=None, *, native=False, defer_fill_terms=False):
    if not book:
        raise Conflict("Load verified market records before starting.")
    now = datetime.now(IST)
    if period.end > now:
        raise Conflict("Choose completed history.")
    try:
        item = cash(book, symbol, period.start, key, defer_fill_terms=defer_fill_terms)
        status = role_status(book, item.id, interval, period, now)
        if status != "Available":
            raise Conflict(
                f"History {status.lower()}. Check the requested dates and interval."
            )
        spans = list(sessions(book, item.id, period))
        source_interval = interval
        if (
            not native
            and interval not in ("1m", "1d")
            and all(
                book.availability(item.id, "1m", s, now) == "Available" for s in spans
            )
        ):
            source_interval = "1m"
        if not all(
            book.availability(item.id, source_interval, s, now) == "Available"
            for s in spans
        ):
            raise Conflict("Check source resolution and historical coverage.")
        terms = []
        calendar = []
        for span in spans:
            listing = cash(book, symbol, span.start, key, defer_fill_terms=defer_fill_terms)
            if listing.id != item.id:
                raise Conflict("Listing changed. Split the requested period.")
            if listing not in terms:
                terms.append(listing)
            session = book.session(listing, span.start)
            calendar.append(
                dict(
                    start=span.start.isoformat(),
                    end=span.end.isoformat(),
                    opening=session.start.isoformat(),
                    close=session.end.isoformat(),
                    phase=session.phase,
                    source=session.source,
                    known=session.known.isoformat(),
                    **(
                        {"settlement_holiday": True}
                        if session.settlement_holiday
                        else {}
                    ),
                )
            )
        data = [
            c.model_dump(mode="json")
            for c in book.coverage
            if c.instrument == item.id
            and c.interval == source_interval
            and c.start < period.end
            and c.end > period.start
            and c.known <= now
        ]
        if len({c["basis"] for c in data}) != 1:
            raise Conflict("Check the price adjustment basis.")
        result = dict(
            source_interval=source_interval,
            version=version,
            source=book.source,
            signal=item.id,
            execution=item.id,
            interval=interval,
            calendar=calendar,
            specifications=[r.model_dump(mode="json") for r in terms],
            data=data,
            aggregation="Session open / complete bars v1",
        )
        if defer_fill_terms:
            result["defer_fill_terms"] = True
        return result
    except ValueError as exc:
        raise Conflict(str(exc)) from exc


def backtest(store, request, original=None, *, provider=None, native=False, defer_fill_terms=False):
    book, version = store.current()
    pin = original.get("archive") if original else None
    if original and (pin or defer_fill_terms):
        book, version = store.current(original["version"])
    period = TimeRange(request.start, request.end)
    archive = getattr(store, "archive", None)
    if archive and book and (not original or pin):
        try:
            item = cash(
                book, request.symbol, request.start, request.instrument_id,
                defer_fill_terms=defer_fill_terms,
            )
        except ValueError as exc:
            raise Conflict(str(exc)) from exc
        candidates = {
            d["source"]
            for d in archive.datasets()
            if d["instrument"] == item.id
            and d["basis"] == "raw"
            and d["interval"] in ("1m", request.timeframe)
            and d["first"] <= request.end.astimezone(IST).date().isoformat()
            and d["last"] >= request.start.astimezone(IST).date().isoformat()
        }
        candidates.update(
            m.source
            for m in book.legacy
            if m.instrument == item.id
            and m.basis == "raw"
            and m.interval in ("1m", request.timeframe)
            and m.start < period.end
            and period.start < m.end
        )
        if pin:
            candidates = {pin["source"]}
        if provider is not None:
            candidates.intersection_update({provider})
            if pin and not candidates:
                raise Conflict("Historical provider changed.")
        if len(candidates) > 1:
            raise Conflict("Ambiguous historical source. Verify the research source.")
        if candidates:
            source = candidates.pop()
            dataset = Dataset(
                instrument=item.id, source=source, interval=request.timeframe
            )
            with archive.connection() as db:
                observed = inspect(
                    archive,
                    db,
                    book,
                    dataset,
                    period,
                    revision=pin["revision"] if pin else None,
                    require_trading_terms=not defer_fill_terms,
                )
            pin = identify(observed)
            coverage = Coverage(
                instrument=item.id,
                source=source,
                start=request.start,
                end=request.end,
                interval=request.timeframe,
                known=request.start,
                revision=str(pin["revision"]),
                state="Available",
            )
            book = book.model_copy(update={"coverage": (coverage,)})
    result = history(
        book,
        version,
        request.symbol,
        request.timeframe,
        TimeRange(request.start, request.end),
        request.instrument_id,
        native=native,
        defer_fill_terms=defer_fill_terms,
    )
    if pin:
        result["archive"] = pin
    if original and original != result:
        raise Conflict(
            "Market records changed. Review the period and start a new evaluation."
        )
    return result


def identify(observed):
    if observed["status"] != "Complete" or any(
        r["bar"].volume is None for r in observed["bars"]
    ):
        raise Conflict(
            "Check signal and execution history, missing intervals and volume in Market Data."
        )
    inputs = [r["bar"].model_dump(mode="json") for r in observed["bars"]]
    return dict(
        source=observed["source"],
        revision=max(observed["versions"]),
        versions=observed["versions"],
        digest=fingerprint(encode(inputs)),
        rule=RULE,
    )


def standalone_archive_rows(archive, db, book, dataset, market, revision=None):
    from core.market_data.archive import legacy_rows, slots
    from core.market_data.reference import Listing

    coverage, = market["data"]
    start, end = (datetime.fromisoformat(coverage[k]) for k in ("start", "end"))
    windows = {}
    for span in market["calendar"]:
        a, b = (datetime.fromisoformat(span[k]) for k in ("start", "end"))
        windows.update(slots([(a, b)], dataset.interval))
    if db is None:
        return []
    listing = Listing.model_validate(market["specifications"][0])
    rows = legacy_rows(
        db, book, dataset, start, end, windows=windows, listing=listing, require_trading_terms=False
    )
    rows.update(archive.read(db, dataset, start, end, revision))
    usable = []
    for stamp, close in windows.items():
        row = rows.get(stamp)
        if (row and not row["disputed"] and row["bar"].end == close
                and row["bar"].volume is not None):
            try:
                row["bar"].check_candle()
            except Conflict:
                continue
            usable.append(row)
    return usable


def standalone_archive_evidence(archive, db, book, dataset, market, revision=None):
    rows = standalone_archive_rows(archive, db, book, dataset, market, revision)
    return dict(status="Complete" if rows else "Missing", bars=rows, source=dataset.source,
                versions=sorted({row["revision"] for row in rows}))


class CheckedHistory:
    def __init__(self, source, evidence, market=None, digest=None):
        self.market = market
        self.source = source
        self.evidence = evidence
        self.digest = digest

    def retrieve(self, context, request):
        rows = self._retrieve(context, request)
        if self.digest:
            from core.research.reproducibility import dataset_fingerprint
            if dataset_fingerprint(context, request, rows) != self.digest:
                raise Conflict("Historical prices differ from the accepted Backtest inputs.")
        return rows

    def _retrieve(self, context, request):
        if pin := self.evidence.get("archive"):
            book, _ = self.market.current(self.evidence["version"])
            dataset = Dataset(
                instrument=self.evidence["signal"],
                source=pin["source"],
                interval=context.timeframe,
            )
            archive = self.market.archive
            with archive.connection() as db:
                if self.evidence.get("standalone_candles"):
                    data = standalone_archive_evidence(
                        archive, db, book, dataset, self.evidence, pin["revision"]
                    )
                else:
                    data = inspect(
                        archive, db, book, dataset, request, revision=pin["revision"],
                        require_trading_terms=not self.evidence.get("defer_fill_terms"),
                    )
            if identify(data) != pin:
                raise Conflict("History no longer matches the saved inputs.")
            prices = [r["bar"] for r in data["bars"]]
            bars = [
                Candle(
                    b.start,
                    float(b.open),
                    float(b.high),
                    float(b.low),
                    float(b.close),
                    float(b.volume),
                )
                for b in prices
            ]
            verify_times(self.evidence, bars, context.timeframe, request)
            return bars
        finer = self.evidence["source_interval"] != context.timeframe
        source_context = replace(context, timeframe="1m") if finer else context
        bars = list(self.source.retrieve(source_context, request))
        verify_times(self.evidence, bars, self.evidence["source_interval"], request)
        if not finer:
            return bars
        values = []
        offset = 0
        for span in self.evidence["calendar"]:
            start, end = (datetime.fromisoformat(span[k]) for k in ("start", "end"))
            session = Session(
                start=start,
                end=end,
                exchange="NSE",
                segment=self.evidence["specifications"][0]["segment"],
                phase=span["phase"],
                source=span["source"],
                known=span["known"],
            )
            series = []
            while offset < len(bars) and bars[offset].timestamp < end:
                bar = bars[offset]
                close = bar.timestamp + timedelta(minutes=1)
                series.append(
                    Observation(
                        start=bar.timestamp,
                        end=close,
                        available=close,
                        instrument=self.evidence["execution"],
                        basis=self.evidence["data"][0]["basis"],
                        open=bar.open,
                        high=bar.high,
                        low=bar.low,
                        close=bar.close,
                        volume=bar.volume,
                    )
                )
                offset += 1
            for _, _, _, result in aggregate(session, series, context.timeframe, end):
                if not result:
                    raise IncompleteHistoricalCoverageError([request])
                values.append(
                    Candle(
                        result.start,
                        result.open,
                        result.high,
                        result.low,
                        result.close,
                        result.volume,
                    )
                )
        verify_times(self.evidence, values, context.timeframe, request)
        return values


def verify_times(evidence, bars, interval, request):
    step = timedelta(minutes=MINUTES[interval])
    # A standalone run records its unresolved gaps and verified no-trade periods.
    skipped = [
        (datetime.fromisoformat(p["start"]), datetime.fromisoformat(p["end"]))
        for p in (*evidence.get("gaps", ()), *evidence.get("no_trades", ()))
    ]
    expected = []
    for span in evidence["calendar"]:
        start, end, opening, close = [
            datetime.fromisoformat(span[k])
            for k in ("start", "end", "opening", "close")
        ]
        if (start - opening) % step or (end != close and (end - opening) % step):
            raise Conflict("Choose complete intervals aligned to the trading session.")
        while start < end:
            if not any(a <= start < b for a, b in skipped):
                expected.append(start)
            start += step
    if [b.timestamp for b in bars] != expected:
        raise IncompleteHistoricalCoverageError([request])


def paper_window(path, symbol, at, provider_token, key=None, *, evidence=None):
    from core.runtime.live_paper_session import LivePaperSessionWindow

    book, version, check = release(path)
    if not check or check["state"].startswith("Update failed"):
        raise Conflict("Verify current market records before starting Paper Trading.")
    try:
        item = cash(book, symbol, at, key)
        window = book.session(item, at)
    except ValueError as exc:
        raise Conflict(str(exc)) from exc
    end = min(window.end, item.end)
    matches = [
        r
        for r in book.bindings
        if r.instrument == item.id
        and r.provider.lower() == "angelone"
        and r.contains(at)
        and r.known <= at
    ]
    if len(matches) != 1:
        raise Conflict("Check the current Angel One mapping.")
    mapping = matches[0]
    if mapping.token != provider_token:
        raise Conflict("Provider instrument mapping changed. Verify the connection.")
    if evidence is not None:
        evidence.update(
            version=version,
            signal=item.id,
            execution=item.id,
            listing=item.model_dump(mode="json"),
            mapping=mapping.model_dump(mode="json"),
            session=window.model_dump(mode="json"),
            checked=at.isoformat(),
            eligible_until=min(end, mapping.end).isoformat(),
        )
    return LivePaperSessionWindow(
        window.start.astimezone(IST), min(end, mapping.end).astimezone(IST)
    )


def record_paper(path, session_id, market):
    from core.market_data.market_store import append

    key = "paper:" + session_id
    with (
        closing(
            sqlite3.connect(Path(path).resolve().as_uri() + "?mode=rw", uri=True)
        ) as db,
        db,
    ):
        db.execute("BEGIN IMMEDIATE")
        if read(db, "catalogue")["revision"] != market["version"]:
            raise Conflict("Verify the latest market records.")
        existing = read(db, key)
        if existing:
            if existing["market"] != market:
                raise Conflict("Check the original Paper Trading session.")
            return
        append(db, key, 1, dict(market=market))


class PaperHistory:
    def __init__(
        self, path, source, key, *, archive_path=None, provider=None, evidence=None
    ):
        self.path, self.source, self.key = path, source, key
        self.market = ResearchHistory(path, archive_path) if archive_path else None
        self.provider = provider
        self.evidence = evidence

    def retrieve(self, context, request):
        book, version, _ = release(self.path)
        spans = list(sessions(book, self.key, request))
        if not spans:
            raise Conflict("Check indicator preparation dates.")
        period = TimeRange(spans[0].start, spans[-1].end)
        if self.market:
            data = self.market.check(context, self.key, period, provider=self.provider)
            if data.get("archive"):
                bars = CheckedHistory(None, data, self.market).retrieve(context, period)
                if self.evidence is not None:
                    if data["version"] != self.evidence["version"]:
                        raise Conflict(
                            "Market records changed during indicator preparation."
                        )
                    self.evidence.setdefault("preparation", []).append(data)
                return bars
        else:
            data = history(
                book, version, context.symbol, context.timeframe, period, self.key
            )
        bars = CheckedHistory(self.source, data).retrieve(context, period)
        if self.evidence is not None:
            if data["version"] != self.evidence["version"]:
                raise Conflict("Market records changed during indicator preparation.")
            self.evidence.setdefault("preparation", []).append(data)
        return bars


def eligible_update(window, instant, now, interval):
    """A late tick cannot open a new simulated trade in a completed interval."""
    if not window.start <= instant <= now <= window.end:
        return False
    step = timedelta(minutes=MINUTES[interval])
    return (instant - window.start) // step == (now - window.start) // step


class PaperAdmission:
    """Bind preparation and every feed connection to the same verified session."""

    def __init__(self, path, context, token, key, now):
        self.path = path
        self.context = context
        self.token = token
        self.now = now
        self.market = {"interval": context.timeframe}
        self.at = now()
        self.window = paper_window(
            path, context.symbol, self.at, token, key, evidence=self.market
        )

    def check(self):
        details = {}
        window = paper_window(
            self.path,
            self.context.symbol,
            self.now(),
            self.token,
            self.market["execution"],
            evidence=details,
        )
        if self.window != window or self.market["version"] != details["version"]:
            raise Conflict(
                "Trading session changed. Verify current market records before reconnecting."
            )

    def eligible(self, instant):
        return eligible_update(self.window, instant, self.now(), self.context.timeframe)
