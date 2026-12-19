import pytest

from core.market_data.indicators import DEFAULTS, Study, calculate
from core.strategies.conditions import Evaluation, Expression, combine
from tests.market_data.test_charts import sample


def expr(op, *args, **kw):
    return Expression(op=op, args=args, **kw)


def num(value):
    return expr("number", value=value)


@pytest.mark.parametrize("name", DEFAULTS)
def test_same_values_and_start_as_chart(name):
    s = Study(name=name, params=DEFAULTS[name])
    rows = sample(64)
    chart = calculate([r.copy() for r in rows], [s])
    for output, expected in enumerate(chart[-1]["values"][0]):
        rule = expr("indicator", study=s, output=output)
        assert Evaluation(rows).read(rule).result == pytest.approx(expected)
        assert Evaluation(rows[: rule.history - 1]).read(rule).result is None
        assert Evaluation(rows[: rule.history]).read(rule).result is not None
        assert Expression.model_validate_json(rule.model_dump_json()) == rule


@pytest.mark.parametrize(
    "op,prev,now,want",
    [
        (">", 51, 52, True),
        ("crosses above", 51, 52, False),
        ("crosses above", 49, 50, False),
        ("crosses above", 50, 51, True),
        ("crosses below", 50, 49, True),
        ("crosses below", 51, 50, False),
        ("=", 50, 50, True),
        ("!=", 49, 50, False),
        (">=", 52, 50, True),
        ("<=", 51, 50, True),
    ],
)
def test_events(op, prev, now, want):
    rows = sample(2)
    rows[0].update(close=prev)
    rows[1].update(close=now)
    assert Evaluation(rows).read(expr(op, expr("close"), num(50))).result is want


def test_cross_compares_both_observations_and_never_bridges_gaps():
    a, b = sample(2)
    a.update(open=101)
    b.update(open=100)
    rule = expr("crosses above", expr("close"), expr("open"))
    assert Evaluation([a, b]).read(rule).inputs == (100, 101, 101, 100)
    assert Evaluation([a, b]).read(rule).result is True
    for modified in [
        dict(b, breakBefore=True),
        dict(b, state="Forming"),
        dict(b, state="Incomplete"),
    ]:
        assert Evaluation([a, modified]).read(rule).result is None


def test_breakout_group_and_readable_lookback():
    rows = sample(21)
    rows[-2].update(high=500)
    rows[-1].update(close=502, high=505)
    price = expr(">", expr("close"), expr("highest", expr("high"), length=20, offset=1))
    unknown = expr(">", expr("interest"), num(0))
    rows[-1]["interest"] = None
    crossing = expr("crosses above", expr("close"), num(500))
    group = expr("All", price, expr("Any", unknown, crossing))
    assert group.history == 21
    assert Evaluation(rows).read(group).result is True
    assert Evaluation(rows[:-1]).read(group).result is None
    assert "AND" in group.describe() and "OR" in group.describe()
    assert "20 candles ending 1" in group.describe()
    assert (
        Evaluation(rows).read(expr("lowest", expr("low"), length=20, offset=1)).result
        == 99
    )


@pytest.mark.parametrize(
    "kind,known,want",
    [
        ("All", True, None),
        ("All", False, False),
        ("Any", True, True),
        ("Any", False, None),
    ],
)
def test_unavailable(kind, known, want):
    assert combine(kind, [None, known]) is want


def test_arithmetic():
    risk = expr("-", expr("high"), expr("low"))
    ratio = expr("/", expr("*", risk, num(2)), risk)
    assert Evaluation(sample(1)).read(ratio).result == 2
    assert (
        Evaluation(sample(1)).read(expr("/", expr("interest"), expr("interest"))).result
        is None
    )


@pytest.mark.parametrize(
    "bad",
    [
        lambda: expr("All"),
        lambda: expr("Any", num(1)),
        lambda: expr("close", offset=-1),
        lambda: expr("indicator", study=Study(name="EMA", params=(5,)), output=1),
        lambda: expr(">", expr("volume"), expr("close")),
        lambda: expr("/", num(1), num(0)),
        lambda: expr("crosses above", expr("available"), num(1)),
        lambda: expr("highest", expr("lowest", expr("low"))),
        lambda: expr("rewardRisk", offset=1),
        lambda: expr("eval"),
        lambda: num(float("inf")),
    ],
)
def test_invalid(bad):
    with pytest.raises(ValueError):
        bad()
