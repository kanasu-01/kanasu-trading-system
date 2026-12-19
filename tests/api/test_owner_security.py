import hashlib
import os
import secrets
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from api.main import app
from api.security import COOKIE, PUBLIC
from core.security import admin
from core.security.passwords import matches, new_hash
from core.security.store import DAY, Denied, SecurityStore, security_store

ORIGIN = "https://testserver"
HEADERS = {"origin": ORIGIN, "x-kanasu": "1"}
LOGIN = "/api/auth/login"
SESSION = "/api/auth/session"
CONFIG = "/api/backtest/config"
PASSWORD = "/api/auth/password"


def browser():
    return TestClient(app, base_url=ORIGIN, headers=HEADERS)


@pytest.fixture
def store(monkeypatch):
    instance = security_store()
    instance.now = 1800000000
    instance.clock = lambda: instance.now
    instance.password = secrets.token_urlsafe(54) + " test passphrase わ"
    instance.administer("create", "owner", instance.password, instance.password)
    monkeypatch.setattr("api.security.security_store", lambda: instance)
    return instance


def signin(client, store):
    response = client.post(
        LOGIN, json={"username": "owner", "password": store.password}
    )
    assert response.status_code == 200
    return response


def events(store):
    with store.transaction() as (db, _):
        return [dict(row) for row in db.execute("SELECT * FROM events ORDER BY rowid")]


def test_every_route_private_by_default_and_no_public_creation(provisioned_owner):
    client = browser()
    for path, methods in app.openapi()["paths"].items():
        for method in methods:
            if (method.upper(), path) in PUBLIC:
                continue
            result = client.request(method, path)
            assert result.status_code == 401, (method, path)
            assert "no-store" in result.headers["cache-control"]
    for path in (
        "/api/auth/create",
        "/api/auth/register",
        "/api/auth/recover",
        "/api/auth/audit",
        "/future",
        "/api/auth/login/",
    ):
        assert client.post(path).status_code == 401
    for path in (
        "/docs",
        "/openapi.json",
        "/data/research.sqlite3",
        "/replay/private.json",
    ):
        assert client.get(path).status_code == 401
    assert client.get(SESSION).json() == {"authenticated": False}
    assert client.post(LOGIN, json={}).status_code == 422
    with pytest.raises(Exception) as closed:
        with client.websocket_connect("/ws"):
            pytest.fail("unexpected open socket")
    assert closed.value.code == 1008


def test_login_cookie_redaction_and_logout(store, caplog):
    client, other = browser(), browser()
    wrong = [
        client.post(LOGIN, json={"username": user, "password": secrets.token_urlsafe()})
        for user in ("owner", "unknown")
    ]
    assert wrong[0].status_code == wrong[1].status_code == 401
    assert wrong[0].json() == wrong[1].json()
    response = signin(client, store)
    token = client.cookies[COOKIE]
    for attribute in (
        "HttpOnly",
        "Secure",
        "SameSite=strict",
        "Max-Age=2592000",
        "Path=/",
    ):
        assert attribute in response.headers["set-cookie"]
    assert "Domain" not in response.headers["set-cookie"]
    assert response.json()["username"] == "owner"
    assert response.json()["changed"] == store.now == response.json()["last_login"]
    signin(other, store)
    assert client.get(CONFIG).status_code == 200
    assert client.get(CONFIG).headers["cache-control"] == "private, no-store"
    assert client.post("/api/auth/logout").status_code == 200
    assert COOKIE not in client.cookies
    client.cookies.set(COOKIE, token)
    assert client.get(CONFIG).status_code == 401
    assert other.get(CONFIG).status_code == 200
    assert other.post("/api/auth/register").status_code == 404
    assert other.get("/api/auth/audit").status_code == 404
    invalid = other.post(PASSWORD, json={"password": store.password, "extra": token})
    assert invalid.status_code == 422
    trail = events(store)
    assert {
        "owner_created",
        "unauthorized",
        "login",
        "logout",
        "session_invalidated",
    } <= {row["event"] for row in trail}
    for secret in (store.password, token, "$argon2"):
        assert secret not in (caplog.text + str(trail) + response.text + invalid.text)
    for secret in (store.password, token):
        assert secret.encode() not in store.path.read_bytes()


