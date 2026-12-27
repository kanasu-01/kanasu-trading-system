from datetime import date, timedelta
from decimal import Decimal

import pytest

from core.backtest.backtest_engine import BacktestEngine
from core.entities.candle import Candle
from core.execution.charge_schedule import (
    ChargeBasis,
    ChargeProfile,
    ChargeRule,
    ChargeSchedule,
    select_schedule,
)
from core.portfolio.financial_records import Account
from core.research.financial_history import historical_journal
from core.research.reproducibility import (
    stable_backtest_result_payload,
    validate_stable_backtest_result_payload,
)
from core.runtime.dataset_context import DatasetContext
from core.runtime.runtime_context import RuntimeContext
from core.strategies.saved_strategy import SavedStrategy
from tests import test_backup
from tests.execution.test_order_management import configured, history
from tests.market_reference import START
from tests.strategies.test_saved_strategy import market


def schedule(start, end, side="BUY"):
    return ChargeSchedule(
        "isolated fixture",
        start,
        end,
        "NSE",
        "Equity",
        "Delivery",
        side,
        (
            ChargeRule("brokerage", ChargeBasis.VALUE, Decimal("0.01"), Decimal(20)),
            ChargeRule("tax", ChargeBasis.PRIOR_CHARGES, Decimal("0.18")),
        ),
    )


def test_effective_dates_and_side():
    boundary = date(2026, 1, 1)
    old = schedule(date(2025, 1, 1), boundary)
    new = schedule(boundary, None)
    sell = schedule(boundary, None, "SELL")
    terms = {"exchange": "NSE", "segment": "Equity", "product": "Delivery"}
    assert select_schedule((old, new, sell), boundary, side="BUY", **terms) == new
    assert select_schedule((old, new, sell), boundary, side="SELL", **terms) == sell
    with pytest.raises(ValueError, match="missing or ambiguous"):
        select_schedule((old,), boundary, side="BUY", **terms)
    with pytest.raises(ValueError, match="missing or ambiguous"):
        select_schedule((new, new), boundary, side="BUY", **terms)


def test_minimum_only_applies_once_per_charge_group():
    from dataclasses import replace

    rule = ChargeRule(
        "Depository", ChargeBasis.DAILY, Decimal("0.05"), minimum=Decimal(1)
    )
    profile = replace(schedule(date(2026, 1, 1), None), rules=(rule,))
    assert profile.order_total(Decimal(2), 1)["Depository"] == 1
    assert profile.order_total(Decimal(2), 1, paid=("Depository",))["Depository"] == 0
    with pytest.raises(ValueError):
        replace(rule, cap=Decimal("0.50"))


def test_confirmed_parts_share_order_cap():
    profile = schedule(date(2026, 1, 1), None)
    first = profile.order_total(Decimal(1500), 10)
    total = profile.order_total(Decimal(3000), 20)
    assert first == {"brokerage": Decimal("15.00"), "tax": Decimal("2.70")}
    assert total == {"brokerage": Decimal("20.00"), "tax": Decimal("3.60")}
    assert total["brokerage"] - first["brokerage"] == Decimal("5.00")
    assert not any(profile.order_total(Decimal(0), 0).values())


backup = test_backup.env


def example_profile():
    rule = ChargeRule("Brokerage", ChargeBasis.ORDER, Decimal(10))
    return ChargeProfile(
        name="Morning",
        mode="Estimated",
        schedules=tuple(
            ChargeSchedule(
                "Example", START.date(), None, "NSE", "EQ", "Delivery", side, (rule,)
            )
            for side in ["BUY", "SELL"]
        ),
    )


@pytest.mark.parametrize(
    "capital,release", [(100000, False), (100000, True), (10010, False)]
)
def test_breakout_account(backup, capital, release):
    profile = example_profile()
    b = configured(backup, resolution="1m", charges=profile)
    b.definition.rules.update(style="Positional", cutoff=None, leave=None)
    b.definition.rules["long"]["sizes"][0]["amount"] = 20
    data = [
        Candle(START + timedelta(minutes=35 + i), p, p, p, p, 0)
        for i, p in enumerate([499] * 5 + [500] * 5 + [502, 494, 494])
    ]
    m = dict(market(), interval="1m")
    if release:
        m["specifications"][0]["delivery_due"] = [(START.date(), data[-1].timestamp)]
        m["specifications"][0]["proceeds_release"] = [
            (START.date(), data[-1].timestamp)
        ]
    s = SavedStrategy(b, m)
    with pytest.raises(ValueError, match="Exploratory"):
        s.require_paper_terms()
    from dataclasses import replace

    context = RuntimeContext(
        economic_policy=replace(
            RuntimeContext().economic_policy, max_position_pct=100.0
        )
    )
    result = BacktestEngine(
        s, capital, context, DatasetContext("ABC", "1m", "Asia/Kolkata")
    ).run(data)
    events = history(result)
    assert next(e for e in events if e["status"] == "Accepted")["reserved"] == 10010
    payload = validate_stable_backtest_result_payload(
        stable_backtest_result_payload(result)
    )
    journal = historical_journal(
        Account(1, "BACKTEST", "breakout"), payload, s.name, "1", "ABC"
    )
    if capital == 10010:
        assert not result.trades and journal.available == 10010
        assert any("Short ₹40" in e["reason"] for e in events)
        return
    assert result.bar_records[-3].decision_snapshot["delivery_status"] == (
        "Awaiting delivery" if release else "Unresolved"
    )
    assert result.trades[0].pnl == -180
    assert journal.entries[-1].equity == 99820
    assert journal.available == (99820 if release else 89950)
    assert [e["charges"] for e in events if e["status"] == "Filled"] == [10, 10]
    assert (
        next(e for e in events if e["status"] == "Filled" and e["side"] == "Sell")[
            "gross_result"
        ]
        == -160
    )


