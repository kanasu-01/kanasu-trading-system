"""Protected technical diagnostics. No execution, lifecycle or audit controls."""

import shutil
import sqlite3
import time
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.datastructures import MutableHeaders

from api.paper_trading_application import (
    PaperLifecycleConflict,
    paper_trading_application,
)
from api.paper_view import health as named_paper
from api.routes.backtest_routes import activity
from core.app.session_manager import provider
from core.backup.service import Backups
from core.config.loaders import load_app_config
from core.logging.events import (
    activity_info,
    category,
    check,
    context,
    diagnostics,
    emit,
)
from core.logging.storage import MIB, RESERVE

router = APIRouter(prefix="/api/system")
DB = "Database and Storage"
HISTORY = "Historical Data"
PAPER = "Paper Trading"
BACKTEST = "Backtesting"
BROKER = "Angel One API"
WFA = "Walk-Forward Analysis"
LIVE = "Live Market Data"


def service_context(path):
    for prefix, service in (
        ("/api/backtest", BACKTEST),
        ("/api/research", BACKTEST),
        ("/api/paper-trading", PAPER),
        ("/api/provider", BROKER),
    ):
        if path.startswith(prefix + "/") or path == prefix:
            return dict(
                service=service,
                environment=service if service in (BACKTEST, PAPER) else "System",
            )
    return {}


