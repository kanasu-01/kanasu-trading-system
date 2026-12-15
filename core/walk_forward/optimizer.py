from math import isfinite
from typing import Dict, List, Type, Any

from core.backtest.backtest_engine import BacktestEngine
from core.runtime.runtime_context import (
    RuntimeContext,
)
from core.runtime.dataset_context import (
    DatasetContext,
)
from core.backtest.performance_metrics import PerformanceMetrics
from core.strategies.base_strategy import BaseStrategy
from core.entities.candle import Candle

from core.walk_forward.optimization_result import (
    OptimizationResult,
    OptimizationEvaluation,
)

# ==========================================================
# GRID SEARCH OPTIMIZER
# ==========================================================


class GridSearchOptimizer:
    """
    Simple grid-search optimizer for walk-forward analysis.

    Strategy-agnostic.
    Deterministic.
    """

    def optimize(
        self,
        strategy_cls: Type,
        param_space: List[Dict[str, Any]],
        train_bars: List[Candle],
        dataset_context: DatasetContext,
        initial_capital: float,
        runtime_context: RuntimeContext,
        history_bars: List[Candle] | None = None,
    ) -> OptimizationResult:
        """
        Returns the best parameter set based on in-sample performance.
        """

        if not param_space:
            raise ValueError("param_space cannot be empty")

        best_params: Dict[str, Any] | None = None
        best_score: float = float("-inf")
        evaluations: List[OptimizationEvaluation] = []

        for params in param_space:
            # --------------------------------------------------
            # Instantiate fresh strategy & engine (MANDATORY)
            # --------------------------------------------------
            strategy = strategy_cls(params=params)
            self._validate_candidate_parameters(
                strategy=strategy,
                params=params,
            )

            engine = BacktestEngine(
                strategy=strategy,
                initial_capital=initial_capital,
                runtime_context=runtime_context,
                dataset_context=dataset_context,
            )

            backtest_result = engine.run(
                train_bars,
                history_bars=history_bars,
            )

            metrics = PerformanceMetrics.summarize_backtest(
                backtest_result
            )

            score = self._score(metrics)
            evaluations.append(
                OptimizationEvaluation(
                    params=params,
                    score=score,
                    metrics=metrics,
                    backtest_result=backtest_result,
                )
            )

            if score > best_score:
                best_score = score
                best_params = params

        if best_params is None:
            raise RuntimeError("Optimizer failed to find valid parameters")

        return OptimizationResult(
            best_params=best_params,
            best_score=best_score,
            evaluations=evaluations,
        )

    @staticmethod
    def _validate_candidate_parameters(
        *,
        strategy,
        params: Dict[str, Any],
    ) -> None:
        """
        Require optimization evidence to describe what ran.
        """

        effective = strategy.research_parameters()

        if not isinstance(effective, dict):
            raise ValueError(
                "strategy research_parameters() must return a dict"
            )

        ineffective_keys = sorted(
            key
            for key in params
            if key not in effective
        )

        if ineffective_keys:
            raise ValueError(
                "WFA candidate parameters are not effective "
                "strategy parameters: "
                + ", ".join(ineffective_keys)
            )

        missing_keys = sorted(
            key
            for key in effective
            if key not in params
        )

        if missing_keys:
            raise ValueError(
                "WFA candidate parameters omit effective "
                "strategy parameters: "
                + ", ".join(missing_keys)
            )

        mismatched_keys = sorted(
            key
            for key, value in params.items()
            if effective[key] != value
        )

        if mismatched_keys:
            raise ValueError(
                "WFA candidate parameters do not match "
                "resolved effective values: "
                + ", ".join(mismatched_keys)
            )

    # ------------------------------------------------------
    # Scoring logic (simple & transparent)
    # ------------------------------------------------------

    @staticmethod
    def _score(metrics: Dict[str, Any]) -> float:
        """
        Prefer higher account return with lower equity drawdown.
        """

        try:
            account_return = float(
                metrics["account_return_pct"]
            )
            max_drawdown = float(
                metrics["max_equity_drawdown_pct"]
            )
        except KeyError as exc:
            raise ValueError(
                f"optimizer scoring metric missing: {exc.args[0]}"
            ) from exc
        except (TypeError, ValueError) as exc:
            raise ValueError(
                "optimizer scoring metrics must be finite numbers"
            ) from exc

        if (
            not isfinite(account_return)
            or not isfinite(max_drawdown)
        ):
            raise ValueError(
                "optimizer scoring metrics must be finite numbers"
            )

        if max_drawdown < 0:
            raise ValueError(
                "optimizer equity drawdown must be non-negative"
            )

        try:
            score = account_return - (0.5 * max_drawdown)
        except OverflowError as exc:
            raise ValueError(
                "optimizer score must be finite"
            ) from exc

        if not isfinite(score):
            raise ValueError(
                "optimizer score must be finite"
            )

        return score
