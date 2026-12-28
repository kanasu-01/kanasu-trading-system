import asyncio
import logging
from core.logging.events import context, emit
from core.market_data.historical_retrieval import IncompleteHistoricalCoverageError
from threading import Lock
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Header, Request
from core.research.activities import ACTIVE, Conflict
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from api.application_catalog import backtest_config_payload
from core.security.store import security_store
from core.strategies.library import choices
from api.backtest_application import (
    backtest_request_status,
    execute_backtest_request,
    get_saved_backtest,
    list_backtest_rows,
    list_saved_backtests,
    summarize_saved_backtest,
)
from api.models.backtest_models import (
    BacktestConfigResponse,
    BacktestRunRequest,
    BacktestRunResponse,
    ResultListRow,
    ResultSummary,
    SavedBacktestOption,
)
from api.models.common_models import ApiErrorResponse
from core.research.saved_backtest import LegacyBacktest, SavedBacktestMissing

router = APIRouter()
logger = logging.getLogger(__name__)


@router.get(
    "/config",
    response_model=BacktestConfigResponse,
)
async def get_backtest_config() -> BacktestConfigResponse:
    def options():
        with security_store().transaction() as (db, _):
            payload = backtest_config_payload()
            payload["strategies"] = list(choices(db))
            return BacktestConfigResponse.model_validate(payload)

    return await run_in_threadpool(options)


# Bridge the preparation interval before the catalog creates a RunAttempt.
# Like PaperTradingApplication this is scoped to the single application worker.
_active = set()
_lock = Lock()


@router.get("/activity")
def activity(request_id: UUID | None = None, http: Request = None):
    service = getattr(http.app.state, "activities", None) if http else None
    if service:
        with service.store.connection() as db:
            # A Walk-Forward runs as a marked Backtest activity and is counted separately.
            running = db.execute("""SELECT count(*) FROM activity_attempts WHERE kind='Backtest'
                AND json_extract(configuration,'$.walk_forward') IS NULL
                AND state IN ('queued','preparing','running','finalizing','stopping')""").fetchone()[0]
            if request_id:
                row = db.execute("SELECT state FROM activity_attempts WHERE id=? AND kind='Backtest'",
                                 (str(request_id),)).fetchone()
                if row and row[0] in ACTIVE:
                    return {"running": running, "state": row[0].upper()}
                status = backtest_request_status(str(request_id))
                if status:
                    return {"running": running, **status}
                if row:
                    return {"running": running, "state": row[0].upper()}
            return {"running": running, "state": "NO_ATTEMPT"}
    with _lock:
        running = len(_active)
        if request_id in _active:
            return {"running": running, "state": "RUNNING"}
    if request_id and (status := backtest_request_status(str(request_id))):
        return {"running": running, **status}
    return {"running": running, "state": "NO_ATTEMPT"}


@router.post(
    "/run",
    response_model=BacktestRunResponse,
    responses={
        422: {"model": ApiErrorResponse},
        500: {"model": ApiErrorResponse},
    },
)
async def run_backtest(
    request: BacktestRunRequest,
    request_id: Annotated[UUID | None, Header(alias="X-Request-ID")] = None,
    http: Request = None,
):
    identity = request_id or uuid4()
    service = getattr(http.app.state, "activities", None) if http else None
    if service:
        # Keep the original response contract. Only waiting belongs to the client.
        key = str(identity)
        row = await run_in_threadpool(service.submit, key, request)
        while row["state"] in ACTIVE:
            if service.unavailable.is_set():
                raise Conflict("Check research storage and activity status.")
            await asyncio.sleep(0.2)
            row = await run_in_threadpool(service.store.get, key)
        if row["state"] == "completed":
            return await run_in_threadpool(get_saved_backtest, row["evidence"])
        if row["reason"] and "Historical candles" in row["reason"]:
            return _unavailable(409, "history_missing", row["reason"])
        return _unavailable(409, "backtest_incomplete", row["reason"] or "Check activity status.")
    if context.get():
        context.set(context.get() | {
            "activity": str(identity),
            "strategy": request.strategy_id,
            "instrument": request.symbol,
        })
    with _lock:
        if identity in _active:
            return _unavailable(409, "in_progress", "Backtest already running.")
        _active.add(identity)
    try:
        if request_id and await run_in_threadpool(
            backtest_request_status, str(request_id)
        ):
            return _unavailable(
                409,
                "already_submitted",
                "Check the saved Backtest before submitting a new request.",
            )
        result = await run_in_threadpool(
            execute_backtest_request,
            request,
            **({"attempt_id": str(identity)} if request_id else {}),
        )
        if context.get() and getattr(result,"attempt_id",None):
            context.set(context.get() | dict(activity=result.attempt_id))
        return result
    except IncompleteHistoricalCoverageError:
        emit("history_missing","ERROR",service="Historical Data")
        return _unavailable(409,"history_missing","Historical candles are missing. Check coverage or change the date range.")
    except Exception:
        logger.exception("Backtest API execution failed")

        error = ApiErrorResponse(
            code="backtest_execution_failed",
            message="Backtest execution failed",
        )

        return JSONResponse(
            status_code=500,
            content=error.model_dump(),
        )
    finally:
        with _lock:
            _active.discard(identity)


def _unavailable(status: int, code: str, message: str):
    return JSONResponse(
        status_code=status,
        content=ApiErrorResponse(
            code=code,
            message=message,
        ).model_dump(),
    )


@router.get("/results", response_model=list[SavedBacktestOption])
def saved_backtests():
    try:
        return list_saved_backtests()
    except Exception:
        logger.exception("Saved Backtest list unavailable")
        return _unavailable(
            500, "history_unavailable", "Saved Backtests are unavailable."
        )


# Separate from /results: Replay chooses from that list and must not see outcomes.
@router.get("/result-rows", response_model=list[ResultListRow])
def result_rows():
    try:
        return list_backtest_rows()
    except Exception:
        logger.exception("Saved Backtest list unavailable")
        return _unavailable(
            500, "history_unavailable", "Saved Backtests are unavailable."
        )


@router.get("/result-rows/{evidence_id}", response_model=ResultSummary)
def result_row(evidence_id: str):
    try:
        return summarize_saved_backtest(evidence_id)
    except SavedBacktestMissing:
        return _unavailable(404, "result_missing", "Saved Backtest not found.")
    except Exception:
        logger.exception("Saved Backtest verification failed")
        return _unavailable(
            409, "result_unverified", "Saved Backtest records could not be verified."
        )


@router.get("/results/{evidence_id}", response_model=BacktestRunResponse)
def saved_backtest(evidence_id: str):
    try:
        return get_saved_backtest(evidence_id)
    except SavedBacktestMissing:
        return _unavailable(404, "result_missing", "Saved Backtest not found.")
    except LegacyBacktest:
        return _unavailable(
            409,
            "legacy_result",
            "Complete executions, incurred charges and financial Replay are unavailable for this older result.",
        )
    except Exception:
        logger.exception("Saved Backtest verification failed")
        return _unavailable(
            409,
            "result_unverified",
            "Saved Backtest records could not be verified. Financial results and Replay are unavailable.",
        )