def test_password_policy_and_storage(store, tmp_path, monkeypatch):
    assert len(store.password) > 64
    first = new_hash(store.password, store.password)
    second = new_hash(store.password, store.password)
    assert first != second and first.startswith("$argon2id$")
    assert matches(first, store.password) and not matches(first, store.password + " ")
    for value in (
        secrets.token_hex(7),
        " " * 15,
        "1234567890" * 2,
        "123456789012345",
        "6543210987654321",
        "qwertyuiopasdfghjkl",
        "P@ssw0rd12345678",
        "password" * 2,
        "Correct Horse Battery Staple",
        "a" * 1025,
    ):
        with pytest.raises(ValueError):
            new_hash(value, value)
    for value in (
        "orchid lemon bay",
        secrets.token_hex(8)[:15],
        "   " + secrets.token_urlsafe(55),
    ):
        assert matches(new_hash(value, value), value)
    path = tmp_path / "breaches"
    path.write_text(hashlib.sha1(store.password.encode()).hexdigest() + ":1\n")
    monkeypatch.setenv("KANASU_BREACH_FILE", str(path))
    with pytest.raises(ValueError, match="compromised"):
        new_hash(store.password, store.password)
    with pytest.raises(ValueError):
        new_hash(store.password, "different")
    assert store.path.stat().st_mode & 0o077 == 0
    assert store.directory.stat().st_mode & 0o077 == 0


def test_progressive_across_clients_restarts_and_recovery(store, monkeypatch):
    existing = browser()
    signin(existing, store)
    wrong = {"username": "unknown", "password": secrets.token_urlsafe()}
    for count, delay in enumerate(
        [0] * 4 + [30, 60, 120, 300, 900] + [1800] * 10 + [None], 1
    ):
        client = browser()
        fresh = SecurityStore(store.directory, clock=store.clock)
        monkeypatch.setattr("api.security.security_store", lambda fresh=fresh: fresh)
        response = client.post(
            LOGIN, json=wrong, headers={"x-forwarded-for": f"192.0.2.{count}"}
        )
        assert response.status_code == (401 if count < 5 else 429)
        assert existing.get(CONFIG).status_code == 200
        if delay:
            assert int(response.headers["Retry-After"]) == delay
            store.now += delay - 0.01
            blocked = browser().post(
                LOGIN, json={"username": "owner", "password": store.password}
            )
            assert blocked.status_code == 429 and blocked.headers["Retry-After"] == "1"
            store.now += 0.01
    store.now += DAY
    assert (
        browser()
        .post(LOGIN, json={"username": "owner", "password": store.password})
        .json()["code"]
        == "locked"
    )
    replacement = secrets.token_urlsafe()
    fresh.administer("recover", password=replacement, confirmation=replacement)
    assert existing.get(CONFIG).status_code == 401
    assert (
        client.post(
            LOGIN, json={"username": "owner", "password": store.password}
        ).status_code
        == 401
    )
    store.password = replacement
    signin(client, store)
    assert {"admin_recovery", "admin_unlock", "login_restriction"} <= {
        e["event"] for e in events(store)
    }


def test_simultaneous_failed_requests_are_serialized(store):
    def attempt(_):
        with pytest.raises(Denied) as exc:
            SecurityStore(store.directory, store.clock).login(
                "owner", secrets.token_urlsafe()
            )
        return exc.value.status

    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(attempt, range(12)))
    assert results.count(401) == 4 and results.count(429) == 8
    with store.transaction() as (db, now):
        row = db.execute("SELECT * FROM owner").fetchone()
        assert row["failures"] == 5 and row["until"] == now + 30
    store.now += 30
    signin(browser(), store)
    assert attempt(0) == 401


def test_server_deadlines_and_no_poll_extension(store):
    client = browser()
    signin(client, store)
    token = client.cookies[COOKIE]
    store.now += 7 * DAY - 0.01
    assert client.get(CONFIG).status_code == 200
    assert client.get("/api/paper-trading/status").status_code == 200
    assert SecurityStore(store.directory, store.clock).check(token)
    store.now += 0.01
    assert client.post("/api/auth/interaction").status_code == 401
    assert not store.check(token)
    signin(client, store)
    for _ in range(5):
        store.now += 6 * DAY - 1
        assert client.post("/api/auth/interaction").status_code == 200
    store.now += 5
    assert client.get(CONFIG).status_code == 401
    assert {e["reason"] for e in events(store) if e["event"] == "session_expired"} == {
        "inactive",
        "absolute",
    }


