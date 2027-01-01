import gzip
import logging
import secrets
import sqlite3
import time
from datetime import datetime, timezone
from threading import Timer
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from api.main import app
from core.logging.events import Diagnostics, check, diagnostics, emit
from core.logging.storage import DAY, DEFAULTS, MIB, LogStore
from core.security.store import security_store

ORIGIN = "https://testserver"
LOGS = "/api/system/logs"
STATUS = "/api/system/status"
SETTINGS = "/api/system/settings"


@pytest.fixture
def owner(tmp_path, monkeypatch):
    password = secrets.token_urlsafe()
    security_store().administer("create", "tester", password, password)
    monkeypatch.setenv("RESEARCH_DATABASE_PATH", str(tmp_path / "research.sqlite3"))
    monkeypatch.setenv("HISTORICAL_DATABASE_PATH", str(tmp_path / "history.sqlite3"))
    with TestClient(
        app, base_url=ORIGIN, headers={"origin": ORIGIN, "x-kanasu": "1"}
    ) as client:
        assert client.post(
            "/api/auth/login", json=dict(username="tester", password=password)
        ).is_success
        diagnostics().pending.join()
        yield client


def records(owner, **query):
    diagnostics().pending.join()
    response = owner.post(LOGS, json=query)
    assert response.is_success, response.text
    return response.json()["records"]


def test_owner_only_no_secrets_in_storage_or_projections(owner, caplog):
    secret = secrets.token_urlsafe()
    logger = logging.getLogger("core.execution.trade_execution_engine")
    try:
        raise RuntimeError(secret)
    except RuntimeError:
        logger.exception("Authorization: Bearer %s", secret, extra={"password": secret})
    logger.info("TRADE REJECTED | Insufficient cash")
    assert owner.post(LOGS, json={"q": secret}).json()["records"] == []
    assert owner.post(LOGS, json={"password": secret}).status_code == 422
    assert (
        owner.post(
            "/api/auth/login", json=dict(username=secret, password=secret)
        ).status_code
        == 401
    )
    assert owner.get("/api/auth/audit").status_code == 404
    rows = records(owner)
    assert any(r["category"] == "RuntimeError" for r in rows)
    assert any(r["code"] == "rejected_4" and r["incident"] is None for r in rows)
    for value in (secret, owner.cookies["__Host-kanasu"]):
        assert value not in str(rows) + caplog.text
        assert value.encode() not in diagnostics().store.path.read_bytes()
    assert (
        owner.put(
            SETTINGS, headers={"origin": "https://other.invalid"}, json={}
        ).status_code
        == 403
    )
    assert owner.post("/api/auth/logout").is_success
    assert owner.post(LOGS, json={}).status_code == owner.get(STATUS).status_code == 401


def test_request_context_and_validation(owner, monkeypatch):
    secret = secrets.token_urlsafe()
    calls = []

    def fail(on):
        calls.append(on)
        raise RuntimeError(secret)

    monkeypatch.setattr(app.state.paper, "switch_all", fail)
    response = owner.post("/api/paper-trading/switch", json={"on": True})
    assert response.status_code == 500 and secret not in response.text
    identity = response.headers["X-Diagnostic-ID"]
    rows = records(
        owner,
        request=identity,
        environment="Paper Trading",
        severity="ERROR",
        q="application_error",
        start=int(time.time()) - 60,
        end=int(time.time()) + 60,
    )
    assert rows and rows[0]["incident"]
    assert secret not in str(records(owner))
    assert not records(owner, request=identity, end=100)
    assert owner.get(STATUS).is_success
    assert (
        owner.post("/api/backtest/run", json={"strategy_id": secret}).status_code == 422
    )
    assert records(owner, q="validation")[0]["severity"] == "WARNING"
    assert calls == [True]


def test_preferences_boundaries_and_temporary_debug(owner):
    log = diagnostics()
    logger = logging.getLogger("api.example")
    logger.debug("suppressed")
    assert not records(owner, severity="DEBUG")
    prefs = dict(days=DEFAULTS, capacity=1, debug_module="api.example", minutes=1)
    for invalid in (dict(days={}), dict(capacity=0), dict(minutes=61)):
        assert owner.put(SETTINGS, json=prefs | invalid).status_code == 422
    assert owner.put(SETTINGS, json=prefs).is_success
    logger.debug("active")
    logging.getLogger("api.other").debug("other")
    log.store.clock = lambda: time.time() + 61
    logger.debug("expired")
    logger.critical("always")
    assert len(records(owner, severity="DEBUG")) == 1
    assert records(owner, severity="CRITICAL")
    store = LogStore(log.store.path.parent)
    store.initialize()
    assert store.capacity == 1 and store.days == DEFAULTS


