from datetime import timedelta
from decimal import Decimal as D

import pytest

from core.strategies.conditions import Evaluation, Expression
from core.strategies.policies import (
    Adjustment,
    Blocked,
    Protection,
    Restriction,
    Schedule,
    Size,
    choose,
    restrictions,
    tighten,
)
from tests.market_data.test_charts import sample
from tests.market_reference import END, START, example


def condition(key="rewardRisk", amount=2):
    return Expression(
        op=">=", args=[Expression(op=key), Expression(op="number", value=amount)]
    )


def trade(**changes):
    return dict(
        {
            "entry": D(100),
            "stop": D(95),
            "equity": D(100000),
            "available": D(80000),
            "lot": 1,
            "multiplier": D(1),
            "unit_funds": D(100),
            "costs": lambda n: (D(0), D(0)),
        },
        **changes,
    )


def test_first_known_match_only():
    entries = [
        Size(when=condition(), method="Available %", amount=4),
        Size(method="Available %", amount=2),
    ]
    for ratio, quantity in [(2, 32), (1, 16)]:
        rule = choose(entries, Evaluation(sample(2), {"rewardRisk": ratio}))
        assert rule.quantity(**trade()) == quantity
    with pytest.raises(Blocked):
        choose(entries, Evaluation(sample(2)))
    with pytest.raises(Blocked):
        choose(entries[:1], Evaluation(sample(2), {"rewardRisk": 1}))


@pytest.mark.parametrize(
    "method,amount,expected",
    [
        ("Equity %", 4, 40),
        ("Available %", 4, 32),
        ("Capital", 3950, 39),
        ("Risk", 200, 40),
        ("Quantity", 4, 4),
    ],
)
def test_size(method, amount, expected):
    assert Size(method=method, amount=amount).quantity(**trade()) == expected


def test_lots_and_charges():
    assert (
        Size(method="Risk", amount=200).quantity(
            **trade(lot=10, costs=lambda n: (D(5), D(5)))
        )
        == 30
    )
    assert (
        Size(method="Capital", amount=1000).quantity(**trade(unit_funds=D(200), lot=2))
        == 4
    )
    assert Size(method="Quantity", amount=2).quantity(**trade(lot=50)) == 100
    assert Size(method="Capital", amount=1000).quantity(**trade(risk_cap=D(19))) == 3
    with pytest.raises(Blocked):
        Size(method="Quantity", amount=2).quantity(**trade(lot=50, available=D(9999)))
    with pytest.raises(Blocked):
        Size(method="Quantity", amount=2).quantity(**trade(capital_cap=D(199)))


@pytest.mark.parametrize(
    "method,change",
    [
        ("Risk", {"stop": None}),
        ("Equity %", {"lot": 100}),
        ("Capital", {"unit_funds": None}),
        ("Quantity", {"available": 0}),
    ],
)
def test_funds(method, change):
    with pytest.raises(Blocked):
        Size(method=method, amount=1).quantity(**trade(**change))


def level(basis, value):
    return {"basis": basis, "amount": Expression(op="number", value=value)}


def test_protection():
    e = Evaluation(sample(2))
    p = Protection(stop=level("Points", 5), target=level("R", 2))
    assert p.levels(e, D(100), D(".05")) == (95, 110)
    assert p.levels(e, D(101), D(".05"), True) == (106, 91)
    fixed = Protection(stop=level("Price", 95), target=level("Percent", 10))
    assert fixed.levels(e, D(101), D(".05")) == (95, D("111.10"))
    with pytest.raises(Blocked):
        fixed.levels(e, D(95), D(".05"))
    with pytest.raises(Blocked):
        p.levels(e, D("101.03"), D(".05"))
    with pytest.raises(ValueError):
        Protection(target=level("R", 2))
    with pytest.raises(ValueError):
        Protection(when=condition(), stop=level("Price", 95))
    assert tighten(490, [500, 510, None, 480]) == 510
    assert tighten(510, [490]) == 510
    assert tighten(490, [500, 480], short=True) == 480


