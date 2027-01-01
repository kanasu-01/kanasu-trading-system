from dataclasses import dataclass
import json
import os
import tempfile
from pathlib import Path
from uuid import UUID

from pydantic import TypeAdapter
from core.backtest.backtest_result import BacktestResult
from core.backtest.bar_record import BarRecord
from core.entities.trade import Trade
from core.research.saved_backtest import (
    LegacyBacktest, SavedBacktestMissing, load_saved_backtest,
)

from api.models.backtest_models import (
    BacktestEquityPoint,
    BacktestRunRequest,
    BacktestRunResponse,
    BacktestSummaryResponse,
    BacktestTradeResponse,
    ResultListRow,
    ResultSummary,
)
from core.backtest.performance_metrics import PerformanceMetrics
from core.config.app_config import AppConfig
from core.config.backtest_config import BacktestConfig
from core.config.loaders import load_app_config
from core.market_data.historical_source import HistoricalSource
from core.market_data.historical_source_factory import create_historical_source
from core.market_data.reference import IST
from core.research.backtest_research_orchestrator import (
    BacktestResearchOrchestrator,
)
from core.research.models.dataset import (
    PriceAdjustmentBasis,
)
from core.research.successor_backtest_research_coordinator import (
    SuccessorBacktestResearchCoordinator,
)
from core.research.successor_historical_retrieval import (
    SuccessorHistoricalRetrievalService,
)
from core.research.research_artifact_store import (
    ContentAddressedResearchArtifactStore,
)
from core.research.software_identity import (
    GitSoftwareIdentityProvider,
    SoftwareIdentityProvider,
)
from core.research.sqlite_research_catalog_store import (
    SQLiteResearchCatalogStore,
)
from core.research.sqlite_research_evidence_store import (
    SQLiteResearchEvidenceStore,
)
from core.runtime.backtest_runtime import (
    DeterministicBacktestComputationError,
    execute_backtest_candles,
    retrieve_backtest_candles,
)
from core.runtime.dataset_context import DatasetContext
from core.runtime.runtime_context import RuntimeContext
from core.strategies.strategy_factory import create_strategy
from core.strategies.saved_strategy import SavedStrategy
from core.strategies.library import Selection, Binding
from core.strategies.policies import MissingFillTerms
from core.market_data.admission import CheckedHistory
from core.research.activities import Conflict


@dataclass(frozen=True)
class SuccessorBacktestApplicationContext:
    """
    Explicit opt-in context for truthful successor Backtest research.

    Normal callers do not construct this value and therefore retain the
    existing legacy historical-data path.
    """

    request_symbol: str
    instrument_id: str
    provider: str
    price_adjustment_basis: PriceAdjustmentBasis
    retrieval_service: SuccessorHistoricalRetrievalService

    def __post_init__(self) -> None:
        for field_name, value in (
            ("request_symbol", self.request_symbol),
            ("instrument_id", self.instrument_id),
            ("provider", self.provider),
        ):
            if not isinstance(value, str) or not value:
                raise ValueError(
                    f"{field_name} must be a non-empty string"
                )

        if not isinstance(
            self.price_adjustment_basis,
            PriceAdjustmentBasis,
        ):
            raise TypeError(
                "price_adjustment_basis must be "
                "a PriceAdjustmentBasis"
            )

        if not callable(
            getattr(
                self.retrieval_service,
                "retrieve",
                None,
            )
        ):
            raise TypeError(
                "retrieval_service must provide retrieve()"
            )


def _request_evidence_id(request_id: str) -> str:
    return f"evidence-{UUID(request_id).hex}"


def backtest_request_status(request_id: str):
    """Use the existing catalog, including evidence without an exact software identity."""
    database = Path(load_app_config().research_database_path)
    if database.is_file():
        catalog = SQLiteResearchCatalogStore(database, read_only=True)
        attempt = catalog.load_run_attempt(request_id)
        if attempt:
            return {"state": attempt.state.value, "evidence": attempt.evidence_id}
        evidence = SQLiteResearchEvidenceStore(database, read_only=True).load(
            _request_evidence_id(request_id)
        )
        if evidence:
            return {"state": evidence.status.value, "evidence": evidence.evidence_id}
    return None


