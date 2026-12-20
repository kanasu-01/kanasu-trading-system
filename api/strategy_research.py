"""Owner selections for the existing registered trial, WFA and Paper authorities."""

import json
from copy import copy
from datetime import UTC, datetime
from threading import Lock
from uuid import UUID

from api import backtest_application
from api.qualified_paper_campaign_application import (
    build_qualified_paper_campaign_application,
)
from api.research_application import register_research_revision
from core.market_data.admission import backtest
from core.market_data.historical_coverage import TimeRange
from core.research.activities import ACTIVE, Conflict, configuration
from core.research.backtest_financial_configuration import (
    effective_backtest_financial_configuration,
)
from core.research.models.registered_study import EvidenceReusePolicy
from core.research.models.universe import (
    UniverseDefinition,
    UniverseQuality,
    UniverseSnapshot,
)
from core.research.models.wfa_qualification import decode_candidate_wfa_result_bytes
from core.research.qualification_service import QualificationService
from core.research.qualified_paper_campaign_service import QualifiedPaperAdmissionError
from core.research.study_aggregation import StudyAggregationService
from core.runtime.runtime_context import RuntimeContext
from core.security.store import security_store
from core.strategies.library import Selection
from core.strategies.saved_strategy import (
    PROCEDURE,
    SavedStrategy,
    registered_parameters,
)

paper_lock = Lock()


def ensure_current(strategy, db):
    if (
        not isinstance(strategy, SavedStrategy)
        or strategy.binding.selection.bind(db) != strategy.binding
    ):
        raise Conflict(
            "Select the exact saved strategy revision and parameter values again."
        )


def campaign_app(service):
    if not service.wfa or not service.binding:
        raise Conflict("Configure registered research bindings before Paper Trading.")
    inputs, retrieval = service.binding
    return build_qualified_paper_campaign_application(
        app_config=service.config,
        execution_input_resolver=inputs,
        successor_retrieval_service=retrieval,
        instrument_registry=retrieval.registry,
    )


def register_fixed_trial(
    service, key, study, body, binding, market, identity, now, *, membership=None
):
    """Register one frozen instrument and date range in the selected Study."""
    definition = UniverseDefinition(
        name=body.symbol,
        selection_spec="Fixed listed instrument",
        source_reference=body.instrument_id,
    )
    snapshot = UniverseSnapshot(
        definition=definition,
        members=(body.instrument_id,),
        quality=UniverseQuality.CUSTOM_FIXED,
        as_of=study.created_at,
        provenance_refs=(body.instrument_id,),
    )
    if membership:
        from dataclasses import replace

        definition = membership.definition
        snapshot = replace(
            membership, members=(body.instrument_id,),
            provenance_refs=(*membership.provenance_refs, membership.snapshot_id),
        )
    title = f"{study.display_title}_{binding.definition.name} r{binding.selection.revision} {binding.values}_{body.symbol}_{body.start.date()}-{body.end.date()}"
    registration = register_research_revision(
        study_id=study.study_id,
        research_intent=title + " · " + key,
        strategy_procedure_id=PROCEDURE,
        timeframe=body.timeframe,
        research_range=TimeRange(body.start, body.end),
        timezone=body.timezone,
        initial_capital=body.initial_capital,
        risk_economic_configuration=effective_backtest_financial_configuration(
            RuntimeContext(risk_per_trade_pct=service.config.risk_per_trade_pct)
        ),
        parameter_variants=(registered_parameters(binding, market),),
        universe_definition=definition,
        universe_snapshots=(snapshot,),
        require_point_in_time=membership is not None,
        data_treatment_basis={"price_adjustment": "raw"},
        repository_revision=identity.repository_revision,
        evidence_reuse_policy=EvidenceReusePolicy.FORCE_NEW_EXECUTION,
        registered_at=now,
        app_config=service.config,
    )
    revision = registration.study_revision_id
    (trial,) = service.catalog.list_registered_trials_for_revision(revision)
    return revision, trial


