"""Made-up prices through the real strategy, order and account parts."""

from datetime import timedelta
from uuid import uuid4

import pytest

from core.entities.candle import Candle
from core.execution.instructions import ExecutionSettings, Slippage
from core.market_data.live_market_update import LiveMarketUpdate
from core.paper_trading.portfolio import PaperPortfolio
from core.paper_trading.setup_runner import new_activity
from core.paper_trading.shared_account import SharedAccount
from core.strategies.library import Binding, Selection
from tests.market_reference import ABC, START, example
from tests.strategies.test_library import example_draft

STEP = timedelta(minutes=5)
NO_SLIP = Slippage(unit="Zero", amount=0)


def session(day=START, minutes=375):
    return dict(
        opening=day.isoformat(), close=(day + timedelta(minutes=minutes)).isoformat(),
        phase="Regular", source="Fixture", known=day.isoformat(),
    )


def market(days=(START,)):
    item = example().listing(ABC, START)
    return dict(
        signal=ABC, execution=ABC, interval="5m", defer_fill_terms=True,
        specifications=[item.model_dump(mode="json")],
        calendar=[session(day) for day in days],
    )


def spec(key, draft=None, order=1, capital=100000.0, days=(START,), **settings):
    selection = Selection(
        identity=uuid4(), revision=1, setup=uuid4(), setup_revision=1,
        execution=ExecutionSettings(resolution="5m", entry=NO_SLIP, exit=NO_SLIP, **settings),
    )
    binding = Binding(selection=selection, definition=draft or example_draft(2),
                      values={"trend": "2"})
    return dict(
        setup=key, name=key.upper(), symbol="ABC", instrument=ABC, order=order,
        capital=capital, activity=new_activity(key), binding=binding.model_dump(mode="json"),
        market=market(days),
    )


def candle(index, close, *, day=START, low=None, high=None):
    return Candle(day + index * STEP, close, high or close, low or close, close, 1000)


class Desk:
    """A portfolio with its own clock and tick numbers."""

    def __init__(self, path, capital=100000, portfolio=None):
        self.path = path
        account = SharedAccount(str(path))
        account.load()
        account.open(capital, START - timedelta(hours=1))
        self.capital = account.capital
        self.portfolio = portfolio or PaperPortfolio(account)
        self.sequence = 0

    def start(self, *specs, history=None):
        self.portfolio.on |= {s["setup"] for s in specs}
        history = history if history is not None else [candle(0, 100), candle(1, 100)]
        return [self.portfolio.add(s, history, (), START + 2 * STEP) for s in specs]

    def close_candle(self, *keys_or_runners, index=2, close=102, **kw):
        bar = candle(index, close, **kw)
        for runner in self.portfolio.ordered():
            if not keys_or_runners or runner.key in keys_or_runners:
                self.portfolio.on_candle(runner, bar, bar.timestamp + STEP)

    def tick(self, price, at):
        self.sequence += 1
        self.portfolio.on_tick(ABC, LiveMarketUpdate(at, price, 1000 + self.sequence, self.sequence))

    @property
    def account(self):
        return self.portfolio.account

    def fills(self, setup=None):
        return [
            (e.kind, e.fill.quantity, e.fill.price) for e in self.account.history.entries
            if e.fill and (setup is None or e.allocation.setup == setup)
        ]

    def orders(self, status, setup=None):
        return [
            o for o in self.account.history.orders
            if o["status"] == status and (setup is None or o["setup"] == setup)
        ]

    def restart(self, candles, at=None):
        """A new process: nothing in memory, only what was saved."""
        account = SharedAccount(str(self.path))
        account.load()
        portfolio = PaperPortfolio(account)
        saved = portfolio.saved_states()
        desk = Desk(self.path, portfolio=portfolio)
        desk.sequence = self.sequence
        portfolio.on = set(self.portfolio.on)
        for state in sorted(saved.values(), key=lambda s: s["spec"]["order"]):
            portfolio.add(state["spec"], candles, (), at or START + 4 * STEP, state=state)
        return desk


ENTRY_AT = START + 3 * STEP + timedelta(seconds=1)


def buy(desk, *keys, price=103):
    desk.close_candle(*keys)
    desk.tick(price, ENTRY_AT)


@pytest.fixture
def desk(tmp_path):
    return Desk(tmp_path / "research.sqlite3")


