"""Owner workflows and independent examples for the common simulated order book."""

from dataclasses import replace
from datetime import timedelta
from decimal import Decimal

import pytest

from core.backtest.backtest_engine import BacktestEngine
from core.config.execution_config import ExecutionConfig
from core.entities.candle import Candle
from core.execution.instructions import ExecutionSettings, Instruction, Slippage
from core.execution.order import WorkingOrder
from core.market_data.live_market_update import LiveMarketUpdate
from core.portfolio.financial_records import Account
from core.portfolio.paper_records import PaperChange, PaperFinancialStore
from core.research.financial_history import historical_journal
from core.research.reproducibility import (
    stable_backtest_result_payload,
    validate_stable_backtest_result_payload,
)
from core.runtime.dataset_context import DatasetContext
from core.runtime.paper_candle_processor import PaperCandleProcessor
from core.runtime.runtime_context import RuntimeContext
from core.strategies.saved_strategy import Blocked, SavedStrategy
from tests import test_backup
from tests.market_reference import START
from tests.portfolio.test_financial_records import OPEN, A, B, fill
from tests.strategies.test_saved_strategy import bars, bind, market, prior, run

backup = test_backup.env
zero = Slippage(unit="Zero", amount=0)
tick = Decimal("0.05")


def configured(backup, **settings):
    b = bind(backup)
    return b.model_copy(
        update={
            "selection": b.selection.model_copy(
                update={
                    "execution": ExecutionSettings(entry=zero, exit=zero, **settings)
                }
            )
        }
    )


def history(result):
    return [
        event for row in result.bar_records for event in row.decision_snapshot["orders"]
    ]


@pytest.mark.parametrize(
    "buy,at,expected",
    [
        (True, 100, None),
        (True, 99.95, 99.95),
        (False, 100, None),
        (False, 100.05, 100.05),
    ],
)
def test_confirmation(buy, at, expected):
    order = WorkingOrder("1", "Entry", buy, Instruction(kind="L", limit=100), 20, "1")
    ref, _, _ = order.match(at, tick, True)
    assert (float(ref) if ref else None) == expected
    assert order.match(100, tick, False)[0] == 100
    assert (
        Slippage(unit="Points", amount=1).price(
            Decimal(str(at)), buy, tick, Decimal(100)
        )
        == 100
    )


@pytest.mark.parametrize(
    "kind,n,price",
    [
        ("Percent", 1, 103.05),
        ("Points", 0.1, 102.1),
        ("Ticks", 2, 102.1),
        ("Zero", 0, 102),
    ],
)
def test_adverse_prices(kind, n, price):
    model = Slippage(unit=kind, amount=n)
    assert model.price(Decimal(102), True, tick, None) == price
    assert model.price(Decimal(102), False, tick, None) == pytest.approx(204 - price)


def test_stop_limit_persists_and_reconciles(backup):
    b = bind(backup)
    b.definition.rules["long"]["protectionOrder"] = {"kind": "SL", "offset": 10}
    result = run(
        b, bars(*prior, (103, 104, 102, 103), (96, 97, 95, 96), (97.55, 98, 97, 98))
    )
    events = history(result)
    assert [e["status"] for e in events if e["purpose"] == "Stop"] == [
        "Requested",
        "Active",
        "Triggered",
        "Filled",
    ]
    assert result.trades[0].exit_price == 97.55
    assert {e["purpose"] for e in events if e["status"] == "Cancelled"} == {
        "Target",
        "Exit",
    }
    assert result.bar_records[-2].position_size == 3
    payload = stable_backtest_result_payload(result)
    account = Account(1, "BACKTEST", "trial")
    journal = historical_journal(account, payload, "Morning", "1", "ABC")
    assert journal.entries[-1].cash == pytest.approx(100000 - 3 * 5.45)
    assert journal.entries[1].reserved == 303
    assert journal.entries[1].timestamp == START + timedelta(minutes=10)
    last = payload["bar_records"][-1]["decision_snapshot"]["orders"]
    for status in ("Active", "Filled"):
        altered = next(e for e in last if e["status"] == status)
        original = altered.copy()
        altered["price"] = 5
        with pytest.raises(ValueError):
            historical_journal(account, payload, "Morning", "1", "ABC")
        altered.clear()
        altered.update(original)