def services(owner):
    result = owner.get(STATUS)
    assert result.headers["cache-control"] == "private, no-store"
    return {s["name"]: s for s in result.json()["services"]}


def test_status_recovery_checks_are_scoped_and_ack_is_not_resolution(
    owner, monkeypatch
):
    from api import diagnostics as api

    real = api.probe

    def down(*args):
        raise sqlite3.OperationalError()

    monkeypatch.setattr(api, "probe", down)
    assert services(owner)["Database and Storage"]["state"] == "Unavailable"
    incident = records(owner, q="database_error")[0]["incident"]
    assert owner.post(f"/api/system/incidents/{incident}/acknowledge").is_success
    services(owner)
    failed = records(owner, incident=incident)
    assert failed[0]["status"] == "Action Required" and failed[0]["acknowledged"]
    assert any(row["code"] == "check" for row in failed)
    monkeypatch.setattr(api, "probe", real)
    assert services(owner)["Database and Storage"]["state"] == "Operational"
    resolved = records(owner, incident=incident)
    assert resolved[0]["code"] == "verified" and resolved[0]["status"] == "Resolved"
    monkeypatch.setattr(api, "probe", down)
    services(owner)
    assert records(owner, q="database_error")[0]["incident"] != incident


def test_broker_market_and_future_status_are_independent(owner, monkeypatch):
    info = dict(authentication="Authenticated", connected=False, last_update=None)
    monkeypatch.setattr("api.diagnostics.provider.status", lambda: info)
    rows = services(owner)
    for name in ("Historical Data", "Telegram", "Email", "Backup", "Live Market Data"):
        assert rows[name]["state"] == "Inactive"
    assert rows["Angel One API"]["state"] == "Unknown"
    info.update(
        connected=True,
        last_update=datetime.fromtimestamp(time.time() - 120, timezone.utc),
    )
    assert services(owner)["Live Market Data"]["state"] == "Degraded"
    info.update(last_update=datetime.now(timezone.utc))
    assert services(owner)["Live Market Data"]["state"] == "Operational"
    info.update(authentication="Authentication required")
    assert services(owner)["Angel One API"]["state"] == "Unavailable"
    assert services(owner)["Live Market Data"]["state"] != "Operational"


@pytest.fixture
def recorder(tmp_path):
    log = Diagnostics(LogStore(tmp_path))
    log.store.clock = lambda: 20000 * DAY
    log.start()
    try:
        yield log
    finally:
        log.stop()


@pytest.mark.parametrize(("level", "days"), DEFAULTS.items())
def test_rotation_expiry_boundaries_and_separate_stores(recorder, level, days):
    store = recorder.store
    files = [
        store.path.parent / name
        for name in (
            "audit.sqlite3",
            "financial",
            "trading",
            "evidence",
            "notifications",
        )
    ]
    for path in files:
        path.write_bytes(b"independent")
    recorder.debug = {"api": 20001 * DAY}
    emit("runtime", level, subject="incident")
    if level == "CRITICAL":
        check("incident", "Kanasu Server", True)
    recorder.pending.join()
    store.clock = lambda: (20000 + days) * DAY - 1
    store.maintain()
    assert store.search(severity=level)["records"]
    with store.connection() as db:
        assert gzip.decompress(db.execute("SELECT payload FROM archive").fetchone()[0])
        assert not db.execute(
            "SELECT 1 FROM events WHERE details IS NOT NULL"
        ).fetchone()
    store.clock = lambda: (20000 + days) * DAY
    store.maintain()
    assert not store.search(severity=level)["records"]
    assert all(path.read_bytes() == b"independent" for path in files)


def test_open_critical_protection_and_actual_attempt_outcomes(recorder):
    store = recorder.store
    emit("database_error", "CRITICAL", subject="db")
    check("db", "Database and Storage")
    recorder.pending.join()
    assert store.search()["incidents"][0]["status"] == "Recovering"
    check("db", "Database and Storage", False)
    recorder.pending.join()
    store.clock = lambda: 20500 * DAY
    store.maintain()
    assert len(store.search()["records"]) == 3
    check("db", "Database and Storage", True)
    recorder.pending.join()
    store.maintain()
    assert [row["code"] for row in store.search()["records"]] == ["verified"]


