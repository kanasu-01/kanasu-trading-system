"""Practice mode: saved candles played through Paper Trading, with no broker."""

import json
import sqlite3
from contextlib import closing
from datetime import timedelta
from pathlib import Path
from time import monotonic, sleep
from types import SimpleNamespace

import pytest

from api import named_history, paper_history, paper_service
from api.paper_chart import chart, drawn, plan
from api.paper_view import view
from api.practice_service import PracticeDesk, PracticeService
from api.routes import paper_routes
from core.entities.candle import Candle
from core.market_data.reference import IST
from core.paper_trading.practice import SavedCandles, price_path
from core.research.activities import Conflict
from core.strategies.conditions import Expression
from core.strategies.definition import RuleLogic
from tests.market_reference import START
from tests.paper_trading.test_paper_service import DAY, backup, world  # noqa: F401

FIVE = timedelta(minutes=5)


def save(path, symbol, interval, candles):
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS candles(dataset_key TEXT, timestamp_iso TEXT,"
            "open_price REAL, high_price REAL, low_price REAL, close_price REAL, volume REAL)"
        )
        key = json.dumps(
            {"symbol": symbol, "timeframe": interval, "timezone": "Asia/Kolkata"},
            sort_keys=True, separators=(",", ":"),
        )
        db.executemany(
            "INSERT INTO candles VALUES(?,?,?,?,?,?,?)",
            [(key, c.timestamp.isoformat(), c.open, c.high, c.low, c.close, c.volume)
             for c in candles],
        )


def flat(day, price=100):
    return [Candle(day + i * FIVE, price, price, price, price, 1000) for i in range(75)]


def moving_day(day):
    """A signal in the first candle, then a candle that falls through the stop."""
    rows = flat(day, 104)
    rows[0] = Candle(day, 100, 102, 100, 102, 1000)
    rows[1] = Candle(day + FIVE, 103, 103, 103, 103, 1000)
    rows[2] = Candle(day + 2 * FIVE, 103, 104, 97, 104, 1000)
    return rows


@pytest.fixture
def practice(world, monkeypatch):
    def no_broker(*args, **kwargs):
        raise AssertionError("Practice must not ask the broker")

    for module, name in ((paper_history, "fetch"), (paper_history, "recover"),
                         (paper_history, "channel_for"), (paper_service, "angelone_feed")):
        monkeypatch.setattr(module, name, no_broker)
    path = Path("saved.sqlite3").resolve()
    save(path, "ABC", "5m", flat(DAY - timedelta(days=1)) + moving_day(DAY)
         + flat(DAY + timedelta(days=1), 104))
    service = PracticeService(world.service.history.service, path)
    service.chosen = str(world.setup)
    return service


def start(service, **changes):
    values = {"setup": service.chosen, "date": DAY.date(), "speed": 1, **changes}
    service.practice("start", **values)


def play_day(service):
    day = service.now.date()
    while service.state == "playing" and service.now.date() == day:
        service.advance(1800)


def test_prices_move_open_low_high_close_inside_a_candle():
    candle = Candle(START, 100, 110, 90, 105, 3000)
    path = price_path([candle], FIVE)
    prices = [price for _, price, _ in path]
    assert prices[0] == 100 and prices[-1] == 105
    assert prices.index(90) < prices.index(110)
    assert min(prices) == 90 and max(prices) == 110
    assert path[0][0] > START and path[-1][0] < START + FIVE
    volumes = [volume for _, _, volume in path]
    assert volumes == sorted(volumes) and volumes[-1] == 3000


