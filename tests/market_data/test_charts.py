"""Owner-only views on isolated observations, including saved and live contexts."""

import json
from datetime import timedelta
from math import sqrt
from types import SimpleNamespace
from uuid import uuid4

import pytest

from api.routes.charts import Query, history, live
from api.routes.workspace import save_charts, saved
from core.market_data.chart import aggregate, live_rows, recorded
from core.market_data.indicators import DEFAULTS, Preferences, Study, calculate, lines
from core.market_data.live_distribution import Stream
from core.research.activities import Conflict
from core.strategies.sma_crossover_strategy import SMACrossOverStrategy
from tests import test_backup
from tests.api.test_owner_security import browser, signin
from tests.api.test_owner_security import store as owner_store  # noqa: F401
from tests.api.test_saved_backtest import execute as saved_run  # noqa: F401
from tests.market_data import test_history
from tests.market_data.test_history import MIN, store
from tests.market_data.test_live_distribution import (
    ONE,
    SESSION,
    Socket,
    message,
    provider,
)
from tests.market_reference import CASH, END, START, example
from tests.test_backup import sql

service = test_history.service
rights = test_history.rights
env = test_backup.env


def sample(n):
    return [
        {
            "open": x - 0.5,
            "high": x + 1,
            "low": x - 1,
            "close": x,
            "volume": 10,
            "interest": i,
            "session": 1,
            "opening": i == 0,
            "state": "Complete",
        }
        for i, x in enumerate(range(100, 100 + n))
    ]


@pytest.mark.parametrize(
    "name,first,expected",
    [
        ("SMA", 19, [149.5]),
        ("EMA", 19, [149.5]),
        ("Supertrend", 9, [153]),
        ("ADX", 27, [100, 50, 0]),
        ("RSI", 14, [100]),
        ("MACD", 33, [7, 7, 0]),
        ("Stochastic", 17, [1400 / 15, 1400 / 15]),
        ("Bollinger", 19, [149.5, 149.5 + 2 * sqrt(33.25), 149.5 - 2 * sqrt(33.25)]),
        ("ATR", 13, [2]),
        ("VWAP", 0, [129.5]),
        ("OBV", 0, [590]),
        ("Volume MA", 19, [10]),
    ],
)
def test_reference_rising_series(name, first, expected):
    study = Study(name=name, params=DEFAULTS[name])
    result = lines(sample(60), study)
    assert [v[-1] for v in result] == pytest.approx(expected)
    assert all(v[first] is not None for v in result)
    if first:
        assert any(v[first - 1] is None for v in result)
    assert [v[:37] for v in result] == lines(sample(37), study)


def test_mixed_market_flat_denominators_inputs_and_repeated_instances():
    rows = sample(7)
    for r, v in zip(rows, [100, 103, 106, 100, 98, 102, 101]):
        r.update(close=v, high=v + 1, low=v - 1)
    studies = [
        Study(name="SMA", params=[3]),
        Study(name="SMA", source="open", params=[2]),
        Study(name="EMA", params=[3]),
        Study(name="RSI", params=[2]),
        Study(name="OBV", params=[]),
    ]
    rows[2]["state"] = "Forming"
    calculate(rows, studies)
    assert rows[2]["values"] == [(103,), (101,), (103,), (100,), (20,)]
    assert rows[3]["values"][2] == (101.5,)
    assert rows[3]["values"][3][0] == pytest.approx(100 / 3)
    assert rows[3]["values"][4] == (10,)
    strategy = SMACrossOverStrategy({"fast_period": 2, "slow_period": 3})
    strategy.on_new_candle([SimpleNamespace(**r) for r in rows])
    assert strategy.slow_sma == rows[-1]["values"][0][0]
    flat = [dict(rows[0], open=100, high=100, low=100)] * 50
    for name in ("RSI", "ADX", "Stochastic"):
        assert lines(flat, Study(name=name, params=DEFAULTS[name]))[0][-1] is None


def test_gaps_missing_volume_session_reset_and_noninterference():
    rows = sample(12)
    rows[2]["volume"] = None
    rows[5]["breakBefore"] = True
    rows[7]["state"] = "Incomplete"
    for i in range(9, 12):
        rows[i].update(session=2, opening=i == 9)
    studies = [
        Study(name=n, params=p)
        for n, p in [("VWAP", []), ("OBV", []), ("Volume MA", [2]), ("SMA", [2])]
    ]
    calculate(rows, studies)
    assert rows[3]["values"] == [(None,), (None,), (None,), (102.5,)]
    assert rows[4]["values"][2] == (10,)
    assert rows[5]["values"][3] == (None,)
    assert rows[7]["values"] == [[], [], [], []]
    assert rows[8]["values"][0] == (None,)
    assert rows[10]["values"][0] == (109.5,)
    assert rows[10]["values"][3] == (109.5,)


