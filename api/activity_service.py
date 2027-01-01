"""Application lifetime for the local research queue, independent of HTTP sessions."""

from dataclasses import replace
import logging
from datetime import date, datetime, timezone
from threading import Event, Lock, Thread
from uuid import uuid4

from api import backtest_application as backtests
from api import walk_forward_application
from api.history_service import HistoryService
from api.models.backtest_models import BacktestRunRequest
from api.named_history import (
    CoverageBlocked, MissingCandles, coverage_record, prepare as prepare_named_history,
)
from api.research_workers import registered_workers
from core.config.historical_source_policy import HistoricalSourcePolicy
from core.logging.events import check, context, emit
from core.market_data.admission import backtest, CheckedHistory
from core.market_data.backtest_preparation import prepare_standalone
from core.market_data.instrument_master import InstrumentMaster
from core.market_data.market_store import MarketStore
from core.market_data.historical_retrieval import IncompleteHistoricalCoverageError
from core.research.activities import ACTIVE, Activities, Conflict, configuration
from core.research.research_job_queue import ResearchJobQueueService
from core.research.saved_backtest import load_saved_backtest
from core.research.scheduling import Schedules
from core.research.sqlite_research_catalog_store import SQLiteResearchCatalogStore
from core.research.sqlite_research_evidence_store import SQLiteResearchEvidenceStore
from core.research.wfa_activities import WfaActivities
from core.runtime.activity import Cancelled, observer
from core.security.store import security_store
from core.strategies.library import Selection
from core.strategies.policies import Blocked, MissingFillTerms
from core.strategies.saved_strategy import SavedStrategy
from core.walk_forward.standalone import NotEnoughData
from core.walk_forward.standalone_store import WalkForwardStore


logger = logging.getLogger(__name__)


def timestamp():
    return datetime.now(timezone.utc)


def walk_forward(row):
    """A Walk-Forward of a named setup runs as a Backtest activity with this mark."""
    return row["kind"] == "Backtest" and bool(configuration(row).get("walk_forward"))


def service(row):
    if row["kind"] == "Backtest" and not walk_forward(row):
        return "Backtesting"
    return "Walk-Forward Analysis"


def diagnostic(row):
    return dict(
        activity=row["id"],
        request=row["activity"],
        service=service(row),
        revision=row["revision"],
        environment="Backtesting" if service(row) == "Backtesting" else "WFA",
        module="research.activities",
    )


def transient(error):
    while error:
        if isinstance(error, (TimeoutError, ConnectionError)):
            return True
        error = error.__cause__
    return False


def check_bindings(payload):
    from core.strategies.library import Binding
    for item in payload["selected"]:
        if "binding" in item:
            frozen=Binding.model_validate(item["binding"])
            with security_store().transaction() as (db,_):
                if frozen.selection.bind(db)!=frozen:
                    raise Conflict("Select the original saved configuration.")

