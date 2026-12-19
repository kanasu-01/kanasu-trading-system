"""Protected, read-only chart views and versioned owner display preferences."""

from datetime import date, datetime, time, timedelta
from types import SimpleNamespace
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Request
from pydantic import Field

from api.live_service import Watch
from api.routes.activities import workers
from api.routes.backtest_routes import saved_backtest
from api.routes.market import evidence
from core.market_data.archive import Dataset, permit, schedule, slots
from core.market_data.chart import aggregate, historical, live_rows, point, recorded
from core.market_data.historical_coverage import TimeRange
from core.market_data.history_plan import inspect
from core.market_data.indicators import VERSION, Study, calculate
from core.market_data.reference import IST, Interval, Record, Text
from core.research.activities import Conflict

router = APIRouter(prefix="/api/market/charts")


class Query(Record):
    instrument: Text | None = None
    interval: Interval
    source: Text = "angelone"
    basis: Literal["raw", "adjusted"] = "raw"
    start: date | None = None
    end: date | None = None
    studies: tuple[Study, ...] = Field((), max_length=32)
    limit: int = Field(500, ge=1, le=50000)
    live: UUID | None = None
    result: Text | None = None
    cursor: int = Field(0, ge=0)


@router.get("")
def sources(request: Request):
    service = workers(request)
    book, _ = service.market.current()
    items = service.history.archive.datasets()
    if book:
        for legacy in book.legacy:
            items.append(
                {
                    "instrument": legacy.instrument,
                    "source": legacy.source,
                    "interval": legacy.interval,
                    "basis": legacy.basis,
                    "first": legacy.start.date(),
                    "last": (legacy.end - timedelta(microseconds=1)).date(),
                    "revision": 0,
                }
            )
    return items