def test_larger_candles_are_built_only_from_complete_smaller_ones(tmp_path):
    path = tmp_path / "saved.sqlite3"
    save(path, "ABC", "5m", moving_day(DAY)[:5])
    saved = SavedCandles(path)
    slots = [(DAY, DAY + 3 * FIVE), (DAY + 3 * FIVE, DAY + 6 * FIVE)]
    found = saved.slots("ABC", "15m", slots)
    first = found[DAY]
    assert (first.open, first.high, first.low, first.close, first.volume) == (100, 104, 97, 104, 3000)
    assert list(found) == [DAY]
    assert saved.intervals("ABC", "1m") == [] and saved.days({"ABC"}) == [DAY.date()]


def test_a_practice_day_buys_and_takes_the_stop_without_a_broker(practice):
    start(practice)
    shown = view(practice)
    assert shown["practice"]["state"] == "playing" and shown["account"]["cash"] == 100000
    assert shown["practice"]["setup"] == practice.chosen and shown["setups"][0]["on"]
    practice.advance(60 + 301)  # to just after the first candle
    trade, = view(practice)["trades"]
    assert trade["buy_price"] == 103 and trade["sell_price"] is None

    practice.advance(10 * 60)
    trade, = view(practice)["trades"]
    assert 97 <= trade["sell_price"] <= 98, trade
    play_day(practice)  # runs on into the next saved day
    assert practice.state == "playing" and practice.now.date() == DAY.date() + timedelta(days=1)
    play_day(practice)
    assert practice.state == "finished"
    shown = view(practice)
    assert shown["account"]["cash"] == shown["account"]["total"]
    assert any("Practice finished" in i["text"] for d in shown["days"] for i in d["items"])


def test_pause_play_stop_and_start_again_from_zero(practice):
    start(practice, money=5000)
    practice.advance(60 + 301)
    practice.practice("pause")
    paused_at = practice.now
    practice.advance(3600)
    assert practice.now == paused_at and view(practice)["practice"]["state"] == "paused"
    practice.practice("continue", speed=4)
    assert practice.state == "playing" and practice.speed == 4
    practice.practice("continue", speed=0.5)  # the speed can change while playing
    assert practice.speed == 0.5
    with pytest.raises(Conflict, match="listed speeds"):
        practice.practice("continue", speed=60)
    practice.practice("stop")
    assert practice.state == "stopped" and view(practice)["trades"]
    practice.practice("continue")  # Stop is final; only Start begins again
    assert practice.state == "stopped"

    start(practice, money=7000)
    shown = view(practice)
    assert not shown["trades"] and shown["account"]["cash"] == 7000
    assert shown["practice"]["run"] == 2
    with pytest.raises(Conflict, match="saved candles"):
        start(practice, date=(DAY + timedelta(days=30)).date())
    with pytest.raises(Conflict, match="named setup"):
        start(practice, setup="no such setup")
    offered, = shown["practice"]["setups"]
    assert (offered["first"], offered["last"]) == (
        DAY.date() - timedelta(days=1), DAY.date() + timedelta(days=1)
    )


def today_of(service, setup):
    shown = chart(service, setup, live=False)
    return [c for c in shown["candles"] if c["start"].startswith(DAY.date().isoformat())]


def today(service):
    return today_of(service, service.chosen)


def test_the_practice_chart_shows_whole_candles_only_up_to_the_practice_time(practice):
    start(practice)
    practice.advance(60 + 630)  # two candles have ended; the third is 30 seconds old
    assert [c["close"] for c in today(practice)] == [102, 103]
    assert not any(c["forming"] for c in today(practice))
    shown = chart(practice, practice.chosen, live=False)
    assert shown["message"] == "" and len(shown["candles"]) > 2  # with earlier candles
    assert all(len(line["values"]) == len(shown["candles"]) for line in shown["lines"])
    trade, = shown["trades"]
    assert trade["buy_price"] == 103
    # The position's stop and target after each candle, for going back.
    last = shown["candles"][-1]
    assert last["stop"] is not None and last["stop"] < 103


