from datetime import datetime, timedelta, UTC
import json
from pathlib import Path
import sqlite3
from types import SimpleNamespace
from uuid import uuid4

import pytest

from api import backtest_application
from api import named_history
from api import walk_forward_application
from api.activity_service import ActivityService
from api.main import app
from api.models.backtesting_workflow import StartSetup
from core.config.app_config import AppConfig
from core.entities.candle import Candle
from core.research.activities import verify_activities
from core.execution.instructions import ExecutionSettings
from core.market_data.reference import Catalogue
from core.research.activities import configuration
from core.strategies.library import Action, NamedSetup, manage, save_setup
from core.walk_forward import standalone
from tests import test_backup
from tests.api.test_owner_security import browser
from tests.market_reference import ABC, START, example
from tests.research.test_m94d_claimed_research_job_executor import StaticIdentityProvider
from tests.strategies.test_library import example_draft, publish

backup = test_backup.env


def test_figures_match_a_hand_worked_example():
    def part(profit, candles, drawdown=0.0, trades=1):
        return dict(profit=profit, return_pct=profit / 1000, candles=candles,
                    drawdown_pct=drawdown, trades=trades)

    at = [datetime(2026, 1, 1, tzinfo=UTC) + timedelta(days=n) for n in range(4)]
    # Out-of-sample: +10% then -10% from a fresh ₹1,00,000 each.
    curve = standalone.combined_curve(
        [[(at[0], 100000), (at[1], 110000)], [(at[2], 100000), (at[3], 90000)]], 100000
    )
    assert [round(value) for _, value in curve] == [100000, 110000, 110000, 99000]
    checked = [
        dict(in_sample=part(6000, 300), out_sample=part(10000, 150, 2.0, 3)),
        dict(in_sample=part(6000, 300), out_sample=part(-10000, 150, 10.0, 2)),
    ]
    result = standalone.figures(checked, curve, 100000)
    assert result["combined_return_pct"] == pytest.approx(-1)
    assert result["combined_drawdown_pct"] == pytest.approx(10)
    assert result["average_return_pct"] == 0
    assert result["efficiency_pct"] == 0
    assert result["worst_part_drawdown_pct"] == 10
    assert result["profitable_parts"] == 1 and result["trades"] == 5
    assert result["largest_share_pct"] is None  # The total is not a profit.

    # 6% over 300 candles in-sample and 2% over 150 out-of-sample is 66.67%.
    one = [dict(in_sample=part(6000, 300), out_sample=part(2000, 150))]
    result = standalone.figures(one, [(at[0], 100000), (at[1], 102000)], 100000)
    assert result["efficiency_pct"] == pytest.approx(200 / 3)
    assert result["largest_share_pct"] == 100
    losing = [dict(in_sample=part(-1000, 300), out_sample=part(2000, 150))]
    assert standalone.figures(losing, [(at[0], 100000)], 100000)["efficiency_pct"] is None

    # ₹2,000, ₹1,500, a ₹500 loss, ₹1,000 and ₹1,000 total ₹5,000: a 40% share.
    five = [dict(in_sample=part(1000, 300), out_sample=part(profit, 150))
            for profit in (2000, 1500, -500, 1000, 1000)]
    assert standalone.figures(five, [(at[0], 100000)], 100000)["largest_share_pct"] == 40

    # A fall from ₹1,10,000 to ₹99,000 is 10%; the starting capital counts as a high.
    assert standalone.drawdown_pct([110000, 99000, 105000], 100000) == pytest.approx(10)
    assert standalone.drawdown_pct([95000], 100000) == pytest.approx(5)


def test_windows_step_by_the_out_of_sample_length():
    plan = list(standalone.windows_of(1050 + 7, 7))
    assert len(plan) == 5
    assert plan[0] == {"in": (7, 307), "out": (307, 457)}
    assert plan[1]["in"] == (157, 457)
    assert not list(standalone.windows_of(449, 0))


class Prices:
    """Flat on the first day; rising from the second candle of the second day."""

    def __init__(self):
        self.later = START + timedelta(days=1)
        self.missing = ()
        self.changed = {}

    def retrieve(self, context, period):
        rows = []
        for day in (START, self.later):
            last = 100
            for n in range(12):
                at = day + timedelta(minutes=5 * n)
                close = 100 + n if day == self.later else 100
                if day == self.later:
                    close = self.changed.get(n, close)
                if day == self.later and n in self.missing:
                    continue
                if period.start <= at < period.end:
                    rows.append(Candle(at, last, max(last, close) + 1,
                                       min(last, close) - 1, close, 1000))
                last = close
        return rows


