import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Event
from uuid import uuid4

import pytest

from api import backtest_application as backtests
from api.activity_service import ActivityService
from api.models.backtest_models import BacktestRunRequest
from core.config.app_config import AppConfig
from core.research.activities import Conflict, configuration, execution_lease
from core.research.scheduling import Schedules
from core.research.wfa_activities import WfaActivities
from tests.api.test_application_integration import StaticSoftwareIdentityProvider
from tests.api.test_owner_security import browser, signin
from tests.api.test_owner_security import store as owner_store  # noqa: F401
from tests.api.test_saved_backtest import START, LocalFixture
from tests.research.test_m96_candidate_bound_wfa import _real_registered_fixture


def identity():
    return str(uuid4())


def run(capital=10000):
    return BacktestRunRequest(
        symbol="RELIANCE",
        timeframe="15m",
        strategy_id="sma_crossover",
        start=START,
        end=START + timedelta(minutes=75),
        timezone="Asia/Kolkata",
        initial_capital=capital,
        strategy_params={"fast_period": 1, "slow_period": 2},
    )


def wait_for(read, condition):
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        value = read()
        if condition(value):
            return value
        time.sleep(0.02)
    pytest.fail(f"Activity did not reach expected state: {value}")


@pytest.fixture
def service(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(backtests, "GitSoftwareIdentityProvider", StaticSoftwareIdentityProvider)
    monkeypatch.setattr(backtests, "create_historical_source", lambda _: LocalFixture())
    monkeypatch.setenv("RESEARCH_DATABASE_PATH", "research.sqlite3")
    monkeypatch.setenv("RESEARCH_ARTIFACT_ROOT", "artifacts")
    config = AppConfig(
        research_database_path="research.sqlite3",
        research_artifact_root="artifacts",
        research_max_workers=2,
    )
    from tests.market_reference import seed
    service=ActivityService(config)
    seed(service.market)
    return service


def test_authorized_background_logout_and_lost_response(service, monkeypatch, request):
    store = request.getfixturevalue("owner_store")
    began, release = Event(), Event()
    original = backtests.execute_backtest_candles

    def controlled(**kwargs):
        began.set()
        assert release.wait(10)
        return original(**kwargs)

    monkeypatch.setattr(backtests, "execute_backtest_candles", controlled)
    key = identity()
    url = "/api/activities"
    headers = {"X-Request-ID": key}
    payload = run().model_dump(mode="json")
    with browser() as client:
        signin(client, store)
        try:
            for _ in range(2):
                response = client.post(url + "/backtest", headers=headers, json=payload)
                assert response.status_code == 202, response.text
                assert response.json()["id"] == key
            assert began.wait(5)
            assert (
                client.post(
                    url + "/backtest", headers=headers, json=dict(payload, initial_capital=20000)
                ).status_code
                == 409
            )
            assert client.post("/api/auth/logout").status_code == 200
            assert client.post(f"{url}/{key}/cancel").status_code == 401
            assert client.get(url).status_code == 401
        finally:
            release.set()
        signin(client, store)
        row = wait_for(
            lambda: client.get(f"{url}/{key}").json(), lambda r: r["state"] == "completed"
        )
        assert row["progress"]["bars"] == row["progress"]["total_bars"] == 5
        assert len(row["attempts"]) == 1
        assert client.get("/api/backtest/results/" + row["evidence"]).json()["summary"][
            "account_pnl"
        ] == pytest.approx(49.639)
        assert len(client.get("/api/backtest/results").json()) == 1


def test_concurrent_claims_capacity_and_stops(service, monkeypatch):
    original = backtests.execute_backtest_candles
    release = Event()
    entered = []

    def controlled(**kwargs):
        entered.append(1)
        assert release.wait(10)
        return original(**kwargs)

    monkeypatch.setattr(backtests, "execute_backtest_candles", controlled)
    keys = [identity() for _ in range(4)]
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda _: service.submit(keys[0], run()), range(8)))
    assert len(service.store.history()) == 1
    for key in keys[1:]:
        service.submit(key, run(20000))
    service.start()
    try:
        wait_for(lambda: len(entered), lambda n: n == 2)
        assert service.store.get(keys[2])["state"] == "queued"
        assert service.store.cancel(keys[2])["state"] == "cancelled"
        assert service.store.cancel(keys[0])["state"] == "stopping"
        release.set()
        wait_for(lambda: service.store.get(keys[3]), lambda r: r["state"] == "completed")
    finally:
        release.set()
        service.close()
    assert len(entered) == 3
    assert service.store.get(keys[0])["state"] == "cancelled"
    assert service.catalog.load_run_attempt(keys[0]).state.value == "CANCELLED"
    assert service.store.get(keys[1])["state"] == "completed"
    assert service.store.get(keys[1])["evidence"] != service.store.get(keys[3])["evidence"]


