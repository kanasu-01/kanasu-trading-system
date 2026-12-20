import json
from types import SimpleNamespace
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import pytest

from api import backtest_application
from api.activity_service import ActivityService
from api.backtest_workflow import preview, reproduce, save_parameters, stop, submit
from api.models.backtest_models import BacktestRunRequest
from api.models.backtesting_workflow import Plan, SaveResultParameters, Submission, Universe
from api.research_workers import historical_binding
from core.config.app_config import AppConfig
from core.execution.charge_schedule import ChargeProfile
from core.execution.instructions import ExecutionSettings
from core.market_data.historical_coverage import TimeRange
from core.market_data.sqlite_candle_store import SQLiteCandleStore
from core.research.activities import Conflict
from core.research.backtest_batch import verify_batches
from core.research.models.dataset import DatasetAcquisitionStreamIdentity, PriceAdjustmentBasis
from core.research.models.registered_study import Study
from tests import test_backup
from tests.market_reference import ABC, START, seed
from tests.research.test_m94d_claimed_research_job_executor import StaticIdentityProvider
from tests.strategies.test_saved_strategy import bars, bind, prior

backup = test_backup.env


@pytest.fixture
def workflow(backup, monkeypatch):
    monkeypatch.setattr(backtest_application, "GitSoftwareIdentityProvider", StaticIdentityProvider)
    config = AppConfig(
        research_database_path="research.sqlite3", historical_database_path="history.sqlite3",
        research_artifact_root="artifacts",
    )
    path = Path("bindings.json").resolve()
    path.write_text(json.dumps({
        "instruments": [{"instrument_id": ABC, "symbol": "ABC"}],
        "bindings": [{
            "binding_id": "a", "instrument_id": ABC, "provider": "angelone",
            "provider_instrument_id": "provider-abc",
        }],
    }))
    monkeypatch.setenv("KANASU_RESEARCH_BINDINGS", str(path))
    activity = ActivityService(config, historical_binding(config))
    seed(activity.market)
    activity.catalog.save_study(Study(
        study_id="backtesting", created_at=START, display_title="Morning independent tests",
    ))
    prices = bars(*prior, (102, 104, 101, 103), (104, 113, 103, 112), (112, 114, 108, 109))
    stream = DatasetAcquisitionStreamIdentity(
        instrument_id=ABC, provider="angelone", binding_id="a", timeframe="5m",
        timezone="Asia/Kolkata", price_adjustment_basis=PriceAdjustmentBasis.RAW,
    )
    SQLiteCandleStore("history.sqlite3").save_acquisition_stream_retrieval(
        stream.stream_id, prices, [TimeRange(START, START + timedelta(minutes=25))]
    )
    selection = bind(backup).selection.model_copy(update={"execution": ExecutionSettings(
        resolution="5m", charges=ChargeProfile(name="Fixture zero", mode="Zero")
    )})
    test = BacktestRunRequest(
        instrument_id=ABC, symbol="ABC", timeframe="5m",
        strategy_id=str(selection.identity), strategy_params=selection, timezone="Asia/Kolkata",
        start=START + timedelta(minutes=10), end=START + timedelta(minutes=25),
        initial_capital=10000,
    )
    return activity, test


def test_batch_preview_explicit_subset_idempotency_and_execution(workflow):
    service, test = workflow
    plan = Plan(study="backtesting", tests=[
        test, test.model_copy(update={"initial_capital": 20000}),
        test.model_copy(update={"end": test.end + timedelta(minutes=5)}),
    ])
    checked, ready, _ = preview(service, plan)
    assert checked["ready"] == 2, checked
    assert ready[0][2]["historical_plan"]["warmup"]["start"] == START.isoformat()
    assert service.claim_registered("before-start") is None
    key = str(uuid4())
    body = Submission(plan=plan, preview=checked["preview"], selected=[0, 1])
    accepted = submit(service, key, body)
    assert accepted["total"] == 3 and accepted["excluded"] == 1
    assert {job["state"] for job in accepted["jobs"]} == {"QUEUED"}
    assert submit(service, key, body) == accepted
    with pytest.raises(Conflict, match="another"):
        submit(service, key, body.model_copy(update={"selected": [0]}))
    with service.store.connection() as db:
        verify_batches(db)
    for _ in range(2):
        job = service.claim_registered("test-worker")
        service.execute_registered(job)
    saved = submit(service, key, body)
    assert saved["completed"] == 2, saved
    assert saved["jobs"][0]["evidence"] != saved["jobs"][1]["evidence"]
    for i, job in enumerate(saved["jobs"]):
        result = backtest_application.get_saved_backtest(job["evidence"])
        assert result.initial_capital == 10000 * (i + 1)
        assert len(result.bar_records) == 3
        assert result.bar_records[0].timestamp == test.start
        assert not result.bar_records[0].executions

    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(activities=service)))
    from api.routes.market import evidence as market_evidence

    for job in saved["jobs"]:
        assert market_evidence(request, job["evidence"])["market"] == (
            ready[job["choice"]][2]["historical_plan"]["test"]
        )
    copied = reproduce(request, key, 0, uuid4())
    assert copied["jobs"][0]["trial"] != saved["jobs"][0]["trial"]
    job = service.claim_registered("test-worker")
    service.execute_registered(job)
    evidence = service.catalog.load_run_attempt(
        service.catalog.load_research_job(job.job_id).attempt_id
    ).evidence_id
    original = backtest_application.get_saved_backtest(saved["jobs"][0]["evidence"])
    repeated = backtest_application.get_saved_backtest(evidence)
    assert original.equity_curve == repeated.equity_curve
    assert original.trades == repeated.trades
    request_id = uuid4()
    params = SaveResultParameters(name="Research values")
    first = save_parameters(request, evidence, params, request_id)
    assert save_parameters(request, evidence, params, request_id) == first