def test_same_origin_https_csrf_and_bad_host(store):
    client = browser()
    signin(client, store)
    for headers in (
        {"origin": "null"},
        {"origin": "https://untrusted.test"},
        {"sec-fetch-site": "cross-site"},
        {"host": "wrong.test"},
        {"x-kanasu": ""},
    ):
        result = client.post("/api/auth/logout", headers=headers)
        assert result.status_code == 403
        assert "access-control-allow-origin" not in result.headers
    assert (
        client.get(CONFIG, headers={"origin": "http://testserver"}).status_code == 403
    )
    assert client.get("http://testserver" + CONFIG).status_code == 403
    assert (
        client.options(LOGIN, headers={"origin": "https://other.test"}).status_code
        == 403
    )
    assert client.get(CONFIG).status_code == 200
    client.headers.clear()
    assert client.post("/api/auth/logout").status_code == 403
    assert client.get(CONFIG).status_code == 200


def test_change_conflict_recovery_and_compromise(store):
    client, other = browser(), browser()
    signin(client, store)
    signin(other, store)
    data = {
        "version": 0,
        "selectedSymbol": "RELIANCE",
        "selectedStrategy": "sma_crossover",
    }
    assert (
        client.put(
            "/api/inputs/paper", json={**data, "password": store.password}
        ).status_code
        == 422
    )
    assert client.put("/api/inputs/paper", json=data).status_code == 200
    assert other.put("/api/inputs/paper", json=data).status_code == 409
    replacement = secrets.token_urlsafe()
    change = {
        "current": store.password,
        "password": replacement,
        "confirmation": replacement,
    }
    for bad in (
        {"current": replacement},
        {"confirmation": store.password},
        {"password": "short", "confirmation": "short"},
    ):
        assert client.post(PASSWORD, json={**change, **bad}).status_code == 400
    assert client.post(PASSWORD, json=change).status_code == 200
    assert (
        client.get(CONFIG).status_code == 401 and other.get(CONFIG).status_code == 401
    )
    assert (
        client.post(
            LOGIN, json={"username": "owner", "password": store.password}
        ).status_code
        == 401
    )
    store.password = replacement
    signin(client, store)
    store.administer("revoke")
    assert client.get(CONFIG).status_code == 401
    store.administer("recover", password=replacement, confirmation=replacement)
    signin(client, store)
    assert (
        client.get("/api/inputs/paper").json()["values"]["selectedSymbol"] == "RELIANCE"
    )
    assert any(row["event"] == "password_changed" for row in events(store))


def test_admin_console_and_persistence(monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda _: "operator")
    token = None
    for action in ("create", "recover", "audit", "revoke"):
        password = secrets.token_urlsafe()
        monkeypatch.setattr(
            admin.getpass, "getpass", lambda _, password=password: password
        )
        monkeypatch.setattr("sys.argv", ["admin", action])
        admin.main()
        if action in ("create", "recover"):
            store = SecurityStore()
            if action == "recover":
                assert not store.check(token)
            token, _ = store.login("operator", password)
            with pytest.raises(ValueError, match="already"):
                store.administer("create", "name", password, password)
        assert password not in capsys.readouterr().out


def test_retention_aggregation_and_fail_closed(store, caplog):
    for _ in range(200):
        assert not store.check("")
    log = events(store)
    assert len(log) == 2 and log[-1]["total"] == 200
    store.now += 180 * DAY - 1
    assert len(events(store)) == 2
    store.now += 1
    assert not events(store)
    store.path.rename(store.directory / "detached")
    assert browser().get(CONFIG).status_code == 503
    assert "recording failed" in caplog.text