@pytest.mark.parametrize("validity,expected", [("DAY", True), ("IOC", False)])
def test_limit_lifetime_and_zero_volume(backup, validity, expected):
    b = bind(backup)
    b.definition.rules["long"]["entryOrder"] = {
        "kind": "L",
        "limit": 100,
        "validity": validity,
    }
    data = bars(*prior, (101, 102, 100, 101), (99, 100, 98, 100))
    data[-1] = replace(data[-1], volume=0)
    result = run(b, data)
    assert result.bar_records[-1].position_size == (3 if expected else 0)
    assert result.bar_records[-1].decision_snapshot["reserved"] == 0
    assert result.bar_records[1].decision_snapshot["reserved"] == 300


def test_unknown_entry_sequence_is_blocked(backup):
    b = bind(backup)
    b.definition.rules["long"]["entryOrder"] = {"kind": "L", "limit": 100}
    with pytest.raises(Blocked, match="same-candle"):
        run(b, bars(*prior, (103, 114, 99, 102)))


def test_finer_execution_does_not_move_decision(backup):
    b = configured(backup, resolution="1m")
    s = SavedStrategy(b, dict(market(), interval="1m"))
    runtime = RuntimeContext(execution_config=ExecutionConfig(brokerage_enabled=False))
    engine = BacktestEngine(
        s, 100000, runtime, DatasetContext("ABC", "1m", "Asia/Kolkata")
    )
    data = [
        Candle(START + timedelta(minutes=i), p, p, p, p, 0)
        for i, p in enumerate([100] * 5 + [101] * 5 + [102, 94, 104])
    ]
    result = engine.run(data)
    assert [i for i, row in enumerate(result.bar_records) if row.signal] == [9]
    assert result.trades[0].entry_time == data[10].timestamp
    assert result.trades[0].exit_time == data[11].timestamp
    assert result.bar_records[-1].equity == 99976
    assert engine.run(data).bar_records == result.bar_records


def test_end_liquidation(backup):
    b = configured(backup, liquidate=True)
    result = run(b, bars(*prior, (102, 104, 101, 103), (104, 106, 102, 105)))
    assert result.bar_records[-1].equity == 100006
    assert any(
        e["status"] == "Filled" and e["reason"] == "End of Backtest"
        for e in history(result)
    )


def test_invalid_terms(backup):
    b = bind(backup)
    for terms in [
        {"kind": "SL", "trigger": 100, "limit": 99},
        {"validity": "GTC"},
        {"kind": "MKT", "trigger": 99},
    ]:
        b.definition.rules["long"]["entryOrder"] = terms
        with pytest.raises(ValueError):
            SavedStrategy(b, market())


def test_same_symbol_independent_lots_and_rollback(tmp_path):
    ledger = PaperFinancialStore(tmp_path / "research", owner_id=1)
    ledger.initialize(replace(OPEN, amount=2000))
    beta = replace(B, symbol=A.symbol)
    first = fill()
    second = fill("second", beta, price=110)
    with pytest.raises(ValueError):
        ledger.append_batch([first, second], (0, 0))
    assert not ledger.current().holdings
    for _ in range(2):
        ledger.append_batch([first, second], (1996, 946))
    closed = ledger.append(fill("close", A, "SELL", 100, -4))
    assert len(closed.holdings) == 1 and closed.holdings[0].allocation == beta