class RequestDiagnostics:
    """Inside OwnerBoundary. Keep the original application response contracts."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        path = scope["path"]
        private = not path.startswith("/api/auth/")
        request = uuid4().hex
        token = context.set(dict(request=request, **service_context(path)))
        started = False

        async def respond(message):
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                status = message["status"]
                if private and scope.get("route"):
                    operation = scope["route"].name
                    MutableHeaders(scope=message)["X-Diagnostic-ID"] = request
                    fields = dict(http_status=status, operation=operation)
                    if status >= 400:
                        code = {404: "missing", 422: "invalid_request"}.get(
                            status, "conflict"
                        )
                        if status >= 500:
                            code = "application_error"
                        emit(
                            code,
                            "ERROR" if status >= 500 else "WARNING",
                            subject="broker" if operation == "connect" else None,
                            **fields,
                        )
                    elif scope["method"] != "GET" and not path.startswith(
                        "/api/system/"
                    ):
                        emit("operation", **fields)
            await send(message)

        try:
            if private:
                emit("request", "DEBUG")
            await self.app(scope, receive, respond)
        except (sqlite3.Error, OSError) as exc:
            if started:
                raise
            emit("storage_error", "CRITICAL", category=category(exc))
            await JSONResponse(
                {"code": "unavailable", "message": "Service temporarily unavailable."},
                503,
            )(scope, receive, respond)
        except Exception as exc:
            emit("application_error", "ERROR", category=category(exc))
            if started:
                raise
            await JSONResponse(
                {
                    "code": "application_error",
                    "message": "Operation failed. Check current activity before continuing.",
                },
                500,
            )(scope, receive, respond)
        finally:
            context.reset(token)


class Query(BaseModel):
    model_config = ConfigDict(extra="forbid", str_max_length=160)
    q: str = ""
    severity: str = ""
    module: str = ""
    environment: str = ""
    strategy: str = ""
    activity: str = ""
    request: str = ""
    incident: str = ""
    start: int | None = Field(default=None, ge=-62135596800, le=253402300800)
    end: int | None = Field(default=None, ge=-62135596800, le=253402300800)
    before: int | None = Field(default=None, gt=0, le=2**63 - 1)


class Preferences(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    days: dict[str, int]
    capacity: int
    debug_module: str = Field(
        default="", max_length=120, pattern=r"^((api|core)(\.[a-z_0-9]+)*)?$"
    )
    minutes: int = Field(default=15, ge=1, le=60)


def unavailable():
    return JSONResponse(
        {
            "code": "diagnostics_unavailable",
            "message": "Technical records unavailable. Check storage and retry.",
        },
        503,
    )


@router.post("/logs")
def logs(query: Query):
    log = diagnostics()
    if not log or not log.store.ready:
        return unavailable()
    try:
        return dict(
            **log.store.search(**query.model_dump()),
            storage=log.store.storage(),
            debug={k: v for k, v in log.debug.items() if v > time.time()},
            failed=log.failed,
            dropped=log.dropped,
        )
    except Exception:
        return unavailable()


@router.put("/settings")
def settings(prefs: Preferences):
    log = diagnostics()
    if not log:
        return unavailable()
    try:
        with log.writer_lock:
            log.store.configure(prefs.days, prefs.capacity)
            log.debug = (
                {prefs.debug_module: time.time() + prefs.minutes * 60}
                if prefs.debug_module
                else {}
            )
        log.maintain()
        if log.cleanup_failed:
            return unavailable()
    except ValueError:
        return JSONResponse(
            {
                "code": "invalid_request",
                "message": "Use 1–3650 days per level and 1–4096 MiB with room for open critical incidents.",
            },
            422,
        )
    except Exception:
        return unavailable()
    return {"saved": True}


@router.post("/incidents/{identity}/acknowledge")
def acknowledge(identity: UUID):
    log = diagnostics()
    try:
        if log and log.store.acknowledge(identity.hex):
            return {"acknowledged": True}
    except Exception:
        return unavailable()
    return JSONResponse(
        {"code": "missing", "message": "Incident no longer retained."}, 404
    )


@router.post("/browser/{problem}")
def browser_event(problem: Literal["browser_error", "connection_lost"]):
    # No raw browser messages, stack traces, URLs or form data.
    emit(problem, "ERROR", module="frontend")
    if problem == "connection_lost":
        # Only emitted after the browser received a successful status read.
        # This new authenticated round trip verifies browser-to-server contact,
        # never the outcome or eligibility of any earlier operation.
        check(context.get()["request"], "Kanasu Server")
        check(context.get()["request"], "Kanasu Server", True)
    return {"request": context.get()["request"]}


def probe(path, query):
    file = Path(path).resolve()
    # Wait through a writer's short lock before calling the store unavailable.
    with closing(
        sqlite3.connect(file.as_uri() + "?mode=ro", uri=True, timeout=2)
    ) as db:
        return db.execute(query).fetchone()


@router.get("/backup")
def backup_status():
    try:
        return Backups().status()
    except Exception:
        return dict(state="Unavailable", detail="Check backup configuration", last=None)


@router.get("/status")
def status(request: Request = None):
    now = time.time()
    services = []

    def add(name, state, detail, last=None):
        services.append(dict(name=name, state=state, detail=detail, last=last))

    add("Kanasu Server", "Operational", "Authenticated request received", now)
    config = load_app_config()
    database = config.research_database_path
    running = None
    check("database", DB)
    try:
        free = shutil.disk_usage(Path(database).parent).free
        running = probe(
            database, "SELECT count(*) FROM run_attempts WHERE state='RUNNING'"
        )[0]
        if free < RESERVE:
            raise OSError
        add(
            DB,
            "Degraded" if free < 4 * RESERVE else "Operational",
            f"Research catalogue readable · {free // MIB:,} MiB free · writes checked during use",
            now,
        )
        check("database", DB, True)
    except (OSError, sqlite3.Error):
        running = None
        add(
            DB,
            "Unavailable",
            "Cannot verify research storage or available capacity. Check disk space and retry.",
        )
        emit(
            "database_error",
            "CRITICAL",
            subject="database",
            service=DB,
            transition="Action Required",
        )

    paper_active = False
    recovery = None
    check("paper_status", PAPER)
    try:
        paper = paper_trading_application.status()
        paper_active = paper.active
        snapshot = paper.snapshot
        if paper_active and snapshot:
            recovery = paper_trading_application.recovery_state(snapshot.session_id)
        named = getattr(request.app.state, "paper", None) if request else None
        named_row = named_paper(named) if named and not paper_active else None
        check("paper_status", PAPER, True)
        if snapshot and snapshot.status == "FAILED":
            add(
                PAPER,
                "Unavailable",
                "Session failed. Review diagnostics before starting again.",
            )
        elif paper_active:
            add(PAPER, "Unknown", "Session active. Checking market data.")
        elif named_row:
            add(PAPER, *named_row)
        else:
            add(PAPER, "Inactive", "No active simulation in this worker")
    except PaperLifecycleConflict:
        add(PAPER, "Unknown", "Start in progress. Check again shortly.")
    except Exception:
        add(
            PAPER,
            "Unknown",
            "Cannot verify session state. Do not start another session.",
        )
        emit(
            "service_failure",
            "ERROR",
            service=PAPER,
            subject="paper_status",
            transition="Action Required",
        )
    paper_row = services[-1]
    check("provider_status", BROKER)
    try:
        info = provider.status()
        auth = info["authentication"]
        connected = info["connected"]
        last = info["last_update"]
        if isinstance(last, str):
            last = datetime.fromisoformat(last)
        stamp = last.timestamp() if last else None
        # A price can arrive while this check runs, or be stamped a moment ahead of
        # this PC's clock. Both are fresh.
        fresh = stamp is not None and -5 <= time.time() - stamp <= 60
        authenticated = auth == "Authenticated"
        add(
            BROKER,
            "Inactive"
            if auth == "Not configured"
            else "Unavailable"
            if not authenticated
            else "Operational"
            if connected and fresh
            else "Unknown",
            auth
            + " · "
            + ("stream connected" if connected else "no verified live connection"),
        )
        state = (
            ("Operational" if fresh and authenticated else "Degraded")
            if connected
            else ("Unavailable" if paper_active else "Inactive")
        )
        live = getattr(provider, "live", None)
        detail = ""
        if live and connected:
            watched = live.status()["rows"]
            impaired = [r for r in watched if r["state"] not in
                        ("Receiving", "Closed", "Holiday", "Break", "Post-market", "Pre-open")]
            if impaired:
                state = "Degraded"
                detail = f" · {len(impaired)} subscriptions need attention in Live Data"
            elif watched and all(r["state"] != "Receiving" for r in watched):
                state = "Inactive"
                detail = " · Outside continuous trading"
        add(
            LIVE,
            state,
            ("Connected" if connected else "Disconnected") + detail
            + " · "
            + (
                "last update unknown"
                if not stamp
                else "update within 60 s"
                if fresh
                else "outdated update"
            ),
            stamp,
        )
        check("provider_status", BROKER, True)
        if paper_active and recovery:
            paper_row.update(
                state=recovery,
                detail="Awaiting reconciliation. New entries restricted."
                if recovery == "Recovering"
                else "Cannot verify normal execution. Entry safeguards remain active.",
            )
        elif paper_active:
            paper_row.update(
                state="Degraded" if state != "Operational" else "Unknown",
                detail="Session active · entry eligibility depends on runtime risk and reconciliation checks",
            )
    except Exception:
        emit(
            "service_failure",
            "ERROR",
            service=BROKER,
            subject="provider_status",
            transition="Action Required",
        )
        add(BROKER, "Unknown", "Provider state could not be verified")
        add(LIVE, "Unknown", "Market connection could not be verified")

    count, last, ok = activity_info(HISTORY)
    try:
        if not Path(config.historical_database_path).is_file():
            add(
                HISTORY,
                "Inactive" if ok is not False else "Unavailable",
                "No local candle database. Download status unavailable.",
                last,
            )
        else:
            check("historical", HISTORY)
            data = probe(
                config.historical_database_path, "SELECT 1 FROM candles LIMIT 1"
            )
            check("historical", HISTORY, True)
            add(
                HISTORY,
                "Degraded" if ok is False else "Operational" if data else "Inactive",
                ("Local candles readable" if data else "Empty local store")
                + f" · {count} retrievals running · coverage checked per request"
                + (" · last retrieval failed" if ok is False else ""),
                last,
            )
    except (OSError, sqlite3.Error):
        emit(
            "history_error",
            "ERROR",
            subject="historical",
            service=HISTORY,
            transition="Action Required",
        )
        add(
            HISTORY,
            "Unavailable",
            "Cannot read local candles. Verify storage and retry.",
            last,
        )
    workers = getattr(request.app.state, "activities", None) if request else None
    blocked = running is None or (workers and workers.unavailable.is_set())
    active = activity()["running"]
    count, last, ok = activity_info(WFA)
    waiting = wfa_waiting = 0
    if workers and not blocked:
        try:
            with workers.store.connection() as db:
                totals = {(kind, state): n for kind, state, n in db.execute("""
                    SELECT CASE WHEN json_extract(configuration,'$.walk_forward') THEN 'WFA'
                    ELSE kind END AS service,state,count(*) FROM activity_attempts
                    WHERE state IN ('queued','preparing','running','finalizing','stopping')
                    GROUP BY service,state""")}
                waiting, registered = db.execute("""SELECT count(*) FILTER (WHERE state='QUEUED'),
                    count(*) FILTER (WHERE state='RUNNING') FROM research_jobs""").fetchone()
                waiting += totals.get(("Backtest", "queued"), 0)
                wfa_waiting = totals.get(("WFA", "queued"), 0)
                for stage in ("preparing", "running", "finalizing", "stopping"):
                    active += totals.get(("Backtest", stage), 0)
                active += registered
                count = sum(totals.get(("WFA", stage), 0)
                            for stage in ("preparing", "running", "finalizing", "stopping"))
        except (OSError, sqlite3.Error):
            blocked = True
    unavailable = "Check research storage and worker availability before retrying."
    add(
        BACKTEST,
        "Unavailable" if blocked else "Operational" if active else "Unknown" if running or waiting else "Inactive",
        unavailable if blocked else f"{active} running · {waiting} queued · {running} running catalogue attempts",
    )
    add(
        WFA,
        "Unavailable" if blocked else "Degraded" if ok is False else "Operational" if count else "Unknown" if wfa_waiting else "Inactive",
        unavailable if blocked else f"{count} running · {wfa_waiting} queued · eligibility checked per analysis"
        + (" · last run failed" if ok is False else ""),
        last,
    )
    backup = backup_status()
    add("Backup", backup["state"], backup["detail"], backup["last"])
    for name in ("Telegram", "Email"):
        add(name, "Inactive", "Not implemented in this workspace")
    log = diagnostics()
    try:
        if not log or log.failed:
            raise OSError
        storage = log.store.storage(coverage=False)
        add(
            "Technical logs",
            "Degraded" if storage["low"] or log.dropped else "Operational",
            f"{log.dropped} records missed · "
            + ("low space" if storage["low"] else "storage readable"),
        )
    except Exception:
        add(
            "Technical logs",
            "Unavailable",
            "Logging failed. Verify disk space and permissions.",
        )
    return {"services": services, "checked": now}
