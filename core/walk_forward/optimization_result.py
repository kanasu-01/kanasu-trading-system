from dataclasses import dataclass, field

from core.backtest.backtest_result import BacktestResult
from typing import List, Dict, Any


@dataclass(frozen=True)
class OptimizationEvaluation:
    """
    Single parameter evaluation result.
    """

    params: Dict[str, Any]
    score: float
    metrics: Dict[str, Any]
    backtest_result: BacktestResult | None = field(default=None, compare=False, repr=False)


@dataclass(frozen=True)
class OptimizationResult:
    """
    Canonical optimization result.

    Preserves optimization lineage for:
    - transparency
    - robustness analysis
    - parameter stability analysis
    - future research tooling
    """

    best_params: Dict[str, Any]
    best_score: float

    # All evaluated parameter results
    evaluations: List[OptimizationEvaluation]