@pytest.fixture
def workspace(backup, monkeypatch):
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
    path = Path("walk-reference.json")
    path.write_text(book.model_dump_json(), encoding="utf-8")
    assert service.market.update(path)
    source = Prices()
    monkeypatch.setattr(backtest_application, "create_historical_source", lambda _: source)
    monkeypatch.setattr(app.state, "activities", service, raising=False)
    monkeypatch.setattr(standalone, "IN_SAMPLE", 4)
    monkeypatch.setattr(standalone, "OUT_SAMPLE", 2)
    client = browser()
    assert client.get("/api/walk-forward/results").status_code == 401
    assert client.post("/api/auth/login", json={
        "username": "owner", "password": backup.password,
    }).status_code == 200
    strategy = uuid4()
    setups = {}
    with backup.owner.transaction() as (db, now):
        draft = example_draft(2)
        late = {"start": {"basis": "After open", "minutes": 5},
                "end": {"basis": "Before close", "minutes": 10}}
        draft.rules.update(schedules=[{"windows": [late]}], cutoff=late["end"])
        publish(db, strategy, draft)
        manage(db, strategy, 1, uuid4(), now, Action(kind="Make reusable"), lambda _: (False, False))
        for version, (name, liquidate) in enumerate((("retain", False), ("close", True)), 2):
            setups[name] = uuid4()
            setup = NamedSetup(
                name=name, revision=2, exchange="NSE", signal=ABC, interval="5m", capital=10000,
                settings=ExecutionSettings(resolution="5m", liquidate=liquidate),
            )
            save_setup(db, strategy, setups[name], setup, version, uuid4(), now, book)

    def submit(name="retain", key=None):
        body = StartSetup(strategy=strategy, setup=setups[name], version=1,
                          first=later.date(), last=later.date()).model_dump(mode="json")
        return client.post("/api/walk-forward/start", json=body,
                           headers={"X-Request-ID": str(key or uuid4())})

    def run(name="retain"):
        response = submit(name)
        assert response.status_code == 202, response.text
        service.execute(service.store.claim())
        return service.store.get(response.json()["id"])

    class Workspace:
        pass

    value = Workspace()
    value.service, value.client, value.submit, value.run = service, client, submit, run
    value.source, value.strategy, value.later = source, strategy, later
    value.setups = setups
    return value


def test_a_named_setup_runs_every_window_and_reopens_the_same(workspace):
    client, service = workspace.client, workspace.service
    key = uuid4()
    accepted = workspace.submit(key=key)
    assert accepted.status_code == 202 and accepted.json()["walk_forward"]
    assert workspace.submit(key=key).json() == accepted.json()  # A repeated click adds nothing.
    service.execute(service.store.claim())
    finished = service.store.get(str(key))
    assert finished["state"] == "completed", finished["reason"]
    assert finished["evidence"] is None
    assert configuration(finished)["walk_forward"]

    listed, = client.get("/api/walk-forward/results").json()
    assert listed["evidence_id"] == str(key) and listed["summary"]["before_fees"]
    result = client.get(f"/api/walk-forward/results/{key}").json()
    # 12 candles of the chosen day: four windows of 4 + 2, warmed up on the day before.
    assert [w["index"] for w in result["windows"]] == [1, 2, 3, 4]
    assert all(w["status"] == "Checked" for w in result["windows"])
    first, second = result["windows"][:2]
    assert first["in_sample"]["first"].startswith(workspace.later.date().isoformat())
    assert second["out_sample"]["first"] > first["out_sample"]["last"]
    figures = result["figures"]
    out = [w["out_sample"] for w in result["windows"]]
    assert figures["trades"] == sum(p["trades"] for p in out)
    assert any(p["profit"] for p in out)
    assert figures["average_return_pct"] == pytest.approx(sum(p["return_pct"] for p in out) / 4)
    assert figures["final_value"] == pytest.approx(result["curve"][-1][1])

    opened = [
        client.get(f"/api/walk-forward/results/{key}/{w['index']}/{part}").json()
        for w in result["windows"] for part in ("in", "out")
    ]
    assert all(p["initial_capital"] == 10000 for p in opened)
    assert all(p["bar_records"][0]["position_size"] == 0 for p in opened)
    assert any(p["standalone"]["open_position"] for p in opened)  # Retain and value.
    # Each part's profit and drawdown follow from its own recorded account values.
    saved = [w[name] for w in result["windows"] for name in ("in_sample", "out_sample")]
    for shown, records in zip(saved, opened):
        values = [row["equity"] for row in records["bar_records"]]
        assert shown["profit"] == pytest.approx(values[-1] - 10000)
        peak, worst = 10000, 0
        for value in values:
            peak = max(peak, value)
            worst = max(worst, (peak - value) / peak * 100)
        assert shown["drawdown_pct"] == pytest.approx(worst)
    assert result["assumptions"]

    # Running the same inputs again gives the same figures and keeps the first result.
    again = workspace.run()
    assert again["state"] == "completed", again["reason"]
    other = client.get(f"/api/walk-forward/results/{again['id']}").json()
    assert other["figures"] == figures and other["windows"] == result["windows"]
    assert client.get(f"/api/walk-forward/results/{key}").json() == result
    assert len(client.get("/api/walk-forward/results").json()) == 2

    # It is not a Backtest: no saved Backtest and no standalone history entry.
    assert client.get("/api/backtest/results").json() == []
    assert client.get(f"/api/strategies/{workspace.strategy}/history").json() == []