def test_quotes_recovery_and_isolated_restore(backup):
    b = bind(backup)
    store = PaperFinancialStore("research.sqlite3", owner_id=1)
    account = Account(1, "PAPER", "period")
    store.initialize(PaperChange(account, "opening", START, "OPEN", amount=10000.0))
    s = SavedStrategy(b, market())
    processor = PaperCandleProcessor(
        strategy=s,
        runtime_context=RuntimeContext(
            execution_config=ExecutionConfig(
                slippage_enabled=False, brokerage_enabled=False
            )
        ),
        dataset_context=DatasetContext("ABC", "5m", "Asia/Kolkata"),
        initial_capital=s.connect_account(store, START),
        session_id="session",
    )
    for c in bars(*prior):
        processor.on_live_completed_candle(c)
    assert store.current().available == 9697
    at = START + timedelta(minutes=10)
    first = LiveMarketUpdate(at, 101, 10, 1, 100, 102)
    processor.on_live_market_update(first, True)
    processor.on_live_market_update(first, True)
    assert store.current().holdings[0].entry_price == 102
    processor.on_live_market_update(LiveMarketUpdate(at, 96, 11, 2, 95, 97), False)
    state = store.current()
    assert state.available == 9979
    assert [e["source"] for e in state.orders if e["status"] == "Filled"] == [
        "Ask",
        "Bid",
    ]

    def inspect(paths):
        restored = PaperFinancialStore("unused", owner_id=1)
        restored.path = paths["paper_ledger"].absolute()
        assert restored.current() == state

    backup.service.verify(backup.service.create()["id"], inspect=inspect)


def test_partial_feedback_does_not_duplicate():
    order = WorkingOrder("entry", "Entry", True, Instruction(), 10, "entry")
    assert order.confirm("first", 100, 6)
    assert not order.confirm("first", 100, 6)
    assert order.remaining == 4
    with pytest.raises(ValueError):
        order.confirm("bad", 101, 5)
    assert order.confirm("final", 105, 4)
    assert order.average == 102 and order.remaining == 0


def test_partial_costs_protection_and_realized_balances():
    from core.execution.brokerage_model import BrokerageModel
    from core.portfolio.financial_records import Journal
    from tests.portfolio.test_financial_records import TIME

    debit = BrokerageModel(brokerage_rate=0.01, brokerage_cap=2, tax_rate=0).calculate
    journal = Journal(A.account, TIME, 10000)
    entry = WorkingOrder("buy", "Entry", True, Instruction(), 10, A.trade_id)
    journal.reserve(TIME, "buy", A, 1100)
    exit_order = WorkingOrder("sell", "Exit", False, Instruction(), 0, A.trade_id)
    stop = WorkingOrder(
        "stop", "Stop", False, Instruction(kind="SL-M", trigger=95), 0, A.trade_id
    )
    for _ in range(2):
        journal.confirm_part(entry, A, "first", TIME, 100, 6, debit, (stop, exit_order))
    assert journal.reserved == 440 and journal.history().available == 8958
    assert stop.remaining == exit_order.remaining == 6
    journal.confirm_part(entry, A, "second", TIME, 105, 4, debit, (stop, exit_order))
    assert journal.history().holdings[0].entry_price == 102
    assert not journal.reserved and journal.history().available == 8978
    journal.confirm_part(exit_order, A, "sale", TIME, 110, 3, debit, (stop,))
    assert (
        journal.history().holdings[0].quantity == stop.remaining == 7
        and not journal.completed
    )
    assert journal.history().realized_pnl == pytest.approx(21.4)
    journal.confirm_part(exit_order, A, "last", TIME, 100, 7, debit, (stop,))
    assert not journal.history().holdings and not stop.remaining
    assert journal.completed == {A.trade_id} and journal.history().available == 10006
    assert [row.amount for row in journal.entries if row.kind == "CHARGE"] == [-2, -2]


def test_supplied_exchange_restrictions_and_no_rollover():
    from tests.market_reference import example

    call = example().listing("Call1-100", START)
    physical = call.model_copy(update={"settlement": "Physical"})
    order = WorkingOrder("1", "Entry", True, Instruction(kind="L", limit=100), 25, "1")
    with pytest.raises(ValueError, match="different contract"):
        order.validate_listing(call, "Call1-110", START)
    with pytest.raises(ValueError, match="price band"):
        order.validate_listing(call, call.id, START, band=(90, 99))
    with pytest.raises(ValueError, match="earlier compulsory exit"):
        order.validate_listing(physical, call.id, START)
    assert order.validate_listing(physical, call.id, START, pre_expiry=START)
    with pytest.raises(ValueError, match="physical obligation"):
        order.validate_listing(physical, call.id, physical.cutoff)
    with pytest.raises(ValueError, match="cash settlement"):
        order.validate_listing(call, call.id, call.cutoff)
    with pytest.raises(ValueError, match="lot size"):
        replace(order, quantity=10).validate_listing(call, call.id, START)


