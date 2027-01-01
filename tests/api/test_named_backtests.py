from datetime import timedelta
import json
import sqlite3
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

from api import named_history
from api import backtest_application
from api import backtest_workflow
from api.activity_service import ActivityService
from api.main import app
from api.models.backtest_models import BacktestRunRequest
from api.models.backtesting_workflow import StartSetup
from core.config.app_config import AppConfig
from core.entities.candle import Candle
from core.execution.charge_schedule import ChargeProfile
from core.execution.instructions import ExecutionSettings
from core.market_data.admission import CheckedHistory
from core.market_data.archive import Archive, Dataset, PriceBar
from core.market_data.historical_coverage import TimeRange
from core.market_data.reference import Catalogue, Session
from core.research.activities import Conflict, configuration
from core.runtime.dataset_context import DatasetContext
from core.strategies.library import Action, Binding, NamedSetup, Selection, load, manage, save_setup
from tests import test_backup
from tests.api.test_owner_security import browser
from tests.api.test_workspace_drafts import body as update
from tests.market_reference import ABC, START, example
from tests.research.test_m94d_claimed_research_job_executor import StaticIdentityProvider
from tests.strategies.test_library import example_draft, publish

backup = test_backup.env


@pytest.mark.parametrize("registered", [False, True])
def test_no_calendar_downloads_only_gaps_and_preserves_downloaded_candles(backup, monkeypatch, registered):
    full = example()
    later = START + timedelta(days=1)
    close = timedelta(minutes=375)
    item = full.listing(ABC, START).model_copy(
        update={"start": later, "known": later, "end": later + close, "lot": None, "tick": None}
    )
    book = full.model_copy(update={"listings": (item,), "sessions": ()})
    archive = Archive("history.sqlite3")
    dataset = Dataset(instrument=ABC, interval="5m", source="angelone")
    rights = Path("historical-access.json")
    rights.write_text(json.dumps({"angelone": {
        "until": "2099-01-01T00:00:00Z", "from": START.isoformat(),
        "through": (later + close).isoformat(), "instruments": [ABC],
        "use": True, "obtain": True, "retain": True, "backup": True,
        "convention": "IST open INR", "intervals": ["5m"],
        "exchange": {ABC: "NSE"}, "spacing_seconds": 1,
    }}))
    monkeypatch.setenv("KANASU_HISTORY_RIGHTS", str(rights))
    step = timedelta(minutes=5)
    missing = (START + step, later + step)
    if registered:
        local = Path("private-angelone.sqlite3").resolve()
        with sqlite3.connect(local) as db:
            db.execute("CREATE TABLE source (field TEXT PRIMARY KEY, value TEXT)")
            db.execute("CREATE TABLE candles (ts TEXT PRIMARY KEY, open, high, low, close, volume)")
            db.executemany("INSERT INTO source VALUES (?, ?)", {
                "instrument": ABC, "symbol": "ABC-EQ", "exchange": "NSE", "isin": item.isin,
                "interval": "5m", "provider": "Angel One SmartAPI", "instrument_master_binding": "a",
                "timezone": "Asia/Kolkata", "price_basis": "raw",
            }.items())
            db.execute("INSERT INTO candles VALUES (?, 100, 101, 99, 100, 10)", (missing[0].isoformat(),))
        monkeypatch.setenv("KANASU_ANGELONE_LOCAL_HISTORY", str(local))
    stored = []
    for day in (START, later):
        for n in range(75):
            at = day + n * step
            if at not in missing:
                stored.append((dataset, PriceBar(start=at, end=at + step, open=100,
                               high=101, low=99, close=100, volume=10), {"source": "angelone"}))
    with archive.connection(True) as db:
        archive.write(db, stored, 1, "Fixture", confirm=True, book=book)
    service = SimpleNamespace(market=SimpleNamespace(current=lambda _: (book, 1)),
                              history=SimpleNamespace(archive=archive), config=AppConfig())
    selection = Selection(identity=uuid4(), revision=1, execution=ExecutionSettings(
        resolution="5m", charges=ChargeProfile(name="Fixture zero", mode="Zero")
    ))
    definition = example_draft(2)
    binding = Binding(selection=selection, definition=definition, values={"trend": "2"})
    request = BacktestRunRequest(
        symbol="ABC", instrument_id=ABC, timeframe="5m", strategy_id=str(selection.identity),
        start=later, end=later + close, timezone="Asia/Kolkata", initial_capital=10000,
        strategy_params=selection,
    )
    received = []
    available = {missing[0]}

    def fetch(listing, mapping, interval, period, exchange, **options):
        assert mapping.instrument == listing.id == ABC
        received.append((period.start, period.end))
        return [Candle(period.start, 100, 101, 99, 100, 10)] if period.start in available else []

    monkeypatch.setattr(named_history, "fetch", fetch)
    _, partial, _, _ = named_history.prepare(service, request, binding, 1, lambda stage: None)
    requests = [missing[1]] if registered else list(missing)
    requests.append(missing[1])  # Still missing after the blocks, so asked once more.
    assert received == [(at, at + step) for at in requests]
    assert partial["gaps"] == [dict(period="test", interval="5m", start=missing[1].isoformat(),
                                    end=(missing[1] + step).isoformat(), reason="Reason unknown")]
    available.add(missing[1])
    scored, market, warmup, digest = named_history.prepare(
        service, request, binding, 1, lambda stage: None
    )
    requests.append(missing[1])
    assert received == [(at, at + step) for at in requests]
    assert scored.start == later and warmup["start"] == START.isoformat()
    assert market["archive"]["versions"] and digest
    assert market["gaps"] == []
    assert market["specifications"][0]["tick"] is None
    assert market["specifications"][0]["lot"] is None
    assert market["specifications"][0]["start"] == later.isoformat()
    named_history.prepare(service, request, binding, 1, lambda stage: None)
    assert received == [(at, at + step) for at in requests]
    view = SimpleNamespace(current=lambda _: (book, 1), archive=archive)
    pinned = CheckedHistory(None, market, view, digest=digest)
    observed = pinned.retrieve(DatasetContext("ABC", "5m", "Asia/Kolkata"),
                               TimeRange(scored.start, scored.end))
    assert len(observed) == 75 and observed[1].timestamp == missing[1]