def submit_registered(service, key, study_id, body):
    if not service.wfa or not isinstance(body.strategy_params, Selection):
        raise Conflict(
            "Select a saved strategy and configure registered historical bindings."
        )
    study = service.catalog.load_study(study_id)
    if not study or study.archived:
        raise Conflict("Choose an active Study.")
    resolver = service.wfa.service.plan_resolver
    with service.store.connection() as conn:
        existing = conn.execute(
            "SELECT revision FROM activity_batch_requests WHERE id=? AND owner=1",
            (key,),
        ).fetchone()
    if existing:
        revision = existing[0]
        trials = service.catalog.list_registered_trials_for_revision(revision)
        plan = resolver.resolve(trials[0].trial_id)
        if (
            len(trials) != 1
            or service.catalog.load_study_revision(revision).study_id != study_id
            or plan.strategy_procedure_id != PROCEDURE
            or SavedStrategy(
                params=dict(plan.parameter_configuration)
            ).binding.selection
            != body.strategy_params
            or plan.trial_range != TimeRange(body.start, body.end)
            or plan.initial_capital != body.initial_capital
            or plan.instrument_id != body.instrument_id
            or plan.timeframe != body.timeframe
            or plan.timezone != body.timezone
        ):
            raise Conflict("Request already used for another configuration.")
        return {"revision": revision, "trial": plan.trial_id}
    identity = backtest_application.GitSoftwareIdentityProvider().resolve()
    if not identity.is_exact:
        raise Conflict(
            "Registered research requires a verified clean software revision."
        )
    now = datetime.now(UTC)
    market = backtest(service.market, body, native=True)
    if market["signal"] != body.instrument_id:
        raise Conflict("Verify the selected instrument identity.")
    with security_store().transaction() as (db, _):
        binding = body.strategy_params.bind(db)
        SavedStrategy(binding, market)
        revision, trial = register_fixed_trial(service, key, study, body, binding, market, identity, now)
        inputs = service.wfa.service._resolve_inputs(resolver.resolve(trial.trial_id))
        ensure_current(inputs.strategy, db)
        service.queue.start_revision(
            revision, started_at=datetime.now(UTC), request_id=key
        )
    service.wake.set()
    return {"revision": revision, "trial": trial.trial_id}


def assess(service, trial):
    if not service.wfa:
        raise Conflict("Registered historical bindings unavailable.")
    authority = service.wfa.service
    plan = authority.plan_resolver.resolve(trial)
    if plan.strategy_procedure_id != PROCEDURE:
        raise Conflict("Select a saved strategy trial.")
    with security_store().transaction() as (db, _):
        ensure_current(SavedStrategy(params=dict(plan.parameter_configuration)), db)
        if service.catalog.load_trial(trial).disposition.value not in (
            "EXECUTED",
            "REUSED",
        ):
            raise Conflict("Complete the registered Backtest first.")
        if not authority.qualification_store.load_active_policy():
            raise Conflict("No active qualification policy.")
        current = authority.qualification_store.load_current_decision(trial)
        if current and current.evidence_validity.value == "VALID":
            return current
        return QualificationService(
            catalog_store=service.catalog,
            artifact_store=authority.artifact_store,
            qualification_store=authority.qualification_store,
        ).evaluate_selected_trial(trial, evaluated_at=datetime.now(UTC))


def resolver_for(service):
    from core.research.registered_trial_execution_plan import (
        RegisteredTrialExecutionPlanResolver,
    )
    from core.research.research_artifact_store import (
        ContentAddressedResearchArtifactStore,
    )

    if service.wfa:
        return service.wfa.service.plan_resolver
    return RegisteredTrialExecutionPlanResolver(
        catalog_store=service.catalog,
        artifact_store=ContentAddressedResearchArtifactStore(
            service.config.research_artifact_root
        ),
    )


