"""Server composition for registered trials and WFA using explicit historical bindings."""

import json
import os
from datetime import datetime
from pathlib import Path

from api.backtest_application import _create_backtest_research_orchestrator
from core.config.backtest_config import BacktestConfig
from core.config.backtest_economic_policy import BacktestEconomicPolicy
from core.config.execution_config import ExecutionConfig
from core.entities.instrument import Instrument
from core.market_data.admission import (
    CheckedHistory,
    ResearchHistory,
    history,
    selected_market,
    verify_times,
)
from core.market_data.backtest_preparation import complete_preparation, observations
from core.market_data.historical_coverage import TimeRange
from core.market_data.historical_retrieval import IncompleteHistoricalCoverageError
from core.market_data.instrument_registry import StaticInstrumentRegistry
from core.market_data.provider_instrument_binding import ProviderInstrumentBinding
from core.market_data.sqlite_candle_store import SQLiteCandleStore
from core.research.activities import Conflict
from core.research.candidate_wfa_service import CandidateWfaService
from core.research.claimed_research_job_executor import ClaimedResearchJobExecutor
from core.research.claimed_trial_execution_inputs import ClaimedTrialExecutionInputs
from core.research.reproducibility import dataset_fingerprint
from core.research.models.dataset import (
    DatasetAcquisitionStreamIdentity,
    PriceAdjustmentBasis,
)
from core.research.registered_trial_execution_plan import (
    RegisteredTrialExecutionPlanResolver,
)
from core.research.sqlite_candidate_wfa_store import SQLiteCandidateWfaStore
from core.research.sqlite_qualification_store import SQLiteQualificationStore
from core.research.successor_backtest_research_coordinator import (
    SuccessorBacktestResearchCoordinator,
)
from core.research.successor_historical_retrieval import (
    SuccessorHistoricalRetrievalService,
)
from core.runtime.dataset_context import DatasetContext
from core.runtime.runtime_context import RuntimeContext
from core.strategies.saved_strategy import (
    PROCEDURE,
    SavedStrategy,
    registered_parameters,
)
from core.strategies.strategy_factory import create_registered_research_strategy


class VerifiedStreams:
    """Expose one validated snapshot to the successor's existing provenance logic."""

    def __init__(self, windows, candles):
        self.windows = windows
        self.candles = candles

    def load_acquisition_stream_coverage(self, stream_id):
        return [self.windows[stream_id]]

    def load_acquisition_stream(self, stream_id, start, end):
        if self.windows[stream_id] != TimeRange(start, end):
            raise Conflict("Unexpected segment in reviewed history.")
        return [c for c in self.candles if start <= c.timestamp < end]


class CacheOnly:
    def fetch(self, context, request, *, provider_binding):
        raise IncompleteHistoricalCoverageError([request])