@pytest.mark.parametrize("missing_days,first,outcome", [
    ((0,), 1, "continue"), ((1,), 2, "continue"), ((0, 1), 1, "consecutive"),
    ((1, 2), 1, "consecutive"),  # A known weekend falls between these two.
    ((2, 3), 2, "no usable candles"),
])
def test_isolated_missing_sessions_continue_and_consecutive_ones_stop(
    backup, monkeypatch, missing_days, first, outcome,
):
    full = example()
    close = timedelta(minutes=375)
    # Thursday, Friday, then Monday and Tuesday.
    days = [START + timedelta(days=n) for n in (3, 4, 7, 8)]
    item = full.listing(ABC, START).model_copy(update={"end": days[-1] + close})
    book = full.model_copy(update={"listings": (item,), "sessions": ()})
    archive = Archive("history.sqlite3")
    dataset = Dataset(instrument=ABC, interval="5m", source="angelone")
    rights = Path("historical-access.json")
    rights.write_text(json.dumps({"angelone": {
        "until": "2099-01-01T00:00:00Z", "from": START.isoformat(),
        "through": (days[-1] + close).isoformat(), "instruments": [ABC],
        "use": True, "obtain": True, "retain": True, "backup": True,
        "convention": "IST open INR", "intervals": ["5m"],
        "exchange": {ABC: "NSE"}, "spacing_seconds": 1,
    }}))
    monkeypatch.setenv("KANASU_HISTORY_RIGHTS", str(rights))
    step = timedelta(minutes=5)
    stored = [
        (dataset, PriceBar(start=day + n * step, end=day + (n + 1) * step, open=100,
                           high=101, low=99, close=100, volume=10), {"source": "angelone"})
        for index, day in enumerate(days) if index not in missing_days for n in range(75)
    ]
    with archive.connection(True) as db:
        archive.write(db, stored, 1, "Fixture", confirm=True, book=book)
    service = SimpleNamespace(market=SimpleNamespace(current=lambda _: (book, 1)),
                              history=SimpleNamespace(archive=archive), config=AppConfig())
    selection = Selection(identity=uuid4(), revision=1, execution=ExecutionSettings(resolution="5m"))
    binding = Binding(selection=selection, definition=example_draft(2), values={"trend": "2"})
    request = BacktestRunRequest(
        symbol="ABC", instrument_id=ABC, timeframe="5m", strategy_id=str(selection.identity),
        start=days[first], end=days[-1] + close,
        timezone="Asia/Kolkata", initial_capital=10000, strategy_params=selection,
    )
    monkeypatch.setattr(named_history, "fetch", lambda *a, **k: [])
    if outcome == "continue":
        _, market, _, _ = named_history.prepare(service, request, binding, 1, lambda stage: None)
        assert {g["start"][:10] for g in market["gaps"]} == {days[missing_days[0]].date().isoformat()}
        return
    with pytest.raises(named_history.MissingCandles) as exc:
        named_history.prepare(service, request, binding, 1, lambda stage: None)
    assert str(exc.value).startswith("Insufficient data to evaluate.")
    assert outcome in str(exc.value)
    assert exc.value.gaps and all(g["reason"] == "Reason unknown" for g in exc.value.gaps)