@pytest.mark.parametrize("exact", [True, False])
def test_inflight_backtest_logout_recovery_and_reconciliation(
    store, monkeypatch, tmp_path, exact
):
    from api import backtest_application as backtest
    from tests.api.test_application_integration import StaticSoftwareIdentityProvider
    from tests.api.test_saved_backtest import START, LocalFixture

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("RESEARCH_DATABASE_PATH", str(tmp_path / "evidence.db"))
    monkeypatch.setenv("RESEARCH_ARTIFACT_ROOT", str(tmp_path / "artifacts"))
    if exact:
        monkeypatch.setattr(
            backtest, "GitSoftwareIdentityProvider", StaticSoftwareIdentityProvider
        )
    else:
        from core.research.software_identity import SoftwareIdentity

        monkeypatch.setattr(
            backtest.GitSoftwareIdentityProvider,
            "resolve",
            lambda self: SoftwareIdentity(None, None),
        )
    monkeypatch.setattr(backtest, "create_historical_source", lambda _: LocalFixture())
    began, release = Event(), Event()
    calls = []
    original = backtest.execute_backtest_candles

    def controlled(**kwargs):
        calls.append(1)
        began.set()
        assert release.wait(10)
        return original(**kwargs)

    monkeypatch.setattr(backtest, "execute_backtest_candles", controlled)
    client, peer = browser(), browser()
    signin(client, store)
    peer.cookies.update(client.cookies)
    identity = str(uuid4())
    request = dict(
        symbol="RELIANCE",
        timeframe="15m",
        strategy_id="sma_crossover",
        start=START.isoformat(),
        end="2026-01-05T10:30:00+05:30",
        timezone="Asia/Kolkata",
        initial_capital=10000,
        strategy_params={"fast_period": 1, "slow_period": 2},
    )
    headers = {"X-Request-ID": identity}
    with ThreadPoolExecutor(max_workers=1) as pool:
        job = pool.submit(
            client.post, "/api/backtest/run", json=request, headers=headers
        )
        try:
            assert began.wait(8)
            assert peer.post("/api/auth/logout").status_code == 200
            assert (
                peer.post(
                    "/api/backtest/run", json=request, headers=headers
                ).status_code
                == 401
            )
            signin(peer, store)
            assert peer.get("/api/backtest/activity").json()["running"] == 1
            assert (
                peer.post(
                    "/api/backtest/run", json=request, headers=headers
                ).status_code
                == 409
            )
        finally:
            release.set()
        assert job.result().status_code == 401
    outcome = peer.get("/api/backtest/activity?request_id=" + identity).json()
    assert outcome["state"] == ("SUCCEEDED" if exact else "INCOMPLETE")
    assert (
        peer.post("/api/backtest/run", json=request, headers=headers).status_code == 409
    )
    path = "/api/backtest/results/" + outcome["evidence"]
    result = peer.get(path).json()
    assert result["attempt_id"] == (identity if exact else None)
    assert result["summary"]["account_pnl"] == pytest.approx(49.639)
    assert result["bar_records"][-1]["financials"]["total_incurred_charges"] == 4.53
    artifacts = {p: p.read_bytes() for p in Path("artifacts").rglob("*") if p.is_file()}
    store.administer("recover", password=store.password, confirmation=store.password)
    assert peer.get(path).status_code == 401
    signin(peer, store)
    assert peer.get(path).json() == result
    assert artifacts and all(p.read_bytes() == data for p, data in artifacts.items())
    assert calls == [1]