@pytest.mark.parametrize(
    "name,params",
    [
        ("MACD", [15, 12, 9]),
        ("ATR", [0]),
        ("SMA", [2.5]),
        ("Other", []),
        ("VWAP", [1]),
        ("EMA", [float("inf")]),
    ],
)
def test_invalid_study(name, params):
    with pytest.raises(ValueError):
        Study(name=name, params=params)


@pytest.mark.parametrize(
    "interval,count",
    [
        ("1m", 375),
        ("3m", 125),
        ("5m", 75),
        ("10m", 38),
        ("15m", 25),
        ("30m", 13),
        ("1h", 7),
    ],
)
def test_chart_all_intraday_intervals(service, interval, count):
    store(service.archive, range(375))
    rows, meta, more = history(
        service.service, example(), Query(instrument=CASH, interval=interval), END
    )
    assert len(rows) == count and not more
    assert rows[-1]["end"] == END and rows[-1]["interest"] == 374
    assert sum(r["volume"] for r in rows) == 3750
    assert meta["basis"] == "raw" and not meta["gaps"]


def test_daily_missing_never_synthesized_and_revision_is_pinned(service):
    from tests.market_data.test_history import DATA, PriceBar

    store(service.archive, range(375))
    q = Query(instrument=CASH, interval="1d")
    with pytest.raises(Conflict):
        history(service.service, example(), q, END)
    d = DATA.model_copy(update={"interval": "1d"})
    bar = PriceBar(
        start=START, end=END, open=101, high=105, low=99, close=104, volume=4000
    )
    with service.archive.connection(True) as db:
        service.archive.write(db, [(d, bar, {"file": "file"})], 1, "test", confirm=True)
    rows, meta, _ = history(service.service, example(), q, END)
    assert rows[0]["close"] == 104 and rows[0]["kind"] == "Independent"
    assert rows[0]["acquisition"] == ["CSV"] and meta["warnings"]


def test_protected_chart_rights_studies_pagination_and_coverage(
    service, request, rights
):
    owner = request.getfixturevalue("owner_store")
    path = "/api/market/charts"
    with browser() as client:
        query = {
            "instrument": CASH,
            "interval": "1m",
            "limit": 2,
            "studies": [{"name": "SMA", "params": [2]}],
        }
        assert client.post(path, json=query).status_code in (401, 403)
        signin(client, owner)
        store(service.archive, [0, 1, 3, 4])
        response = client.post(path, json=query)
        assert response.status_code == 200, response.text
        view = response.json()
        assert view["more"] and view["rows"][0]["breakBefore"]
        assert view["rows"][0]["values"] == [[None]]
        assert view["rows"][1]["values"] == [[101]]
        assert view["detail"]["gaps"]
        assert (
            client.post(path, json=query | {"limit": 4}).json()["rows"][-2:]
            == view["rows"]
        )
        assert client.post(path, json=query | {"interval": "2m"}).status_code == 422
        rights.write_text("{}")  # the owner's Angel One data needs no permission file
        assert client.post(path, json=query).status_code == 200
        assert not client.get("/api/market/history").json()["jobs"]


def test_replay_uses_available_prefix_only_and_respects_shortened_close():
    bars = [
        SimpleNamespace(timestamp=START + i * MIN, **row)
        for i, row in enumerate(sample(7))
    ]
    result = SimpleNamespace(bar_records=bars, timeframe="1m")
    market = {
        "calendar": [
            {"opening": START.isoformat(), "close": (START + 7 * MIN).isoformat()}
        ]
    }
    early = recorded(result, market, 2, "5m")
    assert (
        len(early) == 1 and early[0]["high"] == 103 and early[0]["state"] == "Forming"
    )
    assert early[0]["volume"] == 30 and early[0]["interest"] == 2
    final = recorded(result, market, 6, "5m")
    assert final[0]["close"] == 104 and final[-1]["end"] == START + 7 * MIN
    assert all(r["state"] == "Complete" for r in final)
    assert recorded(result, market, 2, "5m") == early
    with pytest.raises(Conflict):
        recorded(result, None, 2, "5m")
    with pytest.raises(Conflict):
        aggregate(final, "5m", "1m")
    del bars[1]
    assert recorded(result, market, 3, "5m")[0]["state"] == "Incomplete"


