"""Authenticated library and review. Starting an activity belongs to its workspace."""

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Request
from pydantic import ValidationError

from api.models.backtest_models import BacktestRunRequest
from api.routes.activities import Identity, workers
from api.routes.charts import Query
from api.routes.charts import history as chart_history
from api.routes.drafts import Update
from api.strategy_research import assess, links, submit_registered
from core.market_data.reference import IST
from core.research.activities import ACTIVE, Conflict, configuration
from core.security.store import security_store
from core.security.workspace import read
from core.strategies.conditions import Evaluation
from core.strategies.library import (
    Action,
    Draft,
    finalize,
    identities,
    key,
    load,
    manage,
    save_draft,
    NamedSetup,
    save_setup,
)

router = APIRouter(prefix="/api")


def view(db, identity):
    current, item = load(db, identity)
    version, snapshot = read(db, key(identity) + "/draft")
    has = snapshot and snapshot.values is not None
    return {
        "current": current,
        "revision": len(item.revisions) if item else 0,
        "version": version,
        "base": snapshot.base if has else current,
        "saved": snapshot.saved if has else None,
        "values": snapshot.values if has else item.editable() if item else Draft(execution_mode="Same instrument"),
    }


@router.get("/workspace/strategy/{identity}")
def draft(identity: UUID):
    with security_store().transaction() as (db, _):
        return view(db, identity)


@router.put("/workspace/strategy/{identity}")
def save(identity: UUID, body: Update[Draft | None]):
    with security_store().transaction() as (db, now):
        save_draft(
            db, identity, body.version, body.base, body.request, now, body.values
        )
        return view(db, identity)


def issues(error):
    if isinstance(error, ValidationError):
        return [
            {"field": ".".join(map(str, e["loc"])), "message": e["msg"]}
            for e in error.errors(include_input=False, include_context=False)[:30]
        ]
    return [{"field": "", "message": str(error)}]


@router.post("/strategies/inspect")
def inspect_conditions(request: Request, body: Draft, query: Query, at: int):
    if body.execution_mode:
        raise Conflict("Choose a named setup with verified history before inspecting signals.")
    service = workers(request)
    try:
        rules, _ = body.resolve()
        book, _ = service.market.current()
        rules.check_roles(book)
        if (
            query.live
            or query.result
            or query.instrument != rules.signal
            or query.interval != rules.interval
        ):
            raise Conflict(
                "Select the strategy signal, historical data and matching interval."
            )
        rows, _, _ = chart_history(
            service, book, query, datetime.now(IST), prepare=True
        )
        rows = [row for row in rows if row["start"].timestamp() <= at]
        if (
            not rows
            or rows[-1]["start"].timestamp() != at
            or rows[-1]["state"] != "Complete"
        ):
            raise Conflict("Select an available completed historical candle.")
        return rules.inspect(Evaluation(rows))
    except Conflict:
        raise
    except (ValueError, OverflowError) as exc:
        raise Conflict(
            "Check the strategy, session and historical observations."
        ) from exc


@router.post("/strategies/review")
def review(request: Request, body: Draft):
    try:
        rules, values = body.resolve()
        if not body.execution_mode:
            rules.check_roles(workers(request).market.current()[0])
        return dict(
            **rules.review(), values=values, alternatives=body.alternatives(), issues=[]
        )
    except ValueError as exc:
        return {"issues": issues(exc)}


@router.post("/strategies/{identity}/save")
def publish(request: Request, identity: UUID, body: Update[None]):
    try:
        with security_store().transaction() as (db, now):
            finalize(
                db,
                identity,
                body.version,
                body.base,
                body.request,
                now,
                lambda r: r.check_roles(workers(request).market.current()[0]),
            )
            return view(db, identity)
    except Conflict:
        raise
    except ValueError as exc:
        raise Conflict(issues(exc)[0]["message"]) from exc