def test_restart_lease_repeat_recovery_and_immutable_retry(service):
    first = service.submit(identity(), run())
    assert service.store.claim()["id"] == first["id"]
    with execution_lease(service.store.path):
        with pytest.raises(sqlite3.OperationalError), execution_lease(service.store.path):
            pytest.fail("duplicate ownership")
    restarted = ActivityService(service.config)
    restarted.recover()
    restarted.recover()
    assert restarted.store.get(first["id"])["state"] == "interrupted"
    key = identity()
    for _ in range(2):
        assert restarted.retry(first["id"], key)["configuration"] == first["configuration"]
    with pytest.raises(Conflict):
        restarted.retry(first["id"], identity())
    with pytest.raises(PermissionError):
        restarted.store.submit(identity(), "Backtest", {}, owner_id=2)
    with pytest.raises(Conflict):
        restarted.store.submit(key, "Backtest", {"changed": True}, previous=first["id"])
    with pytest.raises(Conflict):
        configuration(dict(first, configuration="{}"))
    restarted.execute(restarted.store.claim())
    assert restarted.store.get(key)["state"] == "completed"
    assert len(restarted.store.history()) == 2


def test_recover_after_evidence_commit_without_rerun(service):
    row = service.submit(identity(), run())
    service.store.claim()
    result = backtests.execute_backtest_request(
        run(), app_config=service.config, attempt_id=row["id"]
    )
    service.recover()
    service.recover()
    assert service.store.get(row["id"])["evidence"] == result.evidence_id
    with pytest.raises(Conflict):
        service.retry(row["id"], identity())
    assert not service.store.claim()


def test_recovery_restricts_missing_financial_history_without_rerun(service):
    from core.research.activities import verify_activities

    row = service.submit(identity(), run())
    service.store.claim()
    result = backtests.execute_backtest_request(
        run(), app_config=service.config, attempt_id=row["id"]
    )
    with service.store.connection(True) as db:
        db.execute(
            "UPDATE research_evidence SET provenance='[]' WHERE evidence_id=?",
            (result.evidence_id,),
        )
        with pytest.raises(ValueError, match="Missing activity financial records"):
            verify_activities(db)
    service.recover()
    service.recover()
    assert service.store.get(row["id"])["state"] == "restricted"
    with pytest.raises(Conflict):
        service.retry(row["id"], identity())
    assert service.store.claim() is None
    assert len(service.store.history()) == 1


def test_recovery_resolves_original_incident(service, tmp_path):
    from core.logging.events import Diagnostics
    from core.logging.storage import LogStore

    log = LogStore(tmp_path / "diagnostics")
    log.initialize()
    writer = Diagnostics(log)
    writer.start()
    try:
        first = service.submit(identity(), run())
        service.store.claim()
        service.recover()
        service.retry(first["id"], identity())
        service.execute(service.store.claim())
    finally:
        writer.stop()
    with log.connection() as db:
        incidents = db.execute(
            "SELECT id,status FROM incidents WHERE subject=?", (first["id"],)
        ).fetchall()
        assert len(incidents) == 1 and incidents[0]["status"] == "Resolved"
        events = db.execute("SELECT code FROM events WHERE incident=?", (incidents[0]["id"],))
        assert {"interrupted", "activity_failed", "activity_retry", "verified"} <= {
            r[0] for r in events
        }