@pytest.mark.parametrize("buy", [True, False])
def test_trigger_then_trade_in_both_directions(buy):
    for kind in ("SL", "SL-M"):
        limit = 100 if kind == "SL" else None
        order = WorkingOrder(
            "o", "Stop", buy, Instruction(kind=kind, limit=limit, trigger=100), 5, "o"
        )
        gap = 101 if buy else 99
        price, new, uncertain = order.match(gap, tick, True)
        assert new and not uncertain and price == (None if limit else gap)
        order.triggered = True
        assert order.match(200 - gap, tick, True) == (200 - gap, False, False)


def intraday_processor(backup, store=None):
    strategy = SavedStrategy(bind(backup), market())
    capital = strategy.connect_account(store, START) if store else 10000
    process = PaperCandleProcessor(
        strategy=strategy,
        runtime_context=RuntimeContext(
            execution_config=ExecutionConfig(
                slippage_enabled=False, brokerage_enabled=False
            )
        ),
        dataset_context=DatasetContext("ABC", "5m", "Asia/Kolkata"),
        initial_capital=capital,
        session_id="session",
    )
    for c in bars(*prior):
        process.on_live_completed_candle(c)
    return process


def test_suspension_waits_for_current_price_after_gap(backup):
    store = PaperFinancialStore("research.sqlite3", owner_id=1)
    store.initialize(
        PaperChange(
            Account(1, "PAPER", "period"), "opening", START, "OPEN", amount=10000.0
        )
    )
    process = intraday_processor(backup, store)
    at = START + timedelta(minutes=10)
    process.on_live_market_update(
        LiveMarketUpdate(at - timedelta(seconds=1), 101, 8, 1), False
    )
    assert not store.current().holdings
    process.on_live_market_update(LiveMarketUpdate(at, 102, 9, 2), True)
    process.begin_live_reconciliation()
    interrupted = store.current()
    assert interrupted.valuation_issues and not interrupted.allows_new_entries
    assert interrupted.summary()["withdrawable"] is None
    process.on_live_market_update(
        LiveMarketUpdate(at + timedelta(minutes=2), 90, 10, 3), False
    )
    assert store.current().holdings
    end = at + timedelta(minutes=5)
    process.apply_live_reconciliation_candles(
        [Candle(at, 102, 103, 92, 95, 100)], expected_start=at, expected_end=end
    )
    assert store.current().orders[-1]["status"] == "Triggered"
    process.on_live_market_update(LiveMarketUpdate(end, 100, 11, 4), True)
    assert not store.current().holdings
    assert store.current().available == 9994
    assert not store.current().valuation_issues
    assert [row.fill.price for row in store.current().entries if row.fill] == [102, 100]


@pytest.mark.parametrize("open_position", [False, True])
def test_supplied_liquidation_cancels_or_exits(backup, open_position):
    processor = intraday_processor(backup)
    engine = processor.execution_engine
    at = START + timedelta(minutes=10)
    if open_position:
        processor.on_live_market_update(LiveMarketUpdate(at, 102, 1, 1), True)
    engine.orders.require_exit(at, "ABC", "Margin liquidation")
    if open_position:
        assert engine.orders.events[-1]["status"] == "Outstanding"
        assert engine.portfolio_manager.position_size == 3
    processor.on_live_market_update(LiveMarketUpdate(at, 100, 2, 2), False)
    assert (
        engine.portfolio_manager.position_size == 0 and processor.strategy.reserved == 0
    )
    assert len(engine.completed_trades) == int(open_position)


def test_reject_missing_finer_price(backup):
    data = bars(*prior, (102, 104, 102, 103), (104, 105, 103, 104))
    with pytest.raises(Blocked, match="Missing"):
        run(bind(backup), data[:2] + data[3:])


def test_shortened_session_cutoff_and_expiry(backup):
    b = bind(backup)
    b.definition.rules["long"]["entryOrder"] = {"kind": "L", "limit": 90}
    m = market()
    m["calendar"][0].update(close=START + timedelta(minutes=50), phase="Special")
    strategy = SavedStrategy(b, m)
    engine = BacktestEngine(
        strategy, 100000, RuntimeContext(), DatasetContext("ABC", "5m", "Asia/Kolkata")
    )
    result = engine.run(bars(*prior, (101, 103, 100, 102), (89, 95, 89, 95)))
    assert not result.trades and not result.bar_records[-1].position_size
    assert any(
        e["status"] == "Cancelled" and "cutoff" in e["reason"] for e in history(result)
    )
    m["calendar"][0]["phase"] = "Holiday"
    with pytest.raises(ValueError):
        SavedStrategy(b, m)


