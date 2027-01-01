import asyncio
import logging
import sqlite3
from contextlib import asynccontextmanager, suppress
from datetime import datetime, timezone

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from api.activity_service import ActivityService
from api.paper_service import PaperService
from api.practice_service import PracticeDesk
from api.research_workers import historical_binding
from api.routes.activities import router as activities_router
from api.backtest_workflow import router as backtest_workflow_router
from api.stock_runs import router as stock_runs_router
from api.routes.walk_forward import router as walk_forward_router
from api.routes.market import router as market_router
from api.routes.charts import router as charts_router
from core.research.activities import Conflict, execution_lease
from api.diagnostics import RequestDiagnostics, router as diagnostics_router
from core.backup.maintenance import lease
from core.backup.service import Backups
from core.research.scheduling import backup_handlers
from core.logging.events import emit
from api.models.common_models import ApiErrorResponse
from api.routes.backtest_routes import router as backtest_router
from api.routes.paper_routes import router as paper_router
from api.routes.paper_trading_routes import (
    router as paper_trading_router,
)
from api.routes.provider import router as provider_router
from api.routes.research_routes import (
    router as research_router,
)
from api.routes.drafts import router as draft_router
from api.routes.strategies import router as strategies_router
from api.routes.workspace import router as workspace_router
from api.security import OwnerBoundary, origin
from api.security import router as security_router
from core.config.loaders import load_app_config
from core.logging.log_config import configure_logging, secure_request_logging
from core.research.sqlite_paper_campaign_store import (
    SQLitePaperCampaignStore,
)
from core.research.sqlite_research_catalog_store import (
    SQLiteResearchCatalogStore,
)
from core.security.passwords import validate_corpus
from core.security.store import security_store

load_dotenv()
secure_request_logging()


def recover_stale_research_attempts():
    """
    Recover stale durable research execution state after restart.

    ResearchJob recovery is authoritative for linked Trial/Job/Attempt
    lifecycle state. Legacy attempt-only recovery then catches any
    standalone RUNNING RunAttempts that are not owned by a ResearchJob.
    """

    config = load_app_config()
    store = SQLiteResearchCatalogStore(config.research_database_path)

    terminal_at = datetime.now(timezone.utc)

    jobs = store.recover_running_research_jobs(terminal_at=terminal_at)
    if jobs:
        emit("interrupted", "ERROR", service="Backtesting", environment="Backtesting")

    return store.recover_running_attempts(terminal_at=terminal_at)


def recover_stale_paper_campaign_sessions() -> int:
    """Mark unfinished qualified Paper sessions interrupted after restart."""

    config = load_app_config()
    store = SQLitePaperCampaignStore(config.research_database_path)
    return store.recover_incomplete_sessions(terminal_at=datetime.now(timezone.utc))


@asynccontextmanager
async def application_lifespan(_app: FastAPI):
    with lease(), execution_lease(load_app_config().research_database_path):
        log = configure_logging()
        try:
            async with application_workers(_app):
                yield
        finally:
            await asyncio.to_thread(log.stop)


@asynccontextmanager
async def application_workers(application):
    origin()
    store = security_store()
    store.observe_provider()
    try:
        await asyncio.to_thread(validate_corpus)
    except OSError:
        # Existing logins must keep working. Password writes fail closed.
        logging.getLogger(__name__).critical("Local password screening unavailable")

    async def cleanup():
        while True:
            await asyncio.sleep(60)
            try:
                await asyncio.to_thread(store.check, "", required=False)
            except Exception:
                # Store errors are logged. Never terminate independent workers.
                logging.getLogger(__name__).critical("Security cleanup failed")

    if recover_stale_research_attempts():
        emit("interrupted", "ERROR", service="Backtesting", environment="Backtesting")
    if recover_stale_paper_campaign_sessions():
        emit(
            "interrupted",
            "CRITICAL",
            service="Paper Trading",
            environment="Paper Trading",
        )
    config = load_app_config()
    handlers = dict(getattr(application.state, "scheduled_handlers", {}))
    handlers.update(backup_handlers(Backups()))
    try:
        binding = historical_binding(config)
    except (OSError, ValueError, KeyError, TypeError):
        binding = None
        emit("history_error", "ERROR", service="Historical Data", transition="Action Required")
    activities = ActivityService(config, binding, handlers)
    import os
    reference = os.getenv("KANASU_MARKET_REFERENCE")
    if reference and not await asyncio.to_thread(activities.market.update, reference):
        emit("history_error", "ERROR", service="Historical Data", transition="Action Required")
    await asyncio.to_thread(activities.recover)
    application.state.activities = activities
    activities.start()
    try:
        paper = await asyncio.to_thread(PaperService, activities)
    except (OSError, ValueError, sqlite3.Error):
        paper = None
        emit("runtime_error", "ERROR", service="Paper Trading", transition="Action Required")
    if paper:
        application.state.paper = paper
        paper.start()
    application.state.practice = PracticeDesk(activities)
    task = asyncio.create_task(cleanup())
    try:
        yield
    finally:
        await asyncio.to_thread(application.state.practice.close)
        del application.state.practice
        if paper:
            del application.state.paper
            await asyncio.to_thread(paper.close)
        del application.state.activities
        await asyncio.to_thread(activities.close)
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


app = FastAPI(
    title="Kanasu Trading System API",
    lifespan=application_lifespan,
)


@app.exception_handler(RequestValidationError)
async def handle_request_validation_error(
    _request: Request,
    _exc: RequestValidationError,
) -> JSONResponse:
    error = ApiErrorResponse(
        code="invalid_request",
        message="Request validation failed",
    )

    return JSONResponse(
        status_code=422,
        content=error.model_dump(),
    )


app.add_middleware(RequestDiagnostics)
app.add_middleware(OwnerBoundary)


@app.exception_handler(Conflict)
async def activity_conflict(_request: Request, error: Conflict):
    return JSONResponse({"code": "activity_conflict", "message": str(error)}, status_code=409)


app.include_router(activities_router)
app.include_router(backtest_workflow_router)
app.include_router(stock_runs_router)
app.include_router(walk_forward_router)
app.include_router(market_router)
app.include_router(charts_router)
app.include_router(diagnostics_router)
app.include_router(security_router)
app.include_router(provider_router)
app.include_router(workspace_router)
app.include_router(draft_router)
app.include_router(strategies_router)

app.include_router(
    backtest_router,
    prefix="/api/backtest",
    tags=["Backtest"],
)

app.include_router(
    paper_trading_router,
    prefix="/api/paper-trading",
    tags=["Paper Trading"],
)

app.include_router(paper_router, prefix="/api/paper-trading", tags=["Paper Trading"])

app.include_router(
    research_router,
    prefix="/api/research",
    tags=["Research"],
)