def test_wfa_and_paper_continue_after_expiry(store, monkeypatch, tmp_path):
    from api.routes import paper_trading_routes as paper
    from tests.api.test_application_integration import (
        ControlledRuntime,
        prepared_paper_run,
    )
    from tests.research.test_m96_candidate_bound_wfa import F, _service_fixture

    fixture = _service_fixture(tmp_path, 479)
    retrieve = fixture.service.retrieval_service.retrieve
    began, release = Event(), Event()

    def pause(*args, **kw):
        began.set()
        assert release.wait(10)
        return retrieve(*args, **kw)

    monkeypatch.setattr(fixture.service.retrieval_service, "retrieve", pause)
    runtime = ControlledRuntime()
    application = paper.paper_trading_application.__class__(
        lambda _: prepared_paper_run(runtime)
    )
    monkeypatch.setattr(paper, "paper_trading_application", application)
    from types import SimpleNamespace
    from uuid import uuid4
    def qualified(*args):
        response=application.start_prepared(prepared_paper_run(runtime))
        return SimpleNamespace(sessions=[response])
    monkeypatch.setattr(paper,"workers",lambda _:object())
    monkeypatch.setattr("api.strategy_research.start_paper",qualified)
    client = browser()
    signin(client, store)
    with ThreadPoolExecutor(max_workers=1) as pool:
        job = pool.submit(fixture.service.evaluate_study_revision, F("2"))
        try:
            assert began.wait(5)
            response = client.post(
                "/api/paper-trading/start",
                json={"strategy_id": "sha256:"+"a"*64, "symbol": "RELIANCE"},
                headers={"X-Request-ID":str(uuid4())},
            )
            assert response.status_code == 200
            assert runtime.started.wait(1)
            store.now += 7 * DAY
            assert client.post("/api/paper-trading/stop").status_code == 401
            assert not runtime.stop_calls and application.status().active
            store.administer(
                "recover", password=store.password, confirmation=store.password
            )
            signin(client, store)
            assert client.get("/api/paper-trading/status").json()["active"]
        finally:
            release.set()
            if application.status().active:
                assert client.post("/api/paper-trading/stop").status_code == 200
        assert runtime.stop_calls == 1
        assert job.result()[0].wfa_verdict in {"PASS", "FAIL"}


def test_broker_scope_independence_expiry_and_no_secret_leaks(
    store, monkeypatch, caplog
):
    from datetime import datetime, timedelta

    import pyotp

    from api.routes import provider as routes
    from core.app.session_manager import SessionManager
    from core.broker import angelone, market_api
    from core.execution.broker_execution_engine import BrokerExecutionEngine

    manager = SessionManager("ANGELONE")
    monkeypatch.setattr(routes, "provider", manager)
    api_key, client_id, pin, jwt, refresh, feed = (
        secrets.token_urlsafe() for _ in range(6)
    )
    totp = pyotp.random_base32()
    for key, value in zip(
        ("API_KEY", "CLIENT_ID", "CLIENT_PIN", "TOTP_SECRET"),
        (api_key, client_id, pin, totp),
    ):
        monkeypatch.setenv("ANGELONE_" + key, value)
    calls = []

    def request(method, url, **kwargs):
        assert kwargs["verify"] and not kwargs["allow_redirects"]
        assert "?" not in url and not kwargs.get("params")
        calls.append(url)

        class Result:
            status_code = 401 if url.endswith("getCandleData") else 200

            def json(self):
                return {
                    "status": True,
                    "data": {
                        "jwtToken": jwt,
                        "refreshToken": refresh,
                        "feedToken": feed,
                        "clientcode": client_id,
                    },
                }

        return Result()

    monkeypatch.setattr(market_api.requests, "request", request)
    client = browser()
    assert client.post("/api/provider/connect").status_code == 401
    signin(client, store)
    assert calls == []
    assert (
        client.post("/api/provider/connect").json()["authentication"] == "Authenticated"
    )
    broker = manager.get_broker()
    assert len(calls) == 2
    assert client.post("/api/auth/logout").status_code == 200
    assert broker.get_live_market_data_session()[1] == feed
    signin(client, store)
    with pytest.raises(PermissionError):
        broker._api._request("api.order.place", "POST")
    with pytest.raises(ValueError, match="disabled"):
        BrokerExecutionEngine(None, broker, 1, enable_live_trading=True)
    broker.paper_mode = False
    assert broker.place_order(None).message == "Live trading disabled"
    with pytest.raises(RuntimeError, match="authentication required"):
        now = datetime.now()
        broker.get_historical_candles("RELIANCE", "15m", now, now + timedelta(hours=1))
    assert client.get(CONFIG).status_code == 200
    assert (
        client.get("/api/provider").json()["authentication"]
        == "Authentication required"
    )
    assert (
        client.post("/api/provider/connect").json()["authentication"] == "Authenticated"
    )
    assert client.post("/api/provider/disconnect").status_code == 200
    with pytest.raises(RuntimeError, match="Reconnect"):
        manager.get_broker()
    monkeypatch.setenv("ANGELONE_CLIENT_PIN", secrets.token_urlsafe())

    def failed(*args, **kwargs):
        raise ConnectionError(jwt + pin)

    monkeypatch.setattr(market_api.requests, "request", failed)
    monkeypatch.setattr(angelone.RetryPolicy, "execute", lambda _, fn, *args: fn(*args))
    response = client.post("/api/provider/connect")
    assert response.status_code == 502
    trail = events(store)
    assert sum(r["event"] == "broker_configuration" for r in trail) == 2
    assert {r["reason"] for r in trail if r["event"] == "broker_authentication"} == {
        "expired",
        "failed",
    }
    for secret in (api_key, client_id, pin, jwt, refresh, feed, totp):
        assert (
            secret
            not in str(trail)
            + str(calls)
            + response.text
            + repr(broker.config)
            + caplog.text
        )


