"""A daily setup must keep the candle it followed, and act on it at the next session."""

import json
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import pytest

from api import named_history, paper_history
from api.activity_service import ActivityService
from api.paper_service import PaperService
from api.paper_view import view
from core.config.app_config import AppConfig
from core.entities.candle import Candle
from core.execution.charge_schedule import ChargeProfile
from core.execution.instructions import ExecutionSettings, Slippage
from core.market_data.reference import IST, Catalogue
from core.strategies.library import Action, NamedSetup, manage, save_setup
from tests import test_backup
from tests.market_reference import ABC, START, example
from tests.paper_trading.test_paper_service import DAY, Now, World
from tests.strategies.test_library import example_draft, publish

backup = test_backup.env
CLOSE = DAY.replace(hour=15, minute=30)


class Daily(World):
    """Earlier days have one daily candle each. Later ones appear once published."""

    asked = []
    refuse = False

    def __init__(self, factory):
        self.published = {}  # day -> close
        super().__init__(factory)

    def history(self, listing, mapping, interval, period, exchange, **options):
        self.asked.append(period.end)
        if self.refuse and period.end > DAY:
            raise RuntimeError("AngelOne historical data request failed")
        rows, day = [], period.start.astimezone(IST).date()
        while day <= period.end.astimezone(IST).date():
            at = START.replace(year=day.year, month=day.month, day=day.day, hour=0, minute=0)
            close = 100 if day < DAY.date() else self.published.get(day)
            if close and day.weekday() < 5 and period.start <= at < period.end:
                rows.append(Candle(at, close, close, close, close, 1000))
            day += timedelta(days=1)
        return rows


@pytest.fixture
def world(backup, monkeypatch):
    full = example()
    far, early = START + timedelta(days=400), START - timedelta(days=900)
    listing = full.listing(ABC, START).model_copy(
        update={"tick": None, "lot": None, "end": far, "start": early})
    bindings = [b.model_copy(update={"end": far, "start": early, "known": early})
                for b in full.bindings if b.instrument == ABC]
    book = Catalogue.model_validate(full.model_dump() | {
        "listings": [listing], "sessions": [], "bindings": bindings,
        "membership": (), "prices": (), "coverage": (),
    })
    rights = Path("historical-access.json")
    rights.write_text(json.dumps({"angelone": {
        "until": "2099-01-01T00:00:00Z", "from": "2023-01-01T00:00:00+05:30",
        "through": "2099-01-01T00:00:00+05:30", "instruments": [ABC],
        "use": True, "obtain": True, "retain": True, "backup": True,
        "convention": "IST open INR", "intervals": ["1d"], "exchange": {ABC: "NSE"},
        "spacing_seconds": 1, "live": {ABC: {"exchange": 1, "divisor": 100, "quote": True}},
    }}))
    monkeypatch.setenv("KANASU_HISTORY_RIGHTS", str(rights))
    monkeypatch.setattr(named_history, "sleep", lambda _: None)
    activities = ActivityService(AppConfig(
        research_database_path="research.sqlite3", historical_database_path="history.sqlite3",
        research_artifact_root="artifacts",
    ))
    activities.market.current = lambda version=None: (book, 1)
    made = Daily(lambda w: PaperService(activities, feed=w.feed, clock=lambda: w.now, loader=Now()))
    made.asked = []
    monkeypatch.setattr(named_history, "fetch", made.history)
    monkeypatch.setattr(paper_history, "fetch", made.history)
    monkeypatch.setattr(paper_history, "sleep", lambda _: None)
    made.strategy, made.setup = uuid4(), uuid4()
    with backup.owner.transaction() as (db, now):
        draft = example_draft(2)
        draft.rules.update(style="Positional", leave=None, cutoff=None, schedules=[{"windows": [{
            "start": {"basis": "After open", "minutes": 0},
            "end": {"basis": "Before close", "minutes": 0}}]}])
        draft.rules["long"].update(protectionEnabled=False, protections=[],
                                   sizes=[{"method": "Capital", "amount": 1000}])
        publish(db, made.strategy, draft)
        manage(db, made.strategy, 1, uuid4(), now, Action(kind="Make reusable"),
               lambda _: (False, False))
        setup = NamedSetup(
            name="Daily", revision=2, exchange="NSE", signal=ABC, interval="1d", capital=10000,
            settings=ExecutionSettings(
                resolution="1d", charges=ChargeProfile(name="Fixture zero", mode="Zero"),
                entry=Slippage(unit="Zero", amount=0), exit=Slippage(unit="Zero", amount=0),
            ),
        )
        save_setup(db, made.strategy, made.setup, setup, 2, uuid4(), now, book)
    made.service.set_start(1000000)
    made.service.switch_setup(str(made.setup), True)
    made.service.switch_all(True)
    made.now = DAY - timedelta(minutes=10)  # 09:05, before the open
    made.service.step()
    made.service.step()
    made.feeds[-1].on_open()
    made.service.step()
    return made