def test_standalone_sessions_skip_closures_and_use_instrument_boundaries():
    book = example()
    listing = book.listing(ABC, START)
    market = book.session(listing, START)
    shorter = market.model_copy(update={"instrument": ABC, "end": market.end - timedelta(minutes=15)})
    holiday = Session(start=START - timedelta(days=3), end=START - timedelta(days=3, hours=-6),
                      known=market.known - timedelta(days=30), source="Fixture exchange",
                      exchange="NSE", segment=listing.segment, phase="Holiday")
    view = book.model_copy(update={"sessions": (market, shorter, holiday)})
    assert named_history.session_on(view, listing, START.date()) == [shorter]
    assert named_history.session_on(view, listing, holiday.start.date()) == []


def test_an_ambiguous_angel_one_mapping_is_refused():
    book = example()
    listing = book.listing(ABC, START)
    binding = named_history.broker_binding(book, listing)
    second = binding.model_copy(update={"id": binding.id + "-2", "token": binding.token + "-2"})
    with pytest.raises(Conflict, match="Angel One token"):
        named_history.broker_binding(book.model_copy(update={"bindings": (*book.bindings, second)}), listing)


def test_named_backtest_resolves_once_and_keeps_its_history_after_setup_edit(backup, monkeypatch):
    monkeypatch.setattr(backtest_application, "GitSoftwareIdentityProvider", StaticIdentityProvider)
    service = ActivityService(AppConfig(
        research_database_path="research.sqlite3", historical_database_path="history.sqlite3",
        research_artifact_root="artifacts",
    ))
    full = example()
    listing = full.listing(ABC, START)
    session = full.session(listing, START)
    length = timedelta(minutes=60)
    later = START + timedelta(days=1)
    book = Catalogue.model_validate(full.model_dump() | {
        "listings": [listing.model_copy(update={"end": later + length, "tick": None, "lot": None})],
        "sessions": [session.model_copy(update={"end": START + length}),
                     session.model_copy(update={"start": later, "end": later + length})],
        "bindings": [b for b in full.bindings if b.instrument == ABC],
        "membership": (), "prices": (),
        "coverage": [c.model_copy(update={"end": later + length}) for c in full.coverage if c.instrument == ABC],
    })
    path = Path("named-reference.json")
    path.write_text(book.model_dump_json(), encoding="utf-8")
    assert service.market.update(path)

    class Prices:
        missing = False
        signal = False

        def retrieve(self, context, period):
            step = 5 if context.timeframe == "5m" else 15
            rows = []
            for day in (START, later):
                if self.missing and day == START:
                    continue
                for offset in range(0, 60, step):
                    at = day + timedelta(minutes=offset)
                    if period.start <= at < period.end:
                        close = 101 if self.signal and day == later and offset == 5 else 100
                        rows.append(Candle(at, 100, 101, 99, close, 1000))
            return rows

    source = Prices()
    monkeypatch.setattr(backtest_application, "create_historical_source", lambda _: source)
    monkeypatch.setattr(app.state, "activities", service, raising=False)
    client = browser()
    assert client.get("/api/backtesting/setups").status_code == 401
    assert client.post("/api/auth/login", json={
        "username": "owner", "password": backup.password,
    }).status_code == 200
    strategy, fast, slow = uuid4(), uuid4(), uuid4()
    with backup.owner.transaction() as (db, now):
        publish(db, strategy, example_draft(2))
        manage(db, strategy, 1, uuid4(), now, Action(kind="Make reusable"), lambda _: (False, False))
        setup = NamedSetup(
            name="ABC 5m", revision=2, exchange="NSE", signal=ABC, interval="5m",
            capital=10000, settings=ExecutionSettings(
                resolution="5m", charges=ChargeProfile(name="Fixture zero", mode="Zero"),
            ),
        )
        assert save_setup(db, strategy, fast, setup, 2, uuid4(), now, book) == 1
        slow_setup = NamedSetup.model_validate(setup.model_dump() | {
            "name": "ABC 15m", "interval": "15m",
        })
        assert save_setup(db, strategy, slow, slow_setup, 3, uuid4(), now, book) == 1
        _, item = load(db, strategy)
        assert item.at(1).resolve()[0].interval == "5m"
        assert item.at(2).execution_mode == "Same instrument"
        assert "interval" not in item.at(2).rules
    listed = client.get("/api/backtesting/setups").json()
    assert {s["interval"] for s in listed} == {"5m", "15m"}
    assert all(s["values"] == {"trend": "2"} for s in listed)
    body = StartSetup(
        strategy=strategy, setup=fast, version=1, first=later.date(), last=later.date()
    ).model_dump(mode="json")
    draft_url = "/api/workspace/backtest-setup"
    assert client.put(draft_url, json=update(body)).status_code == 200
    assert client.get(draft_url).json()["values"] == body

    def submit(payload, key=None):
        return client.post(
            "/api/backtesting/setups/start", json=payload,
            headers={"X-Request-ID": str(key or uuid4())},
        )

    assert submit(body | {"last": START.date().isoformat()}).status_code == 422
    source.missing = True
    monkeypatch.setattr(named_history, "fetch", lambda *a, **k: [])  # the broker has none either
    monkeypatch.setattr(named_history, "sleep", lambda _: None)
    blocked = submit(body)
    assert blocked.status_code == 202
    service.execute(service.store.claim())
    rejected = service.store.get(blocked.json()["id"])
    assert rejected["state"] == "failed" and rejected["evidence"] is None
    assert json.loads(rejected["progress"])["stage"] == "Insufficient data to evaluate"
    assert rejected["reason"].startswith("Insufficient data to evaluate.")
    assert client.get(draft_url).json()["values"] == body
    source.missing = False
    key = uuid4()
    accepted = submit(body, key)
    assert accepted.status_code == 202, accepted.text
    assert submit(body, key).json() == accepted.json()
    payload = configuration(service.store.get(str(key)))
    assert payload["named_setup"] == body
    assert "market" not in payload
    with backup.owner.transaction() as (db, now):
        assert save_setup(db, strategy, fast, setup.model_copy(update={"capital": 20000}),
                          4, uuid4(), now, book) == 2
    service.execute(service.store.claim())
    finished = service.store.get(str(key))
    assert finished["state"] == "completed", finished["reason"]
    payload = configuration(finished)
    assert payload["preparation"]["start"] == START.isoformat()
    saved = backtest_application.get_saved_backtest(finished["evidence"])
    assert saved.initial_capital == 10000
    assert saved.bar_records[0].timestamp == later
    assert len(saved.bar_records) == 12
    assert saved.strategy_params["selection"]["setup_revision"] == 1
    recorded = client.get("/api/market/evidence", params={"result": finished["evidence"]})
    assert recorded.status_code == 200 and recorded.json()["market"] == payload["market"]

    # A standalone run creates no Study trial, so nothing can qualify it (M9.8.13 2.2, 5.2).
    with sqlite3.connect("research.sqlite3") as db:
        assert db.execute("SELECT COUNT(*) FROM studies").fetchone() == (0,)
        assert db.execute("SELECT COUNT(*) FROM trials").fetchone() == (0,)

    second = uuid4()
    assert submit(body | {"setup": str(slow)}, second).status_code == 202
    service.execute(service.store.claim())
    other = service.store.get(str(second))
    assert other["state"] == "completed", other["reason"]
    result = backtest_application.get_saved_backtest(other["evidence"])
    assert result.strategy_params["selection"]["setup"] == str(slow)
    assert result.strategy_params["definition"]["rules"]["interval"] == "15m"

    source.signal = True
    blocked_fill = submit(body)
    assert blocked_fill.status_code == 202
    service.execute(service.store.claim())
    assumed = service.store.get(blocked_fill.json()["id"])
    assert assumed["state"] == "completed", assumed["reason"]
    reopened = backtest_application.get_saved_backtest(assumed["evidence"])
    assert reopened.standalone["before_fees"]
    assert [text.split(":")[0] for text in reopened.standalone["assumptions"]] == ["Lot size", "Price step"]
    assert reopened.trades and reopened.standalone["open_position"] is None
    assert reopened.standalone["coverage"]["requested"] == {"from": later.date().isoformat(),
                                                           "to": later.date().isoformat()}
    assert reopened.standalone["coverage"]["gaps"] == []
    assert reopened.summary.completed_trade_transaction_cost_total == 0

    # Without a verified calendar the request keeps date bounds and the run uses candle times.
    rights = Path("historical-access.json")
    rights.write_text(json.dumps({"angelone": {
        "until": "2099-01-01T00:00:00Z", "from": START.isoformat(),
        "through": (later + length).isoformat(), "instruments": [ABC],
        "use": True, "obtain": True, "retain": True, "backup": True,
        "convention": "IST open INR", "intervals": ["5m"],
        "exchange": {ABC: "NSE"}, "spacing_seconds": 1,
    }}))
    monkeypatch.setenv("KANASU_HISTORY_RIGHTS", str(rights))

    def unverified(*args):
        raise Conflict("Calendar not verified.")

    monkeypatch.setattr(backtest_workflow, "verify_calendar_days", unverified)
    monkeypatch.setattr(named_history, "fetch", lambda listing, mapping, interval, period, exchange, **o:
                        source.retrieve(SimpleNamespace(timeframe=interval), period))
    dated = submit(body)
    service.execute(service.store.claim())
    done = service.store.get(dated.json()["id"])
    assert done["state"] == "completed", done["reason"]
    saved_inputs = configuration(done)
    assert saved_inputs["request"]["start"] != saved_inputs["scored_request"]["start"]
    assert backtest_application.get_saved_backtest(done["evidence"]).standalone["before_fees"]

    legacy_url = f"/api/strategies/{strategy}/setups/{uuid4()}"
    legacy = setup.model_dump(mode="json") | {
        "name": "Original ABC setup", "revision": 1, "execution": ABC,
    }
    incompatible = legacy | {"settings": legacy["settings"] | {"resolution": "15m"}}
    assert client.put(legacy_url, json=update(incompatible, 5)).status_code == 409
    assert client.put(legacy_url, json=update(legacy, 5)).json() == {"revision": 1}
    listed = client.get("/api/backtesting/setups").json()
    assert {s["version"] for s in listed if s["setup"] == str(fast)} == {1, 2}
    original = next(s for s in listed if s["revision"] == 1)
    assert (original["exchange"], original["signal"], original["interval"]) == ("NSE", ABC, "5m")

    due = later + timedelta(days=1)
    old_terms, = book.listings
    terms = old_terms.model_copy(update=dict(
        start=later, known=later, tick=listing.tick, lot=listing.lot,
        delivery_due=((later.date(), due),), delivery_confirmed=((later.date(), due),),
        proceeds_due=((later.date(), due),), proceeds_release=((later.date(), due),),
    ))
    new_book = book.model_copy(update={
        "listings": (old_terms.model_copy(update={"end": later}), terms),
        "verified": later + length,
    })
    path.write_text(new_book.model_dump_json(), encoding="utf-8")
    assert service.market.update(path)
    exit_only, exit_setup = uuid4(), uuid4()
    draft = example_draft(2)
    draft.rules.update(style="Positional", leave=None, cutoff=None)
    draft.rules["long"].update(protectionEnabled=False, protections=[], sizes=[{"method": "Quantity", "amount": 10}])
    with backup.owner.transaction() as (db, now):
        publish(db, exit_only, draft)
        exit_spec = setup.model_copy(update={
            "name": "ABC exit only", "revision": 1, "execution": ABC,
        })
        assert save_setup(db, exit_only, exit_setup, exit_spec, 1, uuid4(), now, new_book) == 1
    launched = submit(body | {"strategy": str(exit_only), "setup": str(exit_setup)})
    assert launched.status_code == 202, launched.text
    service.execute(service.store.claim())
    executed = service.store.get(launched.json()["id"])
    assert executed["state"] == "completed", executed["reason"]
    completed = backtest_application.get_saved_backtest(executed["evidence"])
    trade, = completed.trades
    assert trade.quantity == 10 and trade.stop_price is None
    assert trade.exit_reason == "STRATEGY_EXIT"