def test_capacity_eviction_and_disk_failure(recorder, monkeypatch):
    store = recorder.store
    emit("database_error", "CRITICAL", subject="db")
    recorder.pending.join()
    store.configure(DEFAULTS, 1)
    for _ in range(140):
        for _ in range(32):
            emit("operation")
        recorder.pending.join()
    assert store.evicted and store.path.stat().st_size <= MIB
    assert store.search(severity="CRITICAL")["records"]
    with monkeypatch.context() as patch:
        patch.setattr(
            "core.logging.storage.shutil.disk_usage", lambda _: SimpleNamespace(free=0)
        )
        emit("operation")
        recorder.pending.join()
        assert recorder.failed and store.storage()["low"]
    emit("operation")
    recorder.pending.join()
    assert not recorder.failed and store.search(q="log_failure")["records"]


def test_unrelated_database_is_never_managed(tmp_path):
    store = LogStore(tmp_path)
    db = sqlite3.connect(store.path)
    db.execute("CREATE TABLE events (security_record TEXT)")
    db.execute("INSERT INTO events VALUES ('preserve')")
    db.commit()
    db.close()
    content = store.path.read_bytes()
    with pytest.raises(OSError):
        store.maintain()
    assert store.path.read_bytes() == content


def test_correlated_context_survives_restart_and_search(recorder):
    secret = secrets.token_urlsafe()
    request = secrets.token_hex(16)
    revision = "sha256:" + secrets.token_hex(32)
    emit("request", request=request)
    emit(
        "runtime_error",
        "ERROR",
        request=request,
        revision=revision,
        notification=secret,
        instrument="RELIANCE",
        strategy="sma_crossover",
        password=secret,
    )
    emit("runtime_error", "CRITICAL", request=request)
    recorder.pending.join()
    store = LogStore(recorder.store.path.parent)
    store.initialize()
    result = store.search(request=request)
    assert len({row["incident"] for row in result["records"]}) == 1
    assert (
        result["incidents"][0]["critical"]
        and result["records"][1]["revision"] == revision
    )
    assert secret not in str(result)
    assert secret.encode() not in store.path.read_bytes()


def test_healthy_service_does_not_resolve_unrelated_failures(owner, monkeypatch):
    def fail():
        raise RuntimeError()

    monkeypatch.setattr("api.diagnostics.provider.status", fail)
    services(owner)
    ref = records(owner, q="service_failure")[0]["incident"]
    assert records(owner, incident=ref)[0]["status"] == "Action Required"
    assert services(owner)["Database and Storage"]["state"] == "Operational"
    assert records(owner, incident=ref)[0]["status"] == "Action Required"


def test_storage_failure_is_reported_and_independent_services_continue(
    owner, monkeypatch
):
    log = diagnostics()

    def fail(*args):
        raise OSError()

    monkeypatch.setattr(log.store, "write", fail)
    emit("operation")
    log.pending.join()
    assert services(owner)["Technical logs"]["state"] == "Unavailable"
    assert owner.get("/api/backtest/config").is_success
    assert owner.post(LOGS, json={}).json()["failed"]


def test_paper_recovery_report_does_not_resume_execution(owner, monkeypatch):
    runtime = SimpleNamespace(
        active=True, snapshot=SimpleNamespace(status="RUNNING", session_id="demo")
    )
    monkeypatch.setattr(
        "api.diagnostics.paper_trading_application.status", lambda: runtime
    )
    monkeypatch.setattr(
        "api.diagnostics.paper_trading_application.recovery_state",
        lambda _: "Recovering",
    )
    assert services(owner)["Paper Trading"]["state"] == "Recovering"
    monkeypatch.setattr(
        "api.diagnostics.paper_trading_application.recovery_state", lambda _: "Degraded"
    )
    assert services(owner)["Paper Trading"]["state"] == "Degraded"


def test_paper_status_row_shows_the_named_setups(owner, monkeypatch):
    monkeypatch.setattr("api.diagnostics.named_paper", lambda _: ("Operational", "2 on"))
    row = services(owner)["Paper Trading"]
    assert (row["state"], row["detail"]) == ("Operational", "2 on")


def test_a_short_database_lock_is_not_reported_as_unavailable(tmp_path):
    from api.diagnostics import probe

    path = tmp_path / "busy.sqlite3"
    writer = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
    writer.execute("CREATE TABLE t (n)")
    writer.execute("BEGIN EXCLUSIVE")
    release = Timer(0.5, writer.commit)
    release.start()
    try:
        assert probe(path, "SELECT count(*) FROM t") == (0,)
    finally:
        release.join()
        writer.close()
