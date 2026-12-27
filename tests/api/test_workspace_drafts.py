import json
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest

from api.routes.drafts import Update, update
from core.backup.validation import check_owner
from core.research.activities import Conflict
from core.security.workspace import (
    BacktestValues,
    Fields,
    Location,
    ResearchChoices,
    Startup,
    change,
    finish,
    read,
    ResultListView,
)
from tests import test_backup
from tests.api import test_owner_security
from tests.api.test_owner_security import browser, signin
from tests.test_backup import sql

owner_store = test_owner_security.store
backup_env = test_backup.env

BT = {
    "initialCapital": "120000.",
    "fastPeriod": "2",
    "slowPeriod": "",
    "startValue": "2026-01-",
    "endValue": "",
    "selectedTimezone": "Asia/Kolkata",
    "selectedTimeframe": "5m",
    "selectedInstrument": "NSE-EQ-ABC",
    "selectedStrategy": "sma_crossover",
    "selectedSymbol": "ABC",
}
URL = "/api/workspace/"


def body(values, version=0, base=0):
    return {"version": version, "base": base, "request": str(uuid4()), "values": values}


def test_versioned_owner_draft(owner_store):
    c = browser()
    url = URL + "backtest"
    assert c.get(url).status_code == 401
    assert c.put(url, json=body(BT)).status_code == 401
    signin(c, owner_store)
    old = dict(BT, initialCapital="100000")
    assert c.put("/api/inputs/backtest", json=dict(old, version=0)).status_code == 200
    assert c.get(url).json()["values"] == old
    request = body(BT, base=1)
    first = c.put(url, json=request).json()
    assert first["version"] == 1 and first["saved"] and first["values"] == BT
    assert c.put(url, json=request).json() == first
    assert c.put(url, json=dict(request, values=old)).status_code == 409
    assert c.put("/api/inputs/backtest", json=dict(old, version=1)).status_code == 409
    other = browser()
    signin(other, owner_store)
    assert other.get(url).json() == first
    assert other.put(url, json=body(old, base=1)).status_code == 409
    clear = body(None, 1, 1)
    assert c.put(url, json=clear).json()["values"] == old
    assert c.put(url, json=clear).json()["version"] == 2
    assert other.put(url, json=request).status_code == 409
    assert other.put(url, json=body(BT, 1, 1)).status_code == 409
    assert not other.get(url).json()["saved"]


@pytest.mark.parametrize(
    "key,values",
    [
        ("backtest", dict(BT, password="private")),
        ("wfa", {"token": "private"}),
        ("wfa", {"selections": {"a": ["t"], "b": ["t"]}}),
        ("startup", {"mode": "custom", "page": "https://example.org"}),
        ("location", {"page": "/paper", "attempt": str(uuid4())}),
        ("location", {"page": "/api/backtest/run"}),
        ("location", {"page": "/market", "cookie": "private"}),
        ("startup", None),
        ("backtest-results", {"sort": "password"}),
        ("backtest-results", {"query": "a" * 129}),
    ],
)
def test_allowlist(owner_store, key, values):
    c = browser()
    signin(c, owner_store)
    r = c.put(URL + key, json=body(values))
    assert r.status_code == 422 and "private" not in r.text
    assert c.get(URL + key).json()["version"] == 0


def test_past_results_view_is_kept_for_the_owner(owner_store):
    c = browser()
    url = URL + "backtest-results"
    values = {"query": "abc", "strategy": "SMA", "sort": "profit", "down": False, "page": 2}
    assert c.get(url).status_code == 401
    signin(c, owner_store)
    assert c.put(url, json=body(values)).status_code == 200
    other = browser()
    signin(other, owner_store)
    assert other.get(url).json()["values"] == values
    with owner_store.transaction() as (db, _):
        db.execute("DELETE FROM sessions")  # as a backup copy does
        check_owner(db)  # a backup accepts the saved view


def test_two_devices_and_idle(owner_store):
    clients = [browser(), browser()]
    for c in clients:
        signin(c, owner_store)
    with owner_store.transaction() as (db, _):
        before = list(map(tuple, db.execute("SELECT * FROM sessions")))
    owner_store.now += 120

    def write(i):
        return (
            clients[i]
            .put(
                URL + "startup",
                json=body({"mode": "custom", "page": ["/market", "/wfa"][i]}),
            )
            .status_code
        )

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(write, [0, 1])) == [200, 409]
    assert (
        clients[0].get(URL + "startup").json() == clients[1].get(URL + "startup").json()
    )
    with owner_store.transaction() as (db, _):
        assert list(map(tuple, db.execute("SELECT * FROM sessions"))) == before


class Example(Fields):
    period: str


def test_controlled_new_and_edited_strategies(owner_store):
    ids = [str(uuid4()) for _ in range(3)]
    with owner_store.transaction() as (db, now):
        for i, key in enumerate(ids):
            change(
                db,
                key,
                version=0,
                base=4 if i == 2 else 0,
                request=uuid4(),
                now=now,
                inputs=Example(period=str(i)),
            )
    key = ids[2]
    req = uuid4()

    def commit(db, values):
        db.execute("INSERT INTO inputs VALUES('final',5,?)", (json.dumps(values),))

    def interrupted(db, values):
        commit(db, values)
        raise RuntimeError

    def save(base, callback):
        with owner_store.transaction() as (db, now):
            return finish(
                db, key, version=1, request=req, now=now, base=base, finalize=callback
            )

    with pytest.raises(Conflict):
        save(5, commit)
    with pytest.raises(RuntimeError):
        save(4, interrupted)
    assert save(4, commit) == save(4, commit) == 2
    with owner_store.transaction() as (db, _):
        assert read(db, key)[1].values is None
        assert [read(db, k)[1].values for k in ids[:2]] == [
            {"period": "0"},
            {"period": "1"},
        ]


def test_restore_drafts(backup_env):
    items = {
        "backtest": BacktestValues(**BT),
        "wfa": ResearchChoices(
            selections={"study1": ["t1"], "study2": ["t2"]}, query="ABC"
        ),
        "startup": Startup(mode="last"),
        "location": Location(page="/wfa", attempt=uuid4()),
        "backtest-results": ResultListView(query="ABC", sort="profit", down=False),
    }
    for name, obj in items.items():
        update(name, Update[type(obj)](**body(obj.model_dump())))
    point = backup_env.service.create()

    def verify(paths):
        for name, obj in items.items():
            row = sql(
                paths["owner"],
                "select version,payload from inputs where workspace=?",
                ("workspace/" + name,),
            )[0]
            assert row[0] == 1 and json.loads(row[1])["values"] == obj.model_dump(
                mode="json", exclude_none=True
            )
        assert not sql(paths["owner"], "SELECT * FROM sessions")

    backup_env.service.verify(point["id"], inspect=verify)
