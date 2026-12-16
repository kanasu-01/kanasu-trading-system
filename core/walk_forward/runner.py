from typing import Type, List, Dict, Any

from core.logging.events import monitored
from core.runtime.activity import progress

from core.entities.candle import Candle
from core.strategies.base_strategy import BaseStrategy
from core.backtest.backtest_engine import BacktestEngine
from core.runtime.runtime_context import (
    RuntimeContext,
)
from core.runtime.dataset_context import (
    DatasetContext,
)
from core.walk_forward.window_generator import (
    WalkForwardWindowGenerator,
    WalkForwardWindow,
)
from core.walk_forward.optimizer import GridSearchOptimizer
from core.walk_forward.metrics import WalkForwardMetrics
from core.walk_forward.result import (
    WalkWindowResult,
    WalkForwardResult,
)

# ==========================================================
# WALK-FORWARD RUNNER
# ==========================================================


class WalkForwardRunner:
    """
    Orchestrates full walk-forward analysis.

    Coordinates:
    - window generation
    - parameter optimization
    - out-sample evaluation
    """

    def __init__(
        self,
        window_generator: WalkForwardWindowGenerator,
        optimizer: GridSearchOptimizer,
        metrics: WalkForwardMetrics,
    ):
        self.window_generator = window_generator
        self.optimizer = optimizer
        self.metrics = metrics

    # ------------------------------------------------------
    # Public API
    # ------------------------------------------------------

    @monitored("Walk-Forward Analysis", "WFA")
    def run(
        self,
        strategy_cls: Type[BaseStrategy],
        param_space: List[Dict[str, Any]],
        candles: List[Candle],
        dataset_context: DatasetContext,
        initial_capital: float,
        runtime_context: RuntimeContext,
    ) -> WalkForwardResult:

        window_results: List[WalkWindowResult] = []

        prehistory_bars = self._required_prehistory_bars(
            strategy_cls=strategy_cls,
            param_space=param_space,
        )

        for window in self.window_generator.generate(
            candles,
            prehistory_bars=prehistory_bars,
        ):
            progress("In sample", windows=len(window_results), phase="IS", bars=0, total_bars=len(window.train_bars))
            window_result = self._run_single_window(
                strategy_cls=strategy_cls,
                param_space=param_space,
                window=window,
                dataset_context=dataset_context,
                initial_capital=initial_capital,
                runtime_context=runtime_context,
            )
            window_results.append(window_result)
            progress("Window complete", windows=len(window_results))

        if not window_results:
            raise ValueError(
                "WFA requires enough candles for strategy "
                "prehistory, in-sample and out-of-sample bars"
            )

        return WalkForwardResult.from_windows(window_results)

    # ------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------

    @staticmethod
    def _required_prehistory_bars(
        *,
        strategy_cls: Type,
        param_space: List[Dict[str, Any]],
    ) -> int:
        """
        Use one common scored boundary for every candidate.
        """

        required = 0

        for params in param_space:
            strategy = strategy_cls(params=params)
            warmup_method = getattr(
                strategy,
                "warmup_bars",
                None,
            )
            warmup = (
                warmup_method()
                if callable(warmup_method)
                else 0
            )

            if (
                not isinstance(warmup, int)
                or isinstance(warmup, bool)
                or warmup < 0
            ):
                raise ValueError(
                    "strategy warmup_bars must return a "
                    "non-negative integer"
                )

            # StrategyRunner appends the current scored candle
            # before evaluating the warm-up requirement. Therefore
            # W - 1 preceding bars make the first scored candle
            # decision-eligible.
            required = max(
                required,
                max(0, warmup - 1),
            )

        return required

    def _run_single_window(
        self,
        strategy_cls: Type,
        param_space: List[Dict[str, Any]],
        window: WalkForwardWindow,
        dataset_context: DatasetContext,
        initial_capital: float,
        runtime_context: RuntimeContext,
    ) -> WalkWindowResult:

        # -----------------------------
        # 1. IN-SAMPLE OPTIMIZATION
        # -----------------------------
        optimization_result = self.optimizer.optimize(
            strategy_cls=strategy_cls,
            param_space=param_space,
            train_bars=window.train_bars,
            dataset_context=dataset_context,
            initial_capital=initial_capital,
            runtime_context=runtime_context,
            history_bars=window.train_history_bars,
        )

        # -----------------------------
        # 2. OUT-SAMPLE EVALUATION
        # -----------------------------
        progress("Out of sample", phase="OOS", bars=0, total_bars=len(window.test_bars))
        strategy = strategy_cls(params=optimization_result.best_params)
        engine = BacktestEngine(
            strategy=strategy,
            initial_capital=initial_capital,
            runtime_context=runtime_context,
            dataset_context=dataset_context,
        )

        backtest_result = engine.run(
            window.test_bars,
            history_bars=window.test_history_bars,
        )

        test_metrics = self.metrics.compute(backtest_result)

        evaluation_scores = [
            evaluation.score for evaluation in optimization_result.evaluations
        ]

        optimization_stability_score = WalkForwardMetrics.optimization_stability_score(
            evaluation_scores
        )

        return WalkWindowResult(
            window_index=window.window_index,
            best_params=optimization_result.best_params,
            backtest_result=backtest_result,
            test_metrics=test_metrics,
            trade_count=len(backtest_result.trades),
            optimization_result=optimization_result,
            optimization_stability_score=(optimization_stability_score),
        )
