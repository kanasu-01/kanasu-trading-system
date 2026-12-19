"""Run selected candidates using the existing WFA evaluator and decision authority."""

from copy import copy

from core.logging.events import context
from core.market_data.admission import selected_market
from core.research.activities import Conflict, configuration, decision_id
from core.research.candidate_wfa_service import CandidateWfaOperationalError
from core.research.models.wfa_qualification import WfaEvidenceValidity
from core.runtime.activity import progress
from core.strategies.saved_strategy import SavedStrategy


class WfaActivities:
    def __init__(self, activities, service):
        self.activities = activities
        self.service = service

    def eligible(self, revision):
        return {
            d.trial_id: d
            for d in self.service.qualification_store.list_current_eligible_decisions(revision)
        }

    def plan(self, revision, trials, original=None):
        if not trials or len(set(trials)) != len(trials):
            raise Conflict("Choose distinct qualified trials.")
        current = self.eligible(revision)
        if not current.keys() >= set(trials):
            raise Conflict("Review current Backtest eligibility for every selection.")
        selected = []
        for trial in trials:
            plan = self.service.plan_resolver.resolve(trial)
            token = selected_market.set((original or {}).get(trial))
            try:
                inputs = self.service._resolve_inputs(plan)
            finally:
                selected_market.reset(token)
            selected.append(
                dict(
                    trial=trial,
                    historical=current[trial].decision_id,
                    candidate=current[trial].candidate_revision_id,
                    strategy=plan.strategy_procedure_id,
                    instrument=plan.instrument_id,
                    provider=inputs.provider,
                    **({"binding":inputs.strategy.binding.model_dump(mode="json")} if isinstance(getattr(inputs,"strategy",None),SavedStrategy) else {}),
                    symbol=inputs.config.symbol,
                    **({"market": inputs.market} if getattr(inputs, "market", None) else {}),
                )
            )
        return dict(
            revision=revision,
            selected=selected,
            settings=self.service._wfa_configuration_fingerprint,
        )

    def validate(self, payload):
        trials = [s["trial"] for s in payload["selected"]]
        pinned = {r["trial"]: r.get("market") for r in payload["selected"]}
        if self.plan(payload["revision"], trials, pinned) != payload:
            raise Conflict("Qualification, binding or settings changed. Review the selection.")

    def results(self, row, *, verify=False):
        payload = configuration(row)
        attempts = self.activities.history(row["activity"])
        # Deterministic decision IDs close the crash interval between committing a
        # candidate's evidence and recording progress. A new root never shares IDs.
        attempts = attempts[: next(i for i, a in enumerate(attempts) if a["id"] == row["id"]) + 1]
        results = {}
        for selection in payload["selected"]:
            trial = selection["trial"]
            for attempt in attempts:
                key = decision_id(attempt["id"], selection["historical"])
                decision = self.service.wfa_store.load_decision(key)
                if decision is None:
                    continue
                if (
                    decision.trial_id != trial
                    or trial in results
                    or decision.candidate_revision_id != selection["candidate"]
                    or decision.study_revision_id != payload["revision"]
                    or decision.historical_qualification_decision_id != selection["historical"]
                    or decision.wfa_configuration_fingerprint != payload["settings"]
                    or decision.evidence_validity == WfaEvidenceValidity.INVALID
                ):
                    raise Conflict("WFA evidence does not match the saved selection.")
                if verify:
                    self.service.wfa_store.verify_for_reuse(decision)
                results[trial] = dict(
                    decision=key, outcome=decision.outcome.value, result=decision.result_artifact_id
                )
        return results

    def execute(self, row):
        payload = configuration(row)
        self.validate(payload)
        results = self.results(row, verify=True)
        total = len(payload["selected"])
        failed = False
        for item in payload["selected"]:
            trial = item["trial"]
            if trial in results:
                continue
            self.validate(payload)
            decision = self.eligible(payload["revision"])[trial]
            if decision.decision_id != item["historical"]:
                raise Conflict("Historical admission changed. Check qualification.")
            context.set(
                context.get() | dict(strategy=item["strategy"], instrument=item["instrument"])
            )
            progress(
                "Preparing candidate",
                trial=trial,
                completed=len(results),
                total=total,
                instrument=item["instrument"],
                strategy=item["strategy"],
            )
            # Do not mutate a shared evaluator while other revisions are running.
            evaluator = copy(self.service)
            key = decision_id(row["id"], decision.decision_id)
            evaluator._decision_id_factory = lambda key=key: key
            evaluator.before_decision = self.before_decision
            token = selected_market.set(item.get("market"))
            try:
                outcome = evaluator._evaluate_one(
                    decision, evaluator.catalog_store.load_trial(trial)
                )
            except InvalidEvaluation:
                failed = True
                continue
            finally:
                selected_market.reset(token)
            results[trial] = outcome
            progress("Candidate saved", completed=len(results), total=total)
        if failed:
            raise CandidateWfaOperationalError("Incomplete WFA. Check execution inputs and resume.")
        self.validate(payload)
        progress("Verifying results", completed=len(results), total=total)
        if len(self.results(row, verify=True)) != total:
            raise Conflict("WFA evidence is incomplete. Check storage.")

    @staticmethod
    def before_decision(decision):
        progress("Saving candidate")
        if decision.evidence_validity == WfaEvidenceValidity.INVALID:
            # A technical failure is recorded on the attempt. It must not become
            # the newest economic decision for a previously qualified candidate.
            raise InvalidEvaluation


class InvalidEvaluation(Exception):
    pass
