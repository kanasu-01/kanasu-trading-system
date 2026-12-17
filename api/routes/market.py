"""Owner-only market browsing and preparation. No activity side effects."""

from datetime import datetime, timedelta

from fastapi import APIRouter, Request
from pydantic import AwareDatetime

from api.routes.activities import workers
from core.market_data.historical_coverage import TimeRange
from core.market_data.market_store import Save, group_members, read
from core.market_data.reference import IST
from core.market_data.selection import MINUTES, Selection, inspect_selection
from core.research.activities import Conflict, configuration

router = APIRouter(prefix="/api/market")


@router.get("")
def browse(
    request: Request,
    at: AwareDatetime | None = None,
    historical: bool = False,
    version: int | None = None,
):
    store = workers(request).market
    rows, last = store.records()
    now = datetime.now(IST)
    at = at or now
    try:
        book, number = store.current(version)
    except Conflict:
        if version:
            raise
        book, number = None, 0
    result = dict(
        version=number, checked=now, at=at, records=rows, check=last, items=[]
    )
    if not book:
        return result
    result.update(source=book.source, verified=book.verified)
    today = {r.id for r in book.listings if r.active(now)}
    for item in book.listings:
        if not historical and not (item.contains(at) and item.known <= at):
            continue
        status = "Check period"
        if not item.active(at):
            status = "Outside verified trading life"
        elif item.kind == "Index":
            status = "Analysis only"
        elif not item.executable(at):
            status = "Unknown specifications"
        elif item.id not in today:
            status = "Historical only"
        if (
            item.kind == "Equity"
            and item.symbol == "RELIANCE"
            and item.exchange == "NSE"
        ):
            simulation = "Check at start"
        else:
            simulation = "Unsupported"
        result["items"].append(
            dict(**item.model_dump(mode="json"), use=status, simulation=simulation)
        )
    return result


@router.get("/details")
def details(request: Request, key: str, at: AwareDatetime, version: int):
    book, _ = workers(request).market.current(version)
    if not book:
        raise Conflict("Missing market records.")
    items = [r for r in book.listings if r.id == key]
    if not items:
        raise Conflict("Check listing identity.")
    item = items[0]
    return dict(
        listings=items,
        mappings=[r for r in book.bindings if r.instrument == key],
        sessions=[
            s
            for s in book.sessions
            if (s.exchange, s.segment) == (item.exchange, item.segment)
            and s.instrument in (None, key)
            and s.start.astimezone(IST).date() == at.astimezone(IST).date()
        ],
        coverage=[r for r in book.coverage if r.instrument == key],
        availability={
            interval: book.availability(
                key,
                interval,
                TimeRange(at, at + timedelta(microseconds=1)),
                datetime.now(IST),
            )
            for interval in MINUTES
        },
    )


@router.post("/preview")
def preview(request: Request, choice: Selection):
    store = workers(request).market
    book, number = store.current()
    if not book:
        raise Conflict("Load verified market records before checking this period.")
    with store.activities.connection() as db:
        group = group_members(db, choice)
    if group and choice.signal not in group:
        raise Conflict("Choose a signal from this group.")
    now = datetime.now(IST)
    try:
        return dict(
            inspect_selection(book, choice, now),
            version=number,
            checked=now,
            group=group,
        )
    except ValueError as exc:
        raise Conflict(str(exc)) from exc


@router.put("")
def save(request: Request, body: Save):
    return workers(request).market.save(body)


@router.get("/evidence")
def evidence(request: Request, result: str):
    service = workers(request)
    with service.store.connection() as db:
        if result.startswith("paper:"):
            saved = read(db, result)
            return {"market": saved["market"] if saved else None}
        row = db.execute(
            "SELECT * FROM activity_attempts WHERE evidence=? AND kind='Backtest'",
            (result,),
        ).fetchone()
    market = configuration(row).get("market") if row else None
    if market:
        service.market.current(market["version"])
    return {"market": market}