def _create_backtest_research_orchestrator(
    app_config: AppConfig,
    *,
    attempt_id: str | None = None,
    software_identity_provider: SoftwareIdentityProvider | None = None,
) -> BacktestResearchOrchestrator:
    provider = (
        software_identity_provider
        if software_identity_provider is not None
        else GitSoftwareIdentityProvider()
    )

    return BacktestResearchOrchestrator(
        catalog_store=SQLiteResearchCatalogStore(
            app_config.research_database_path,
            attempt_id_factory=(lambda: attempt_id) if attempt_id else None,
        ),
        evidence_store=SQLiteResearchEvidenceStore(
            app_config.research_database_path
        ),
        artifact_store=ContentAddressedResearchArtifactStore(
            app_config.research_artifact_root
        ),
        evidence_id_factory=(
            (lambda: _request_evidence_id(attempt_id)) if attempt_id else None
        ),
        software_identity_provider=provider,
        retrieve_candles=retrieve_backtest_candles,
        execute_candles=execute_backtest_candles,
    )


def execute_backtest_request(
    request: BacktestRunRequest,
    *,
    app_config: AppConfig | None = None,
    binding: dict | None = None,
    historical_source: HistoricalSource | None = None,
    preparation: dict | None = None,
    coverage: dict | None = None,
    attempt_id: str | None = None,
    software_identity_provider: SoftwareIdentityProvider | None = None,
    successor_context: (
        SuccessorBacktestApplicationContext
        | None
    ) = None,
) -> BacktestRunResponse:
    resolved_app_config = (
        app_config
        if app_config is not None
        else load_app_config()
    )

    config = BacktestConfig(
        symbol=request.symbol,
        timeframe=request.timeframe,
        strategy_name=request.strategy_id,
        start=request.start,
        end=request.end,
        initial_capital=request.initial_capital,
        enable_replay=False,
        enable_visualization=False,
        enable_exports=False,
        strategy_params=binding or request.strategy_params.model_dump(),
        timezone=request.timezone,
    )

    dataset_context = DatasetContext(
        symbol=request.symbol,
        timeframe=request.timeframe,
        timezone=request.timezone,
    )

    if (
        successor_context is not None
        and historical_source is not None
    ):
        raise ValueError(
            "historical_source and successor_context "
            "cannot be supplied together"
        )

    if (
        successor_context is not None
        and request.symbol
        != successor_context.request_symbol
    ):
        raise ValueError(
            "successor context symbol does not match "
            "the Backtest request"
        )

    source = None

    if successor_context is None:
        source = (
            historical_source
            if historical_source is not None
            else create_historical_source(
                resolved_app_config
            )
        )

    if isinstance(request.strategy_params, Selection):
        if not binding or not isinstance(source, CheckedHistory):
            raise Conflict("Verified strategy and historical inputs are required.")
        saved = Binding.model_validate(binding)
        if saved.selection != request.strategy_params:
            raise Conflict("Saved strategy differs from the submitted selection.")
        if preparation:
            from datetime import datetime
            from core.market_data.backtest_preparation import prepared_strategy
            from core.market_data.historical_coverage import TimeRange

            period = TimeRange(
                datetime.fromisoformat(preparation["start"]), datetime.fromisoformat(preparation["end"])
            )
            earlier = CheckedHistory(
                source.source, preparation["market"], source.market, digest=preparation["digest"]
            ).retrieve(dataset_context, period)
            strategy = prepared_strategy(
                saved, source.evidence, preparation["market"], earlier
            )
        else:
            strategy = SavedStrategy(saved, source.evidence)
        strategy.coverage = coverage
    else:
        strategy = create_strategy(config)

    runtime_context = RuntimeContext(
        risk_per_trade_pct=(
            resolved_app_config.risk_per_trade_pct
        ),
    )

    orchestrator = (
        _create_backtest_research_orchestrator(
            resolved_app_config,
            attempt_id=attempt_id,
            software_identity_provider=(
                software_identity_provider
            ),
        )
    )

    if successor_context is None:
        try:
            research_execution = orchestrator.execute(
                historical_source=source,
                strategy=strategy,
                config=config,
                runtime_context=runtime_context,
                dataset_context=dataset_context,
            )
        except DeterministicBacktestComputationError as error:
            if isinstance(error.original_error, MissingFillTerms):
                raise error.original_error from None
            raise
    else:
        research_execution = (
            SuccessorBacktestResearchCoordinator(
                retrieval_service=(
                    successor_context.retrieval_service
                ),
                orchestrator=orchestrator,
            ).execute(
                strategy=strategy,
                config=config,
                runtime_context=runtime_context,
                dataset_context=dataset_context,
                instrument_id=(
                    successor_context.instrument_id
                ),
                provider=(
                    successor_context.provider
                ),
                price_adjustment_basis=(
                    successor_context
                    .price_adjustment_basis
                ),
            )
        )

    return _result_response(
        result=research_execution.result,
        attempt_id=research_execution.attempt_id,
        evidence_id=research_execution.evidence_id,
        evidence_status=research_execution.evidence_status.value,
        strategy_id=request.strategy_id,
        strategy_params=binding or request.strategy_params.model_dump(),
        dataset_context=dataset_context,
        start=request.start, end=request.end,
    )