def check_trial(service, trial):
    plan = resolver_for(service).resolve(trial)
    if plan.strategy_procedure_id == PROCEDURE:
        if not service.wfa:
            raise Conflict("Check registered bindings before starting.")
        with security_store().transaction() as (db, _):
            ensure_current(SavedStrategy(params=dict(plan.parameter_configuration)), db)


def plans(service):
    resolver = resolver_for(service)
    with service.store.connection() as db:
        ids = db.execute("""SELECT t.trial_id,s.display_title FROM trials t JOIN study_revisions r
            ON r.study_revision_id=t.study_revision_id JOIN studies s ON s.study_id=r.study_id ORDER BY t.rowid DESC""").fetchall()
    for trial, title in ids:
        plan = resolver.resolve(trial)
        if plan.strategy_procedure_id == PROCEDURE:
            yield (
                plan,
                title,
                SavedStrategy(params=dict(plan.parameter_configuration)).binding,
            )


def performance(authority, plan, jobs, windows, sessions):
    # Display only reconciled, completed evidence. Missing observations remain absent.
    result = {}
    if jobs and jobs[0]["state"] == "SUCCEEDED":
        verified = StudyAggregationService(
            catalog_store=authority.catalog_store,
            artifact_store=authority.artifact_store,
        ).load_verified_trial_backtest(plan.trial_id)
        bars = verified.payload["bar_records"]
        if bars and bars[-1].get("financials"):
            summary = dict(bars[-1]["financials"])
            peak = plan.initial_capital
            worst = 0.0
            for bar in bars:
                peak = max(peak, bar["equity"])
                worst = max(worst, (peak - bar["equity"]) * 100 / peak)
            summary.update(
                max_equity_drawdown_pct=worst, result=verified.result_artifact_id
            )
            summary["orders"] = [
                dict(event, activity=plan.trial_id, account=verified.result_artifact_id)
                for bar in bars
                for event in bar["decision_snapshot"].get("orders", [])
            ]
            result["Registered Backtest"] = summary
    for window in windows:
        if not window["result_artifact_id"]:
            continue
        payload = decode_candidate_wfa_result_bytes(
            authority.artifact_store.load_bytes(window["result_artifact_id"])
        )
        if (
            payload["trial_id"] != plan.trial_id
            or payload["strategy_parameters"] != dict(plan.parameter_configuration)
            or payload["historical_qualification_decision_id"]
            != window["historical_qualification_decision_id"]
        ):
            raise Conflict("WFA evidence differs from the saved selection.")
        combined = payload["stitched_equity_metrics"]
        metrics = [w["test_metrics"] for w in payload["windows"]]
        count = sum(m["completed_trade_count"] for m in metrics)
        wins = sum(m["net_profitable_trade_count"] for m in metrics)
        accounts = payload.get("financial_accounts", {})
        if accounts:
            from core.research.financial_history import recover_wfa_accounts

            recover_wfa_accounts(payload, authority.artifact_store, owner_id=1)
        result["WFA"] = {
            "orders": [
                dict(
                    event,
                    activity=window["result_artifact_id"],
                    account=f"1/{'OOS' if i % 2 else 'IS'}/{accounts['run_id']}/{i // 2}",
                )
                for i, item in enumerate(accounts.get("accounts", []))
                for bar in item["result"]["bar_records"]
                for event in bar["decision_snapshot"].get("orders", [])
            ],
            "result": window["result_artifact_id"],
            "account_return_pct": combined["stitched_total_return_pct"],
            "max_equity_drawdown_pct": combined["stitched_max_drawdown_pct"],
            "completed_trade_count": count,
            "net_profitable_trade_rate_pct": wins * 100 / count if count else None,
        }
        break
    for session in sessions:
        raw = session.pop("terminal_snapshot_json", None)
        if session["state"] != "STOPPED" or not raw or "Paper Trading" in result:
            continue
        snapshot = json.loads(raw)
        if snapshot["session_id"] != session["session_id"]:
            raise Conflict("Mismatched Paper session.")
        pnl = snapshot["total_pnl"]
        result["Paper Trading"] = {
            "result": session["session_id"],
            "account_pnl": pnl,
            "account_return_pct": pnl * 100 / snapshot["initial_capital"]
            if pnl is not None
            else None,
            "completed_trade_count": snapshot["completed_trade_count"],
            "start": session["created_at"],
            "end": session["terminal_at"],
        }
    return result