@pytest.mark.parametrize("volume", [5, None])
def test_observing_live_updates_does_not_deliver_provisional_prices(volume):
    stream = Stream(CASH, ONE)

    def tick(n, seconds, price):
        at = START + timedelta(seconds=seconds)
        msg = message(
            n, at, price, None if volume is None else n * volume, open_interest=n
        )
        assert stream.accept(msg, at, SESSION)
        assert not stream.accept(msg, at, SESSION)
        return live_rows(stream, example(), at)

    tick(1, 0, 10000)
    rows = tick(2, 20, 10100)
    assert len(rows) == 1 and rows[-1]["high"] == 101 and rows[-1]["state"] == "Forming"
    assert stream.completed is None
    rows = tick(3, 60, 10200)
    assert len(rows) == 2 and rows[0]["state"] == "Complete"
    assert rows[0]["interest"] == 2 and rows[1]["state"] == "Forming"
    assert rows[0]["volume"] == (10 if volume else None)
    stream.interrupt("Stale")
    assert len(live_rows(stream, example(), START + MIN)) == 1


def test_shared_live_chart_subscriptions(service, rights, monkeypatch):
    grant = json.loads(rights.read_text())
    grant["angelone"]["live"] = {CASH: {"exchange": 1, "quote": True, "divisor": 100}}
    rights.write_text(json.dumps(grant))
    monkeypatch.setattr(provider, "status", lambda: {"authentication": "Authenticated"})
    monkeypatch.setattr(provider, "tokens", lambda: (None, None))
    monkeypatch.setattr(provider, "received", lambda at: None)
    app = service.service
    hub = app.live
    q = Query(instrument=CASH, interval="1m", live=uuid4())
    live(app, example(), q, START)
    other = q.model_copy(update={"live": uuid4()})
    live(app, example(), other, START)
    hub.socket = Socket()
    hub.connected = True
    hub.maintain(START)
    hub.receive(hub.socket, message(), START)
    hub.release(str(other.live))
    rows, detail, _ = live(app, example(), q, START)
    assert rows[-1]["close"] == 100 and detail["freshness"] == "Live"
    assert len(hub.streams) == 1
    hub.release(str(q.live))
    assert not hub.streams


def test_template_backup_restore_and_stale_save(env):
    study = {"name": "EMA", "params": [9], "color": "#aa22ff"}
    prefs = Preferences(
        version=0,
        instrument=CASH,
        templates={"Trend": [study]},
        views={"Market": {"kind": "Bar", "studies": [study], "sizes": [300, 90]}},
    )
    assert save_charts(prefs) == {"version": 1}
    assert save_charts(prefs).status_code == 409
    before = saved("charts")
    backup = env.service.create()

    def verify(paths):
        raw = sql(
            paths["owner"], "select payload from inputs where workspace='charts'"
        )[0][0]
        assert json.loads(raw) == before["values"]
        assert "instrument" not in json.loads(raw)["templates"]["Trend"][0]

    env.service.verify(backup["id"], inspect=verify)
    assert saved("charts") == before


def test_independent_live_daily_fields_and_interruption(service, rights, monkeypatch):
    grant = json.loads(rights.read_text())
    grant["angelone"]["live"] = {CASH: {"exchange": 1, "quote": True, "divisor": 100}}
    rights.write_text(json.dumps(grant))
    monkeypatch.setattr(provider, "status", lambda: {"authentication": "Authenticated"})
    monkeypatch.setattr(provider, "tokens", lambda: (None, None))
    monkeypatch.setattr(provider, "received", lambda at: None)
    app = service.service
    hub = app.live
    q = Query(instrument=CASH, interval="1d", live=uuid4())
    assert not live(app, example(), q, START)[0]
    hub.socket = Socket()
    hub.connected = True
    hub.maintain(START)
    hub.receive(
        hub.socket,
        message(
            open_price_of_the_day=9900,
            high_price_of_the_day=11000,
            low_price_of_the_day=9800,
        ),
        START,
    )
    rows, detail, _ = live(app, example(), q, START)
    assert rows[0]["open"] == 99 and rows[0]["high"] == 110 and rows[0]["low"] == 98
    assert rows[0]["state"] == "Forming" and detail["freshness"] == "Live"
    hub.connected = False
    rows, detail, _ = live(app, example(), q, START + MIN)
    assert rows[0]["close"] == 100 and detail["freshness"] == "Disconnected"
    assert not service.archive.datasets()


def test_saved_open_levels_and_version(request):
    execute = request.getfixturevalue("saved_run")
    result = execute()
    assert all("indicator_version" in r.decision_snapshot for r in result.bar_records)
    positions = [r for r in result.bar_records if r.position_size]
    assert positions and all(
        r.decision_snapshot["stop_price"] is not None
        and r.decision_snapshot["entry_price"] > 0
        for r in positions
    )
