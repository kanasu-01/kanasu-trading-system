import sqlite3
from types import SimpleNamespace
from uuid import uuid4

import pytest

from tests.api import test_activities, test_owner_security
from tests.api.test_activities import identity, run
from tests.api.test_owner_security import browser, signin
from tests.api.test_workspace_drafts import body
from tests.market_reference import CASH, example
from tests.strategies.test_library import example_draft, publish

service = test_activities.service
owner_store = test_owner_security.store
base = "/api/strategies"


@pytest.fixture
def clients(owner_store, monkeypatch):
    market = SimpleNamespace(current=lambda: (example(), 1))
    monkeypatch.setattr(
        "api.routes.strategies.workers", lambda _: SimpleNamespace(market=market)
    )
    a, b = browser(), browser()
    for c in (a, b):
        signin(c, owner_store)
    return a, b


def test_owner_drafts_and_revisions(clients):
    a, b = clients
    item = str(uuid4())
    url = "/api/workspace/strategy/" + item
    save = base + "/" + item + "/save"
    other = browser()
    assert other.get(base).status_code == other.get(url).status_code == 401
    assert other.post(save, json=body(None)).status_code == 401
    assert a.put(url, json=body({"rules": {"password": "private"}})).status_code == 422
    incomplete = {"name": "Morning", "parameters": [{"name": "period", "default": ""}]}
    assert a.put(url, json=body(incomplete)).status_code == 200
    assert b.get(url).json()["values"]["parameters"][0]["default"] == ""
    assert b.post(save, json=body(None, 1)).status_code == 409
    assert b.get(base).json()[0]["draft"] == "Morning"
    valid = example_draft().model_dump(mode="json")
    r = b.post(base + "/review", json=valid).json()
    assert not r["issues"] and r["history"] == 20
    assert "EMA" in r["summary"][2]
    assert b.put(url, json=body(valid, 1)).status_code == 200
    assert a.put(url, json=body(incomplete, 1)).status_code == 409
    request = body(None, 2)
    for _ in range(2):
        result = b.post(save, json=request).json()
        assert result["version"] == 3 and result["current"] == 1 and not result["saved"]
    assert a.put(url, json=body(incomplete, 3)).status_code == 409
    assert a.put(url, json=body(incomplete, 3, 1)).status_code == 200
    record = b.get(base).json()[0]
    assert (
        record["record"]["name"] == "Morning"
        and len(record["record"]["revisions"]) == 1
    )
    assert (
        a.get("/api/backtest/config").json()["strategies"][0]["selection"]["identity"]
        == item
    )
    action = base + "/" + item + "/manage"
    request = body({"kind": "Copy", "name": "Another"}, 1)
    first = b.post(action, json=request).json()
    assert first == b.post(action, json=request).json() and first["id"] != item
    assert len(a.get(base).json()) == 2
    assert a.post("/api/auth/logout").status_code == 200
    assert a.get(url).status_code == 401


def test_server_checks_roles_and_keeps_invalid_draft(clients):
    a, b = clients
    item = str(uuid4())
    url = "/api/workspace/strategy/" + item
    invalid = example_draft().model_dump(mode="json")
    invalid["rules"].update(signal="N50", execution="N50")
    assert (
        "observation-only"
        in a.post(base + "/review", json=invalid).json()["issues"][0]["message"]
    )
    assert a.put(url, json=body(invalid)).status_code == 200
    result = b.post(base + "/" + item + "/save", json=body(None, 1))
    assert result.status_code == 409
    assert b.get(url).json()["values"]["rules"] == invalid["rules"]
    assert a.get(base).json()[0]["record"] is None