def test_digest_corpus_and_access_log_privacy(tmp_path, monkeypatch):
    import logging

    from core.logging.log_config import SafeAccessLog
    from core.security.passwords import _compromised

    values = [secrets.token_urlsafe() for _ in range(70)]
    digests = sorted(hashlib.sha1(item.encode()).hexdigest().upper() for item in values)
    path = tmp_path / "breaches"
    path.write_text(
        "".join(
            entry + ":" + str(i) + "\r\n" for i, entry in enumerate(digests, start=1)
        )
    )
    monkeypatch.setenv("KANASU_BREACH_FILE", str(path))
    assert all(_compromised(value) for value in values)
    assert not _compromised(secrets.token_urlsafe())
    record = logging.LogRecord(
        "uvicorn.access",
        logging.INFO,
        "",
        0,
        "%s %s %s %s %s",
        ("localhost", "GET", "/?private=" + values[0], "1.1", 400),
        None,
    )
    assert SafeAccessLog().filter(record)
    assert values[0] not in record.getMessage()


def test_non_private_directory_fails_closed(tmp_path):
    folder = tmp_path / "shared"
    folder.mkdir()
    folder.chmod(0o755)
    with pytest.raises(PermissionError):
        SecurityStore(folder)


def test_provider_jwt_expiry_fails_closed(store):
    import base64

    from core.broker.angelone import AngelOneBroker
    from core.broker.angelone_config import AngelOneConfig

    broker = AngelOneBroker(
        AngelOneConfig(*(secrets.token_urlsafe() for _ in range(3)))
    )
    broker._logged_in = True
    broker._auth_token = (
        "Bearer test." + base64.urlsafe_b64encode(b'{"exp":0}').decode() + ".test"
    )
    broker._feed_token = secrets.token_urlsafe()
    with pytest.raises(RuntimeError, match="unavailable"):
        broker.get_live_market_data_session()
    assert broker._auth_token is broker._feed_token is None
    assert events(store)[-1]["reason"] == "expired"


@pytest.mark.parametrize("newline", [b"\n", b"\r\n"])
@pytest.mark.parametrize("final_newline", [True, False])
def test_offline_corpus_boundaries(tmp_path, monkeypatch, newline, final_newline):
    from core.security.passwords import _compromised

    path = tmp_path / "screening"
    monkeypatch.setenv("KANASU_BREACH_FILE", str(path))
    values = sorted(
        (secrets.token_urlsafe() for _ in range(11)),
        key=lambda item: hashlib.sha1(item.encode()).digest(),
    )
    rows = [
        hashlib.sha1(value.encode()).hexdigest().encode() + b":12"
        for value in values[1::2]
    ]
    for length in range(1, len(rows) + 1):
        path.write_bytes(
            newline.join(rows[:length]) + (newline if final_newline else b"")
        )
        for index, value in enumerate(values):
            assert _compromised(value) == (index % 2 == 1 and index < length * 2)


