"""Server-only scheduling with disposable stores, clocks and a simulated provider."""

import json
import sqlite3
from contextlib import closing
from uuid import uuid4

import pytest

from api import history_service
from api.activity_service import ActivityService
from core.config.app_config import AppConfig
from core.entities.candle import Candle
from core.market_data.collection import (
    Change,
    Collection,
    Contracts,
    calendar,
    load,
    resolve,
)
from core.market_data.reference import Rule, Spot
from core.research.activities import Conflict
from tests.api.test_owner_security import browser, signin
from tests.api.test_owner_security import store as owner_store  # noqa: F401
from tests.market_data import test_history
from tests.market_data.test_history import MIN, check, choice, store
from tests.market_reference import ABC, CASH, END, START, example, seed
from tests.test_backup import env as backup_env  # noqa: F401

rights = test_history.rights
service = test_history.service


def enable(service, action="enable", **kw):
    c = service.collector
    plan = Collection(**({"first": START.date(), "instruments": [CASH]} | kw))
    change = Change(version=c.status()["version"], action="preview", plan=plan)
    info = c.change(change, START)
    return c.change(
        change.model_copy(update={"action": action, "token": info["token"]}), START
    )


def test_enabled_delay_daily_and_duplicate(service, monkeypatch):
    c = service.collector
    enable(service)
    assert not c.run(END + 29 * MIN, "Schedule")["queued"]
    assert len(c.run(END + 30 * MIN, "Schedule")["queued"]) == 2
    assert not c.run(END + 30 * MIN, "First opening")["queued"]
    calls = []

    def fetch(item, binding, interval, period, exchange):
        calls.append(interval)
        return (
            [Candle(START + i * MIN, 100, 102, 99, 101, 10) for i in range(375)]
            if interval == "1m"
            else []
        )

    monkeypatch.setattr(history_service, "fetch", fetch)
    monkeypatch.setattr(
        history_service.time, "time", lambda: END.timestamp() + 4000 + len(calls) * 2
    )
    for _ in range(4):
        service.step()
    assert calls == ["1m", "1d"]
    assert sorted(r["state"] for r in c.status()["runs"]) == ["completed", "partial"]
    assert len(c.run(END + 60 * MIN, "Pre-market recovery")["queued"]) == 1
    assert c.status()["runs"][0]["selection"]["intervals"] == ["1d"]
    assert check(service.archive)["verified"] == 375


@pytest.mark.parametrize(
    "reason", ["First opening", "Pre-market recovery", "Reconnection"]
)
def test_restart_only_missing_native_periods(service, reason):
    c = service.collector
    enable(service, delay=0)
    store(service.archive, range(375))
    (job,) = c.run(END, reason)["queued"]
    with service.store.connection(True) as db:
        history_service.update(db, history_service.get(db, job), "running")
    service.recover()
    assert len(c.run(END, "Restart")["queued"]) == 1
    assert not c.run(END, reason)["queued"]
    assert c.status()["runs"][0]["tasks"][0]["interval"] == "1d"


def test_disable_cancels_retries_but_preserves_manual(service, monkeypatch):
    c = service.collector
    enable(service, intervals=["15m"], delay=5)
    (first,) = c.run(END + 5 * MIN, "Schedule")["queued"]
    assert c.status()["runs"][0]["tasks"][0]["interval"] == "15m"

    def timeout(*args):
        raise TimeoutError()

    monkeypatch.setattr(history_service, "fetch", timeout)
    service.step()
    assert c.status()["runs"][0]["attempts"] == 1
    c.change(Change(version=1, action="suspend"))
    assert c.run(END + 30 * MIN, "First opening") is None
    c.change(Change(version=2, action="resume"))
    assert len(c.run(END + 30 * MIN, "Schedule")["queued"]) == 1
    c.change(Change(version=3, action="disable"))
    service.recover()
    assert c.run(END + 30 * MIN, "Restart") is None
    with pytest.raises(Conflict):
        service.control(first, "retry")
    assert all(j["state"] == "cancelled" for j in c.status()["runs"])
    request = choice()
    assert (
        service.start(request, str(uuid4()), service.preview(request)["token"])["state"]
        == "queued"
    )