def test_queued_revision_keeps_its_original_evidence(service, owner_store, monkeypatch):
    from api.backtest_application import get_saved_backtest
    from api.models.backtest_models import BacktestRunRequest
    from core.research.activities import Conflict
    from core.strategies.library import Action, manage

    monkeypatch.setattr("api.routes.strategies.workers", lambda _: service)
    item = uuid4()
    draft = example_draft(2)
    draft.rules.update(
        signal=CASH,
        execution=CASH,
        interval="15m",
        leave={"basis": "Before close", "minutes": 15},
    )
    with owner_store.transaction() as (db, _):
        publish(db, item, draft)
    payload = run().model_dump(mode="json")
    payload.update(
        strategy_id=str(item),
        instrument_id=CASH,
        strategy_params={"identity": str(item), "revision": 1},
    )
    request = BacktestRunRequest.model_validate(payload)
    key = identity()
    assert (
        service.submit(key, request)["id"] == service.submit(key, request)["id"] == key
    )
    with owner_store.transaction() as (db, _):
        publish(db, item, example_draft(20))
        manage(
            db,
            item,
            2,
            uuid4(),
            3,
            Action(kind="Archive", confirm=True),
            lambda i: (True, True),
        )
    with pytest.raises(Conflict):
        service.submit(identity(), request)
    row = service.store.claim()
    service.execute(row)
    completed = service.store.get(key)
    assert completed["state"] == "completed", completed["reason"]
    saved = get_saved_backtest(completed["evidence"])
    assert saved.strategy_params["values"] == {"trend": "2"}
    assert saved.strategy_params["selection"]["revision"] == 1
    assert saved.strategy_id == str(item)
    assert saved.bar_records[1].signal == "BUY"
    assert saved.bar_records[2].executions[0].quantity == 1
    client = browser()
    signin(client, owner_store)
    loads = []

    def load_while_writing(evidence):
        # Others must be able to write while a saved result is being loaded.
        with sqlite3.connect(service.store.path, timeout=0.1) as db:
            db.execute("BEGIN EXCLUSIVE")
        loads.append(evidence)
        return get_saved_backtest(evidence)

    monkeypatch.setattr(
        "api.backtest_application.get_saved_backtest", load_while_writing
    )
    for _ in range(2):
        history = client.get(f"{base}/{item}/history").json()
        assert len(history) == 1 and history[0]["summary"] == saved.summary.model_dump(
            mode="json"
        )
    assert loads == [completed["evidence"]]


def test_registered_saved_variant(service, owner_store, tmp_path, monkeypatch):
    import json

    from api.activity_service import ActivityService
    from api.models.backtest_models import BacktestRunRequest
    from api.research_application import create_research_study
    from api.research_workers import historical_binding
    from api.strategy_research import assess, links, submit_registered
    from core.research.activities import Conflict
    from core.strategies.library import Selection

    (tmp_path / "data").mkdir(exist_ok=True)
    file = tmp_path / "registered.json"
    file.write_text(
        json.dumps(
            {
                "instruments": [{"instrument_id": CASH, "symbol": "RELIANCE"}],
                "bindings": [
                    {
                        "binding_id": "one",
                        "instrument_id": CASH,
                        "provider": "angelone",
                        "provider_instrument_id": "one",
                    }
                ],
            }
        )
    )
    monkeypatch.setenv("KANASU_RESEARCH_BINDINGS", str(file))
    service = ActivityService(service.config, historical_binding(service.config))
    study = create_research_study("Morning", app_config=service.config).study_id
    item = uuid4()
    draft = example_draft(2)
    draft.rules.update(
        signal=CASH,
        execution=CASH,
        interval="15m",
        leave={"basis": "Before close", "minutes": 15},
    )
    with owner_store.transaction() as (db, _):
        publish(db, item, draft)
    payload = run().model_dump(mode="json")
    payload.update(
        strategy_id=str(item),
        instrument_id=CASH,
        strategy_params=Selection(identity=item, revision=1),
    )
    request = BacktestRunRequest.model_validate(payload)
    key = identity()
    result = submit_registered(service, key, study, request)
    assert submit_registered(service, key, study, request) == result
    with pytest.raises(Conflict):
        submit_registered(
            service, key, study, request.model_copy(update={"initial_capital": 9000})
        )
    (linked,) = links(service, item)
    assert (
        linked["active"]
        and linked["eligibility"] == "Not assessed"
        and linked["trial"] == result["trial"]
    )
    with pytest.raises(Conflict):
        assess(service, result["trial"])
    with pytest.raises(Conflict):
        service.submit_wfa(identity(), result["revision"], [result["trial"]])