def test_the_setup_choice_closes_the_position_at_the_final_opening(workspace):
    finished = workspace.run("close")
    assert finished["state"] == "completed", finished["reason"]
    key = finished["id"]
    result = workspace.client.get(f"/api/walk-forward/results/{key}").json()
    opened = [
        workspace.client.get(f"/api/walk-forward/results/{key}/{w['index']}/{part}").json()
        for w in result["windows"] for part in ("in", "out")
    ]
    assert any(p["trades"] for p in opened)
    assert not any(p["standalone"]["open_position"] for p in opened)


def test_too_few_candles_and_cancel_save_no_result(workspace, monkeypatch):
    monkeypatch.setattr(standalone, "IN_SAMPLE", 40)
    failed = workspace.run()
    assert failed["state"] == "failed"
    assert failed["reason"].startswith("Insufficient data to evaluate.")
    assert "One window needs 42" in failed["reason"]
    assert json.loads(failed["progress"])["stage"] == "Insufficient data to evaluate"
    assert workspace.client.get("/api/walk-forward/results").json() == []

    monkeypatch.setattr(standalone, "IN_SAMPLE", 4)
    queued = workspace.submit().json()["id"]
    workspace.service.store.cancel(queued)
    assert workspace.service.store.get(queued)["state"] == "cancelled"
    retried = workspace.service.retry(queued, str(uuid4()))
    workspace.service.execute(workspace.service.store.claim())
    done = workspace.service.store.get(retried["id"])
    assert done["state"] == "completed", done["reason"]


def test_changed_records_are_not_trusted(workspace):
    finished = workspace.run()
    with sqlite3.connect("research.sqlite3") as db:
        db.execute("UPDATE walk_forward_results SET summary=replace(summary,'10000','20000')")
    response = workspace.client.get(f"/api/walk-forward/results/{finished['id']}")
    assert response.status_code == 409
    assert workspace.client.get("/api/walk-forward/results").json() == []


def test_later_candles_do_not_change_earlier_windows(workspace):
    first = workspace.client.get(f"/api/walk-forward/results/{workspace.run()['id']}").json()
    workspace.source.changed = {8: 60}
    changed = workspace.run()
    assert changed["state"] == "completed", changed["reason"]
    second = workspace.client.get(f"/api/walk-forward/results/{changed['id']}").json()
    # The ninth candle first appears in the third window.
    assert second["windows"][:2] == first["windows"][:2]
    assert second["windows"][2] != first["windows"][2]


def test_retry_uses_the_original_setup_and_prices_and_a_restart_keeps_nothing(workspace, backup, monkeypatch):
    service = workspace.service
    real = walk_forward_application.execute

    def stopped(store, key, *args):
        service.store.cancel(key)
        real(store, key, *args)

    monkeypatch.setattr(walk_forward_application, "execute", stopped)
    cancelled = workspace.run()
    assert cancelled["state"] == "cancelled" and cancelled["evidence"] is None
    assert workspace.client.get("/api/walk-forward/results").json() == []
    original = configuration(cancelled)
    assert original["market"]

    # The setup is edited afterwards; Retry still uses what Start accepted.
    with backup.owner.transaction() as (db, now):
        book, _ = service.market.current()
        setup = NamedSetup(
            name="retain", revision=2, exchange="NSE", signal=ABC, interval="5m",
            capital=25000, settings=ExecutionSettings(resolution="5m"),
        )
        save_setup(db, workspace.strategy, workspace.setups["retain"], setup, 4, uuid4(), now, book)

    def interrupted(store, key, *args):
        raise KeyboardInterrupt

    monkeypatch.setattr(walk_forward_application, "execute", interrupted)
    retried = service.retry(cancelled["id"], str(uuid4()))
    with pytest.raises(KeyboardInterrupt):
        service.execute(service.store.claim())
    service.recover()
    assert service.store.get(retried["id"])["state"] == "interrupted"
    assert workspace.client.get("/api/walk-forward/results").json() == []

    monkeypatch.setattr(walk_forward_application, "execute", real)
    again = service.retry(retried["id"], str(uuid4()))
    service.execute(service.store.claim())
    done = service.store.get(again["id"])
    assert done["state"] == "completed", done["reason"]
    assert configuration(done)["market"] == original["market"]
    result = workspace.client.get(f"/api/walk-forward/results/{done['id']}").json()
    assert result["capital"] == 10000