def attempts(request, identity):
    # Read every row and close the database before the caller uses them. Loading a
    # saved result takes seconds, and an open read blocks everything that writes.
    with workers(request).store.connection() as db:
        rows = db.execute(
            "SELECT * FROM activity_attempts WHERE owner=1 ORDER BY created DESC"
        ).fetchall()
    for row in rows:
        payload = configuration(row)
        if payload.get("request", {}).get("strategy_id") == str(identity):
            yield row, payload


# What the Strategies list shows of a saved result. A saved result never changes,
# so it is loaded and verified once while Kanasu runs, not on every list.
RESULTS = {}


def listed_result(database, evidence):
    key = (str(database), evidence)
    if key not in RESULTS:
        from api.backtest_application import get_saved_backtest

        saved = get_saved_backtest(evidence)
        RESULTS[key] = dict(
            strategy_id=saved.strategy_id,
            strategy_params=saved.strategy_params,
            summary=saved.summary,
            standalone=saved.standalone,
        )
    return RESULTS[key]


def references(request, identity):
    states = [r["state"] for r, _ in attempts(request, identity)]
    service = workers(request)
    from core.portfolio.paper_records import PaperFinancialStore

    ledger = PaperFinancialStore(service.config.research_database_path, owner_id=1)
    retained = False
    if ledger.path.exists():
        try:
            account = ledger.current()
        except (ValueError, OSError):
            return True, True
        retained = any(
            e.allocation and e.allocation.strategy == str(identity)
            for e in account.entries
        )
        released = {e.linked_entry for e in account.entries if e.linked_entry}
        if (
            any(a.strategy == str(identity) for a, *_ in account.exposures)
            or any(h.allocation.strategy == str(identity) for h in account.holdings)
            or any(
                e.kind == "RESERVE"
                and e.entry_id not in released
                and e.allocation.strategy == str(identity)
                for e in account.entries
            )
            or retained
            and account.discrepancy
        ):
            return True, True
    if not service.wfa:
        from api.strategy_research import plans

        if any(
            binding.selection.identity == identity for _, _, binding in plans(service)
        ):
            # Losing a provider binding does not release a retained trial.
            return True, True
        records = []
    else:
        records = list(links(service, identity))
    return any(state in (*ACTIVE, "restricted") for state in states) or any(
        r["active"] for r in records
    ), bool(states or records or retained)


@router.post("/strategies/{identity}/manage")
def action(request: Request, identity: UUID, body: Update[Action]):
    try:
        with security_store().transaction() as (db, now):
            target = manage(
                db,
                identity,
                body.version,
                body.request,
                now,
                body.values,
                lambda i: references(request, i),
            )
            return {"id": target}
    except Conflict:
        raise
    except ValueError as exc:
        raise Conflict(issues(exc)[0]["message"]) from exc


@router.put("/strategies/{identity}/setups/{setup_id}")
def put_setup(request: Request, identity: UUID, setup_id: UUID, body: Update[NamedSetup]):
    book, _ = workers(request).market.current()
    try:
        with security_store().transaction() as (db, now):
            return {"revision": save_setup(
                db, identity, setup_id, body.values, body.version, body.request, now, book
            )}
    except ValueError as exc:
        raise Conflict(issues(exc)[0]["message"]) from exc


@router.get("/strategies")
def library(request: Request):
    result = []
    try:
        book, _ = workers(request).market.current()
        listings = {i.id: i for i in book.listings} if book else {}
    except (ValueError, RuntimeError, OSError):
        listings = {}
    with security_store().transaction() as (db, _):
        for identity in identities(db):
            version, saved = read(db, key(identity))
            _, draft = read(db, key(identity) + "/draft")
            has = draft and draft.values is not None
            if not has and not (saved and saved.values):
                continue
            _, item = load(db, identity)
            incompatible = []
            if item:
                for ident, record in item.sets.items():
                    if not record.deleted:
                        try:
                            item.editable().resolve(record.versions[-1])
                        except ValueError:
                            incompatible.append(ident)
            listing = (
                listings.get(item.at(len(item.revisions)).rules.get("signal"))
                if item
                else None
            )
            result.append(
                {
                    "id": identity,
                    "exchange": listing.exchange if listing else None,
                    "instrumentType": listing.kind if listing else None,
                    "version": version,
                    "record": item,
                    "incompatible": incompatible,
                    "draft": draft.values.get("name", "") if has else None,
                    "changed": max(
                        draft.saved if has else 0, saved.saved if saved else 0
                    ),
                }
            )
    return sorted(result, key=lambda x: (-x["changed"], str(x["id"])))