def test_signal_buys_at_the_next_price_and_the_stop_sells(desk):
    runner, = desk.start(spec("a"))
    assert not desk.portfolio.problems
    desk.close_candle()
    # The signal candle never fills. Money is set aside at its close.
    assert desk.fills() == [] and desk.account.reserved() == 102
    desk.tick(103, ENTRY_AT)
    assert desk.fills() == [("BUY", 1, 103.0)]
    assert desk.account.reserved() == 0 and desk.account.cash == 100000 - 103
    assert runner.position.stop_price == 98
    assert desk.portfolio.total_value() == 100000
    desk.tick(99, ENTRY_AT + timedelta(seconds=10))
    assert desk.portfolio.total_value() == 100000 - 4
    desk.tick(97, ENTRY_AT + timedelta(seconds=20))
    assert desk.fills()[-1] == ("STOP_EXIT", 1, 97.0)
    assert desk.account.cash == 100000 - 6
    assert desk.account.realized("a") == -6
    # An intraday setup may reuse its sale money the same day.
    assert desk.account.unsettled(START.date()) == 0


def test_slippage_is_against_the_trade(desk):
    value = spec("a")
    one_rupee = Slippage(unit="Points", amount=1)
    value["binding"]["selection"]["execution"].update(
        entry=one_rupee.model_dump(mode="json"), exit=one_rupee.model_dump(mode="json"),
    )
    desk.start(value)
    buy(desk)
    desk.tick(90, ENTRY_AT + timedelta(seconds=10))
    assert [f[2] for f in desk.fills()] == [104, 89]


def test_signal_exit_sells_at_the_next_price(desk):
    runner, = desk.start(spec("a"))
    buy(desk)
    desk.close_candle(index=3, close=101)
    assert len(desk.fills()) == 1
    desk.tick(101.5, START + 4 * STEP + timedelta(seconds=1))
    assert desk.fills()[-1] == ("SELL", 1, 101.5) and not runner.position


def test_two_setups_of_one_stock_stay_separate(desk):
    first, second = desk.start(spec("a", order=1), spec("b", order=2))
    buy(desk)
    assert desk.fills("a") == desk.fills("b") == [("BUY", 1, 103.0)]
    assert len(desk.account.holdings()) == 2
    desk.portfolio.on = {"a"}
    assert desk.portfolio.sell_now("b", ENTRY_AT)
    desk.portfolio.sell_now("b", ENTRY_AT)
    desk.tick(105, ENTRY_AT + timedelta(seconds=10))
    desk.tick(106, ENTRY_AT + timedelta(seconds=20))
    assert desk.fills("b") == [("BUY", 1, 103.0), ("SELL", 1, 105.0)]
    assert desk.fills("a") == [("BUY", 1, 103.0)]
    assert "b" not in desk.portfolio.runners and first.position.quantity == 1
    assert desk.account.realized("b") == 2 and desk.account.realized("a") == 0


def no_stop_draft():
    draft = example_draft(2)
    draft.rules.update(style="Positional")
    for field in ("cutoff", "leave"):
        draft.rules.pop(field)
    draft.rules["long"]["protectionEnabled"] = False
    draft.rules["long"]["protections"] = []
    return draft


def test_two_signals_with_money_for_only_one(tmp_path):
    desk = Desk(tmp_path / "research.sqlite3", capital=150)
    # Turned on in the order "early", then "late".
    desk.start(spec("late", no_stop_draft(), order=2), spec("early", no_stop_draft(), order=1))
    assert not desk.portfolio.problems
    desk.close_candle()
    assert [e.allocation.setup for e in desk.account.reservations().values()] == ["early"]
    rejected, = desk.orders("Rejected", "late")
    assert "Available ₹48.00" in rejected["reason"]
    desk.tick(103, ENTRY_AT)
    assert desk.fills("early") == [("BUY", 1, 103.0)] and desk.fills("late") == []


def test_reserved_money_stays_in_the_equity_used_for_sizing(tmp_path):
    desk = Desk(tmp_path / "research.sqlite3", capital=600)
    desk.start(*(spec(f"s{n}", order=n) for n in range(1, 7)))
    desk.close_candle()
    held = [e.allocation.setup for e in desk.account.reservations().values()]
    assert held == ["s1", "s2", "s3", "s4", "s5"]
    assert len(desk.orders("Rejected", "s6")) == 1
    desk.tick(103, ENTRY_AT)
    assert [e.allocation.setup for e in desk.account.history.entries if e.fill] == held
    assert desk.account.cash == 600 - 5 * 103 and desk.account.reserved() == 0


