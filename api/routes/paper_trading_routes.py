import logging
from core.research.activities import Conflict
from core.logging.events import context

from fastapi import APIRouter, Request
from api.routes.activities import workers
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from api.application_catalog import (
    paper_trading_config_payload,
)
from api.models.common_models import (
    ApiErrorResponse,
)
from api.models.paper_trading_models import (
    PaperTradingConfigResponse,
    PaperTradingStartRequest,
    PaperTradingStartResponse,
    PaperTradingStatusResponse,
    PaperTradingStopResponse,
)
from api.paper_trading_application import (
    PaperLifecycleConflict,
    paper_trading_application,
)


router = APIRouter()
logger = logging.getLogger(__name__)


def _error_response(
    *,
    status_code: int,
    code: str,
    message: str,
) -> JSONResponse:
    error = ApiErrorResponse(
        code=code,
        message=message,
    )

    return JSONResponse(
        status_code=status_code,
        content=error.model_dump(),
    )


@router.get(
    "/config",
    response_model=PaperTradingConfigResponse,
)
async def get_paper_trading_config(http: Request = None) -> PaperTradingConfigResponse:
    payload = paper_trading_config_payload()
    payload["strategies"] = []
    if http and getattr(http.app.state, "activities", None):
        from api.strategy_research import paper_options

        payload["strategies"] = await run_in_threadpool(paper_options, workers(http))
    return PaperTradingConfigResponse.model_validate(payload)


@router.post(
    "/start",
    response_model=PaperTradingStartResponse,
    responses={
        409: {"model": ApiErrorResponse},
        422: {"model": ApiErrorResponse},
        500: {"model": ApiErrorResponse},
    },
)
async def start_paper_trading(
    request: PaperTradingStartRequest,
    http: Request = None,
):
    if http:
        if context.get():
            context.set(
                context.get()
                | {"strategy": request.strategy_id, "instrument": request.symbol}
            )
        from api.strategy_research import start_paper

        try:
            key = http.headers.get("X-Request-ID")
            if not key or not request.strategy_id.startswith("sha256:"):
                raise Conflict("Select a qualified saved strategy before starting.")
            history = await run_in_threadpool(
                start_paper,
                workers(http),
                request.strategy_id,
                key,
                request.symbol,
                request.instrument_id,
            )
            status = await run_in_threadpool(paper_trading_application.status)
            if not status.snapshot or not any(
                s.session_id == status.snapshot.session_id for s in history.sessions
            ):
                raise Conflict(
                    "Check the registered Paper session history before retrying."
                )
            return PaperTradingStartResponse.model_validate(
                status.snapshot.model_dump()
            )
        except Conflict as exc:
            return _error_response(
                status_code=409, code="paper_unavailable", message=str(exc)
            )
        except RuntimeError:
            logger.exception("Paper trading API start failed")
            return _error_response(
                status_code=500,
                code="paper_start_failed",
                message="Paper trading start failed. Check qualification, account recovery and current status.",
            )
        except (LookupError, ValueError, OSError):
            return _error_response(
                status_code=409,
                code="paper_unavailable",
                message="Check qualification, market readiness, funds and account recovery before starting.",
            )
    if context.get():
        context.set(context.get() | dict(strategy=request.strategy_id, instrument=request.symbol))
    try:
        result = await run_in_threadpool(
            paper_trading_application.start,
            request,
        )
        if context.get() and getattr(result,"session_id",None):
            context.set(context.get() | dict(activity=result.session_id))
        return result
    except Conflict as exc:
        return _error_response(status_code=409,code="market_unavailable",message=str(exc))
    except PaperLifecycleConflict:
        return _error_response(
            status_code=409,
            code="paper_lifecycle_conflict",
            message="Paper trading lifecycle conflict",
        )
    except Exception:
        logger.exception(
            "Paper trading API start failed"
        )

        return _error_response(
            status_code=500,
            code="paper_start_failed",
            message="Paper trading start failed",
        )


@router.get(
    "/status",
    response_model=PaperTradingStatusResponse,
    responses={
        500: {"model": ApiErrorResponse},
    },
)
async def get_paper_trading_status():
    try:
        return await run_in_threadpool(
            paper_trading_application.status
        )
    except PaperLifecycleConflict:
        return _error_response(status_code=409, code="in_progress",
                               message="Starting Paper Trading. Refresh status before continuing.")
    except Exception:
        logger.exception(
            "Paper trading API status failed"
        )

        return _error_response(
            status_code=500,
            code="paper_status_failed",
            message="Paper trading status failed",
        )


@router.post(
    "/stop",
    response_model=PaperTradingStopResponse,
    responses={
        409: {"model": ApiErrorResponse},
        500: {"model": ApiErrorResponse},
    },
)
async def stop_paper_trading():
    try:
        return await run_in_threadpool(
            paper_trading_application.stop
        )
    except PaperLifecycleConflict:
        return _error_response(
            status_code=409,
            code="paper_lifecycle_conflict",
            message="Paper trading lifecycle conflict",
        )
    except Exception:
        logger.exception(
            "Paper trading API stop failed"
        )

        return _error_response(
            status_code=500,
            code="paper_stop_failed",
            message="Paper trading stop failed",
        )