def historical_binding(config):
    """A trusted server registry is required. Never infer instrument IDs from symbols."""
    source = os.getenv("KANASU_RESEARCH_BINDINGS")
    if not source:
        return None
    data = json.loads(Path(source).read_text())

    def dated(row):
        return {
            k: datetime.fromisoformat(v) if k in ("effective_from", "effective_to") and v else v
            for k, v in row.items()
        }

    registry = StaticInstrumentRegistry(
        instruments=tuple(Instrument(**dated(r)) for r in data["instruments"]),
        provider_bindings=tuple(ProviderInstrumentBinding(**dated(r)) for r in data["bindings"]),
    )

    view = ResearchHistory(config.research_database_path, config.historical_database_path)

    def verified(context, period, key, provider, basis):
        saved = selected_market.get()
        original = (
            {k: v for k, v in saved.items() if k != "bindings"}
            if saved and saved.get("archive")
            else None
        )
        if basis != PriceAdjustmentBasis.RAW:
            book, version = view.current()
            return history(
                book, version, context.symbol, context.timeframe, period, key, native=True
            )
        return view.check(context, key, period, provider=provider, native=True, original=original)

    class RegisteredHistory(SuccessorHistoricalRetrievalService):
        def retrieve(
            self, context, request, *, instrument_id, provider, price_adjustment_basis
        ):
            metadata = verified(context, request, instrument_id, provider, price_adjustment_basis)
            backend = super().retrieve
            if metadata.get("archive"):
                candles = CheckedHistory(None, metadata, view).retrieve(context, request)
                book, _ = view.current(metadata["version"])
                actual = book.registry(request.end).resolve_bindings(
                    instrument_id=instrument_id, provider=provider, request=request
                )
                registered = registry.resolve_bindings(
                    instrument_id=instrument_id, provider=provider, request=request
                )
                windows = {}
                if len(actual) != len(registered):
                    raise Conflict("Check the research mapping.")
                for part, expected in zip(actual, registered):
                    binding = part.binding
                    if (
                        binding.provider_instrument_id != expected.binding.provider_instrument_id
                        or binding.binding_id != expected.binding.binding_id
                        or part.applied_range != expected.applied_range
                    ):
                        raise Conflict("Research binding differs from acquired history.")
                    stream = DatasetAcquisitionStreamIdentity(
                        instrument_id=instrument_id,
                        provider=provider,
                        binding_id=binding.binding_id,
                        timeframe=context.timeframe,
                        timezone=context.timezone,
                        price_adjustment_basis=price_adjustment_basis,
                    )
                    windows[stream.stream_id] = part.applied_range
                backend = SuccessorHistoricalRetrievalService(
                    store=VerifiedStreams(windows, candles), provider=CacheOnly(), registry=registry
                ).retrieve
            result = backend(
                context,
                request,
                instrument_id=instrument_id,
                provider=provider,
                price_adjustment_basis=price_adjustment_basis,
            )
            verify_times(metadata, result.candles, context.timeframe, request)
            return result

    retrieval = RegisteredHistory(
        store=SQLiteCandleStore(config.historical_database_path),
        registry=registry,
        provider=CacheOnly(),
    )

    def inputs(plan):
        symbols = {i.symbol for i in registry.instruments if i.instrument_id == plan.instrument_id}
        providers = {
            p.provider for p in registry.provider_bindings if p.instrument_id == plan.instrument_id
        }
        if len(symbols) != 1 or len(providers) != 1:
            raise Conflict("Check canonical instrument and provider bindings.")
        symbol, provider = symbols.pop(), providers.pop()
        basis = PriceAdjustmentBasis(plan.data_treatment_basis["price_adjustment"].upper())
        historical = None
        if plan.strategy_procedure_id == PROCEDURE:
            saved = json.loads(plan.parameter_configuration["configuration"])["market"]
            historical = saved.get("historical_plan")
        context = DatasetContext(symbol, plan.timeframe, plan.timezone)
        token = selected_market.set(historical["test"]) if historical else None
        try:
            market = verified(context, plan.trial_range, plan.instrument_id, provider, basis)
        finally:
            if token is not None:
                selected_market.reset(token)
        if historical:
            if market != historical["test"]:
                raise Conflict("The original verified Backtest inputs are unavailable.")
            market["historical_plan"] = historical
        book, _ = view.current(market["version"])
        actual = book.registry(plan.trial_range.end).resolve_bindings(
            instrument_id=plan.instrument_id,
            provider=provider,
            request=plan.trial_range,
        )
        expected = registry.resolve_bindings(
            instrument_id=plan.instrument_id,
            provider=provider,
            request=plan.trial_range,
        )

        def signature(parts):
            return [
                dict(
                    token=p.binding.provider_instrument_id,
                    start=p.applied_range.start.isoformat(),
                    end=p.applied_range.end.isoformat(),
                )
                for p in parts
            ]

        if signature(actual) != signature(expected):
            raise Conflict("Provider mapping changed. Check the binding history.")
        market["bindings"] = signature(actual)
        financial = dict(plan.risk_economic_configuration)
        risk = financial.pop("risk_per_trade_pct")
        execution = ExecutionConfig(
            **{
                k: financial.pop(k)
                for k in ("slippage_pct", "slippage_enabled", "brokerage_enabled")
            }
        )
        runtime = RuntimeContext(execution, risk, BacktestEconomicPolicy(**financial))
        run = BacktestConfig(
            symbol=symbol,
            timeframe=plan.timeframe,
            strategy_name=PROCEDURE if plan.strategy_procedure_id == PROCEDURE else "sma_crossover",
            start=plan.trial_range.start,
            end=plan.trial_range.end,
            initial_capital=plan.initial_capital,
            strategy_params=dict(plan.parameter_configuration),
            timezone=plan.timezone,
            enable_replay=False,
            enable_visualization=False,
            enable_exports=False,
        )
        strategy=create_registered_research_strategy(plan.strategy_procedure_id, run)
        if isinstance(strategy,SavedStrategy) and registered_parameters(strategy.binding,market)!=run.strategy_params:
            raise Conflict("Saved strategy calendar, listing or interval changed.")
        if historical and historical["warmup"]:
            prep = historical["warmup"]
            period = TimeRange(datetime.fromisoformat(prep["start"]), datetime.fromisoformat(prep["end"]))
            candles = observations(
                retrieval, context, period, plan.instrument_id, provider, prep["market"]
            )
            if dataset_fingerprint(context, period, candles) != prep["digest"]:
                raise Conflict("Original indicator preparation prices are unavailable.")
            strategy.prepared_backtest_history = complete_preparation(
                strategy.binding, market, prep["market"], candles
            )
        return ClaimedTrialExecutionInputs(
            market=market,
            strategy=strategy,
            config=run,
            runtime_context=runtime,
            dataset_context=DatasetContext(symbol, plan.timeframe, plan.timezone),
            provider=provider,
            price_adjustment_basis=PriceAdjustmentBasis(
                plan.data_treatment_basis["price_adjustment"].upper()
            ),
            strategy_procedure_id=plan.strategy_procedure_id,
            risk_economic_configuration=plan.risk_economic_configuration,
            data_treatment_basis=plan.data_treatment_basis,
        )

    return inputs, retrieval


def registered_workers(config, catalog, binding):
    if binding is None:
        return None, None
    inputs, retrieval = binding
    orchestrator = _create_backtest_research_orchestrator(config)
    artifacts = orchestrator.artifact_store
    resolver = RegisteredTrialExecutionPlanResolver(catalog_store=catalog, artifact_store=artifacts)
    shared = dict(catalog_store=catalog, plan_resolver=resolver, execution_input_resolver=inputs)
    executor = ClaimedResearchJobExecutor(
        **shared,
        successor_coordinator=SuccessorBacktestResearchCoordinator(
            retrieval_service=retrieval,
            orchestrator=orchestrator,
        ),
    )
    decisions = SQLiteCandidateWfaStore(config.research_database_path, artifact_store=artifacts)
    service = CandidateWfaService(
        **shared,
        artifact_store=artifacts,
        retrieval_service=retrieval,
        qualification_store=SQLiteQualificationStore(config.research_database_path),
        wfa_store=decisions,
        software_identity_provider=decisions.software_identity_provider,
        executable_compatibility_checker=decisions.executable_compatibility_checker,
    )
    return executor, service
