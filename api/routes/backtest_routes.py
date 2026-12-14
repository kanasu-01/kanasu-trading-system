import logging

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from api.application_catalog import backtest_config_payload
from api.backtest_application import execute_backtest_request, get_saved_backtest, list_saved_backtests
from core.research.saved_backtest import LegacyBacktest, SavedBacktestMissing
from api.models.backtest_models import (
    BacktestConfigResponse,
    BacktestRunRequest,
    BacktestRunResponse,
    SavedBacktestOption,
)
from api.models.common_models import ApiErrorResponse


router = APIRouter()
logger = logging.getLogger(__name__)


@router.get(
    "/config",
    response_model=BacktestConfigResponse,
)
async def get_backtest_config() -> BacktestConfigResponse:
    return BacktestConfigResponse.model_validate(
        backtest_config_payload()
    )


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
):
    try:
        return await run_in_threadpool(
            execute_backtest_request,
            request,
        )
    except Exception:
        logger.exception(
            "Backtest API execution failed"
        )

        error = ApiErrorResponse(
            code="backtest_execution_failed",
            message="Backtest execution failed",
        )

        return JSONResponse(
            status_code=500,
            content=error.model_dump(),
        )


def _unavailable(status: int, code: str, message: str):
    return JSONResponse(status_code=status, content=ApiErrorResponse(
        code=code, message=message,
    ).model_dump())


@router.get("/results", response_model=list[SavedBacktestOption])
def saved_backtests():
    try:
        return list_saved_backtests()
    except Exception:
        logger.exception("Saved Backtest list unavailable")
        return _unavailable(500, "history_unavailable", "Saved Backtests are unavailable.")


@router.get("/results/{evidence_id}", response_model=BacktestRunResponse)
def saved_backtest(evidence_id: str):
    try:
        return get_saved_backtest(evidence_id)
    except SavedBacktestMissing:
        return _unavailable(404, "result_missing", "Saved Backtest not found.")
    except LegacyBacktest:
        return _unavailable(
            409, "legacy_result",
            "Complete executions, incurred charges and financial Replay are unavailable for this older result.",
        )
    except Exception:
        logger.exception("Saved Backtest verification failed")
        return _unavailable(
            409, "result_unverified",
            "Saved Backtest records could not be verified. Financial results and Replay are unavailable.",
        )