def test_transient_attempt_limit(service, monkeypatch):
    def timeout(*args, **kwargs):
        raise TimeoutError("sensitive response")

    monkeypatch.setattr(backtests, "execute_backtest_request", timeout)
    first = service.submit(identity(), run())
    for _ in range(3):
        service.execute(service.store.claim())
    assert service.store.claim() is None
    rows = service.store.history(first["id"])
    assert len(rows) == 3 and all(r["state"] == "failed" for r in rows)
    assert len({r["configuration"] for r in rows}) == 1
    assert "sensitive" not in str(rows)


def test_scheduling_boundaries_overlap_missed_and_interrupted(service):
    now = [100]
    calls = []

    def task():
        calls.append(1)
        assert not schedule.run_due()
        return len(calls) == 1

    schedule = Schedules(service.store, {"backup": task}, lambda: now[0])
    schedule.configure("backup", enabled=False, due=100, period=10)
    assert not schedule.run_due()
    schedule.configure("backup", enabled=True, due=100, period=10)
    assert schedule.run_due() and not schedule.run_due()
    now[0] = 135
    assert schedule.run_due() and len(calls) == 2
    now[0] = 140
    assert schedule._claim() == ("backup", 140)
    schedule.recover()
    schedule.recover()
    assert not schedule.run_due()
    with service.store.connection() as db:
        assert [r[0] for r in db.execute("SELECT state FROM scheduled_runs ORDER BY due")] == [
            "completed",
            "missed",
            "failed",
            "interrupted",
        ]
    with pytest.raises(ValueError):
        schedule.configure("trade", enabled=True, due=200, period=10)


def test_real_wfa_recovery_and_deliberate_new_run(tmp_path, monkeypatch):
    fixture = _real_registered_fixture(tmp_path)
    service = ActivityService(
        AppConfig(
            research_database_path=str(fixture.database_path),
            research_artifact_root=str(tmp_path / "artifacts"),
        )
    )
    service.wfa = WfaActivities(service.store, fixture.service)
    revision = fixture.trial.study_revision_id
    trials = [fixture.trial.trial_id]
    first = service.submit_wfa(identity(), revision, trials)
    assert service.submit_wfa(first["id"], revision, trials) == first
    with pytest.raises(Conflict):
        service.submit_wfa(identity(), revision, trials)
    row = service.store.claim()
    service.wfa.execute(row)
    service.recover()
    service.recover()
    saved = service.store.get(row["id"])
    assert saved["state"] == "completed"
    result = service.wfa.results(saved)
    again = service.submit_wfa(identity(), revision, trials)
    service.execute(service.store.claim())
    latest = service.store.get(again["id"])
    assert latest["state"] == "completed"
    assert service.wfa.results(latest) != result
    assert configuration(latest) == configuration(first)
    assert service.wfa.results(saved, verify=True) == result


def test_registered_server_binding_queue_and_verified_evidence(tmp_path, monkeypatch):
    import json

    from api.research_workers import historical_binding
    from tests.research import test_m94d_claimed_research_job_executor as registered

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(backtests, "GitSoftwareIdentityProvider", registered.StaticIdentityProvider)
    catalog, trial, _, _, retrieval, _ = registered._environment(
        tmp_path, execution_input_resolver=lambda _: registered._inputs(), claim_job=False
    )
    bindings = tmp_path / "registry.json"
    bindings.write_text(
        json.dumps(
            dict(
                instruments=[dict(instrument_id=registered.INSTRUMENT_ID, symbol="ABC")],
                bindings=[
                    dict(
                        binding_id="angelone-abc-v1",
                        instrument_id=registered.INSTRUMENT_ID,
                        provider="angelone",
                        provider_instrument_id="provider-abc",
                    )
                ],
            )
        )
    )
    monkeypatch.setenv("KANASU_RESEARCH_BINDINGS", str(bindings))
    config = AppConfig(
        research_database_path=str(catalog.database_path),
        historical_database_path=str(tmp_path / "history.db"),
        research_artifact_root=str(tmp_path / "artifacts"),
    )
    inputs, _ = historical_binding(config)
    service = ActivityService(config, (inputs, retrieval))
    from tests.market_reference import seed
    seed(service.market)
    request_id = identity()
    for _ in range(2):
        service.queue.start_revision(
            trial.study_revision_id, started_at=registered.BATCH_STARTED_AT, request_id=request_id
        )
    with pytest.raises(Conflict):
        service.submit(request_id, run())
    service.start()
    try:
        job = wait_for(
            lambda: catalog.list_research_jobs_for_trial(trial.trial_id)[0],
            lambda j: j.state.value not in ("QUEUED", "RUNNING"),
        )
    finally:
        service.close()
    assert job.state.value == "SUCCEEDED", job.failure_message
    assert len(retrieval.calls) == 1
    with service.store.connection() as db:
        saved = db.execute(
            "SELECT progress FROM activity_job_progress WHERE job_id=?", (job.job_id,)
        ).fetchone()
        assert json.loads(saved[0])["bars"] == 3
    assert catalog.load_run_attempt(job.attempt_id).evidence_id