def test_percent_and_multiple_levels_move_to_the_price_step_towards_the_buy_price():
    e = Evaluation(sample(2))
    p = Protection(stop=level("Percent", D("0.5")), target=level("Percent", 1))
    entry, tick = D("1217.05"), D(".05")
    assert p.levels(e, entry, tick) == (D("1211.00"), D("1229.20"))
    assert p.levels(e, entry, tick, True) == (D("1223.10"), D("1204.90"))
    stop, target = p.levels(e, entry, tick)
    assert 0 < entry - stop <= entry * D("0.005") and 0 < target - entry <= entry / 100
    multiple = Protection(stop=level("Points", 1), target=level("R", D("1.33")))
    assert multiple.levels(e, D(101), tick) == (D(100), D("102.30"))
    # Without a known price step there is nothing to round to.
    assert p.levels(e, entry, None) == (D("1210.96475"), D("1229.2205"))
    # A distance smaller than one step leaves no valid stop, so it is still refused.
    with pytest.raises(Blocked):
        Protection(stop=level("Percent", D("0.001"))).levels(e, entry, tick)
    # Points and prices are left as written.
    with pytest.raises(Blocked):
        Protection(stop=level("Points", D("5.03"))).levels(e, entry, tick)
    with pytest.raises(Blocked):
        Protection(stop=level("Price", D("1200.03"))).levels(e, entry, tick)


def test_a_percent_trailing_stop_moves_to_the_price_step():
    e = Evaluation(sample(2))
    rule = Adjustment(when=condition("rewardRisk", 0), basis="Percent",
                      amount=Expression(op="number", value=D("0.5")))
    e.context["rewardRisk"] = 1
    best, tick = D("1217.05"), D(".05")
    assert rule.candidate(e, D(1200), best, tick) == D("1211.00")
    assert rule.candidate(e, D(1230), best, tick, True) == D("1223.10")
    points = Adjustment(when=condition("rewardRisk", 0), basis="Points",
                        amount=Expression(op="number", value=D("6.03")))
    with pytest.raises(Blocked):
        points.candidate(e, D(1200), best, tick)


def restriction(name, n, unit="Percent", **kw):
    return Restriction(measure=name, threshold=n, unit=unit, **kw)


def test_risk_restrictions():
    rules = [
        restriction("Allocation", 4),
        restriction("Allocation", 2, when=condition("losses")),
        restriction("Allocation", 1, when=condition("drawdown", 5)),
        restriction("Drawdown", 10),
        restriction("Overall loss", 5),
        restriction("Risk per trade", 500, "Amount"),
    ]
    ctx = {
        "equity": 108000,
        "initial": 100000,
        "peak": 120000,
        "losses": 2,
        "drawdown": 10,
    }
    caps, breaches = restrictions(rules, Evaluation(sample(1), ctx))
    assert caps == {"capital_cap": 1080, "risk_cap": 500}
    assert breaches == [("Drawdown", "Block")]
    with pytest.raises(Blocked):
        restrictions(rules, Evaluation(sample(1), {}))


def test_profit_activation():
    rule = restriction("Profit retreat", 30, activation=4000)
    assert not rule.value({"dailyPeak": 3900, "dailyProfit": 2000})
    assert not rule.value({"dailyPeak": 5000, "dailyProfit": 3501})
    assert rule.value({"dailyPeak": 5000, "dailyProfit": 3500})


@pytest.mark.parametrize(
    "name,n,unit,key,at",
    [
        ("Daily loss", 2, "Percent", "dailyProfit", -200),
        ("Daily profit", 200, "Amount", "dailyProfit", 200),
        ("Minimum reward/risk", 2, "Ratio", "rewardRisk", 1),
        ("Losses", 3, "Count", "losses", 3),
        ("Losing days", 2, "Count", "losingDays", 3),
        ("Trades", 5, "Count", "trades", 5),
    ],
)
def test_limit(name, n, unit, key, at):
    assert restriction(name, n, unit).value({key: at, "sessionStart": 10000})
    with pytest.raises(Blocked):
        restriction(name, n, unit).value({})


def window(a, b):
    return {
        "start": {"basis": "After open", "minutes": a},
        "end": {"basis": "Before close", "minutes": b},
    }


def test_calendar():
    session = example().sessions[0]
    hours = Schedule(expiry="Only", windows=[window(10, 200), window(210, 15)])
    assert not hours.permits(session, START, True)
    assert hours.permits(session, START + timedelta(minutes=10), True)
    assert not hours.permits(session, START + timedelta(minutes=10), False)
    assert not hours.permits(session, END - timedelta(minutes=15), True)
    assert not hours.permits(
        session.model_copy(update={"phase": "Holiday"}), START, True
    )
    with pytest.raises(Blocked):
        hours.permits(session, START, None)
    with pytest.raises(Blocked):
        Schedule(windows=[window(10, 100), window(210, 10)]).permits(
            session, START, True
        )