def test_delivery_requires_confirmation_even_after_due_date(backup):
    s = SavedStrategy(configured(backup, charges=example_profile()), market())
    s.delivery_due = START + timedelta(days=1)
    assert s.delivery_status(s.delivery_due) == "Due, awaiting confirmation"
    s.delivery_confirmed = START + timedelta(days=2)
    assert s.delivery_status(s.delivery_due) == "Due, awaiting confirmation"
    assert s.delivery_status(s.delivery_confirmed) == "Settled"


def test_settlement_holiday_preserves_restricted_proceeds(backup):
    m = market()
    m["calendar"][0]["settlement_holiday"] = True
    due = START + timedelta(minutes=20)
    m["specifications"][0]["proceeds_release"] = [(START.date(), due)]
    s = SavedStrategy(configured(backup, charges=example_profile()), m)
    assert s.record_sale(s.listings[0], START, 9870) == ("Unresolved", False)
    assert s.unsettled(due + timedelta(days=1)) == 9870


def test_profile_versions_and_restoration(backup):
    from uuid import uuid4

    from api.routes.drafts import Update, charges
    from core.execution.charge_schedule import ProfileLibrary
    from core.portfolio.paper_records import PaperChange, PaperFinancialStore
    from core.research.activities import Conflict
    from tests.portfolio.test_financial_records import ACCOUNT, OPEN, TIME

    profile = example_profile()
    request = Update[ProfileLibrary](
        request=uuid4(), version=0, values=ProfileLibrary(profiles=(profile,))
    )
    assert charges(request) == charges(request)
    with pytest.raises(Conflict):
        charges(
            Update[ProfileLibrary](
                request=uuid4(), version=1, values=ProfileLibrary(profiles=())
            )
        )
    ledger = PaperFinancialStore("research.sqlite3", owner_id=1)
    ledger.initialize(OPEN)
    state = ledger.append(PaperChange(ACCOUNT, "deposit", TIME, "DEPOSIT", amount=200))

    def inspect(paths):
        restored = PaperFinancialStore("unused", owner_id=1)
        restored.path = paths["paper_ledger"].absolute()
        assert restored.current() == state

    backup.service.verify(backup.service.create()["id"], inspect=inspect)


def test_verified_liquidity_and_side_coverage(backup):
    from dataclasses import replace

    from core.market_data.live_market_update import LiveMarketUpdate
    from core.portfolio.paper_records import PaperChange, PaperFinancialStore
    from core.runtime.paper_candle_processor import PaperCandleProcessor
    from tests.strategies.test_saved_strategy import bars, prior

    profile = ChargeProfile(mode="Verified", name="Exchange")
    b = configured(backup, charges=profile)
    m = market()
    m["specifications"][0]["tariffs"] = [
        replace(s, product="Intraday") for s in example_profile().schedules
    ]
    strategy = SavedStrategy(b, m)
    ledger = PaperFinancialStore("research.sqlite3", owner_id=1)
    ledger.initialize(
        PaperChange(
            Account(1, "PAPER", "verified"), "start", START, "OPEN", amount=10000
        )
    )
    ctx = RuntimeContext()
    processor = PaperCandleProcessor(
        strategy=strategy,
        runtime_context=ctx,
        dataset_context=DatasetContext("ABC", "5m", "Asia/Kolkata"),
        initial_capital=strategy.connect_account(ledger, START),
        session_id="confirmed",
    )
    for candle in bars(*prior):
        processor.on_live_completed_candle(candle)
    assert ledger.current().available == 9687
    at = START + timedelta(minutes=10)
    processor.on_live_market_update(LiveMarketUpdate(at, 101, 10, 1, 100, 102), True)
    processor.on_live_market_update(LiveMarketUpdate(at, 96, 11, 2, 95, 97), False)
    state = ledger.current()
    assert state.available == 9959
    assert [
        e["charge_components"] for e in state.orders if e["status"] == "Filled"
    ] == [{"Brokerage": "10.00"}] * 2
    assert state.summary()["net"] == -41
    from tests.strategies.test_saved_strategy import run

    result = run(b, bars(*prior, (102, 115, 101, 110)))
    assert any("missing or ambiguous" in e["reason"] for e in history(result))
    assert not result.trades


def test_grouped_depository_charge_and_selective_tax():
    rules = (
        ChargeRule("Depository", ChargeBasis.DAILY, Decimal(10)),
        ChargeRule("STT", ChargeBasis.VALUE, Decimal(".001")),
        ChargeRule(
            "GST", ChargeBasis.PRIOR_CHARGES, Decimal(".18"), taxable=("Depository",)
        ),
    )
    s = ChargeSchedule(
        "Fixture", START.date(), None, "NSE", "EQ", "Delivery", "SELL", rules
    )
    first = s.order_total(Decimal(1000), 10)
    assert first == {"Depository": 10, "STT": 1, "GST": Decimal("1.80")}
    second = s.order_total(Decimal(500), 5, paid=set(first))
    assert second == {"Depository": 0, "STT": Decimal(".50"), "GST": 0}