def test_the_chart_opens_with_250_earlier_candles_and_trading_is_unchanged(practice, tmp_path):
    days = (DAY - timedelta(days=back) for back in range(1, 15))
    earlier = [c for day in days if day.weekday() < 5 for c in flat(day)]
    path = tmp_path / "long.sqlite3"
    save(path, "ABC", "5m", earlier + moving_day(DAY))
    service = PracticeService(practice.history.service, path)
    service.chosen = practice.chosen
    start(service)

    shown = chart(service, service.chosen, live=False)
    assert 250 <= len(shown["candles"]) <= len(earlier)
    assert all(c["start"] < DAY.isoformat() for c in shown["candles"])
    average, = shown["lines"]  # drawn across every earlier candle
    assert average["name"] == "EMA 2" and average["values"][-200:] == [100.0] * 200

    service.advance(60 + 301)  # the same first purchase as with one earlier day
    trade, = view(service)["trades"]
    assert trade["buy_price"] == 103


def test_scrolling_back_loads_more_saved_candles_in_practice(practice, tmp_path):
    days = (DAY - timedelta(days=back) for back in range(1, 29))
    christmas = (DAY.year - 1, 12, 25)  # An exchange holiday: no session that day.
    earlier = [c for day in days
               if day.weekday() < 5 and (day.year, day.month, day.day) != christmas
               for c in flat(day)]
    path = tmp_path / "longer.sqlite3"
    save(path, "ABC", "5m", earlier + moving_day(DAY))
    service = PracticeService(practice.history.service, path)
    service.chosen = practice.chosen
    start(service)
    first = chart(service, service.chosen, live=False)
    assert first["back"] == 0 and first["more"]

    wider = chart(service, service.chosen, live=False, back=250)
    assert wider["back"] == 250 and wider["more"]
    assert len(wider["candles"]) == len(first["candles"]) + 250
    assert wider["candles"][250:] == first["candles"]
    starts = [c["start"] for c in wider["candles"]]
    assert starts == sorted(set(starts))
    average, = wider["lines"]  # the line runs on across what were its first candles
    assert average["values"][1:] == [100.0] * (len(starts) - 1)

    everything = chart(service, service.chosen, live=False, back=20000)
    assert len(everything["candles"]) == len(earlier) and not everything["more"]


def test_a_missing_saved_candle_does_not_end_the_scrolling_back(practice, tmp_path):
    days = (DAY - timedelta(days=back) for back in range(1, 29))
    earlier = [c for day in days if day.weekday() < 5 for c in flat(day)]
    del earlier[5 * 75 + 10]  # one candle of the sixth day back
    path = tmp_path / "gap.sqlite3"
    save(path, "ABC", "5m", earlier + moving_day(DAY))
    service = PracticeService(practice.history.service, path)
    service.chosen = practice.chosen
    start(service)

    shown = chart(service, service.chosen, live=False, back=300)  # four whole days
    assert len(shown["candles"]) == 599 and shown["more"]


def test_scrolling_back_downloads_only_the_missing_candles_for_real_paper(
    world, monkeypatch
):
    asked = []

    def fetch(listing, mapping, interval, period, exchange, **options):
        asked.append(period)
        return world.history(listing, mapping, interval, period, exchange)

    monkeypatch.setattr(named_history, "fetch", fetch)
    service = world.service
    service.set_start(100000)
    service.switch_setup(str(world.setup), True)
    service.switch_all(True)
    world.connect()
    key = str(world.setup)
    first = chart(service, key)
    runner = service.portfolio.runners[key]
    rules_saw = len(runner.strategy.rows), len(runner.processor.series)
    had = list(asked)

    wider = chart(service, key, back=250)
    assert len(wider["candles"]) == len(first["candles"]) + 250 and wider["more"]
    downloaded = asked[len(had):]
    assert downloaded and max(p.end for p in downloaded) <= min(p.start for p in had)
    assert (len(runner.strategy.rows), len(runner.processor.series)) == rules_saw

    assert chart(service, key, back=250)["candles"] == wider["candles"]
    assert len(asked) == len(had) + len(downloaded)