def test_switch_off_keeps_the_stop(desk):
    desk.start(spec("a"))
    buy(desk)
    desk.portfolio.switch(set(), ENTRY_AT + timedelta(seconds=5))
    assert "a" in desk.portfolio.runners
    desk.tick(95, ENTRY_AT + timedelta(seconds=10))
    assert desk.fills()[-1] == ("STOP_EXIT", 1, 95.0)
    assert "a" not in desk.portfolio.runners and desk.portfolio.saved_states() == {}


def test_switch_off_cancels_a_waiting_purchase(desk):
    desk.start(spec("a"))
    desk.close_candle()
    desk.portfolio.switch(set(), ENTRY_AT)
    desk.tick(103, ENTRY_AT)
    assert desk.fills() == [] and desk.account.reserved() == 0
    assert desk.orders("Cancelled")[0]["reason"] == "Switched off"


def test_intraday_exit_time(desk):
    runner, = desk.start(spec("a"))
    buy(desk)
    desk.tick(104, START + timedelta(minutes=369))
    assert runner.position
    desk.tick(104, START + timedelta(minutes=370))
    assert desk.fills()[-1] == ("SELL", 1, 104.0) and not runner.position


def test_restart_records_each_purchase_once(desk):
    desk.start(spec("a"))
    buy(desk)
    entries = desk.account.history.entries
    history = [candle(0, 100), candle(1, 100), candle(2, 102)]
    again = desk.restart(history)
    assert not again.portfolio.problems
    runner = again.portfolio.runners["a"]
    assert runner.position.quantity == 1 and runner.position.stop_price == 98
    assert again.account.history.entries == entries
    again.tick(97, ENTRY_AT + timedelta(seconds=30))
    assert again.fills() == [("BUY", 1, 103.0), ("STOP_EXIT", 1, 97.0)]


def test_restart_expires_a_waiting_purchase_only_after_missed_candles(desk):
    desk.start(spec("a"))
    desk.close_candle()
    history = [candle(0, 100), candle(1, 100), candle(2, 102)]
    same = desk.restart(history, START + 3 * STEP)
    assert same.account.reserved() == 102 and same.portfolio.runners["a"].waiting_entry
    later = same.restart(history + [candle(3, 102)])
    assert later.account.reserved() == 0 and not later.portfolio.runners["a"].waiting_entry
    later.tick(103, START + 4 * STEP + timedelta(seconds=1))
    assert later.fills() == []


def test_stop_touched_during_a_break_sells_after_the_price_recovers(desk):
    runner, = desk.start(spec("a"))
    buy(desk)
    at = START + 4 * STEP
    desk.portfolio.interrupt(ABC, ENTRY_AT + timedelta(seconds=30), "Market data interrupted")
    desk.tick(101, at - STEP / 2)
    assert runner.position
    desk.portfolio.catch_up(runner, [candle(3, 101, low=96, high=104)], (), at)
    assert runner.position, "nothing is sold at a missed price"
    desk.tick(101, at + timedelta(seconds=5))
    assert desk.fills()[-1] == ("STOP_EXIT", 1, 101.0)


def test_overnight_position_stop_and_money_carry_over(tmp_path):
    draft = example_draft(2)
    draft.rules.update(style="Positional")
    for field in ("cutoff", "leave"):
        draft.rules.pop(field)
    tomorrow = START + timedelta(days=1)
    desk = Desk(tmp_path / "research.sqlite3")
    runner, = desk.start(spec("a", draft, days=(START, tomorrow)))
    assert not desk.portfolio.problems
    buy(desk)
    assert runner.position
    desk.portfolio.end_session(runner, runner.strategy.sessions[0],
                               START + timedelta(minutes=375))
    desk.tick(102, tomorrow + timedelta(seconds=1))
    assert runner.position.stop_price == 98
    desk.tick(97, tomorrow + timedelta(seconds=2))
    assert desk.fills()[-1] == ("STOP_EXIT", 1, 97.0)
    # Money from an overnight sale waits for the next trading day.
    assert desk.account.unsettled(tomorrow.date()) == 97
    assert desk.account.unsettled(tomorrow.date() + timedelta(days=1)) == 0


def test_no_stop_setup_holds_until_the_strategy_sells(tmp_path):
    desk = Desk(tmp_path / "research.sqlite3")
    runner, = desk.start(spec("a", no_stop_draft()))
    assert not desk.portfolio.problems
    buy(desk)
    assert runner.position.stop_price is None
    desk.tick(50, ENTRY_AT + timedelta(seconds=10))
    assert runner.position
    desk.close_candle(index=3, close=49)
    desk.tick(48, START + 4 * STEP + timedelta(seconds=1))
    assert desk.fills()[-1] == ("SELL", 1, 48.0)