def links(service, identity):
    for plan, title, binding in plans(service):
        if binding.selection.identity != identity:
            continue
        trial = plan.trial_id
        authority = service.wfa.service
        historical = authority.qualification_store.load_current_decision(trial)
        candidate = historical.candidate_revision_id if historical else None
        wfa = (
            authority.wfa_store.load_current_decision(candidate) if candidate else None
        )
        eligibility = "Not assessed"
        reason = "Requires a qualified Backtest and a current WFA PASS."
        if historical and historical.outcome.value != "ELIGIBLE":
            eligibility = "Not eligible"
            reason = historical.reason
        elif candidate and wfa:
            try:
                verified = campaign_app(service).service._resolve_candidate_authority(
                    candidate
                )
                if verified.execution_inputs.strategy.binding != binding:
                    raise Conflict("Mismatched saved strategy.")
                eligibility = "Eligible"
                reason = "Verified historical qualification and WFA PASS. Start checks still apply."
            except QualifiedPaperAdmissionError:
                eligibility = (
                    "Not eligible"
                    if wfa.wfa_verdict == "FAIL"
                    else "Reassessment required"
                )
                reason = "Check current WFA, historical evidence and executable compatibility."
            except (RuntimeError, ValueError, OSError, AttributeError):
                eligibility = "Unknown"
                reason = "Cannot verify current qualification."
        with service.store.connection() as db:
            jobs = [
                dict(r)
                for r in db.execute(
                    "SELECT job_id,state,attempt_id,failure_classification FROM research_jobs WHERE trial_id=? ORDER BY rowid DESC",
                    (trial,),
                )
            ]
            sessions = [
                dict(r)
                for r in db.execute(
                    """SELECT p.campaign_id,session_id,state,p.created_at,terminal_at,terminal_snapshot_json FROM paper_campaign_sessions p JOIN paper_campaigns c ON p.campaign_id=c.campaign_id WHERE c.trial_id=? ORDER BY p.session_sequence DESC""",
                    (trial,),
                )
            ]
            decisions = [
                dict(r)
                for r in db.execute(
                    "SELECT decision_id,policy_id,threshold_text,outcome,evidence_id,reason FROM qualification_decisions WHERE trial_id=? ORDER BY decision_sequence DESC",
                    (trial,),
                )
            ]
            windows = [
                dict(r)
                for r in db.execute(
                    "SELECT decision_id,outcome,wfa_verdict,result_artifact_id,historical_qualification_decision_id FROM candidate_wfa_decisions WHERE trial_id=? ORDER BY created_at DESC",
                    (trial,),
                )
            ]
            attempts = [
                {"id": r["id"], "state": r["state"], "reason": r["reason"]}
                for r in db.execute(
                    "SELECT * FROM activity_attempts WHERE owner=1 AND revision=?",
                    (plan.study_revision_id,),
                )
                if any(i["trial"] == trial for i in configuration(r)["selected"])
            ]
        try:
            metrics = performance(authority, plan, jobs, windows, sessions)
        except (
            OSError,
            RuntimeError,
            TypeError,
            ValueError,
            KeyError,
            ZeroDivisionError,
        ):
            metrics = {}
            eligibility = "Unknown"
            reason = "Cannot verify linked result evidence."
        for session in sessions:
            session.pop("terminal_snapshot_json", None)
        active = any(
            r["state"] in ("QUEUED", "RUNNING", "CREATED", *ACTIVE, "restricted")
            for r in jobs + sessions + attempts
        )
        yield {
            "study": title,
            "performance": metrics,
            "revision": plan.study_revision_id,
            "trial": trial,
            "selection": binding.selection,
            "values": binding.values,
            "start": plan.trial_range.start,
            "end": plan.trial_range.end,
            "instrument": plan.instrument_id,
            "interval": plan.timeframe,
            "capital": plan.initial_capital,
            "costs": dict(plan.risk_economic_configuration),
            "software": plan.repository_revision,
            "active": active,
            "jobs": jobs,
            "sessions": sessions,
            "history": decisions,
            "windows": windows,
            "attempts": attempts,
            "candidate": candidate,
            "eligible_wfa": bool(candidate and historical.outcome.value == "ELIGIBLE"),
            "eligibility": eligibility,
            "reason": reason,
        }