def history(service, book, q, at, *, prepare=False):
    d = Dataset(
        instrument=q.instrument, source=q.source, basis=q.basis, interval=q.interval
    )
    archive = service.history.archive
    start = q.start
    end = q.end
    items = [
        r
        for r in archive.datasets()
        if r["instrument"] == q.instrument
        and r["source"] == q.source
        and r["basis"] == q.basis
        and r["interval"] in ({q.interval, "1m"} if q.interval != "1d" else {"1d"})
    ]
    if book:
        items.extend(
            {
                "first": m.start.astimezone(IST).date().isoformat(),
                "last": (m.end.astimezone(IST) - timedelta(microseconds=1))
                .date()
                .isoformat(),
            }
            for m in book.legacy
            if m.instrument == d.instrument
            and m.source == d.source
            and m.basis == d.basis
            and (m.interval == q.interval or m.interval == "1m" and q.interval != "1d")
        )
    if items:
        first = min(date.fromisoformat(r["first"]) for r in items)
        end = end or max(date.fromisoformat(r["last"]) for r in items)
        start = start or first
    else:
        first = start
    if (
        not start
        or not end
        or end < start
        or end > at.date()
        or end.year >= 9999
        or (end - start).days > 36525
    ):
        raise Conflict(
            "Unavailable. Check the source, dates and independent history for this interval."
        )
    # Warm-up is anchored to original history, independent of the visible page.
    # Avoid a full scan when no study is requested.
    since = min(first, start) if q.studies or prepare else start
    if q.start and since > first and not q.studies:
        since = max(first, since - timedelta(days=7))
    if not prepare and not q.studies and not q.start and q.interval != "1d":
        since = max(start, end - timedelta(days=max(2, q.limit // 100)))
    begin = datetime.combine(since, time(), IST)
    stop = datetime.combine(end + timedelta(days=1), time(), IST)
    with archive.connection() as db:
        info = inspect(archive, db, book, d, TimeRange(begin, stop), provenance=True)
    rows = historical(info)
    detail = {
        k: info[k]
        for k in ("excluded", "warnings", "disputed", "gaps", "versions", "pending")
    }
    detail.update(
        source=d.source,
        basis=d.basis,
        from_date=start,
        to_date=end,
        original_intervals=sorted(
            {"1m" if r["kind"] == "Calculated from 1m" else q.interval for r in rows}
        ),
        acquisition=sorted({a for r in rows for a in r["acquisition"]}),
        preparation_from=since,
    )
    return rows, detail, since > start


def live(service, book, q, at):
    info = service.live.watch(Watch(view=q.live, instruments=(q.instrument,)), at)
    if q.instrument in info["errors"]:
        raise Conflict(info["errors"][q.instrument])
    with service.live.lock:
        stream = next(
            (
                s
                for s in service.live.streams.values()
                if str(q.live) in s.interests and s.key == q.instrument
            ),
            None,
        )
        if stream is None:
            raise Conflict("Check the live subscription.")
        status = next(
            (
                r
                for r in info["rows"]
                if r["instrument"] == q.instrument and r["latest"] == stream.latest
            ),
            None,
        )
        if status is None:
            status = next(
                r
                for r in service.live.status(at)["rows"]
                if r["instrument"] == q.instrument and r["latest"] == stream.latest
            )
        state = status["state"]
        detail = {
            "source": "Angel One live",
            "basis": "raw",
            "phase": status["phase"],
            "quote": status["latest"],
            "freshness": "Market closed"
            if status["phase"] in ("Closed", "Holiday", "Post-market")
            else {"Receiving": "Live", "Closed": "Market closed"}.get(state, state),
        }
        # Snapshot only. Do not hold the distribution lock during calendar
        # lookups, history retrieval, calculation or rendering.
        window = SimpleNamespace(
            key=stream.key,
            recent=list(stream.recent),
            preview=stream.preview.copy() if stream.preview else None,
        )
    daily = q.interval == "1d"
    rows = [] if daily else live_rows(window, book, at)
    # Only compatible, authorized stored prices may precede a live window.
    try:
        past, meta, _ = history(
            service,
            book,
            Query(
                instrument=q.instrument, interval="1d" if daily else "1m", limit=q.limit
            ),
            at,
        )
        detail["context"] = meta
    except ValueError:
        detail["history"] = "Compatible authorized context unavailable"
        past = []
    if daily:
        # Provider day OHLC fields are independent of our minute stream.
        # A last trade is provisional, never an official daily close.
        quote = detail["quote"]
        if not quote or not all(quote.get(k) for k in ("open", "high", "low", "price")):
            detail["warning"] = "No verified live daily observation."
            return past, detail, False
        stamp = quote["exchange_time"]
        start = stamp.replace(hour=0, minute=0, second=0, microsecond=0)
        spans, _ = next(
            schedule(book, q.instrument, TimeRange(start, start + timedelta(days=1)))
        )
        if (
            not spans
            or quote["low"] > min(quote["open"], quote["price"])
            or quote["high"] < max(quote["open"], quote["price"])
        ):
            raise Conflict("Verify daily price fields and session.")
        a, b = next(slots(spans, "1d"))
        if a <= stamp < b and (not past or past[-1]["start"] < a):
            past.append(
                point(
                    a,
                    b,
                    dict(quote, close=quote["price"]),
                    a,
                    "Forming" if at < b else "Incomplete",
                    kind="Provider day so far",
                )
            )
        return past, detail, False
    by_time = {r["start"]: r for r in past}
    for r in rows:
        old = by_time.get(r["start"])
        if old:
            if r["state"] == "Complete" and any(
                old[k] != r[k] for k in ("open", "high", "low", "close")
            ):
                old["state"] = "Incomplete"
                detail["warning"] = "Conflicting live and archive observations."
            continue
        by_time[r["start"]] = r
    merged = sorted(by_time.values(), key=lambda r: r["start"])
    for i, r in enumerate(merged):
        if "anchor" not in r:
            session = book.session(book.listing(q.instrument, r["start"]), r["start"])
            r.update(anchor=session.start, boundary=session.end)
        if i:
            r["breakBefore"] = (
                r["start"] != merged[i - 1]["end"] and r["start"] != r["anchor"]
            )
    return aggregate(merged, "1m", q.interval), detail, False


@router.post("")
def chart(request: Request, q: Query):
    service = workers(request)
    at = datetime.now(IST)
    if q.result:
        if q.live or q.instrument or q.start or q.end:
            raise Conflict(
                "Saved results use only their original observation boundaries."
            )
        result = saved_backtest(q.result)
        if not hasattr(result, "bar_records"):
            raise Conflict("Original evidence unavailable.")
        market = evidence(request, q.result)["market"]
        if market and market.get("archive"):
            permit(
                Dataset(
                    instrument=market["signal"],
                    source=market["archive"]["source"],
                    interval=market["source_interval"],
                ),
                "use",
            )
        rows = recorded(result, market, q.cursor, q.interval)
        detail = {
            "source": "Saved research",
            "revision": q.result,
            "original_interval": result.timeframe,
            "archive": (market or {}).get("archive"),
            "parameters": result.strategy_params,
            "identity": (market or {}).get("signal", result.symbol),
            "provider": (market or {}).get("source", "Unknown"),
            "basis": next(
                (r.get("basis") for r in (market or {}).get("data", [])), "Unknown"
            ),
            "verification": result.evidence_status,
        }
        more = False
    else:
        book, _ = service.market.current()
        if not book or not q.instrument:
            raise Conflict("Choose a verified listing.")
        try:
            rows, detail, more = (live if q.live else history)(service, book, q, at)
        except Conflict:
            raise
        except (ValueError, OverflowError) as exc:
            raise Conflict(
                "Verify the market calendar, dates and observations."
            ) from exc
    if len(rows) * len(q.studies) > 1500000:
        raise Conflict(
            "Reduce the indicator count or choose an earlier end date for this history."
        )
    calculate(rows, q.studies)
    if q.start and not q.result and not q.live:
        earlier = next((r for r in reversed(rows) if r["start"].date() < q.start), None)
        rows = [r for r in rows if r["start"].date() >= q.start]
        if (
            rows
            and earlier
            and earlier["state"] == "Complete"
            and not rows[0].get("breakBefore")
        ):
            rows[0]["previousInterest"] = earlier["interest"]
    if len(rows) > q.limit:
        previous = rows[-q.limit - 1]
        if previous["state"] == "Complete" and not rows[-q.limit].get("breakBefore"):
            rows[-q.limit]["previousInterest"] = previous["interest"]
    detail["calculations"] = VERSION
    return {
        "rows": rows[-q.limit :],
        "more": more or len(rows) > q.limit,
        "detail": detail,
    }
