"""Server-side checks for the existing single-instrument simulators."""

import sqlite3
from contextlib import closing
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path

from core.entities.candle import Candle
from core.market_data.historical_coverage import TimeRange
from core.market_data.historical_retrieval import IncompleteHistoricalCoverageError
from core.market_data.market_store import read
from core.market_data.reference import IST, Catalogue, Session, unique
from core.market_data.selection import (
    MINUTES,
    Observation,
    aggregate,
    role_status,
    sessions,
)
from core.research.activities import Conflict


def release(path):
    with closing(
        sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
    ) as db:
        row = read(db, "catalogue")
        check = read(db, "checks")
    if not row:
        raise Conflict("Load verified market records before starting.")
    return Catalogue.model_validate(row["catalogue"]), row["revision"], check


def cash(book, symbol, at, key=None):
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
        not listing.executable(at)
        or listing.kind != "Equity"
        or listing.lot != 1
        or listing.multiplier not in (None, 1)
    ):
        raise ValueError("Check trading status and supported cash specifications.")
    return listing


def history(book, version, symbol, interval, period, key=None, *, native=False):
    if not book:
        raise Conflict("Load verified market records before starting.")
    now = datetime.now(IST)
    if period.end > now:
        raise Conflict("Choose completed history.")
    try:
        item = cash(book, symbol, period.start, key)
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
            listing = cash(book, symbol, span.start, key)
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
        return dict(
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
    except ValueError as exc:
        raise Conflict(str(exc)) from exc


def backtest(store, request, original=None):
    book, version = store.current()
    result = history(
        book,
        version,
        request.symbol,
        request.timeframe,
        TimeRange(request.start, request.end),
        request.instrument_id,
    )
    if original and original != result:
        raise Conflict(
            "Market records changed. Review the period and start a new evaluation."
        )
    return result


class CheckedHistory:
    def __init__(self, source, evidence):
        self.source = source
        self.evidence = evidence

    def retrieve(self, context, request):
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
    expected = []
    for span in evidence["calendar"]:
        start, end, opening, close = [
            datetime.fromisoformat(span[k])
            for k in ("start", "end", "opening", "close")
        ]
        if (start - opening) % step or (end != close and (end - opening) % step):
            raise Conflict("Choose complete intervals aligned to the trading session.")
        while start < end:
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
    def __init__(self, path, source, key):
        self.path, self.source, self.key = path, source, key

    def retrieve(self, context, request):
        book, version, _ = release(self.path)
        spans = list(sessions(book, self.key, request))
        if not spans:
            raise Conflict("Check indicator preparation dates.")
        period = TimeRange(spans[0].start, spans[-1].end)
        data = history(
            book, version, context.symbol, context.timeframe, period, self.key
        )
        return CheckedHistory(self.source, data).retrieve(context, period)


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