def test_limit_order_the_price_jumps_over_stays_unfilled(desk):
    draft = example_draft(2)
    draft.rules["long"]["entryOrder"] = {"kind": "L", "limit": {"basis": "Price", "value": 101}}
    value = spec("a")
    value["binding"]["definition"]["rules"]["long"]["entryOrder"] = {"kind": "L", "limit": "101"}
    desk.start(value)
    assert not desk.portfolio.problems
    buy(desk)
    assert desk.fills() == [] and desk.account.reserved() == 101
    desk.tick(100, ENTRY_AT + timedelta(seconds=10))
    assert desk.fills() == [("BUY", 1, 100.0)]


def test_target_sells_and_cancels_the_stop(desk):
    value = spec("a")
    value["binding"]["definition"]["rules"]["long"]["protections"][0]["target"] = {
        "basis": "Points", "amount": {"op": "number", "value": 4},
    }
    desk.start(value)
    buy(desk)
    desk.tick(108, ENTRY_AT + timedelta(seconds=10))
    desk.tick(90, ENTRY_AT + timedelta(seconds=20))
    assert desk.fills() == [("BUY", 1, 103.0), ("TARGET_EXIT", 1, 108.0)]
    assert desk.orders("Cancelled")[-1]["purpose"] == "Stop"


def test_trailing_stop_rises_on_live_prices(desk):
    value = spec("a")
    value["binding"]["definition"]["rules"]["long"]["protections"][0]["adjustments"] = [
        {"basis": "Points", "amount": {"op": "number", "value": 2}},
    ]
    runner, = desk.start(value)
    assert not desk.portfolio.problems
    buy(desk)
    desk.tick(110, ENTRY_AT + timedelta(seconds=10))
    assert runner.position.stop_price == 108
    desk.tick(107, ENTRY_AT + timedelta(seconds=20))
    assert desk.fills()[-1] == ("STOP_EXIT", 1, 107.0)


def test_exit_time_without_a_price_sells_at_the_next_price(tmp_path):
    tomorrow = START + timedelta(days=1)
    desk = Desk(tmp_path / "research.sqlite3")
    runner, = desk.start(spec("a", days=(START, tomorrow)))
    buy(desk)
    desk.portfolio.end_session(runner, runner.strategy.sessions[0],
                               START + timedelta(minutes=375))
    assert runner.position
    desk.tick(99, tomorrow + timedelta(seconds=1))
    assert desk.fills()[-1] == ("SELL", 1, 99.0) and not runner.position


def test_prices_outside_market_hours_do_nothing(desk):
    desk.start(spec("a"))
    desk.close_candle()
    desk.tick(103, START + timedelta(minutes=400))
    assert desk.fills() == []


def test_an_unverifiable_account_cannot_buy(desk):
    desk.start(spec("a"))
    desk.account.problem = "Kanasu cannot verify the Paper account."
    buy(desk)
    assert desk.fills() == [] and desk.account.reserved() == 0
    assert desk.orders("Rejected")[0]["reason"] == desk.account.problem


def test_price_that_opens_past_the_stop_sells_at_the_first_price(desk):
    runner, = desk.start(spec("a"))
    buy(desk)
    desk.tick(90, ENTRY_AT + timedelta(seconds=30))
    assert desk.fills()[-1] == ("STOP_EXIT", 1, 90.0)
    assert not runner.position


def test_stop_with_a_limit_the_price_jumps_over_stays_unfilled(desk):
    value = spec("a")
    value["binding"]["definition"]["rules"]["long"]["entryOrder"] = {
        "kind": "SL", "trigger": "104", "limit": "105",
    }
    desk.start(value)
    assert not desk.portfolio.problems
    desk.close_candle()
    desk.tick(110, ENTRY_AT)
    assert desk.fills() == []
    desk.tick(104, ENTRY_AT + timedelta(seconds=10))
    assert desk.fills() == [("BUY", 1, 104.0)]


def test_restart_just_after_a_sale_records_it_once(desk):
    desk.start(spec("a"))
    buy(desk)
    desk.tick(97, ENTRY_AT + timedelta(seconds=30))
    entries, cash = desk.account.history.entries, desk.account.cash
    again = desk.restart([candle(0, 100), candle(1, 100), candle(2, 102)])
    assert not again.portfolio.problems and not again.portfolio.runners["a"].position
    assert again.account.history.entries == entries and again.account.cash == cash == 100000 - 6
    again.tick(96, ENTRY_AT + timedelta(seconds=40))
    assert again.account.history.entries == entries