def test_daily_close_and_next_open(backup):
    b = configured(backup, resolution="1d")
    rules = b.definition.rules
    rules.update(style="Positional", interval="1d", cutoff=None, leave=None)
    rules["long"]["entryOrder"] = {"validity": "GTC"}
    rules["schedules"][0]["windows"][0]["start"]["minutes"] = 0
    m = market()
    m["interval"] = "1d"
    m["specifications"][0]["end"] = START + timedelta(days=4)
    m["calendar"] = [
        dict(
            m["calendar"][0],
            opening=START + timedelta(days=i),
            close=START + timedelta(days=i, minutes=375),
        )
        for i in range(4)
    ]
    s = SavedStrategy(b, m)
    engine = BacktestEngine(
        s,
        100000,
        RuntimeContext(execution_config=ExecutionConfig(brokerage_enabled=False)),
        DatasetContext("ABC", "1d", "Asia/Kolkata"),
    )
    candles = [
        Candle(START + timedelta(days=i), p, p, p, p, 100)
        for i, p in enumerate((100, 101, 102, 94))
    ]
    result = engine.run(candles)
    assert result.trades[0].entry_time == candles[2].timestamp
    assert result.trades[0].exit_price == 94
    assert result.bar_records[-1].equity == 99976


def test_finer_wfa_and_paper_prehistory_and_configuration(backup):
    from types import SimpleNamespace

    from api.strategy_research import paper_assumptions
    from core.strategies.saved_strategy import registered_parameters
    from core.walk_forward.runner import WalkForwardRunner

    b = configured(backup, resolution="1m", confirmation="Touch")
    params = registered_parameters(b, dict(market(), interval="1m"))
    required = WalkForwardRunner._required_prehistory_bars(
        strategy_cls=SavedStrategy, param_space=[params]
    )
    assert required == 9
    strategy = SavedStrategy(params=params)
    assert strategy.decision_bars() == 2 and strategy.warmup_bars() == 10
    cfg = RuntimeContext()
    summary = paper_assumptions(SimpleNamespace(strategy=strategy, runtime_context=cfg))
    assert "5m" in summary and "touch" in summary and "0 Zero" in summary
    data = [
        Candle(START + timedelta(minutes=i), p, p, p, p, 100)
        for i, p in enumerate([100] * 5 + [101] * 5 + [102])
    ]
    processor = PaperCandleProcessor(
        strategy=strategy,
        runtime_context=cfg,
        dataset_context=DatasetContext("ABC", "1m", "Asia/Kolkata"),
        initial_capital=10000,
        session_id="test",
        history_bars=data[:9],
    )
    assert not processor.execution_engine.orders.active and not strategy.reserved
    processor.on_live_completed_candle(data[9])
    assert strategy.reserved > 0
    changed = b.model_copy(
        update={
            "selection": b.selection.model_copy(
                update={"execution": ExecutionSettings(resolution="1m")}
            )
        }
    )
    assert registered_parameters(changed, dict(market(), interval="1m")) != params