class ActivityService:
    def __init__(self, config, binding=None, handlers=None):
        self.config = config
        self.binding = binding
        self.catalog = SQLiteResearchCatalogStore(config.research_database_path)
        self.store = Activities(self.catalog)
        self.walk_forward = WalkForwardStore(self.store)
        self.market = MarketStore(self.store)
        self.instrument_master = InstrumentMaster(self.store)
        self.history = HistoryService(self)
        from api.live_service import LiveService
        self.live = LiveService(self)
        self.queue = ResearchJobQueueService(catalog_store=self.catalog, app_config=config)
        self.executor, wfa = registered_workers(config, self.catalog, binding)
        self.wfa = WfaActivities(self.store, wfa) if wfa else None
        self.schedules = Schedules(self.store, handlers or {})
        self.stop = Event()
        self.wake = Event()
        self.claim_lock = Lock()
        self.unavailable = Event()
        self.batch_turn = False

    def submit(self, key, request, *, named_setup=None, market_version=None, walk_forward=False,
               group=None, software=None):
        existing = self.store.existing(key)
        if existing:
            if (
                existing["kind"] != "Backtest"
                or existing["previous"]
                or configuration(existing)["request"] != request.model_dump(mode="json")
                or configuration(existing).get("named_setup") != named_setup
                or bool(configuration(existing).get("walk_forward")) != walk_forward
                or configuration(existing).get("group") != group
            ):
                raise Conflict("Request identity conflicts with the original Backtest.")
            return existing
        identity = software or backtests.GitSoftwareIdentityProvider().resolve()
        payload = dict(
            request=request.model_dump(mode="json"),
            risk=self.config.risk_per_trade_pct,
            source=HistoricalSourcePolicy.LOCAL_ONLY.value,
            software=identity.repository_revision,
            clean=identity.worktree_clean,
        )
        if named_setup:
            payload.update(named_setup=named_setup, market_version=market_version)
            if walk_forward:
                payload["walk_forward"] = True
            if group:
                payload["group"] = group
        else:
            payload["market"] = backtest(self.market, request)
        if isinstance(request.strategy_params, Selection):
            if bool(request.strategy_params.setup) != bool(named_setup):
                raise Conflict("Start named setups from the Backtesting launch form.")
            with security_store().transaction() as (db, _):
                binding = request.strategy_params.bind(db)
            payload["binding"] = binding.model_dump(mode="json")
            try:
                if not named_setup:
                    SavedStrategy(binding, payload["market"])
            except ValueError as exc:
                raise Conflict(str(exc)) from exc
            with security_store().transaction() as (db, _):
                if request.strategy_params.bind(db) != binding:
                    raise Conflict("The saved configuration changed. Review the Backtest inputs.")
                row = self.store.submit(key, "Backtest", payload, archive=self.history.archive)
        else:
            row = self.store.submit(key, "Backtest", payload, archive=self.history.archive)
        self.wake.set()
        return row

    def _keep_figures(self, key):
        """Work out this stock's row now, so that the table of all stocks opens quickly."""
        try:
            backtests.stock_figures(self.store.get(key)["evidence"])
        except Exception:
            logger.exception("The row for one stock could not be worked out")

    def submit_wfa(self, key, revision, trials):
        # A duplicate read must still work after admission settings change.
        existing = self.store.existing(key)
        if existing:
            if (
                existing["kind"] != "WFA"
                or existing["revision"] != revision
                or existing["previous"]
                or [s["trial"] for s in configuration(existing)["selected"]] != trials
            ):
                raise Conflict("Request identity conflicts with the original WFA selection.")
            return dict(existing)
        if not self.wfa:
            raise Conflict("Configure historical instrument and provider bindings before WFA.")
        try:
            payload=self.wfa.plan(revision,trials)
        except RuntimeError as exc:
            raise Conflict("Check active qualification policy and current evidence.") from exc
        check_bindings(payload)
        row = self.store.submit(key,"WFA",payload,archive=self.history.archive)
        self.wake.set()
        return row

    def retry(self, key, request_id):
        row = self.store.get(key)
        existing = self.store.existing(request_id)
        if existing:
            if existing["previous"] != key:
                raise Conflict("Retry identity belongs to another request.")
            return existing
        payload = configuration(row)
        if row["kind"] == "WFA":
            if not self.wfa:
                raise Conflict("Check registered research bindings before resuming.")
            check_bindings(payload)
            self.wfa.validate(payload)
            self.wfa.results(row, verify=True)
        elif self._evidence(row):
            raise Conflict("An existing result requires reconciliation. Check saved Backtests.")
        elif not payload.get("named_setup"):
            backtest(
                self.market,
                BacktestRunRequest.model_validate(payload["request"]),
                payload.get("market"),
            )
        if "binding" in payload:
            check_bindings({"selected":[payload]})

        def submit_attempt():
            return self.store.submit(
                request_id, row["kind"], payload, previous=key, archive=self.history.archive
            )

        if "binding" in payload:
            with security_store().transaction() as (db, _):
                selection = Selection.model_validate(payload["request"]["strategy_params"])
                if selection.bind(db).model_dump(mode="json") != payload["binding"]:
                    raise Conflict("Original settings are no longer selectable.")
                attempt = submit_attempt()
        else:
            attempt = submit_attempt()
        self.wake.set()
        return attempt

    def _evidence(self, row):
        key = row["id"]
        evidence_id = backtests._request_evidence_id(key)
        evidence = SQLiteResearchEvidenceStore(self.store.path, read_only=True).load(evidence_id)
        attempt = self.catalog.load_run_attempt(key)
        if evidence and evidence.result_fingerprint:
            _, saved, _, manifest, _ = load_saved_backtest(
                self.store.path, self.config.research_artifact_root, evidence_id
            )
            # A named run is simulated, and saved, over the candle times it resolved to.
            # The claimed row predates preparation, so read the stored inputs again.
            saved_inputs = configuration(self.store.get(key))
            request = BacktestRunRequest.model_validate(
                saved_inputs.get("scored_request", saved_inputs["request"])
            )
            if (
                attempt != saved
                or dict(evidence.provenance).get("financial_version") != "1"
                or manifest["strategy_name"]
                != (
                    "SMACrossOver"
                    if request.strategy_id == "sma_crossover"
                    else request.strategy_id
                )
                or evidence.dataset_context.symbol != request.symbol
                or evidence.dataset_context.timeframe != request.timeframe
                or evidence.requested_range.start != request.start
                or evidence.requested_range.end != request.end
                or manifest["strategy_params"] != configuration(row).get(
                    "binding", request.strategy_params.model_dump()
                )
                or manifest["effective_risk_per_trade_pct"] != configuration(row)["risk"]
                or evidence.dataset_context.timezone != request.timezone
                or manifest["initial_capital"] != request.initial_capital
            ):
                raise Conflict("Saved result differs from the submitted Backtest.")
            return evidence_id
        if attempt and attempt.state.value in ("RUNNING", "SUCCEEDED"):
            raise Conflict("Unverified attempt. Check storage and restart the research service.")
        return None

    def recover(self):
        """Called under the server lease, after job and standalone attempt recovery."""
        self.schedules.recover()
        self.history.recover()
        self.instrument_master.recover()
        for row in self.store.history():
            if row["state"] not in ACTIVE or row["state"] == "queued":
                continue
            emit("interrupted", "ERROR", subject=row["activity"], **diagnostic(row))
            self.reconcile(row, interrupted=True)

    def reconcile(self, row, *, interrupted=False, error=None):
        evidence = None
        try:
            payload = configuration(row)
            if payload.get("walk_forward"):
                complete = self.walk_forward.exists(row["id"])
            elif row["kind"] == "Backtest":
                evidence = self._evidence(row)
                complete = bool(evidence)
            else:
                complete = bool(self.wfa) and len(self.wfa.results(row, verify=True)) == len(
                    payload["selected"]
                )
            if complete:
                state, reason = "completed", None
            elif interrupted:
                state, reason = (
                    "interrupted",
                    "Execution was interrupted. Review saved results and retry.",
                )
            elif isinstance(error, IncompleteHistoricalCoverageError):
                state, reason = (
                    "failed",
                    "Historical candles are missing. Check coverage or change dates.",
                )
            elif isinstance(error, Conflict):
                state, reason = (
                    "restricted",
                    "Check original settings, eligibility and research evidence.",
                )
            else:
                state, reason = (
                    "failed",
                    "Execution incomplete. Check diagnostics and retry when safe.",
                )
        except Exception:
            state, reason = (
                "restricted",
                "Cannot verify the saved state. Check storage and restore integrity.",
            )
        self.store.finish(row["id"], state, reason, evidence)
        if state == "completed":
            emit("activity_completed", **diagnostic(row))
            if row["previous"] or interrupted or error:
                check(row["activity"], outcome=True, **diagnostic(row))
        else:
            emit(
                "activity_failed",
                "ERROR",
                subject=row["activity"],
                transition="Action Required",
                category=type(error).__name__ if error else "interruption",
                **diagnostic(row),
            )
        return state

    def execute(self, row):
        key = row["id"]
        counts = {}

        def report(stage, **values):
            if stage == "Preparing candidate":
                counts.clear()
            counts.update(values)
            state = "finalizing" if stage in ("Saving result", "Verifying results") else "running"
            self.store.report(key, state, dict(stage=stage, **counts))

        signal = observer.set(report)
        trace = context.set(diagnostic(row))
        try:
            if row["previous"]:
                emit("activity_retry", subject=row["activity"], transition="Recovering")
            emit("activity_started")
            payload = configuration(row)
            if row["kind"] == "WFA":
                if not self.wfa:
                    raise Conflict("Check registered research bindings.")
                self.wfa.execute(row)
            else:
                request = BacktestRunRequest.model_validate(payload["request"])
                identity = backtests.GitSoftwareIdentityProvider().resolve()
                if (identity.repository_revision, identity.worktree_clean) != (
                    payload["software"],
                    payload["clean"],
                ):
                    raise Conflict("Software revision changed. Check the original configuration.")
                config = replace(
                    self.config,
                    risk_per_trade_pct=payload["risk"],
                    historical_source_policy=HistoricalSourcePolicy(payload["source"]),
                )
                context.set(
                    context.get() | dict(strategy=request.strategy_id, instrument=request.symbol)
                )
                self.store.report(key, "preparing", {"stage": "Retrieving candles"})
                if payload.get("named_setup") and "market" not in payload:
                    from core.strategies.library import Binding

                    binding = Binding.model_validate(payload["binding"])
                    def report_preparation(stage):
                        self.store.report(key, "preparing", {"stage": stage})

                    listed = (payload.get("group") or {}).get("listed")
                    try:
                        if request.start.hour == request.start.minute == 0:
                            raise Conflict("Use candle-based session coverage.")
                        market = backtest(self.market, request, defer_fill_terms=True)
                        if market["version"] != payload["market_version"]:
                            raise Conflict("Market reference changed.")
                        prep, digest = prepare_standalone(
                            self.market, request, binding, market, backtests.create_historical_source(config)
                        )
                        scored = request
                    except (Conflict, ValueError, IncompleteHistoricalCoverageError):
                        try:
                            scored, market, prep, digest = prepare_named_history(
                                self, request, binding, payload["market_version"], report_preparation,
                                listed=date.fromisoformat(listed) if listed else None,
                            )
                        except Blocked as error:
                            raise CoverageBlocked(str(error)) from error
                    payload = self.store.bind_backtest_prices(
                        key, dict(market=market, preparation=prep, test_digest=digest,
                                  scored_request=scored.model_dump(mode="json"),
                                  coverage=coverage_record(payload["named_setup"], market, prep)),
                        self.history.archive
                    )
                if payload.get("named_setup") and "scored_request" in payload:
                    request = BacktestRunRequest.model_validate(payload["scored_request"])
                    market = payload["market"]
                    if not market.get("standalone_candles"):
                        market = backtest(
                            self.market, request, market,
                            defer_fill_terms=market.get("defer_fill_terms", False),
                        )
                else:
                    market = backtest(self.market, request, payload.get("market"))
                source = CheckedHistory(
                    backtests.create_historical_source(
                        replace(
                            config,
                            historical_source_policy=HistoricalSourcePolicy.LOCAL_ONLY,
                        )
                    ),
                    market,
                    self.market,
                    digest=payload.get("test_digest"),
                )
                if payload.get("walk_forward"):
                    self.store.report(key, "running", {"stage": "Preparing windows"})
                    try:
                        walk_forward_application.execute(
                            self.walk_forward, key, request, payload, source
                        )
                    except NotEnoughData as error:
                        raise MissingCandles(
                            payload.get("coverage", {}).get("gaps", []), str(error)
                        ) from error
                else:
                    backtests.execute_backtest_request(
                        request, app_config=config, attempt_id=key, historical_source=source,
                        **({"binding": payload["binding"]} if "binding" in payload else {}),
                        preparation=payload.get("preparation"),
                        **({"coverage": payload["coverage"]} if "coverage" in payload else {}),
                    )
            done = self.reconcile(row) == "completed"
            if done and payload.get("group") and not payload.get("walk_forward"):
                self._keep_figures(key)
        except (CoverageBlocked, MissingCandles, MissingFillTerms) as error:
            if isinstance(error, MissingCandles):
                progress = {"stage": "Insufficient data to evaluate", "gaps": error.gaps}
            elif isinstance(error, MissingFillTerms):
                progress = {"stage": "Unsupported trading terms"}
            else:
                progress = {"stage": "Coverage check blocked"}
            try:
                self.store.report(key, "preparing", progress)
            except Cancelled:
                self.store.finish(key, "cancelled", "Stopped at a safe boundary.")
            else:
                self.store.finish(key, "failed", str(error))
        except Cancelled:
            if row["kind"] == "WFA" and len(self.wfa.results(row)) == len(payload["selected"]):
                self.reconcile(row)
                return
            self.store.finish(key, "cancelled", "Stopped at a safe boundary.")
            emit("activity_cancelled")
        except Exception as error:
            state = self.reconcile(row, error=error)
            if (
                state == "failed"
                and transient(error)
                and not self.store.get(key)["cancel_requested"]
                and len(self.store.history(row["activity"])) < 3
            ):
                try:
                    self.retry(key, str(uuid4()))
                except (Conflict, ValueError):
                    emit(
                        "check_failed",
                        "ERROR",
                        subject=row["activity"],
                        transition="Action Required",
                    )
        finally:
            observer.reset(signal)
            context.reset(trace)

    def claim_registered(self, worker):
        if not self.executor:
            return None
        while True:
            with self.store.connection() as db:
                queued = db.execute("""SELECT j.job_id,t.study_revision_id,j.trial_id,j.created_at
                    FROM research_jobs j JOIN trials t ON t.trial_id=j.trial_id
                    WHERE j.state='QUEUED' ORDER BY j.created_at,j.rowid LIMIT 1""").fetchone()
            if not queued:
                return None
            job, revision, trial, created = queued
            if not self.batch_stop_requested(trial, created):
                return self.queue._claim_next_in_worker_slot(
                    revision, worker_id=worker, claimed_at=timestamp()
                )
            try:
                self.catalog.cancel_queued_research_job(job_id=job, terminal_at=timestamp())
            except ValueError:
                current = self.catalog.load_research_job(job)
                if current is None or current.state.value == "QUEUED":
                    raise

    def next_work(self, worker):
        # One slot per active claim, shared by standalone runs, WFA and registered trials.
        with self.claim_lock:
            if self.stop.is_set() or self.unavailable.is_set():
                return None
            self.batch_turn = not self.batch_turn
            if self.batch_turn:
                job = self.claim_registered(worker)
                if job:
                    return job
            row = self.store.claim()
            if row or self.batch_turn:
                return row
            return self.claim_registered(worker)

    def batch_stop_requested(self, trial, created):
        if isinstance(created, datetime):
            created = created.isoformat(timespec="microseconds")
        with self.store.connection() as db:
            return bool(db.execute(
                """SELECT 1 FROM backtest_batches b, json_each(b.configuration, '$.members') member
                   WHERE b.stop_requested >= ? AND json_extract(member.value, '$.trial')=?""",
                (created, trial),
            ).fetchone())

    def execute_registered(self, work):
        counts = {}

        def report(stage, **values):
            counts.update(values)
            self.store.report_job(work.job_id, stage, counts)

        trace = context.set(
            dict(activity=work.job_id, service="Backtesting", environment="Backtesting")
        )
        signal = observer.set(report)
        try:
            if self.batch_stop_requested(work.trial_id, work.created_at):
                current = self.catalog.load_research_job(work.job_id)
                if current and not current.cancel_requested_at:
                    self.catalog.request_running_research_job_cancellation(
                        job_id=work.job_id, requested_at=timestamp(),
                    )
            report("Preparing")
            self.executor.execute(work)
            job = self.queue._require_terminal_job(work)
            attempts = self.catalog.list_research_jobs_for_trial(job.trial_id)
            if job.state.value == "FAILED":
                emit("activity_failed", "ERROR", subject=job.trial_id, transition="Action Required")
                if (
                    job.failure_classification == "transient_operational_failure"
                    and not job.cancel_requested_at
                    and not self.batch_stop_requested(job.trial_id, job.created_at)
                    and len(attempts) < 3
                ):
                    try:
                        self.catalog.retry_trial(
                            job.trial_id, retry_requested_at=timestamp(), previous_job_id=job.job_id
                        )
                    except ValueError:
                        # An explicit retry may already own the next attempt.
                        if self.catalog.list_research_jobs_for_trial(job.trial_id) == attempts:
                            raise
                    else:
                        emit("activity_retry", subject=job.trial_id, transition="Recovering")
            elif job.state.value == "SUCCEEDED" and len(attempts) > 1:
                check(job.trial_id, "Backtesting", True)
        finally:
            observer.reset(signal)
            context.reset(trace)

    def worker(self, index):
        worker = f"research-{index}-{uuid4().hex}"
        try:
            while not self.stop.is_set() and not self.unavailable.is_set():
                self.wake.clear()
                work = self.next_work(worker)
                if isinstance(work, dict):
                    self.execute(work)
                elif work:
                    self.execute_registered(work)
                else:
                    self.wake.wait(1)
        except Exception:
            self.unavailable.set()
            emit("database_error", "CRITICAL", service="Backtesting", transition="Action Required")

    def run_schedules(self):
        while not self.stop.is_set():
            try:
                if not self.schedules.run_due():
                    self.stop.wait(1)
            except Exception:
                emit("schedule_failed", "ERROR", transition="Action Required")
                return

    def run_instrument_master(self):
        while not self.stop.is_set():
            try:
                self.instrument_master.tick()
            except Exception:
                emit("schedule_failed", "ERROR", service="Instrument Master", transition="Action Required")
            self.stop.wait(1)

    def start(self):
        self.pool = self.queue.worker_pool()
        from core.app.session_manager import provider
        provider.live = self.live
        self.live.worker.start()
        self.history.worker.start()
        for i in range(self.queue.research_max_workers):
            self.pool.submit(self.worker, i)
        if self.schedules.handlers:
            self.scheduler = Thread(target=self.run_schedules, name="kanasu-schedules")
            self.scheduler.start()
        self.instrument_scheduler = Thread(
            target=self.run_instrument_master, name="kanasu-instrument-master"
        )
        self.instrument_scheduler.start()

    def close(self):
        self.stop.set()
        self.wake.set()
        self.pool.shutdown(wait=True)
        self.history.worker.join()
        self.live.worker.join()
        from core.app.session_manager import provider
        if provider.live is self.live:
            provider.live = None
        if self.schedules.handlers:
            self.scheduler.join()
        self.instrument_scheduler.join()