def candle_records(path):
    with closing(sqlite3.connect(path)) as db:
        return db.execute("SELECT count(*) FROM historical_events").fetchone()[0]


def test_practice_uses_the_candles_paper_and_backtest_saved(world, monkeypatch):
    real = world.service
    real.set_start(100000)
    real.switch_setup(str(world.setup), True)
    real.switch_all(True)
    world.connect()
    chart(real, str(world.setup))  # real Paper has downloaded and saved candles

    def no_broker(*args, **kwargs):
        raise AssertionError("Practice must not ask the broker")

    for module, name in ((named_history, "fetch"), (paper_history, "fetch"),
                         (paper_history, "recover"), (paper_history, "channel_for")):
        monkeypatch.setattr(module, name, no_broker)
    saved = Path(real.history.service.config.historical_database_path).resolve()
    count = candle_records(saved)
    assert count

    service = PracticeService(real.history.service, saved)
    offered, = service.practice_state()["setups"]
    assert offered["first"] and offered["last"] == DAY.date() - timedelta(days=1)
    service.chosen = str(world.setup)
    start(service, date=offered["last"])
    service.advance(60 + 301)
    shown = chart(service, service.chosen, live=False)
    assert shown["message"] == "" and len(shown["candles"]) > 150
    assert shown["candles"][-1]["start"].startswith(offered["last"].isoformat())
    assert candle_records(saved) == count

    # The owner's own Angel One data needs no permission file.
    Path("historical-access.json").write_text("{}")
    assert service.practice_state()["setups"][0]["last"] == offered["last"]


def test_a_long_unsaved_stretch_is_not_taken_for_holidays(practice, tmp_path):
    before, after = DAY - timedelta(days=21), DAY + timedelta(days=1)
    path = tmp_path / "apart.sqlite3"
    save(path, "ABC", "5m", flat(before) + flat(after))
    service = PracticeService(practice.history.service, path)
    instrument = view(service)["setups"][0]["instrument"]
    service.now = after + timedelta(hours=1)
    opened = service.history.sessions(instrument, DAY.date() - timedelta(days=10), DAY.date())
    assert opened  # these days are missing candles, not closed days


def test_real_paper_downloads_candles_with_no_permission_file(world):
    Path("historical-access.json").unlink()
    service = world.service
    service.set_start(100000)
    service.switch_setup(str(world.setup), True)
    service.switch_all(True)
    world.connect()
    shown = chart(service, str(world.setup))
    assert shown["message"] == "" and len(shown["candles"]) >= 250


def test_the_live_chart_adds_the_candle_still_being_formed(practice):
    start(practice)
    practice.advance(60 + 630)
    candles = chart(practice, practice.chosen)["candles"]
    forming = candles[-1]
    assert forming["forming"] and forming["start"].startswith(f"{DAY.date()}T09:25")
    # Only the prices already received: not the low of 97 or the close of 104 still to come.
    assert forming["open"] == forming["high"] == 103 and 101 < forming["low"] <= forming["close"]
    assert 0 < forming["volume"] < 1000


def test_a_setup_that_is_not_switched_on_says_how_to_see_its_chart(world, practice):
    real = world.service
    real.set_start(100000)
    shown = chart(real, str(world.setup))
    assert not shown["candles"] and "Switch this setup on" in shown["message"]