ASSUMED_TERMS = {
    "lot size": "Lot size: traded in multiples of 1 share where no verified lot size applied.",
    "price step": "Price step: ₹0.01 used where no verified tick applied.",
    "settlement": "Settlement: bought shares or sale proceeds assumed available at the start of the next trading session.",
}


def _standalone_facts(result: BacktestResult):
    """Before-fees basis, coverage, assumptions and open position saved in the bars."""
    bars = result.bar_records
    saved = bars and bars[0].decision_snapshot.get("standalone")
    if not saved:
        return None
    used = set()
    for bar in bars:
        for order in bar.decision_snapshot.get("orders", ()):
            used.update(order.get("fill_terms", {}).get("assumed", ()))
            if order.get("settlement_assumed"):
                used.add("settlement")
    last = bars[-1]
    position = None
    if last.position_size:
        position = dict(
            quantity=last.position_size, entry_price=last.decision_snapshot.get("entry_price"),
            last_price=last.close, priced_at=last.timestamp.isoformat(),
            unrealized_pnl=last.financials.unrealized_pnl,
        )
    return saved | dict(
        assumptions=[text for key, text in ASSUMED_TERMS.items() if key in used],
        open_position=position,
    )


def list_saved_backtests():
    config = load_app_config()
    return SQLiteResearchEvidenceStore(
        config.research_database_path, read_only=True,
    ).list_backtest_results()


def _summary_file(evidence_id: str) -> Path:
    # Derived from immutable evidence, so it can be deleted and rebuilt at any time.
    database = Path(load_app_config().research_database_path)
    return database.parent / "backtest_list_cache" / (evidence_id + ".v2.json")


def _cached_summary(evidence_id: str) -> ResultSummary | None:
    try:
        return ResultSummary.model_validate_json(_summary_file(evidence_id).read_bytes())
    except (OSError, ValueError):
        return None


def list_backtest_rows() -> list[ResultListRow]:
    """The saved results with any figures already worked out. Reads no result artifact."""
    return [
        ResultListRow(**row, summary=_cached_summary(row["evidence_id"]))
        for row in list_saved_backtests()
    ]


def summarize_saved_backtest(evidence_id: str) -> ResultSummary:
    """Work out one row's figures from its verified saved result."""
    if all(row["evidence_id"] != evidence_id for row in list_saved_backtests()):
        raise SavedBacktestMissing
    cached = _cached_summary(evidence_id)
    if cached:
        return cached
    try:
        result = get_saved_backtest(evidence_id)
    except LegacyBacktest:
        return ResultSummary()
    facts = result.standalone or {}
    requested = facts.get("coverage", {}).get("requested", {})
    definition = (result.strategy_params or {}).get("definition", {})
    name = definition.get("name") or result.strategy_id
    summary = ResultSummary(
        strategy="SMACrossOver" if name == "sma_crossover" else name,
        first=requested.get("from") or result.start.date().isoformat(),
        last=requested.get("to") or result.end.date().isoformat(),
        trades=len(result.trades),
        drawdown_pct=result.summary.max_equity_drawdown_pct,
        # Before fees means closed trades only; an open position is shown separately.
        profit=result.summary.net_realized_pnl if facts else result.summary.account_pnl,
        before_fees=bool(facts),
        incomplete_candles=bool(facts.get("coverage", {}).get("gaps")),
    )
    _keep_summary(_summary_file(evidence_id), summary.model_dump_json())
    return summary


