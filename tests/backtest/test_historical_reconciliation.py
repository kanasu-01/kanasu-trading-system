from copy import deepcopy
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from core.backtest.backtest_engine import BacktestEngine
from core.backtest.performance_metrics import PerformanceMetrics
from core.config.execution_config import ExecutionConfig
from core.entities.candle import Candle
from core.execution.brokerage_model import BrokerageModel
from core.research.reproducibility import (
    decode_stable_backtest_result_bytes, stable_backtest_result_bytes,
    validate_stable_backtest_result_payload,
)
from core.runtime.dataset_context import DatasetContext
from core.runtime.runtime_context import RuntimeContext
from core.strategies.base_strategy import BaseStrategy
from core.strategies.signal import SignalType


class Script(BaseStrategy):
    def __init__(self, actions):
        super().__init__("fixture")
        self.actions = actions

    def reset(self):
        self.debug = {}

    def on_new_candle(self, series):
        self.debug["step"] = len(series)
        return self.actions.get(len(series))

    def get_debug_state(self):
        return self.debug


def engine(actions, *, capital=10000, charges=True, slippage=False):
    return BacktestEngine(
        Script(actions), capital,
        RuntimeContext(execution_config=ExecutionConfig(
            brokerage_enabled=charges, slippage_enabled=slippage,
        )),
        DatasetContext("TEST", "15m", "Asia/Kolkata"),
    )


def bar(index, price=100, low=None, close=None):
    return Candle(
        datetime(2026, 1, 5, tzinfo=timezone.utc) + timedelta(minutes=index * 15),
        price, max(price, close or price), low or min(price, close or price),
        close or price, 1000,
    )


@pytest.mark.parametrize("price, gross, charges, net, counts", [
    (110, 200, 3.36, 196.64, (1, 0, 0)),
    (99, -20, 3.18, -23.18, (0, 1, 0)),
    (100, 0, 0, 0, (0, 0, 1)),
])
def test_twenty_share_round_trip(tmp_path, monkeypatch, price, gross, charges, net, counts):
    monkeypatch.chdir(tmp_path)
    run = engine({1: SignalType.BUY, 2: SignalType.SELL}, charges=bool(charges))
    result = run.run([bar(0), bar(1, close=103), bar(2, price, close=120)])
    trade, = result.trades
    # 20% of 10,000 at 100. Exit uses the next open even though the close is 120.
    assert (trade.entry_price, trade.exit_price, trade.quantity) == (100, price, 20)
    assert trade.gross_pnl == gross
    assert trade.pnl == pytest.approx(net)
    final = result.bar_records[-1]
    facts = final.financials
    assert facts.total_incurred_charges == charges
    assert facts.net_realized_pnl == pytest.approx(net)
    assert (facts.net_profitable_trade_count, facts.net_losing_trade_count,
            facts.net_breakeven_trade_count) == counts
    assert final.cash == final.equity == pytest.approx(10000 + net)
    assert facts.account_return_pct == pytest.approx(net / 100)
    assert [r.decision_snapshot["step"] for r in result.bar_records] == [1, 2, 3]
    assert PerformanceMetrics.summarize_backtest(result)["account_pnl"] == pytest.approx(net)