@pytest.mark.parametrize("failure", ["interruption", "invalid", "cancel"])
def test_incomplete_wfa_resume_reuses_only_saved_selected_decisions(service, failure):
    from types import SimpleNamespace

    from core.research.candidate_wfa_service import CandidateWfaOperationalError
    from core.research.models.wfa_qualification import (
        WfaEvidenceValidity,
        WfaQualificationOutcome,
    )
    from core.runtime.activity import progress

    calls, saved, verified = [], {}, []
    trials = ["first", "second"]
    eligible = [
        SimpleNamespace(trial_id=t, candidate_revision_id="c" + t, decision_id="d" + t)
        for t in trials
    ]

    class Evaluator:
        _wfa_configuration_fingerprint = "settings"
        qualification_store = SimpleNamespace(list_current_eligible_decisions=lambda _: eligible)
        wfa_store = SimpleNamespace(load_decision=saved.get, verify_for_reuse=verified.append)
        catalog_store = SimpleNamespace(load_trial=lambda t: t)
        plan_resolver = SimpleNamespace(
            resolve=lambda t: SimpleNamespace(
                strategy_procedure_id="sma-crossover-v1", instrument_id="ABC"
            )
        )

        def _resolve_inputs(self, plan):
            return SimpleNamespace(provider="local", config=SimpleNamespace(symbol="ABC"))

        def _evaluate_one(self, current, trial):
            calls.append(trial)
            progress("Preparing windows", windows=0, total_windows=3)
            if len(calls) == 2:
                if failure == "interruption":
                    raise CandidateWfaOperationalError("interrupted")
                if failure == "cancel":
                    service.store.cancel(first["id"])
                self.before_decision(SimpleNamespace(evidence_validity=WfaEvidenceValidity.INVALID))
                pytest.fail("Invalid evaluation cannot become a qualification decision")
            decision = SimpleNamespace(
                trial_id=trial,
                historical_qualification_decision_id=current.decision_id,
                candidate_revision_id=current.candidate_revision_id,
                study_revision_id="revision",
                wfa_configuration_fingerprint="settings",
                evidence_validity=WfaEvidenceValidity.VALID,
                outcome=WfaQualificationOutcome.REJECTED,
                result_artifact_id=trial,
            )
            self.before_decision(decision)
            saved[self._decision_id_factory()] = decision
            return decision

    service.wfa = WfaActivities(service.store, Evaluator())
    first = service.submit_wfa(identity(), "revision", trials)
    service.execute(service.store.claim())
    incomplete = service.store.get(first["id"])
    assert incomplete["state"] == ("cancelled" if failure == "cancel" else "failed")
    assert len(saved) == 1
    decision = eligible.pop()
    with pytest.raises(Conflict):
        service.retry(first["id"], identity())
    eligible.append(decision)
    attempt = service.retry(first["id"], identity())
    service.execute(service.store.claim())
    assert service.store.get(attempt["id"])["state"] == "completed"
    assert calls == ["first", "second", "second"]
    assert len(saved) == 2 and verified
    assert len(service.wfa.results(incomplete)) == 1
    assert len(service.wfa.results(attempt)) == 2
