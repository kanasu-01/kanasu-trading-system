"""Owner-only market browsing, preparation and explicit historical acquisition."""

import json
import os
from datetime import datetime, timedelta
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Query, Request
from pydantic import AwareDatetime

from api.live_service import Watch
from core.market_data.collection import Change
from api.history_service import backup, jobs
from api.routes.activities import workers
from core.market_data.archive import Dataset, audit_event, capacity, combine, permit
from core.market_data.historical_coverage import TimeRange
from core.market_data.history_csv import TEMPLATE, Import, exchange, export_csv
from core.market_data.history_plan import RequestPlan, inspect
from core.market_data.market_store import Save, group_members, read
from core.market_data.reference import IST, Period, Text
from core.market_data.retention import Removal, remove
from core.market_data.selection import MINUTES, Selection, inspect_selection
from core.research.activities import Conflict, configuration
from core.research.saved_backtest import LegacyBacktest, SavedBacktestMissing, load_saved_backtest

router = APIRouter(prefix="/api/market")


@router.get("/instrument-master")
def instrument_master(request: Request):
    return workers(request).instrument_master.status()


@router.post("/instrument-master/download")
def download_instrument_master(request: Request):
    return workers(request).instrument_master.download()


@router.post("/instrument-master/update")
def update_instrument_master(
    request: Request, snapshot: str | None = Query(None, pattern=r"^[a-f0-9]{64}$")
):
    return workers(request).instrument_master.apply(snapshot)


