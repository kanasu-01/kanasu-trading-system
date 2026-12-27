import uuid
from typing import List

from core.backtest.backtest_result import BacktestResult
from core.backtest.bar_record import BarRecorder
from core.entities.candle import Candle
from core.entities.candle_series import CandleSeries
from core.execution.pending_intent import PendingIntent
from core.execution.trade_execution_engine import TradeExecutionEngine
from core.logging.logger import get_logger
from core.runtime.activity import observer, progress
from core.runtime.dataset_context import (
    DatasetContext,
)
from core.runtime.runtime_context import (
    RuntimeContext,
)
from core.strategies.base_strategy import BaseStrategy
from core.strategies.strategy_runner import StrategyRunner


class BacktestEngine:
    """
    Runs a candle-by-candle backtest and records bar-level strategy decisions.
    Strategy-agnostic by design.
    """

    def __init__(
        self,
        strategy: BaseStrategy,
        initial_capital: float,
        runtime_context: RuntimeContext,
        dataset_context: DatasetContext,
    ):
        self.strategy = strategy
        self.runtime_context = runtime_context
        self.dataset_context = dataset_context
        self.logger = get_logger(__name__)
        self.initial_capital = initial_capital
        self._started = False
        self._initialize_account()

    def _initialize_account(self) -> None:
        self.session_id = str(uuid.uuid4())[:8]
        self.runner = StrategyRunner(self.strategy)

        self.bar_recorder = BarRecorder()

        self.execution_engine = TradeExecutionEngine(
            strategy=self.strategy,
            account_capital=self.initial_capital,
            session_id=self.session_id,
            runtime_context=self.runtime_context,
            risk_per_trade_pct=self.runtime_context.risk_per_trade_pct,
            economic_policy=self.runtime_context.economic_policy,
        )

    # -------------------------------------------------
    # Internal engine (used by both batch & stream)
    # -------------------------------------------------

    def _run_internal(
        self,
        candles,
        *,
        history_bars=None,
    ) -> BacktestResult:
        if self._started:
            self._initialize_account()
        self._started = True
        self.logger.info(
            f"BACKTEST STARTED | "
            f"Session={self.session_id} | "
            f"Strategy={self.strategy.name}"
        )
        series = CandleSeries()
        book = self.execution_engine.orders
        if book:
            if self.dataset_context.timeframe != self.strategy.resolution:
                raise ValueError("Verify execution interval")
            if not hasattr(candles, "__len__"):
                candles = list(candles)
        fills = []

        self.runner.start(series)
        if history_bars is None:
            for primary in getattr(self.strategy, "prepared_backtest_history", ()):
                series.append(primary)
        for history in history_bars or []:
            primary = self.strategy.completed(history) if book else history
            if primary:
                series.append(primary)
        pending_intent = None

        monitor = observer.get()
        total = len(candles) if monitor and hasattr(candles, "__len__") else None
        for index, candle in enumerate(candles):
            if monitor and index % 64 == 0:
                progress("Simulating", bars=index, total_bars=total)

            try:

                feedback_events = self.execution_engine.process_backtest_candle(
                    pending_signal=(pending_intent.signal if pending_intent else None),
                    decision_close=(
                        pending_intent.decision_close if pending_intent else None
                    ),
                    rejection_midpoint=(
                        pending_intent.rejection_midpoint if pending_intent else None
                    ),
                    candle=candle,
                    execution_index=len(series),
                    final=bool(book and index == len(candles) - 1),
                    symbol=self.dataset_context.symbol,
                )
                self.runner.deliver_execution_feedback(feedback_events)
                self.execution_engine.mark_open_position_to_market(
                    symbol=self.dataset_context.symbol,
                    price=candle.close,
                )

                primary = candle
                if book:
                    fills.extend(self.execution_engine.executions)
                    primary = self.strategy.completed(candle)
                    self.strategy.debug = {}
                    if not primary:
                        book.observe_protection(candle, self.dataset_context.symbol)
                if book and primary:
                    self.strategy.prepare_observation(
                        primary.timestamp,
                        self.execution_engine.portfolio_manager.snapshot(),
                        self.initial_capital,
                        fills,
                        self.execution_engine.portfolio_manager.position_book.get_position(
                            self.dataset_context.symbol
                        ),
                    )
                    fills.clear()
                signal = self.runner.on_new_candle(primary) if primary else None
                if book:
                    if primary:
                        book.submit(signal, primary, self.dataset_context.symbol)
                    s = self.strategy
                    at = min(candle.timestamp + s.observation_step, book.session.end)
                    if at == book.session.end:
                        book.expire(at, "Session ended")
                    if index == len(candles) - 1:
                        book.outstanding(at)
                        book.cancel_all(at, "End of evaluation")
                    s.debug.update(
                        orders=book.events,
                        reserved=s.reserved,
                        execution_interval=s.resolution,
                        primary_interval=s.rules.interval,
                        confirmation="Beyond" if book.beyond else "Touch",
                        sufficient_liquidity=True,
                    )
                    if s.defer_fill_terms and index == 0:
                        # Saved with the result so reopening shows the same coverage.
                        s.debug["standalone"] = {"before_fees": True, "coverage": s.coverage or {}}
                    if s.charge_profile or s.defer_fill_terms:
                        account = self.execution_engine.portfolio_manager.snapshot()
                        if s.charge_profile:
                            s.debug["charge_mode"] = s.charge_profile.mode
                        s.debug.update(
                            delivery_status=s.delivery_status(at)
                            if s.rules.style == "Positional" and account.position_size
                            else None,
                            outstanding_proceeds=s.unsettled(at),
                            available_funds=account.cash - s.reserved - s.unsettled(at),
                            financial_time=at.isoformat(),
                        )
                    book.events = []

                pending_intent = (
                    PendingIntent(
                        signal=signal,
                        decision_timestamp=candle.timestamp,
                        decision_close=candle.close,
                        rejection_midpoint=getattr(
                            self.strategy,
                            "rejection_midpoint",
                            None,
                        ),
                    )
                    if signal is not None
                    else None
                )

                state = self.execution_engine.portfolio_manager.snapshot()

                position = self.execution_engine.get_runtime_position(self.dataset_context.symbol)
                self.bar_recorder.record(
                    candle=candle,
                    strategy=self.strategy,
                    signal=(signal.value if signal is not None else None),
                    executions=self.execution_engine.executions,
                    state=state,
                    initial_capital=self.initial_capital,
                    position=position,
                    open_charges=position.entry_transaction_cost if position else 0.0,
                )

            except Exception:

                self.logger.exception(
                    f"Backtest runtime failure " f"at candle: " f"{candle.timestamp}"
                )

                raise

        if monitor:
            progress("Validating", bars=len(self.bar_recorder.records), total_bars=total)
        trades = self.execution_engine.completed_trades

        self.logger.info(
            f"BACKTEST COMPLETED | "
            f"Session={self.session_id} | "
            f"Strategy={self.strategy.name} | "
            f"Trades={len(trades)}"
        )

        return BacktestResult(
            trades=trades,
            bar_records=self.bar_recorder.records,
            session_id=self.session_id,
            initial_capital=self.initial_capital,
        )

    # -------------------------------------------------
    # Public APIs
    # -------------------------------------------------

    def run(
        self,
        candles: List[Candle],
        *,
        history_bars=None,
    ) -> BacktestResult:
        """
        Backward-compatible bulk backtest method.

        history_bars preload historical candle context without
        invoking strategy callbacks, execution, portfolio mutation
        or result recording.
        """
        return self._run_internal(
            candles,
            history_bars=history_bars,
        )

    def run_stream(self, candle_stream) -> BacktestResult:
        """
        Stream-based backtest method.
        """
        return self._run_internal(candle_stream)