def test_missing_candles_are_reported_and_never_invented(workspace, monkeypatch):
    rights = Path("historical-access.json")
    rights.write_text(json.dumps({"angelone": {
        "until": "2099-01-01T00:00:00Z", "from": START.isoformat(),
        "through": (workspace.later + timedelta(minutes=60)).isoformat(), "instruments": [ABC],
        "use": True, "obtain": True, "retain": True, "backup": True,
        "convention": "IST open INR", "intervals": ["5m"],
        "exchange": {ABC: "NSE"}, "spacing_seconds": 1,
    }}))
    monkeypatch.setenv("KANASU_HISTORY_RIGHTS", str(rights))
    workspace.source.missing = (6,)
    monkeypatch.setattr(named_history, "fetch", lambda listing, mapping, interval, period, exchange, **o:
                        workspace.source.retrieve(SimpleNamespace(timeframe=interval), period))
    finished = workspace.run()
    assert finished["state"] == "completed", finished["reason"]
    result = workspace.client.get(f"/api/walk-forward/results/{finished['id']}").json()
    assert result["coverage"]["gaps"]
    listed, = workspace.client.get("/api/walk-forward/results").json()
    assert listed["summary"]["incomplete_candles"]
    checked = [w for w in result["windows"] if w["status"] == "Checked"]
    assert any(w[p]["incomplete"] for w in result["windows"] for p in ("in_sample", "out_sample"))
    assert result["figures"]["windows"] == len(checked)
    assert result["figures"]["not_checked"] == len(result["windows"]) - len(checked)
    skipped, = (w for w in result["windows"] if w["status"] == "Not checked")
    assert skipped["index"] == 2 and "out-of-sample" in skipped["reason"]
    for w in checked:
        part = workspace.client.get(f"/api/walk-forward/results/{finished['id']}/{w['index']}/in").json()
        assert len(part["bar_records"]) == w["in_sample"]["candles"]


def test_restore_checks_accept_saved_runs_and_refuse_damaged_ones(workspace):
    workspace.run()
    with sqlite3.connect("research.sqlite3") as db:
        verify_activities(db)
        db.execute("DELETE FROM walk_forward_parts WHERE part='out' AND window=1")
        with pytest.raises(ValueError, match="Incomplete Walk-Forward"):
            verify_activities(db)
        db.rollback()
        db.execute("DELETE FROM walk_forward_parts")
        db.execute("DELETE FROM walk_forward_results")
        with pytest.raises(ValueError, match="Missing Walk-Forward"):
            verify_activities(db)
        db.rollback()


@pytest.mark.parametrize("route", ["/api/walk-forward/start", "/api/backtesting/setups/start"])
def test_restore_checks_accept_a_retry_made_before_prices_were_saved(workspace, route):
    body = StartSetup(strategy=workspace.strategy, setup=workspace.setups["retain"], version=1,
                      first=workspace.later.date(), last=workspace.later.date()).model_dump(mode="json")
    queued = workspace.client.post(
        route, json=body, headers={"X-Request-ID": str(uuid4())}
    ).json()["id"]
    workspace.service.store.cancel(queued)
    workspace.service.retry(queued, str(uuid4()))
    workspace.service.execute(workspace.service.store.claim())
    with sqlite3.connect("research.sqlite3") as db:
        verify_activities(db)
        db.execute("UPDATE activity_attempts SET configuration="
                   "json_set(configuration,'$.risk',99) WHERE previous IS NOT NULL")
        db.execute("UPDATE activity_attempts SET fingerprint=fingerprint")
        with pytest.raises(ValueError):
            verify_activities(db)
        db.rollback()
