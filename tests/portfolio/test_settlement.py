from dataclasses import replace
from datetime import timedelta
from decimal import Decimal

import pytest

from core.portfolio.financial_records import Journal
from core.portfolio.obligations import Contract, ContractEvent, Distribution, RiskLimits
from core.portfolio.paper_records import PaperChange, PaperFinancialStore
from core.portfolio.settlement import contract_event, open_contract
from tests.market_reference import START, example
from tests.portfolio import test_financial_records
from tests.portfolio.test_financial_records import ACCOUNT, OPEN, TIME, A, fill, reserve

store = test_financial_records.store


def event(kind, identity, **kwargs):
    return PaperChange(ACCOUNT, identity, TIME, kind, **kwargs)


def test_funding_limits_and_resume(store):
    store.append(event("DEPOSIT", "d", amount=200))
    store.append(reserve("hold", 900))
    with pytest.raises(ValueError):
        store.append(event("WITHDRAW", "invalid", amount=400))
    state = store.append(event("WITHDRAW", "valid", amount=300))
    assert state.net_contributions == 900 and state.available == 0
    assert state.realized_pnl == state.unrealized_pnl == 0
    store.append(
        event("LIMITS", "l", reason=RiskLimits(suspended=True).model_dump_json())
    )
    state = store.append(
        event("LIMITS", "clear", reason=RiskLimits().model_dump_json())
    )
    assert "Manual suspension" in state.restrictions
    assert store.append(event("RESUME", "resume")).allows_new_entries


def test_session_loss_cancels_reservations_and_allows_exit(store):
    store.append(event("SESSION", "start"))
    store.append(
        event("LIMITS", "limits", reason=RiskLimits(daily_amount=52).model_dump_json())
    )
    store.append(fill())
    store.append(
        reserve("pending", 300, replace(A, trade_id="another", strategy="beta"))
    )
    state = store.append(event("VALUE", "quote", allocation=A, amount=90))
    assert state.entries[-1].reserved == 0
    assert state.restrictions == ("Daily loss",)
    assert state.summary()["measured_limits"]["daily_amount"] == {
        "actual": 52,
        "remaining": 0,
        "status": "Reached",
    }
    with pytest.raises(ValueError):
        store.append(reserve("bad", 10, replace(A, trade_id="third")))
    store.append(fill("stop", A, "STOP_EXIT", 90, -54))
    assert store.recover(ACCOUNT).restrictions == ("Daily loss",)
    assert store.append(
        replace(event("SESSION", "next"), at=TIME + timedelta(days=1))
    ).allows_new_entries


def test_exact_utilization_hold_is_consumed_once(store):
    store.append(
        event("LIMITS", "limits", reason=RiskLimits(utilization=60).model_dump_json())
    )
    held = store.append(reserve("buy", 600))
    assert not held.allows_new_entries
    assert not held.permits_entry(500)
    assert held.permits_entry(600)
    with pytest.raises(ValueError):
        store.append(fill(price=120))
    assert store.recover(ACCOUNT) == held
    assert store.append(fill()).available == 498


def test_actions_and_recovery(store):
    store.append(fill())

    def action(kind, **values):
        details = Distribution(kind=kind, identity="action", source="Fixture", **values)
        return store.append(
            event("DISTRIBUTION", kind, allocation=A, reason=details.model_dump_json())
        )

    state = action("Split", numerator=2)
    assert state.holdings[0].quantity == 10 and state.holdings[0].entry_price == 50
    assert state.entries[-1].equity == 998
    assert action("Dividend", amount=3).available == 498
    payment = Distribution(kind="Payment", identity="action", source="Fixture")
    with pytest.raises(ValueError, match="entitlement"):
        store.append(
            event(
                "DISTRIBUTION",
                "wrong",
                allocation=replace(A, strategy="other"),
                reason=payment.model_dump_json(),
            )
        )
    assert action("Payment").available == 528
    assert action("Payment").available == 528
    assert action("Bonus", numerator=2).holdings[0].quantity == 20
    renamed = action("Rename", symbol="NEW")
    assert renamed.holdings[0].allocation.symbol == "NEW"
    assert store.recover(ACCOUNT) == renamed