def test_overlap_manual_and_schedule(service, monkeypatch):
    enable(service, delay=0, intervals=["1m"])
    request = choice(end=START + MIN)
    service.start(request, "manual", service.preview(request)["token"])
    service.collector.run(END, "Scheduled check")
    calls = []

    def fetch(item, binding, interval, period, exchange):
        calls.append(period.start)
        return [Candle(period.start, 100, 102, 99, 101, 10)]

    monkeypatch.setattr(history_service, "fetch", fetch)
    monkeypatch.setattr(
        history_service.time, "time", lambda: END.timestamp() + 2 * len(calls)
    )
    for _ in range(4):
        service.step()
    assert calls == [START, START + MIN]


def test_special_holiday_expiry_and_bounded_intraday_atm(service):
    day = calendar(START.date())
    b = example()
    b = b.model_copy(
        update={
            "prices": [
                *b.prices,
                Spot(
                    at=START + MIN,
                    known=START + MIN,
                    instrument="N50",
                    source="fixture",
                    price=130,
                ),
            ]
        }
    )
    contracts = Contracts(
        rule=Rule(kind="Option", underlying="N50", expiry="Nearest", side="Call"),
        both=True,
        limit=3,
    )
    config = Collection(
        first=START.date(),
        contracts=contracts,
        index="NIFTY 50",
        instruments=[ABC, CASH],
    )
    with service.store.connection() as db:
        windows, details, warnings = resolve(db, b, config, day, END)
        assert set(windows) == {CASH, ABC, "Call1-110", "Put1-110", "Call1-130"}
        assert len(details) == 3 and any("limit" in w for w in warnings)
        short = b.model_copy(
            update={
                "sessions": [
                    s.model_copy(update={"end": START + 60 * MIN, "phase": "Special"})
                    for s in b.sessions
                ]
            }
        )
        assert resolve(db, short, config, day, END)[0][ABC][2] == START + 90 * MIN
        closed = b.model_copy(
            update={
                "sessions": [
                    s.model_copy(update={"phase": "Holiday"}) for s in b.sessions
                ]
            }
        )
        assert not resolve(db, closed, config, day, END)[0]
        expiry = b.model_copy(
            update={
                "listings": [
                    r.model_copy(update={"expiry": START.date(), "cutoff": END})
                    if r.id == "F1"
                    else r
                    for r in b.listings
                ]
            }
        )
        assert resolve(
            db, expiry, Collection(first=START.date(), instruments=["F1"]), day, START
        )[0]["F1"][3]


def test_owner_only_preview_no_requests(service, request):
    owner = request.getfixturevalue("owner_store")
    with browser() as client:
        path = "/api/market/collection"
        assert client.get(path).status_code in (401, 403)
        assert client.post(
            "/api/market/live", json={"view": str(uuid4())}
        ).status_code in (401, 403)
        signin(client, owner)
        body = {
            "version": 0,
            "action": "preview",
            "plan": {"first": str(START.date()), "instruments": [CASH]},
        }
        r = client.post(path, json=body)
        assert r.status_code == 200, r.text
        assert not client.get(path).json()["runs"]
        assert (
            client.post(
                path, json=body | {"action": "save", "token": r.json()["token"]}
            ).json()["state"]
            == "disabled"
        )
        assert (
            client.post(
                path, json=body | {"action": "enable", "token": r.json()["token"]}
            ).status_code
            == 409
        )


def test_restore_settings_and_live_evidence(request, rights):
    env = request.getfixturevalue("backup_env")
    app = ActivityService(
        AppConfig(
            research_database_path="research.sqlite3",
            historical_database_path="history.sqlite3",
        )
    )
    seed(app.market)
    enable(app.history)
    app.live.record(CASH, "Disconnected")
    app.live.flush()
    point = env.service.create()

    def verify(paths):
        with closing(sqlite3.connect(paths["research"])) as db:
            assert load(db)["state"] == "enabled"
            assert db.execute("SELECT COUNT(*) FROM live_records").fetchone()[0] == 1

    env.service.verify(point["id"], inspect=verify)


def test_low_space_and_stale_preview(service, monkeypatch):
    c = service.collector
    enable(service)
    monkeypatch.setattr(
        "api.collection_service.capacity",
        lambda path: {"warning": True, "available": 100},
    )
    assert not c.run(END + 30 * MIN, "Schedule")["queued"]
    assert "Low storage" in c.notice
    with pytest.raises(Conflict):
        c.change(
            Change(
                action="enable",
                version=1,
                plan=Collection(first=START.date(), instruments=[ABC]),
                token="wrong",
            )
        )
    assert c.status()["plan"]["instruments"] == [CASH]