@router.get("/strategies/{identity}/history")
def history(request: Request, identity: UUID):
    with security_store().transaction() as (db, _):
        if not load(db, identity)[1]:
            raise Conflict("Strategy unavailable.")
    result = []
    for row, payload in attempts(request, identity):
        if payload.get("walk_forward"):
            continue  # Walk-Forward runs are listed on the Walk-Forward screen.
        item = {
            k: row[k]
            for k in (
                "id",
                "activity",
                "kind",
                "state",
                "reason",
                "created",
                "updated",
                "evidence",
            )
        }
        item.update(
            inputs=payload["request"],
            values=payload["binding"]["values"],
            market=payload["market"]["version"],
            software=payload["software"],
        )
        if row["state"] == "completed" and row["evidence"]:
            try:
                saved = listed_result(
                    workers(request).config.research_database_path, row["evidence"]
                )
                if (
                    saved["strategy_id"] != str(identity)
                    or saved["strategy_params"] != payload["binding"]
                ):
                    raise Conflict("Mismatched strategy evidence.")
                item["summary"] = saved["summary"]
                if saved["standalone"]:
                    item["before_fees"] = True
            except (ValueError, RuntimeError, OSError):
                item["reason"] = "Evidence could not be verified."
        result.append(item)
    return result


@router.get("/strategies/studies")
def studies(request: Request):
    service = workers(request)
    with service.store.connection() as db:
        return {
            "ready": bool(service.wfa),
            "studies": [
                dict(r)
                for r in db.execute(
                    "SELECT study_id,display_title FROM studies WHERE archived=0 ORDER BY display_title"
                )
            ],
        }


@router.post("/strategies/studies/{study}/run", status_code=202)
def register(
    request: Request, study: str, body: BacktestRunRequest, request_id: Identity
):
    try:
        return submit_registered(workers(request), str(request_id), study, body)
    except Conflict:
        raise
    except (RuntimeError, ValueError, OSError) as exc:
        raise Conflict(
            "Verify the saved configuration, Study, market and research bindings."
        ) from exc


@router.get("/strategies/{identity}/research")
def research(request: Request, identity: UUID):
    with security_store().transaction() as (db, _):
        if not load(db, identity)[1]:
            raise Conflict("Strategy unavailable.")
    service = workers(request)
    if not service.wfa:
        raise Conflict(
            "Registered research bindings unavailable. Qualification unknown."
        )
    return list(links(service, identity))


@router.post("/strategies/assess/{trial}")
def assess_trial(request: Request, trial: str):
    try:
        return assess(workers(request), trial)
    except Conflict:
        raise
    except (ValueError, RuntimeError, OSError) as exc:
        raise Conflict(
            "Qualification unavailable. Verify the policy and original evidence."
        ) from exc


@router.get("/orders/paper/financial")
def paper_financial(request: Request):
    from core.portfolio.paper_records import PaperFinancialStore

    store = PaperFinancialStore(
        workers(request).config.research_database_path, owner_id=1
    )
    if not store.path.exists():
        return None
    try:
        history = store.current()
        if history.discrepancy:
            raise Conflict("Reconcile the Paper account before using balances.")
        return history.summary()
    except (OSError, ValueError) as exc:
        raise Conflict("Paper financial history unavailable. Check recovery.") from exc


@router.get("/orders/paper")
def paper_orders(request: Request):
    """Read the verified owner ledger without provisioning or activating it."""
    from core.portfolio.paper_records import PaperFinancialStore

    store = PaperFinancialStore(
        workers(request).config.research_database_path, owner_id=1
    )
    if not store.path.exists():
        return []
    try:
        return store.current().orders
    except (OSError, ValueError) as exc:
        raise Conflict("Check the shared Paper account before reading orders.") from exc