def follow(world):
    """A rising price all day, one a minute, up to the last second of the session."""
    while world.now < DAY:  # a jump would look like a PC that had slept
        world.now += timedelta(minutes=1)
        world.service.step()
    minute = 0
    while world.now < CLOSE - timedelta(seconds=1):
        world.send(101 + minute * 0.01)
        world.service.step()
        world.now = min(world.now + timedelta(minutes=1), CLOSE - timedelta(seconds=1))
        minute += 1
    world.send(105)
    world.service.step()
    world.asked.clear()
    return next(iter(world.service.portfolio.runners.values()))


def assert_kept(world, runner):
    assert runner.last_completed == DAY
    assert world.asked == []  # taken from live prices, not asked from the broker
    assert runner.waiting_entry is not None


@pytest.mark.parametrize("seconds", [(0, 1, 2, 3, 4, 9, 10, 11, 60, 120), (45,), (110,)])
def test_last_candle_is_completed_at_the_close(world, seconds):
    """On time, late, or very late: the day's candle is kept and gives its signal."""
    runner = follow(world)
    for after in seconds:
        world.now = CLOSE + timedelta(seconds=after)
        world.service.step()
    assert_kept(world, runner)
    assert world.service.feed is None


def test_price_after_the_close_does_not_lose_the_candle(world):
    runner = follow(world)
    world.now = CLOSE + timedelta(seconds=4)
    world.send(106)
    world.service.step()
    assert_kept(world, runner)


def test_signal_at_the_close_buys_at_the_next_session(world):
    runner = follow(world)
    for after in (3, 30, 70, 600):
        world.now = CLOSE + timedelta(seconds=after)
        world.service.step()
    assert_kept(world, runner)
    world.now = DAY + timedelta(days=1) - timedelta(minutes=10)  # 09:05 next morning
    world.service.step()
    world.service.step()
    world.feeds[-1].on_open()
    world.service.step()
    while world.now < DAY + timedelta(days=1):
        world.now += timedelta(minutes=1)
        world.service.step()
    world.now = DAY + timedelta(days=1, seconds=5)
    world.send(106)
    world.service.step()
    runner = next(iter(world.service.portfolio.runners.values()))
    assert runner.position is not None and runner.position.entry_price == 106


def break_feed(world):
    """The connection drops and comes back, so today's candle is not followed whole."""
    world.feeds[-1].on_lost()
    world.service.step()
    world.now += timedelta(seconds=10)
    world.service.step()
    world.feeds[-1].on_open()
    world.service.step()


def broken_day(world):
    """As follow(), with a short break at midday."""
    while world.now < DAY:
        world.now += timedelta(minutes=1)
        world.service.step()
    for minute in range(360):
        if minute == 180:
            break_feed(world)
        world.send(101 + minute * 0.01)
        world.service.step()
        world.now += timedelta(minutes=1)
    world.now = CLOSE - timedelta(seconds=1)
    world.send(105)
    world.service.step()
    world.asked.clear()


def only(world):
    runner, = world.service.portfolio.runners.values()
    return runner


def missing(world):
    """Days with a gap since DAY. The made-up calendar has an older unrelated one."""
    return [start.date() for start, _ in only(world).strategy.gaps if start >= DAY]


def later(world, moment):
    world.now = moment
    world.service.step()
    world.service.step()


def morning(world, day=1):
    """Connect before the open of a later day."""
    later(world, DAY + timedelta(days=day) - timedelta(minutes=10))
    world.feeds[-1].on_open()
    world.service.step()


def first_price(world, price, day=1, seconds=5):
    while world.now < DAY + timedelta(days=day):
        world.now += timedelta(minutes=1)
        world.service.step()
    world.now = DAY + timedelta(days=day, seconds=seconds)
    world.send(price)
    world.service.step()


def fills(world):
    return [o for o in view(world.service)["orders"] if o["status"] == "Filled"]


def test_missed_daily_candle_is_fetched_and_bought_once_at_the_next_open(world):
    broken_day(world)
    assert only(world).waiting_entry is None
    world.published[DAY.date()] = 105
    for after in (70, 80, 2000):
        later(world, CLOSE + timedelta(seconds=after))
    runner = only(world)
    assert runner.last_completed == DAY and runner.waiting_entry is not None
    assert len(world.asked) == 1 and not missing(world)
    morning(world)
    first_price(world, 106)
    first_price(world, 107, seconds=60)
    assert only(world).position.entry_price == 106 and len(fills(world)) == 1