def test_the_chart_draws_what_the_rules_read():
    def number(value):
        return {"op": "number", "value": float(value)}

    def study(name, *params, output=0):
        return {"op": "indicator", "study": {"name": name, "params": params}, "output": output}

    def test(op, a, b):
        return {"op": op, "args": [a, b]}

    fast, slow = study("SMA", 2), study("SMA", 3)
    highest = {"op": "highest", "args": [{"op": "high"}], "length": 2, "offset": 1}
    entry = {"op": "All", "args": [
        test("crosses above", fast, slow),
        test(">", study("RSI", 2), number(60)),
        test(">", {"op": "close"}, highest),
    ]}
    rules = RuleLogic.model_validate(dict(
        style="Positional", schedules=[dict(windows=[dict(
            start=dict(basis="IST", minutes=555), end=dict(basis="IST", minutes=900),
        )], weekdays=[0])],
        long=dict(
            entry=entry, exit=test("<", {"op": "close"}, number(95)),
            protectionEnabled=False, sizes=[dict(method="Quantity", amount="1")],
        ),
    ))
    studies, windows, fixed = plan(rules)
    assert sorted((s.name, where) for s, where in studies.items()) == [
        ("RSI", "RSI"), ("SMA", "price"), ("SMA", "price"),
    ]
    assert list(fixed) == [("RSI", 60.0), ("price", 95.0)]
    rows = [
        dict(state="Complete", session="", breakBefore=False, open=c, high=c, low=c,
             close=c, volume=10)
        for c in (100, 102, 101, 105, 104)
    ]
    lines = {line["name"]: line for line in drawn(rules, rows)}
    assert lines["SMA 2"]["values"] == [None, 101, 101.5, 103, 104.5]
    assert lines["SMA 2"]["pane"] == "price" and lines["RSI 2"]["pane"] == "RSI"
    assert lines["60"]["pane"] == "RSI" and lines["95"]["values"] == [95.0] * 5
    level, = windows
    # The highest of the two candles before each one, as the rule reads it.
    assert lines[level]["values"] == [None, None, 102, 102, 105]
    assert Expression.model_validate(highest).describe() == level
    # Where the rules start again, so do the lines.
    assert lines["SMA 2"]["values"] != {
        line["name"]: line for line in drawn(rules, rows, since=3)
    }["SMA 2"]["values"]


def test_a_holiday_the_calendar_does_not_list_is_not_a_gap(practice, tmp_path):
    before, after = DAY - timedelta(days=1), DAY + timedelta(days=1)
    path = tmp_path / "holiday.sqlite3"
    save(path, "ABC", "5m", flat(before) + flat(after))  # DAY has nothing saved
    save(path, "ABC", "15m", [Candle(DAY + timedelta(hours=9), 1, 1, 1, 1, 1)])  # evening only
    service = PracticeService(practice.history.service, path)
    instrument = view(service)["setups"][0]["instrument"]
    service.now = after + timedelta(hours=1)
    opened = service.history.sessions(instrument, before.date(), after.date())
    assert [s.start.date() for s in opened] == [before.date(), after.date()]
    assert service._saved_days("ABC") == [before.date(), after.date()]


def test_next_candle_moves_one_candle_and_stays_paused(practice):
    def complete():
        return [c["close"] for c in today(practice)]

    start(practice)
    assert practice.now.strftime("%H:%M") == "09:14"
    practice.practice("next")  # also pauses when it was playing
    assert practice.state == "paused" and practice.now.strftime("%H:%M:%S") == "09:20:30"
    assert complete() == [102]
    trade, = view(practice)["trades"]  # the first candle's signal is already filled
    assert trade["buy_price"] == 103 and trade["sell_price"] is None

    practice.practice("next")
    assert practice.now.strftime("%H:%M:%S") == "09:25:30" and complete() == [102, 103]

    practice.practice("continue")
    practice.advance(6 * 3600)  # to just before the close
    practice.practice("pause")
    while practice.now.date() == DAY.date():
        practice.practice("next")
    # The step that closed the day went on to the next day's first candle.
    assert practice.state == "paused" and practice.now.strftime("%H:%M:%S") == "09:20:30"


def files(*paths):
    return {str(p): p.read_bytes() for p in paths}


def real_records(world):
    control = world.service.control
    return control.read(), control.journal()