def test_corpus_invalid_revision_fails_closed(store, tmp_path, monkeypatch, caplog):
    from core.security.passwords import validate_corpus

    client = browser()
    signin(client, store)
    replacement = secrets.token_urlsafe()
    payload = {
        "current": store.password,
        "password": replacement,
        "confirmation": replacement,
    }
    path = tmp_path / "screening"
    monkeypatch.setenv("KANASU_BREACH_FILE", str(path))
    a, b = "0" * 40, "F" * 40
    path.write_text(a + ":1\n" + b + ":2\n")
    validate_corpus()
    for invalid in (
        "",
        "garbage",
        a,
        a + ":",
        a + ":0",
        a + ":-1",
        a + ":abc",
        a + ":1:2",
        "G" * 40 + ":1",
        a + ":1\n\n",
        b + ":1\n" + a + ":2",
        a + ":1\n" + a + ":2",
        a + ":1\n" + b + ":1\ninvalid",
        a + ":1" * 99,
    ):
        path.write_text(invalid)
        with pytest.raises(OSError):
            validate_corpus()
    # Failures on both a malformed and a missing configured corpus preserve
    # the old password, sessions and restrictions. No dictionary-only fallback.
    for name in ("screening", "absent"):
        monkeypatch.setenv("KANASU_BREACH_FILE", str(tmp_path / name))
        failed = client.post(PASSWORD, json=payload)
        assert failed.status_code == 503
        assert "no-store" in failed.headers["cache-control"]
        assert replacement not in failed.text + caplog.text
        with pytest.raises(OSError):
            store.administer("recover", password=replacement, confirmation=replacement)
        empty = SecurityStore(tmp_path / "empty")
        with pytest.raises(OSError):
            empty.administer("create", "tester", replacement, replacement)
        assert not empty.path.exists()
        assert client.get(CONFIG).status_code == 200
        signin(browser(), store)
    # Atomic replacement is recognized without restarting the application.
    monkeypatch.setenv("KANASU_BREACH_FILE", str(path))
    fresh = tmp_path / "fresh"
    fresh.write_text(hashlib.sha1(replacement.encode()).hexdigest() + ":3\n")
    fresh.replace(path)
    assert client.post(PASSWORD, json=payload).status_code == 400
    fresh.write_text(a + ":1\n")
    fresh.replace(path)
    assert client.post(PASSWORD, json=payload).status_code == 200
    store.password = replacement
    signin(client, store)


def test_missing_or_wrong_storage_is_never_initialized_by_api(tmp_path):
    import sqlite3

    instance = security_store()
    assert not instance.directory.exists()
    for action in ("audit", "recover", "revoke"):
        with pytest.raises(OSError):
            if action == "audit":
                with instance.transaction():
                    pytest.fail("unexpected storage initialization")
            elif action == "recover":
                password = secrets.token_urlsafe()
                instance.administer(action, password=password, confirmation=password)
            else:
                instance.administer(action)
    assert browser().get(SESSION).status_code == 503
    assert not instance.directory.exists()
    instance.directory.mkdir(mode=0o700)
    instance.path.touch(mode=0o600)
    with sqlite3.connect(instance.path) as db:
        db.execute("CREATE TABLE unrelated(id INTEGER)")
    db.close()
    original = instance.path.read_bytes()
    assert browser().get(CONFIG).status_code == 503
    assert instance.path.read_bytes() == original
    instance.path.write_bytes(b"invalid sqlite file")
    assert browser().get(SESSION).status_code == 503
    assert instance.path.read_bytes() == b"invalid sqlite file"


def test_lost_or_replaced_owner_storage_blocks_active_session(store):
    import shutil

    client = browser()
    signin(client, store)
    moved = store.path.rename(store.directory / "detached")
    assert client.get(CONFIG).status_code == 503
    assert not store.path.exists()
    shutil.copy2(moved, store.path)
    assert client.get(CONFIG).status_code == 503
    moved.replace(store.path)
    assert client.get(CONFIG).status_code == 200
    with store.transaction() as (db, _):
        db.execute("DELETE FROM owner")
    assert client.get(CONFIG).status_code == 503