def test_expiry_before_normal_close_only_requests_finished_slots(
    service, monkeypatch, rights
):
    book, version = service.market.current()
    contract = book.listing("F1", START).model_copy(
        update={"expiry": START.date(), "cutoff": END}
    )
    binding = book.bindings[0].model_copy(
        update={"id": "future", "instrument": "F1", "token": "dated-future"}
    )
    ref = book.model_copy(
        update={
            "listings": [contract if r.id == "F1" else r for r in book.listings],
            "bindings": [*book.bindings, binding],
        }
    )
    grant = json.loads(rights.read_text())
    grant["angelone"]["instruments"].append("F1")
    grant["angelone"]["exchange"]["F1"] = "NFO"
    rights.write_text(json.dumps(grant))
    monkeypatch.setattr(service.market, "current", lambda *args: (ref, version))
    enable(service, instruments=["F1"])
    c = service.collector
    assert len(c.run(START + 5 * MIN, "Scheduled check")["queued"]) == 1
    (run,) = c.status()["runs"]
    assert run["selection"]["intervals"] == ["1m"]
    assert run["tasks"][0]["end"] == (START + 5 * MIN).isoformat()


def test_verified_progress_after_cancel_during_response(service, monkeypatch):
    c = service.collector
    enable(service)

    def fetch(*args):
        c.change(Change(version=1, action="disable"))
        return [Candle(START, 100, 102, 99, 101, 10)]

    monkeypatch.setattr(history_service, "fetch", fetch)
    c.run(END + 30 * MIN, "Schedule")
    service.step()
    service.step()
    assert check(service.archive)["verified"] == 1
    assert all(j["state"] == "cancelled" for j in c.status()["runs"])
    assert c.run(END + 31 * MIN, "Restart") is None


def test_background_tick_recovery_without_browser(service, monkeypatch):
    c = service.collector
    enable(service)
    monkeypatch.setattr(history_service, "connected", lambda: False)
    c.tick(END + 30 * MIN)
    assert not c.status()["runs"]
    monkeypatch.setattr(history_service, "connected", lambda: True)
    c.next_check = 0
    c.tick(END + 31 * MIN)
    assert len(c.status()["runs"]) == 2
    c.opening()
    c.tick(END + 32 * MIN)
    assert len(c.status()["runs"]) == 2
    assert all(j["collection"]["reason"] == "Reconnection" for j in c.status()["runs"])


def test_enabled_server_collection_survives_owner_logout(service, request, monkeypatch):
    from threading import Event

    owner = request.getfixturevalue("owner_store")
    monkeypatch.setenv("HISTORICAL_SOURCE_POLICY", "LOCAL_FIRST")
    monkeypatch.setenv("HISTORICAL_DATABASE_PATH", str(service.archive.path))
    started = Event()
    release = Event()
    verified = Event()
    requests = []

    def fetch(item, binding, interval, period, exchange):
        requests.append((item.id, interval))
        started.set()
        assert release.wait(15)
        return [Candle(START, 100, 102, 99, 101, 10)]

    def protected():
        verified.set()
        return "Isolated backup fixture"

    monkeypatch.setattr(history_service, "fetch", fetch)
    monkeypatch.setattr(history_service, "backup", protected)
    path = "/api/market/collection"
    with browser() as client:
        signin(client, owner)
        body = {
            "version": 0,
            "action": "preview",
            "plan": {
                "first": str(START.date()),
                "instruments": [CASH],
                "intervals": ["1d"],
            },
        }
        preview = client.post(path, json=body)
        assert preview.is_success and not requests
        try:
            response = client.post(
                path, json=body | {"action": "enable", "token": preview.json()["token"]}
            )
            assert response.is_success
            assert started.wait(10)
            assert client.post("/api/auth/logout").is_success
            assert client.get(path).status_code == 401
        finally:
            release.set()
        assert verified.wait(10)
        signin(client, owner)
        assert check(service.archive, "1d")["verified"] == 1
        assert requests == [(CASH, "1d")]
        assert client.post(path, json={"action": "disable", "version": 1}).is_success