def terms(product="Future", side="Long", settlement="Cash", option="Call"):
    item = next(x for x in example().listings if x.kind == "Option")
    item = item.model_copy(
        update={
            "kind": product,
            "side": option if product == "Option" else None,
            "strike": Decimal(100) if product == "Option" else None,
            "multiplier": Decimal(1),
            "lot": 25,
            "settlement": settlement,
            "end": item.cutoff + timedelta(days=1),
        }
    )
    return Contract(
        listing=item,
        product=product,
        side=side,
        price=100 if product == "Future" else 4,
        margin=500 if product == "Future" or side == "Short" else 0,
        charges=0,
        quantity=50,
        source="Fixture",
        short_authority="Fixture permission",
        exit_by=item.cutoff - timedelta(hours=1),
    )


def test_contract_adjustment_preserves_value(store):
    t = terms()
    a = replace(A, symbol=t.listing.id)
    book = Journal(ACCOUNT, START, 1000)
    book.reserve(START, "contract", a, 500)
    open_contract(book, START, a, t, "contract")
    replacement = t.listing.model_copy(update={"lot": 50, "multiplier": Decimal(2)})
    from core.portfolio.settlement import distribution

    distribution(
        book,
        START,
        a,
        Distribution(
            kind="Contract adjustment",
            source="Exchange",
            identity="revision",
            replacement=replacement,
        ),
    )
    changed = book.contracts[a]
    assert changed.mark == 50 and changed.mark * changed.terms.units == 5000
    assert book.available == 500 and book.portfolio.equity == 1000


def test_futures_margin_and_replay(tmp_path):
    t = terms()
    a = replace(A, symbol=t.listing.id)
    db = PaperFinancialStore(tmp_path / "history", owner_id=1)
    db.initialize(replace(OPEN, at=START))
    db.append(replace(reserve("future", 500, a), at=START))
    opened = db.append(
        PaperChange(
            ACCOUNT, "first", START, "CONTRACT", a, "future", reason=t.model_dump_json()
        )
    )
    assert opened.available == 500 and opened.entries[-1].equity == 1000

    def apply(kind, n, **kwargs):
        change = ContractEvent(kind=kind, source="Exchange", **kwargs)
        return db.append(
            PaperChange(
                ACCOUNT,
                str(n),
                START + timedelta(days=n),
                "CONTRACT_EVENT",
                a,
                reason=change.model_dump_json(),
            )
        )

    assert apply("Daily", 0, price=104).available == 700
    status = apply("Margin", 1, margin=1500, liquidation_required=True)
    assert (
        status.available == -300
        and status.obligations
        and not status.allows_new_entries
    )
    assert db.recover(ACCOUNT) == status
    from core.execution.instructions import Slippage
    from core.market_data.reference import Session
    from core.portfolio.obligations import ExitObservation

    at = START + timedelta(days=2)
    session = Session(
        exchange=t.listing.exchange,
        segment=t.listing.segment,
        phase="Regular",
        start=at,
        end=at + timedelta(hours=1),
        known=START,
        source="Test session",
    )
    quote = ExitObservation(
        session=session,
        observed=at,
        source="Simulated bid",
        charges=0,
        slippage=Slippage(unit="Zero", amount=0),
    )
    missing = PaperChange(
        ACCOUNT, "no-quote", at, "EXIT_OBSERVATION", a, reason=quote.model_dump_json()
    )
    assert db.append(missing).obligations
    with_bid = replace(
        missing,
        request_id="bid",
        reason=quote.model_copy(update={"bid": Decimal(103)}).model_dump_json(),
    )
    closed = db.append(with_bid)
    assert db.append(with_bid) == closed
    assert [row.kind for row in closed.entries[-2:]] == ["MANDATORY_FILL", "EXIT"]
    assert closed.realized_pnl == 150 and closed.available == 1150
    assert db.recover(ACCOUNT) == closed and not closed.obligations


@pytest.mark.parametrize(
    "option,final,value",
    [("Call", 110, 10), ("Put", 90, 10), ("Call", 90, 0), ("Put", 110, 0)],
)
@pytest.mark.parametrize("side", ["Long", "Short"])
def test_options(option, final, value, side):
    t = terms("Option", side, option=option)
    a = replace(A, symbol=t.listing.id)
    book = Journal(ACCOUNT, START, 1000)
    book.reserve(START, "confirmed", a, float(t.required))
    open_contract(book, START, a, t, "confirmed")
    assert book.available == (800 if side == "Long" else 500)
    assert book.portfolio.equity == 1000
    contract_event(
        book,
        t.listing.cutoff,
        a,
        ContractEvent(kind="Expiry", price=final, source="Official", charges=1),
    )
    assert book.available == 1000 + (value - 4) * t.units - 1
    assert book.portfolio.unrealized_pnl == 0