def start_paper(service, candidate, key, symbol, instrument):
    app = campaign_app(service)
    campaign_id = "paper-campaign-" + UUID(str(key)).hex
    with paper_lock:
        previous = app.service.campaign_store.load_campaign(campaign_id)
        if previous and previous.candidate_revision_id != candidate:
            raise Conflict("Paper request belongs to another candidate.")
        if previous and app.service.campaign_store.list_sessions(campaign_id):
            raise Conflict(
                "This request already has a session. Check Paper status and history."
            )
        authority = app.service._resolve_candidate_authority(candidate)
        with security_store().transaction() as (db, _):
            ensure_current(authority.execution_inputs.strategy, db)
            if (
                authority.execution_inputs.dataset_context.symbol != symbol
                or instrument
                and authority.plan.instrument_id != instrument
            ):
                raise Conflict(
                    "The selected instrument differs from the qualified one."
                )
        if not previous:
            creator = copy(app.service)
            creator._campaign_id_factory = lambda: campaign_id
            creator.create_campaign(candidate)
        return app.start_session(campaign_id)


def paper_assumptions(inputs):
    """Describe the actual pinned inputs, never a later library revision."""
    strategy = inputs.strategy
    settings = strategy.settings
    cfg = inputs.runtime_context.execution_config
    if settings:
        entry, exit_ = (f"{s.amount} {s.unit}" for s in (settings.entry, settings.exit))
    else:
        entry = exit_ = (
            f"{cfg.slippage_pct * 100:g}%" if cfg.slippage_enabled else "Zero"
        )
    confirmation = (
        "touch" if settings and settings.confirmation == "Touch" else "one tick beyond"
    )
    charges = (
        "0.03% brokerage up to ₹20 per order plus 0.05% tax"
        if cfg.brokerage_enabled
        else "no charges"
    )
    if settings and settings.charges:
        charges = f"{settings.charges.mode} · {settings.charges.name}"
    return (
        f"Signals every {strategy.rules.interval} · Incoming quotes · Limit confirmation {confirmation} · "
        f"Entry slippage {entry} · Exit slippage {exit_} · {charges} · Intraday square-off"
    )


def paper_options(service):
    if not service.wfa:
        return []
    result = []
    app = campaign_app(service)
    for plan, title, binding in plans(service):
        historical = service.wfa.service.qualification_store.load_current_decision(
            plan.trial_id
        )
        if not historical or not historical.candidate_revision_id:
            continue
        candidate = historical.candidate_revision_id
        try:
            verified = app.service._resolve_candidate_authority(candidate)
            with security_store().transaction() as (db, _):
                ensure_current(verified.execution_inputs.strategy, db)
            if verified.execution_inputs.strategy.binding != binding:
                continue
        except (ValueError, RuntimeError, OSError):
            continue
        result.append(
            {
                "id": candidate,
                "assumptions": paper_assumptions(verified.execution_inputs),
                "name": f"{title} · {binding.definition.name} r{binding.selection.revision} · {binding.values} · {plan.instrument_id} · {candidate[-8:]}",
            }
        )
    return result
