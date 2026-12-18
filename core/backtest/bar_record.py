from typing import List, Dict, Any, Optional
from copy import deepcopy
from dataclasses import dataclass
from decimal import Decimal
from datetime import datetime

from core.entities.candle import Candle
from core.entities.position import Position
from core.logging.logger import get_logger
from core.execution.execution_feedback import ConfirmedExecution
from core.portfolio.portfolio_manager import PortfolioState


@dataclass(frozen=True)
class FinancialSnapshot:
    """Cumulative account and closed-trade facts as of the recorded close."""

    initial_capital: float
    position_value: float
    gross_realized_pnl: float
    net_realized_pnl: float
    gross_unrealized_pnl: float
    unrealized_pnl: float  # portfolio convention, net of open entry charges
    open_position_charges: float
    total_incurred_charges: float
    account_pnl: float
    account_return_pct: float
    completed_trade_count: int
    net_profitable_trade_count: int
    net_losing_trade_count: int
    net_breakeven_trade_count: int
    net_profitable_trade_rate_pct: float | None
    mean_net_pnl_per_completed_trade: float | None


# ==========================================================
# BAR RECORD (STRATEGY-AGNOSTIC)
# ==========================================================


@dataclass
class BarRecord:
    # -------- Market data --------
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float

    # -------- Strategy outputs --------
    strategy: str
    state: Optional[str]
    signal: Optional[str]
    execution_event: Optional[str]

    execution_price: Optional[float]

    execution_quantity: Optional[int]

    # -------- Generic decision snapshot --------
    decision_snapshot: Dict[str, Any]

    # -------- Close-marked portfolio state --------
    equity: float
    cash: float
    position_size: float
    drawdown: float
    # None denotes legacy evidence. An empty tuple means no confirmed fills.
    executions: tuple[ConfirmedExecution, ...] | None = None
    financials: FinancialSnapshot | None = None


# ==========================================================
# BAR RECORDER
# ==========================================================


class BarRecorder:
    """
    Records bar-by-bar strategy evaluation.
    Works with ALL strategies (SMA, PivotBoss, future).
    """

    def __init__(self):
        self.records: List[BarRecord] = []
        self.logger = get_logger(__name__)

        self._charges = Decimal(0)
        self._wins = self._losses = self._breakeven = 0

    def _financials(
        self, state: PortfolioState, executions: tuple[ConfirmedExecution, ...],
        initial_capital: float, open_charges: float,
    ) -> FinancialSnapshot:
        for fill in executions:
            self._charges += Decimal(str(fill.charges.total_cost))
            if fill.net_pnl is not None:
                self._wins += fill.net_pnl > 0
                self._losses += fill.net_pnl < 0
                self._breakeven += fill.net_pnl == 0

        count = self._wins + self._losses + self._breakeven
        closed_cost = float(self._charges - Decimal(str(open_charges)))
        return FinancialSnapshot(
            initial_capital=initial_capital,
            position_value=state.position_value,
            gross_realized_pnl=state.realized_pnl + closed_cost,
            net_realized_pnl=state.realized_pnl,
            gross_unrealized_pnl=state.unrealized_pnl + open_charges,
            unrealized_pnl=state.unrealized_pnl,
            open_position_charges=open_charges,
            total_incurred_charges=float(self._charges),
            account_pnl=state.total_pnl,
            account_return_pct=state.total_pnl / initial_capital * 100,
            completed_trade_count=count,
            net_profitable_trade_count=self._wins,
            net_losing_trade_count=self._losses,
            net_breakeven_trade_count=self._breakeven,
            net_profitable_trade_rate_pct=self._wins / count * 100 if count else None,
            mean_net_pnl_per_completed_trade=state.realized_pnl / count if count else None,
        )

    def record(
        self,
        candle: Candle,
        strategy,
        signal: Optional[str],
        executions: tuple[ConfirmedExecution, ...],
        state: PortfolioState,
        initial_capital: float,
        open_charges: float,
        position: Position | None = None,
    ) -> None:
        """
        Record a single bar evaluation.
        """

        # Fetch strategy debug / decision snapshot (if available)
        snapshot: Dict[str, Any] = {}
        if hasattr(strategy, "get_debug_state"):
            try:
                snapshot = deepcopy(strategy.get_debug_state() or {})
            except Exception as e:

                self.logger.exception("Failed to fetch strategy debug snapshot")

                snapshot = {}

        # Capture only levels already known at this observation. Reopening an
        # older run never requires inferring a stop from a later exit.
        if position and getattr(strategy, "record_position_levels", False):
            snapshot.update(entry_price=position.entry_price, stop_price=position.stop_price)

        # Extract state safely (PivotBoss has state enum, SMA may not)
        state_value: Optional[str] = None
        if hasattr(strategy, "state"):
            try:
                state_value = (
                    strategy.state.value
                    if hasattr(strategy.state, "value")
                    else str(strategy.state)
                )
            except Exception as e:

                self.logger.exception("Failed to extract strategy state")

                state_value = None

        last = executions[-1] if executions else None
        self.records.append(
            BarRecord(
                timestamp=candle.timestamp,
                open=candle.open,
                high=candle.high,
                low=candle.low,
                close=candle.close,
                volume=candle.volume,
                strategy=strategy.name,
                state=state_value,
                signal=signal,
                execution_event=last.event if last else None,
                execution_price=last.price if last else None,
                execution_quantity=last.quantity if last else None,
                executions=executions,
                financials=self._financials(state, executions, initial_capital, open_charges),
                decision_snapshot=snapshot,
                equity=state.equity,
                cash=state.cash,
                position_size=state.position_size,
                drawdown=state.drawdown,
            )
        )