def test_chart_conditions_use_only_matching_history(clients, monkeypatch):
    from datetime import timedelta

    from tests.market_reference import ABC, START

    bars = [
        {"state": "Complete", "start": START + timedelta(minutes=i * 5), "close": c}
        for i, c in enumerate((100.0, 102.0, 85.0))
    ]
    monkeypatch.setattr(
        "api.routes.strategies.chart_history", lambda *args, **kw: (bars, {}, False)
    )
    a, _ = clients
    path = base + "/inspect?at=" + str(int(bars[1]["start"].timestamp()))
    data = {
        "body": example_draft(2).model_dump(mode="json"),
        "query": {"instrument": ABC, "interval": "5m"},
    }
    result = a.post(path, json=data)
    assert result.status_code == 200 and result.json()["direction"] == "Long"
    data["query"]["interval"] = "15m"
    assert a.post(path, json=data).status_code == 409


def test_paper_has_no_web_start(clients):
    a, _ = clients
    response = a.post(
        "/api/paper-trading/start",
        headers={"X-Request-ID": identity()},
        json={"symbol": "RELIANCE", "strategy_id": "sha256:" + "1" * 64},
    )
    assert response.status_code == 404


def test_pending_paper_reservation_and_retained_reference(service, monkeypatch):
    from api.routes.strategies import references
    from core.portfolio.financial_records import Account, Allocation
    from core.portfolio.paper_records import PaperChange, PaperFinancialStore
    from tests.market_reference import START

    monkeypatch.setattr("api.routes.strategies.workers", lambda _: service)
    item = uuid4()
    ledger = PaperFinancialStore(service.config.research_database_path, owner_id=1)
    account = Account(1, "PAPER", "test")
    allocation = Allocation(account, str(item), "1", "RELIANCE", "position")
    ledger.initialize(PaperChange(account, "open", START, "OPEN", amount=10000.0))
    reserved = ledger.append(
        PaperChange(account, "hold", START, "RESERVE", allocation, "order", 500.0)
    )
    assert references(None, item) == (True, True)
    assert references(None, uuid4()) == (False, False)
    ledger.append(
        PaperChange(
            account, "release", START, "RELEASE", target=reserved.entries[-1].entry_id
        )
    )
    assert references(None, item) == (False, True)


def test_paper_shortcut_rechecks_and_reconciles_lost_response(owner_store, monkeypatch):
    from api.strategy_research import start_paper
    from core.research.activities import Conflict
    from core.strategies.library import Selection
    from core.strategies.saved_strategy import SavedStrategy
    from tests.market_reference import ABC
    from tests.strategies.test_library import do
    from tests.strategies.test_saved_strategy import market

    candidate = "sha256:" + "4" * 64
    key = identity()
    item = uuid4()
    with owner_store.transaction() as (db, _):
        publish(db, item, example_draft(2))
        strategy = SavedStrategy(
            Selection(identity=item, revision=1).bind(db), market()
        )
    authority = SimpleNamespace(
        plan=SimpleNamespace(instrument_id=ABC),
        execution_inputs=SimpleNamespace(
            strategy=strategy, dataset_context=SimpleNamespace(symbol="ABC")
        ),
    )
    campaigns = {}
    starts = []

    class QualifiedFixture:
        campaign_store = SimpleNamespace(
            load_campaign=campaigns.get,
            list_sessions=lambda ident: [v for v in starts if v == ident],
        )

        def _resolve_candidate_authority(self, entered):
            assert entered == candidate
            return authority

        def create_campaign(self, entered):
            campaigns[self._campaign_id_factory()] = SimpleNamespace(
                candidate_revision_id=entered
            )

    stub = SimpleNamespace(service=QualifiedFixture(), start_session=starts.append)
    monkeypatch.setattr("api.strategy_research.campaign_app", lambda _: stub)
    with pytest.raises(Conflict):
        start_paper(None, candidate, key, "OTHER", ABC)
    assert not starts
    start_paper(None, candidate, key, "ABC", ABC)
    with pytest.raises(Conflict, match="already has a session"):
        start_paper(None, candidate, key, "ABC", ABC)
    with owner_store.transaction() as (db, _):
        do(db, item, "Archive", confirm=True)
    with pytest.raises(Conflict):
        start_paper(None, candidate, identity(), "ABC", ABC)
    assert len(starts) == len(campaigns) == 1