def stock_figures(evidence_id: str) -> dict:
    """One stock's row in a run over several stocks, from its verified saved result."""
    target = _summary_file(evidence_id).with_name(evidence_id + ".stock.v1.json")
    try:
        return json.loads(target.read_bytes())
    except (OSError, ValueError):
        pass
    config = load_app_config()
    _, _, session_id, _, payload = load_saved_backtest(
        config.research_database_path, config.research_artifact_root, evidence_id,
    )
    result = BacktestResult(
        trades=[Trade(**trade) for trade in payload["trades"]],
        bar_records=TypeAdapter(list[BarRecord]).validate_python(payload["bar_records"]),
        session_id=session_id,
        initial_capital=payload["initial_capital"],
    )
    summary = PerformanceMetrics.summarize_backtest(result)
    facts = _standalone_facts(result) or {}
    days = sorted({bar.timestamp.astimezone(IST).date() for bar in result.bar_records})
    figures = dict(
        first=days[0].isoformat() if days else None,
        last=days[-1].isoformat() if days else None,
        days=len(days),
        trades=len(result.trades),
        won=summary["net_profitable_trade_count"],
        lost=summary["net_losing_trade_count"],
        returns=[trade.pnl_pct for trade in result.trades],
        profit=summary["net_realized_pnl"],
        drawdown_pct=summary["max_equity_drawdown_pct"],
        incomplete_candles=bool(facts.get("coverage", {}).get("gaps")),
    )
    _keep_summary(target, json.dumps(figures))
    return figures


def _keep_summary(target: Path, text: str) -> None:
    # A saved copy only speeds up the list, so failing to keep it is not an error.
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=target.parent, suffix=".tmp", delete=False,
        ) as draft:
            draft.write(text)
        try:
            os.replace(draft.name, target)
        finally:
            Path(draft.name).unlink(missing_ok=True)
    except OSError:
        pass


def get_saved_backtest(evidence_id: str) -> BacktestRunResponse:
    config = load_app_config()
    evidence, attempt, session_id, manifest, payload = load_saved_backtest(
        config.research_database_path, config.research_artifact_root, evidence_id,
    )
    result = BacktestResult(
        trades=[Trade(**trade) for trade in payload["trades"]],
        bar_records=TypeAdapter(list[BarRecord]).validate_python(payload["bar_records"]),
        session_id=session_id,
        initial_capital=payload["initial_capital"],
    )
    name = manifest["strategy_name"]
    return _result_response(
        result=result,
        attempt_id=attempt.attempt_id if attempt else None,
        evidence_id=evidence.evidence_id,
        evidence_status=evidence.status.value,
        strategy_id="sma_crossover" if name == "SMACrossOver" else name,
        strategy_params=manifest["strategy_params"],
        dataset_context=evidence.dataset_context,
        start=evidence.requested_range.start, end=evidence.requested_range.end,
    )


def _result_response(
    *, result: BacktestResult, attempt_id, evidence_id, evidence_status,
    strategy_id, strategy_params, dataset_context, start, end,
) -> BacktestRunResponse:

    summary = BacktestSummaryResponse.model_validate(
        PerformanceMetrics.summarize_backtest(result)
    )

    trades = []
    for trade in result.trades:
        if trade.exit_time is None:
            raise ValueError(
                "completed Backtest trade requires exit_time"
            )

        trades.append(
            BacktestTradeResponse(
                symbol=trade.symbol,
                entry_time=trade.entry_time,
                entry_price=trade.entry_price,
                exit_time=trade.exit_time,
                exit_price=trade.exit_price,
                stop_price=trade.stop_price,
                quantity=trade.quantity,
                direction=trade.direction,
                exit_reason=trade.exit_reason,
                net_pnl=trade.pnl,
                gross_pnl=trade.gross_pnl,
                transaction_cost=trade.transaction_cost,
                instrument_return_pct=trade.pnl_pct,
            )
        )

    return BacktestRunResponse(
        standalone=_standalone_facts(result),
        run_id=result.session_id,
        attempt_id=attempt_id,
        evidence_id=evidence_id,
        evidence_status=evidence_status,
        status="completed",
        symbol=dataset_context.symbol,
        timeframe=dataset_context.timeframe,
        strategy_id=strategy_id,
        strategy_params=strategy_params,
        initial_capital=result.initial_capital,
        bar_records=result.bar_records if result.initial_capital is not None else None,
        start=start,
        end=end,
        timezone=dataset_context.timezone,
        summary=summary,
        equity_curve=[
            BacktestEquityPoint(
                timestamp=timestamp,
                equity=equity,
            )
            for timestamp, equity in result.equity_curve
        ],
        trades=trades,
    )