def test_refused_candle_is_asked_again_until_it_arrives(world):
    broken_day(world)
    world.refuse = True
    later(world, CLOSE + timedelta(seconds=70))
    assert "Waiting for the daily candle" in view(world.service)["setups"][0]["reason"]
    later(world, CLOSE + timedelta(minutes=5))
    assert len(world.asked) == 1  # not again for 15 minutes
    later(world, CLOSE + timedelta(minutes=20))
    assert len(world.asked) == 2 and not missing(world)
    world.refuse, world.published[DAY.date()] = False, 105
    later(world, CLOSE + timedelta(minutes=40))
    assert only(world).waiting_entry is not None


def test_candle_not_obtained_by_the_next_open_brings_no_order(world):
    broken_day(world)
    world.refuse = True
    later(world, CLOSE + timedelta(seconds=70))
    morning(world)
    first_price(world, 106)
    runner = only(world)
    assert runner.waiting_entry is None and runner.position is None
    assert missing(world) == [DAY.date()]
    assert "Missed the daily candle" in view(world.service)["setups"][0]["reason"]


def test_candle_arriving_after_the_next_open_never_buys(world):
    broken_day(world)
    world.refuse = True
    later(world, CLOSE + timedelta(seconds=70))
    world.refuse, world.published[DAY.date()] = False, 105
    later(world, DAY + timedelta(days=1, minutes=30))
    world.service = world.factory(world)
    later(world, world.now + timedelta(seconds=1))
    world.feeds[-1].on_open()
    world.service.step()
    world.send(106)
    world.service.step()
    runner = only(world)
    assert runner.last_completed == DAY and not missing(world)
    assert runner.waiting_entry is None and runner.position is None


def test_waiting_purchase_survives_a_restart_before_the_open(world):
    broken_day(world)
    world.published[DAY.date()] = 105
    later(world, CLOSE + timedelta(seconds=70))
    later(world, CLOSE + timedelta(seconds=80))
    world.service = world.factory(world)
    morning(world)
    first_price(world, 106)
    assert only(world).position.entry_price == 106 and len(fills(world)) == 1


def test_break_keeps_a_daily_purchase_only_until_the_open(world):
    follow(world)
    later(world, CLOSE + timedelta(seconds=70))
    morning(world)
    runner = only(world)
    assert runner.before_its_open(DAY + timedelta(days=1) - timedelta(minutes=5))
    assert not runner.before_its_open(DAY + timedelta(days=1, seconds=1))


def test_late_daily_candle_sells_what_is_held_at_the_next_live_price(world):
    follow(world)
    world.published[DAY.date()] = 105  # the broker has the first day when asked later
    later(world, CLOSE + timedelta(seconds=70))
    morning(world)
    first_price(world, 106)
    assert only(world).position is not None
    break_feed(world)  # the second day's candle is no longer whole
    world.refuse = True
    later(world, CLOSE + timedelta(days=1, seconds=70))
    morning(world, day=2)
    first_price(world, 106, day=2)
    assert only(world).position is not None  # the candle is still missing
    world.refuse, world.published[(DAY + timedelta(days=1)).date()] = False, 50
    later(world, DAY + timedelta(days=2, minutes=30))
    world.service = world.factory(world)
    later(world, world.now + timedelta(seconds=1))
    world.feeds[-1].on_open()
    world.service.step()
    assert only(world).processor.late_sale == 50
    world.now += timedelta(seconds=5)
    world.send(104)
    world.service.step()
    assert not world.service.account.holdings()
    assert len(fills(world)) == 2


@pytest.mark.parametrize("arrives", [True, False])
def test_purchase_is_dropped_when_its_whole_session_was_not_watched(world, arrives):
    follow(world)
    later(world, CLOSE + timedelta(seconds=70))
    assert only(world).waiting_entry is not None
    # Kanasu is off all of the next day and starts the morning after it.
    world.refuse = not arrives
    world.published = {DAY.date(): 105, (DAY + timedelta(days=1)).date(): 110}
    world.now = DAY + timedelta(days=2) - timedelta(minutes=10)
    world.service = world.factory(world)
    later(world, world.now + timedelta(seconds=1))
    world.feeds[-1].on_open()
    world.service.step()
    first_price(world, 108, day=2)
    assert not fills(world) or only(world).position.entry_time >= DAY + timedelta(days=2)
    cancelled = [o for o in view(world.service)["orders"] if o["status"] == "Cancelled"]
    assert any("session passed" in (o["reason"] or "") for o in cancelled)
    assert not world.service.failed and not world.service.portfolio.problems