def test_practice_in_the_same_server_never_touches_real_paper(world, practice):
    real = world.service
    real.set_start(250000)
    real.switch_setup(str(world.setup), True)
    ledger = real.account.store.path
    saved = practice.saved_candles.path
    before_records, before_files = real_records(world), files(ledger, saved)

    world.now = DAY + timedelta(hours=1)  # the market is open for real Paper
    start(practice, money=5000)
    practice.advance(20 * 60 + 301)
    practice.practice("pause")
    practice.practice("next")
    practice.practice("stop")
    start(practice, money=6000)
    practice.close()

    assert real_records(world) == before_records
    assert files(ledger, saved) == before_files
    real.account.load()
    assert real.account.cash == 250000 and before_records[0]["all"] is False
    assert practice.account.store.path != ledger
    assert practice.account.store.path.parent.name == "paper_practice"


def test_a_new_run_of_kanasu_starts_practice_from_zero(practice):
    start(practice)
    practice.advance(60 + 301)
    assert view(practice)["trades"]
    practice.close()

    again = PracticeService(practice.history.service, practice.saved_candles.path)
    shown = view(again)
    assert shown["practice"]["state"] == "ready" and not shown["trades"]
    assert not shown["account"]["opened"] and shown["practice"]["setup"] is None


def test_practice_runs_while_real_paper_trades_in_market_hours(world, practice):
    real = world.service
    real.set_start(100000)
    real.switch_setup(str(world.setup), True)
    real.switch_all(True)
    world.now = DAY + timedelta(hours=1)
    start(practice)
    practice.practice("next")
    practice.practice("next")
    assert practice.state == "paused" and len(today(practice)) == 2
    assert real.control.read()["all"] is True
    assert "blocked" not in view(practice)["practice"]


def test_practice_plays_whole_candles_by_itself(world, practice):
    activities = world.service.history.service
    save(Path(activities.config.historical_database_path).resolve(), "ABC", "5m",
         flat(DAY - timedelta(days=1)) + moving_day(DAY))
    desk = PracticeDesk(activities)
    try:
        service = desk.open()  # its own loop is running
        service.practice("start", setup=str(world.setup), date=DAY.date(), speed=4)
        deadline = monotonic() + 30
        while monotonic() < deadline:
            with service.lock:
                if len(today_of(service, str(world.setup))) >= 3:
                    break
            sleep(0.1)
        service.practice("pause")
        assert len(today_of(service, str(world.setup))) >= 3
        assert service.now.strftime("%S") == "30"  # it rests after a whole candle
    finally:
        desk.close()


def test_practice_addresses_are_separate_from_the_real_ones(world, practice):
    activities = world.service.history.service
    save(Path(activities.config.historical_database_path).resolve(), "ABC", "5m",
         flat(DAY - timedelta(days=1)) + moving_day(DAY))
    desk = PracticeDesk(activities)
    world.now = DAY + timedelta(hours=8)
    request = SimpleNamespace(app=SimpleNamespace(
        state=SimpleNamespace(practice=desk, paper=world.service)
    ))
    try:
        shown = paper_routes.read_practice(request)
        assert shown["practice"]["state"] == "ready" and desk.open() is desk.service
        paper_routes.practice(request, paper_routes.Practice(
            action="start", setup=world.setup, date=DAY.date(),
        ))
        assert paper_routes.read(request)["on"] is False
        assert "practice" not in paper_routes.read(request)
        assert paper_routes.practice_chart(request, world.setup)["candles"]
        assert not paper_routes.price_chart(request, world.setup)["candles"]
    finally:
        desk.close()
    with pytest.raises(Conflict, match="not running"):
        paper_routes.read_practice(SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace())))


def test_real_time_waits_as_long_as_a_candle_takes(practice):
    start(practice, speed=1)
    assert practice._wait() == 0.6
    practice.practice("continue", speed=0)
    assert practice._wait() == 300 and practice.due == 0
    practice.practice("continue", speed=4)
    assert practice._wait() == 0.15