def test_signal_without_fill_and_no_trade(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for actions in ({}, {1: SignalType.BUY}, {2: SignalType.BUY}):
        # A gap to 90 makes the prior stop (98) ineligible. A terminal
        # signal has no subsequent observation on which to execute.
        result = engine(actions).run([bar(0), bar(1, 90)])
        assert not result.trades
        for record in result.bar_records:
            assert record.executions == ()
            assert record.financials.completed_trade_count == 0
            assert record.financials.total_incurred_charges == 0
            assert record.cash == record.equity == 10000


def test_stop_reentry_and_independent_accounts(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    run = engine({1: SignalType.BUY, 2: SignalType.BUY}, slippage=True)
    result = run.run([bar(0), bar(1, low=97), bar(2, close=105)])
    stop = result.bar_records[1]
    # 19 shares. 100 * 1.0005 = 100.05, 98 * .9995 = 97.951.
    # Debits round to 1.52 and 1.49. The new entry costs another 1.52.
    buy, exit_fill = stop.executions
    assert (buy.event, exit_fill.event) == ("BUY", "STOP_EXIT")
    assert buy.quantity == exit_fill.quantity == 19
    assert buy.price == pytest.approx(100.05)
    assert exit_fill.price == pytest.approx(97.951)
    assert exit_fill.reference_price == 98
    assert exit_fill.net_pnl == pytest.approx(-42.891)
    assert stop.cash == pytest.approx(9957.109)
    last = result.bar_records[-1]
    assert last.position_size == 19
    assert last.cash == pytest.approx(8054.639)
    assert last.equity == pytest.approx(10049.639)
    assert last.financials.position_value == 1995
    assert last.financials.gross_unrealized_pnl == pytest.approx(94.05)
    assert last.financials.unrealized_pnl == pytest.approx(92.53)
    assert last.financials.open_position_charges == 1.52
    assert last.financials.total_incurred_charges == 4.53
    assert last.financials.account_return_pct == pytest.approx(0.49639)
    assert last.financials.completed_trade_count == 1
    assert run.execution_engine.portfolio_manager.snapshot().equity == last.equity

    retry = run.run_stream([bar(0)])
    other = engine({}, capital=7654).run([bar(0)])
    assert retry.session_id != result.session_id
    assert retry.bar_records[0].cash == 10000
    assert retry.bar_records[0].financials.total_incurred_charges == 0
    assert other.bar_records[0].equity == 7654
    assert len(result.trades) == 1
    assert len(result.bar_records) == 3


@pytest.mark.parametrize("turnover, expected", [
    (7, (0, .01, .01)), (17, (.01, 0, .01)), (100000, (20, 50, 70)),
])
def test_charge_allocation_preserves_debit(turnover, expected):
    charges = BrokerageModel().calculate(turnover)
    assert (charges.brokerage, charges.taxes, charges.total_cost) == expected
    assert Decimal(str(charges.brokerage)) + Decimal(str(charges.taxes)) == Decimal(str(charges.total_cost))


def test_reject_conflicting_financial_evidence(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = engine({1: SignalType.BUY}).run([bar(0), bar(1, low=97)])
    good = decode_stable_backtest_result_bytes(stable_backtest_result_bytes(result))
    for change in ("missing", "reverse", "item", "total", "stats", "net"):
        payload = deepcopy(good)
        record = payload["bar_records"][1]
        fills = record["executions"]
        if change == "missing":
            record["executions"] = fills[1:]
        elif change == "reverse":
            record["executions"] = fills[::-1]
        elif change == "item":
            fills[0]["charges"]["taxes"] += 0.01
        elif change == "total":
            record["financials"]["total_incurred_charges"] = 0
        elif change == "stats":
            record["financials"]["net_profitable_trade_count"] = 1
        else:
            fills[-1]["net_pnl"] = 1
        with pytest.raises(ValueError):
            validate_stable_backtest_result_payload(payload)


def test_open_cost_without_a_completed_trade_is_reported_and_exported(tmp_path, monkeypatch, capsys):
    import json
    from core.backtest.backtest_runner import print_performance_summary
    from core.backtest.exporters.bar_record_adapter import bar_records_to_dicts

    monkeypatch.chdir(tmp_path)
    result = engine({1: SignalType.BUY}).run([bar(0), bar(1)])
    assert result.trades == []
    last = result.bar_records[-1]
    assert last.cash == pytest.approx(7998.40)
    assert last.equity == pytest.approx(9998.40)
    assert last.financials.gross_unrealized_pnl == pytest.approx(0, abs=1e-9)
    assert last.financials.unrealized_pnl == pytest.approx(-1.60)
    assert last.financials.net_realized_pnl == 0
    assert last.financials.total_incurred_charges == 1.60
    assert last.financials.completed_trade_count == 0
    assert last.financials.net_profitable_trade_rate_pct is None
    print_performance_summary(result)
    assert "total_incurred_charges: 1.60" in capsys.readouterr().out
    row = bar_records_to_dicts(result.bar_records)[-1]
    assert json.loads(row["financials"])["open_position_charges"] == 1.60
    assert json.loads(row["executions"])[0]["charges"]["total_cost"] == 1.60