@router.post("/instrument-master/schedule")
def instrument_master_schedule(request: Request, enabled: bool):
    return workers(request).instrument_master.change_schedule(enabled)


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
        selection = inspect_selection(book, choice, now)
        if choice.activity == "Backtesting" and choice.through:
            at = datetime.fromisoformat(selection["at"])
            roles = [
                (
                    "Signal",
                    selection["signal"]["id"],
                    choice.strategy,
                    at,
                    choice.through,
                ),
                (
                    "Execution",
                    selection["execution"]["id"],
                    choice.resolution,
                    at,
                    choice.through,
                ),
            ]
            if choice.warmup:
                roles.append(
                    ("Warm-up", choice.signal, choice.strategy, choice.warmup, at)
                )
            datasets = store.archive.datasets() + [
                dict(
                    **m.model_dump(),
                    first=m.start.date().isoformat(),
                    last=m.end.date().isoformat(),
                )
                for m in book.legacy
            ]
            for role, key, interval, start, end in roles:
                sources = {
                    d["source"]
                    for d in datasets
                    if d["instrument"] == key
                    and d["basis"] == "raw"
                    and d["interval"] in (interval, "1m")
                    and d["first"] <= end.astimezone(IST).date().isoformat()
                    and d["last"] >= start.astimezone(IST).date().isoformat()
                }
                if len(sources) > 1:
                    selection["data"][role] = "Verify source"
                elif sources:
                    dataset = Dataset(
                        instrument=key, source=sources.pop(), interval=interval
                    )
                    try:
                        with store.archive.connection() as db:
                            coverage = inspect(
                                store.archive, db, book, dataset, TimeRange(start, end)
                            )
                        selection["data"][role] = (
                            coverage["status"]
                            if not coverage["disputed"]
                            else "Disputed"
                        )
                    except ValueError:
                        selection["data"][role] = "Verify source and calendar"
            selection["missing"] = [
                f"{role} · {state}. Check historical data."
                for role, state in selection["data"].items()
                if state not in ("Complete", "Available")
            ]
        return dict(
            selection,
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
    if row is None:
        # Study jobs use the same saved result, but are not standalone activities.
        # Its verified manifest contains the frozen market inputs for a planned Backtest.
        try:
            _, _, _, manifest, _ = load_saved_backtest(
                service.config.research_database_path,
                service.config.research_artifact_root,
                result,
            )
            registered = manifest["strategy_params"].get("configuration")
            if registered:
                plan = json.loads(registered).get("market", {}).get("historical_plan")
                if plan:
                    market = plan["test"]
        except (SavedBacktestMissing, LegacyBacktest):
            pass
        except (KeyError, TypeError, ValueError) as error:
            raise Conflict("Recorded Backtest market inputs could not be verified.") from error
    if market:
        service.market.current(market["version"])
    return {"market": market}


@router.post("/history/reference")
def update_reference(request: Request):
    path = os.getenv("KANASU_MARKET_REFERENCE")
    if not path:
        raise Conflict("Configure the authorized reference release on the server.")
    market = workers(request).market
    if not market.update(path):
        raise Conflict(
            "Reference update failed. Previous verified releases are preserved."
        )
    return market.records()[1]


@router.get("/history")
def inventory(request: Request):
    service = workers(request).history
    with service.store.connection() as db:
        activities = list(jobs(db))
    datasets = service.archive.datasets(details=True)
    book, _ = service.market.current()
    if book:
        for d in datasets:
            rows = [item for item in book.listings if item.id == d["instrument"]]
            if rows:
                item = max(rows, key=lambda r: r.start)
                d.update(
                    name=item.name,
                    symbol=item.symbol,
                    exchange=item.exchange,
                    kind=item.kind,
                    lifecycle=item.status,
                    expiry=item.expiry,
                )
    return dict(
        storage=capacity(service.archive.path),
        datasets=datasets,
        legacy=[m.model_dump(mode="json") for m in book.legacy] if book else [],
        jobs=activities,
        policy=service.service.config.historical_source_policy.value,
        template=TEMPLATE,
        calculated=combine.cache_info().currsize,
    )


@router.post("/history/check")
def check_history(request: Request, body: RequestPlan):
    try:
        return workers(request).history.preview(body)
    except Conflict:
        raise
    except ValueError:
        raise Conflict(
            "Verify historical membership, contract and calendar dates."
        ) from None


@router.post("/history/start")
def start_history(request: Request, body: RequestPlan, key: UUID, token: Text):
    return workers(request).history.start(body, str(key), token)


@router.post("/history/control")
def control_history(
    request: Request, key: UUID, action: Literal["pause", "resume", "cancel", "retry"]
):
    return workers(request).history.control(str(key), action)


@router.post("/history/import")
def import_history(request: Request, body: Import):
    service = workers(request).history
    try:
        result = exchange(service.market, service.archive, body)
    except Conflict:
        raise
    except ValueError:
        raise Conflict("Verify listing and calendar before import.") from None
    if result["confirmed"] and not result.get("replayed"):
        result["backup"] = backup()
    return result


class Range(Period):
    dataset: Dataset


@router.post("/history/export")
def export_history(request: Request, body: Range):
    service = workers(request).history
    book, _ = service.market.current()
    if not book:
        raise Conflict("Verify the historical reference first.")
    return dict(csv=export_csv(service.archive, book, body.dataset, body))


@router.post("/history/revisions")
def revisions(request: Request, body: Range):
    service = workers(request).history
    permit(body.dataset, "use")
    result = []
    with service.archive.connection() as db:
        if db is not None:
            for row in db.execute(
                "SELECT * FROM historical_events WHERE dataset=? AND day BETWEEN ? AND ? ORDER BY revision DESC",
                (
                    body.dataset.key,
                    body.start.astimezone(IST).date().isoformat(),
                    body.end.astimezone(IST).date().isoformat(),
                ),
            ):
                event = audit_event(row)
                entries = [
                    c
                    for c in event["changes"]
                    if body.contains(datetime.fromisoformat(c["bar"]["start"]))
                ]
                if "receipt" in event:
                    receipt = event["receipt"]
                    result.append(
                        dict(
                            at=event["at"],
                            reason=event["reason"],
                            **{
                                k: receipt[k]
                                for k in (
                                    "accepted",
                                    "duplicates",
                                    "rejected",
                                    "conflicts",
                                )
                            },
                        )
                    )
                if event.get("removed"):
                    result.append(
                        dict(
                            revision=row[0],
                            at=event["at"],
                            reason=event["reason"],
                            reproducible=False,
                        )
                    )
                if entries:
                    result.append(
                        dict(
                            revision=row[0],
                            at=event["at"],
                            reason=event["reason"],
                            count=len(entries),
                            observations=entries[:10],
                        )
                    )
    return result


@router.post("/history/removal")
def remove_history(request: Request, body: Removal):
    return remove(workers(request).history, body, jobs)


@router.post("/history/clear")
def clear_calculated():
    combine.cache_clear()
    return {"cleared": True}


@router.get("/collection")
def collection(request: Request):
    return workers(request).history.collector.status()


@router.post("/collection")
def change_collection(request: Request, body: Change):
    return workers(request).history.collector.change(body)


@router.post("/live")
def live(request: Request, body: Watch):
    return workers(request).live.watch(body)