@pytest.mark.parametrize(
    "closing,expected,warning",
    [
        ((494, 495, 493, 494), 494, False),
        ((514, 516, 492, 500), 514, False),
        ((502, 515, 490, 500), 497, True),
    ],
)
def test_approved_example(backup, closing, expected, warning):
    b = configured(backup, resolution="1m")
    b.definition.rules["long"]["sizes"][0]["amount"] = 20
    data = [
        Candle(START + timedelta(minutes=35 + i), p, p, p, p, 0)
        for i, p in enumerate([499] * 5 + [500] * 5 + [502])
    ]
    data.append(Candle(START + timedelta(minutes=46), *closing, 0))
    s = SavedStrategy(b, dict(market(), interval="1m"))
    ctx = RuntimeContext(execution_config=ExecutionConfig(brokerage_enabled=False))
    r = BacktestEngine(s, 100000, ctx, DatasetContext("ABC", "1m", "Asia/Kolkata")).run(
        data
    )
    events = history(r)
    assert (
        events[0]["signal"] == 500 and events[0]["at"] == data[10].timestamp.isoformat()
    )
    assert [i["price"] for i in events if i["status"] == "Filled"] == [502, expected]
    assert len(r.trades) == 1 and r.trades[0].pnl == 20 * (expected - 502)
    assert any(i["status"] == "Warning" for i in events) == warning
    assert {i["purpose"] for i in events if i["status"] == "Cancelled"} == (
        {"Target"} if expected < 502 else {"Stop"}
    )
    p = validate_stable_backtest_result_payload(stable_backtest_result_payload(r))
    state = historical_journal(Account(1, "BACKTEST", "morning"), p, s.name, "1", "ABC")
    assert state.available == 100000 + 20 * (expected - 502)
    assert not state.holdings


@pytest.mark.parametrize("kind", ["MKT", "L", "SL-M", "SL"])
def test_forced_order_on_fine_interval(backup, kind):
    b = configured(backup, resolution="1m")
    b.definition.rules["leave"] = {"basis": "After open", "minutes": 13}
    b.definition.rules["cutoff"] = {"basis": "After open", "minutes": 12}
    b.definition.rules["long"]["entryOrder"] = {
        "kind": kind,
        **({"limit": 104} if kind in ("L", "SL") else {}),
        **({"trigger": 102} if kind in ("SL", "SL-M") else {}),
    }
    data = [
        Candle(START + timedelta(minutes=i), p, p, p, p, 0)
        for i, p in enumerate([100] * 5 + [101] * 5 + [102, 103, 104, 105])
    ]
    s = SavedStrategy(b, dict(market(), interval="1m"))
    ctx = RuntimeContext(execution_config=ExecutionConfig(brokerage_enabled=False))
    r = BacktestEngine(s, 100000, ctx, DatasetContext("ABC", "1m", "Asia/Kolkata")).run(
        data
    )
    assert r.trades[0].entry_price == 102 and r.trades[0].exit_price == 105
    assert r.trades[0].exit_time == data[13].timestamp
    assert [i["reason"] for i in history(r) if i["status"] == "Filled"] == [
        "Entry",
        "Scheduled square-off",
    ]


@pytest.mark.parametrize("live", [False, True])
def test_trailing_between_strategy_decisions(backup, live):
    binding = configured(backup, resolution="1m")
    terms = binding.definition.rules["long"]["protections"][0]
    terms["adjustments"] = [
        {"basis": "Points", "activation": 5, "amount": {"op": "number", "value": 2}}
    ]
    s = SavedStrategy(binding, dict(market(), interval="1m"))
    runtime = RuntimeContext(execution_config=ExecutionConfig(brokerage_enabled=False))
    dataset = DatasetContext("ABC", "1m", "Asia/Kolkata")
    bars = [
        Candle(START + timedelta(minutes=i), p, p, p, p, 0)
        for i, p in enumerate([100] * 5 + [101] * 5)
    ]
    at = START + timedelta(minutes=10)
    if live:
        processor = PaperCandleProcessor(
            strategy=s,
            runtime_context=runtime,
            dataset_context=dataset,
            initial_capital=100000,
            session_id="trail",
        )
        for bar in bars:
            processor.on_live_completed_candle(bar)
        for sequence, price in enumerate([102, 108, 105]):
            processor.on_live_market_update(
                LiveMarketUpdate(at, price, sequence, sequence), sequence == 0
            )
        trades = processor.execution_engine.completed_trades
    else:
        bars.extend(
            [
                Candle(at, 102, 108, 99, 107, 0),
                Candle(at + timedelta(minutes=1), 105, 106, 103, 104, 0),
            ]
        )
        result = BacktestEngine(s, 100000, runtime, dataset).run(bars)
        assert result.bar_records[-2].position_size == 3
        assert any(
            row["status"] == "Updated" and row["trigger"] == 106
            for row in history(result)
        )
        trades = result.trades
    assert len(trades) == 1 and trades[0].exit_price == 105