@pytest.mark.skipif(os.name != "posix", reason="POSIX mode bits")
def test_private_sqlite_files_and_permission_drift(store):
    import sqlite3
    import stat
    from contextlib import closing

    client = browser()
    signin(client, store)
    previous = os.umask(0)
    try:
        with store.transaction() as (db, _):
            db.execute("UPDATE owner SET until=0, failures=1")
            journal = Path(str(store.path) + "-journal")
            assert stat.S_IMODE(journal.stat().st_mode) == 0o600
        with closing(sqlite3.connect(store.path)) as writer:
            assert writer.execute("PRAGMA journal_mode=WAL").fetchone()[0] == "wal"
            writer.execute("SELECT * FROM owner").fetchall()
            for suffix in ("-wal", "-shm"):
                side = Path(str(store.path) + suffix)
                assert stat.S_IMODE(side.stat().st_mode) == 0o600
                side.chmod(0o644)
                assert client.get(CONFIG).status_code == 503
                side.chmod(0o600)
                assert client.get(CONFIG).status_code == 200
    finally:
        os.umask(previous)
    for path in (store.directory, store.path):
        mode = stat.S_IMODE(path.stat().st_mode)
        path.chmod(mode | 0o040)
        assert client.get(CONFIG).status_code == 503
        with pytest.raises(PermissionError):
            SecurityStore(store.directory)
        path.chmod(mode)
    hard_link = store.directory / "other"
    hard_link.hardlink_to(store.path)
    assert client.get(CONFIG).status_code == 503
    hard_link.unlink()
    for suffix in ("-wal", "-shm", "-journal"):
        side = Path(str(store.path) + suffix)
        side.symlink_to(store.directory / "missing")
        assert client.get(CONFIG).status_code == 503
        side.unlink()
    assert client.get(CONFIG).status_code == 200


def test_provider_transport_redaction_and_order_denial(
    store, tmp_path, monkeypatch, caplog, capsys
):
    from datetime import datetime, timedelta
    from unittest.mock import Mock

    import pyotp

    from core.broker import market_api
    from core.broker.angelone import AngelOneBroker
    from core.broker.angelone_config import AngelOneConfig
    from core.config.loaders import load_app_config
    from core.market_data.angelone_verified_websocket import VerifiedSmartWebSocketV2

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ENABLE_LIVE_TRADING", "true")
    assert not load_app_config().enable_live_trading
    key, account, pin, jwt, refresh, feed = (secrets.token_urlsafe() for _ in range(6))
    config = AngelOneConfig(
        key, account, pin, pyotp.random_base32(), symbol_token_map={"LOCAL": "1"}
    )
    broker = AngelOneBroker(config, enable_historical_api=True, login_retry_attempts=1)
    data = {"jwtToken": jwt, "refreshToken": refresh, "feedToken": feed}
    profile = {"clientcode": account}
    responses = []

    def reply(data, status=200):
        response = Mock(status_code=status)
        response.json.return_value = {"status": True, "data": data}
        return response

    def request(method, url, **kwargs):
        assert url.startswith("https://") and "?" not in url
        assert kwargs["verify"] and not kwargs["allow_redirects"]
        assert "/order/" not in url and "/gtt/" not in url
        return responses.pop(0)

    transport = Mock(side_effect=request)
    monkeypatch.setattr(market_api.requests, "request", transport)
    for field in data:
        for invalid in ("", "  ", None):
            responses.append(reply({**data, field: invalid}))
            with pytest.raises(RuntimeError):
                broker.login()
            assert not broker.authenticated()
    assert transport.call_count == 9  # No profile requests with invalid tokens.
    for payload in ({"clientcode": secrets.token_urlsafe()}, {}):
        responses.extend([reply(data), reply(payload)])
        with pytest.raises(RuntimeError):
            broker.login()
        assert not broker.authenticated()
    responses.extend([reply(data), reply(profile)])
    assert broker.login()
    before = transport.call_count
    for route in broker._api._routes:
        if route.startswith(("api.order.", "api.gtt.")):
            with pytest.raises(PermissionError):
                broker._api._request(route, "POST")
    assert transport.call_count == before
    now = datetime.now()

    def candles():
        return broker.get_historical_candles(
            "LOCAL", "1m", now, now + timedelta(minutes=1)
        )

    responses.append(reply(pin, 403))
    with pytest.raises(RuntimeError, match="authentication required"):
        candles()
    assert not broker.authenticated()
    responses.extend(
        [
            reply(data),
            reply(profile),
            reply([["2026-01-01T09:15:00+05:30", 1, 2, 1, 2, 100]]),
        ]
    )
    assert broker.login()
    assert candles()[0].close == 2
    assert not responses

    socket = VerifiedSmartWebSocketV2(jwt, key, account, feed)
    socket._on_ping(None, jwt.encode())
    captured = capsys.readouterr()
    output = captured.out + captured.err + caplog.text + str(events(store))
    output += "".join(p.read_text() for p in tmp_path.rglob("*.log"))
    for secret in (jwt, feed, pin, key, account, refresh, config.totp_secret):
        assert secret not in output