def test_historical_membership_records_excluded_instrument(workflow):
    service, test = workflow
    plan = Plan(study="backtesting", tests=[test], universe=Universe(index="NIFTY 50"))
    reviewed, ready, _ = preview(service, plan)
    assert reviewed["total"] == 2 and reviewed["ready"] == 1, reviewed
    assert all(item["membership"] for item in reviewed["tests"])
    selected = list(ready)
    accepted = submit(service, str(uuid4()), Submission(
        plan=plan, preview=reviewed["preview"], selected=selected,
    ))
    assert accepted["excluded"] == 1
    assert accepted["excluded_tests"][0]["symbol"] == "RELIANCE"


def test_recover_stop_request_before_next_worker_claim(workflow):
    service, test = workflow
    plan = Plan(study="backtesting", tests=[test])
    reviewed, _, _ = preview(service, plan)
    key = str(uuid4())
    accepted = submit(service, key, Submission(plan=plan, preview=reviewed["preview"], selected=[0]))
    # Model a service interruption after recording stop, before cancelling queued trials.
    from core.research.activities import now
    with service.store.connection(True) as db:
        db.execute("UPDATE backtest_batches SET stop_requested=? WHERE id=?", (now(), key))
    assert service.claim_registered("recovered") is None
    job = service.catalog.load_research_job(accepted["jobs"][0]["id"])
    assert job.state.value == "CANCELLED" and job.attempt_id is None


def test_stop_running_backtest_at_checkpoint_and_retry_original(workflow, monkeypatch):
    from api.routes.activities import retry_job

    service, test = workflow
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(activities=service)))
    plan = Plan(study="backtesting", tests=[test])
    reviewed, _, _ = preview(service, plan)
    key = str(uuid4())
    body = Submission(plan=plan, preview=reviewed["preview"], selected=[0])
    accepted = submit(service, key, body)
    job = service.claim_registered("test-worker")
    assert job.job_id == accepted["jobs"][0]["id"]
    orchestrator = service.executor.successor_coordinator.orchestrator
    execute = orchestrator._execute_candles

    def stop_after_attempt_started(**kwargs):
        stopping = stop(request, key)["jobs"][0]
        assert stopping["state"] == "RUNNING" and stopping["cancel_requested_at"]
        return execute(**kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(orchestrator, "_execute_candles", stop_after_attempt_started)
        service.execute_registered(job)

    cancelled = service.catalog.load_research_job(job.job_id)
    attempt = service.catalog.load_run_attempt(cancelled.attempt_id)
    assert cancelled.state.value == attempt.state.value == "CANCELLED"
    assert attempt.evidence_id is None and attempt.result_artifact_id is None
    assert submit(service, key, body)["completed"] == 0

    queued = retry_job(request, job.job_id)
    restarted = service.claim_registered("test-worker")
    assert restarted.job_id == queued["id"] and restarted.trial_id == cancelled.trial_id
    service.execute_registered(restarted)
    result = submit(service, key, body)
    assert result["completed"] == 1 and result["jobs"][0]["id"] == queued["id"]
    assert service.catalog.load_run_attempt(cancelled.attempt_id) == attempt


def test_changed_or_blocked_plan_never_enqueues(workflow):
    service, test = workflow
    plan = Plan(study="backtesting", tests=[
        test, test.model_copy(update={"start": START}),
    ])
    review, _, _ = preview(service, plan)
    assert review["ready"] == 1
    for token, selected in ((review["preview"], [1]), ("0" * 64, [0])):
        with pytest.raises(Conflict, match="Readiness changed"):
            submit(service, str(uuid4()), Submission(plan=plan, preview=token, selected=selected))
    assert service.claim_registered("must-stay-idle") is None