def test_physical_exit_failure():
    t = terms(settlement="Physical")
    a = replace(A, symbol=t.listing.id)
    book = Journal(ACCOUNT, START, 1000)
    with pytest.raises(ValueError):
        open_contract(book, START, a, t.model_copy(update={"exit_by": None}))
    book.reserve(START, "confirmed", a, float(t.required))
    open_contract(book, START, a, t, "confirmed")
    with pytest.raises(ValueError):
        contract_event(
            book,
            t.listing.cutoff,
            a,
            ContractEvent(kind="Expiry", source="Unknown", price=101),
        )
    contract_event(
        book,
        t.listing.cutoff,
        a,
        ContractEvent(kind="Unresolved", source="Delivery due"),
    )
    assert book.obligations[a] == "Delivery due" and book.available == 500


def test_stale_value_blocks_new_exposure_and_withdrawal(store):
    store.append(fill())
    stale = store.append(event("STALE", "stale", allocation=A, reason="Disconnected"))
    assert stale.summary()["withdrawable"] is None
    assert "Incomplete valuation" in stale.restrictions
    with pytest.raises(ValueError):
        store.append(event("WITHDRAW", "unsupported", amount=2))
    refreshed = store.append(event("VALUE", "update", allocation=A, amount=102))
    assert not refreshed.valuation_issues and refreshed.allows_new_entries
    assert refreshed.summary()["long"] == 510
    assert refreshed.summary()["net"] == 8


def test_intraday_margin_and_historical_estimate():
    item = next(x for x in example().listings if x.kind == "Equity")
    t = Contract(
        listing=item,
        product="Intraday",
        quantity=5,
        side="Long",
        price=100,
        margin=100,
        charges=1,
        source="Controlled intraday margin",
    )
    a = replace(A, symbol=item.id)
    book = Journal(ACCOUNT, START, 1000)
    with pytest.raises(ValueError):
        open_contract(book, START, a, t.model_copy(update={"estimated": True}))
    with pytest.raises(ValueError):
        open_contract(book, START, a, t.model_copy(update={"side": "Short"}))
    book.reserve(START, "intraday", a, 101)
    open_contract(book, START, a, t, "intraday")
    assert book.available == 899 and book.portfolio.equity == 999
    contract_event(
        book,
        START,
        a,
        ContractEvent(kind="Exit", price=105, charges=1, source="confirmed"),
    )
    assert book.available == 1023 and book.history().realized_pnl == 23
    account = replace(ACCOUNT, environment="IS")
    research = Journal(account, START, 1000)
    open_contract(
        research,
        START,
        replace(a, account=account),
        t.model_copy(update={"estimated": True}),
    )
    assert research.available == 899 and book.available == 1023


def test_flow_adjusted_drawdown_and_limits(store):
    store.append(
        event(
            "LIMITS",
            "settings",
            reason=RiskLimits(drawdown=10, utilization=60).model_dump_json(),
        )
    )
    with pytest.raises(ValueError):
        store.append(reserve("over", 601))
    store.append(fill())
    state = store.append(event("VALUE", "loss", allocation=A, amount=80))
    assert "Drawdown" in state.restrictions
    with pytest.raises(ValueError):
        store.append(event("RESUME", "too-early"))
    store.append(event("VALUE", "restored", allocation=A, amount=101))
    assert not store.recover(ACCOUNT).allows_new_entries
    assert store.append(event("RESUME", "now")).allows_new_entries
    assert store.append(event("WITHDRAW", "out", amount=100)).summary()["net"] == 3


def test_committed_margin_and_concurrent_capacity(store):
    from concurrent.futures import ThreadPoolExecutor

    def attempt(n):
        try:
            return store.append(
                reserve("request" + str(n), 600, replace(A, trade_id=str(n)))
            ).available
        except ValueError:
            return None

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(attempt, range(2)))
    assert results.count(None) == 1 and store.current().available == 400
