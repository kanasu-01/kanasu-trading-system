"""The background service with a made-up clock, made-up prices and no network."""

import json
from concurrent.futures import Future
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import pytest

from api import named_history, paper_history
from api.activity_service import ActivityService
from api.paper_chart import chart
from api.paper_service import PaperService
from api.paper_view import view
from core.config.app_config import AppConfig
from core.entities.candle import Candle
from core.execution.charge_schedule import ChargeProfile
from core.execution.instructions import ExecutionSettings, Slippage
from core.market_data.live_market_update import LiveMarketUpdate
from core.market_data.reference import Catalogue
from core.research.activities import Conflict
from core.strategies.library import (
    Action, NamedSetup, key, load, manage, read, save_setup,
)
from tests import test_backup
from tests.market_reference import ABC, START, example
from tests.strategies.test_library import example_draft, publish

backup = test_backup.env
STEP = timedelta(minutes=5)
DAY = START + timedelta(days=1)  # Tuesday 6 January 2026, 9:15 IST


class Now:
    """Loads at once, so a test never waits for a thread."""

    def submit(self, function, *args):
        future = Future()
        try:
            future.set_result(function(*args))
        except Exception as error:  # noqa: BLE001 - as an executor does
            future.set_exception(error)
        return future

    def shutdown(self, **kwargs):
        pass


class Feed:
    def __init__(self, on_open, on_update, on_lost, tokens):
        self.on_open, self.on_update, self.on_lost = on_open, on_update, on_lost
        self.tokens = set(tokens)
        self.closed = False

    def subscribe(self, tokens):
        self.tokens |= set(tokens)

    def close(self):
        self.closed = True


class World:
    def __init__(self, service_factory):
        self.now = DAY - timedelta(minutes=15)
        self.feeds = []
        self.prices = {}  # candle start -> close, for today's history
        self.login = True
        self.sequence = 0
        self.last = None
        self.factory = service_factory
        self.service = service_factory(self)
        self.strategy, self.setup = None, None

    def feed(self, *callbacks):
        if not self.login:
            raise RuntimeError("Provider authentication required")
        self.feeds.append(Feed(*callbacks))
        return self.feeds[-1]

    def history(self, listing, mapping, interval, period, exchange, **options):
        rows, at = [], period.start
        while at < period.end:
            if at.date() < DAY.date() or at in self.prices:
                close = self.prices.get(at, 100)
                rows.append(Candle(at, close, close, close, close, 1000))
            at += STEP
        return rows

    def at(self, moment, quote=None):
        """Let the clock run to moment, a minute at most between two turns."""
        while moment - self.now > timedelta(minutes=1):
            self.now += timedelta(minutes=1)
            if quote and self.now >= DAY:
                self.send(quote)
            self.service.step()
        self.now = moment
        self.service.step()

    def send(self, price):
        self.sequence += 1
        feed = self.feeds[-1]
        token, = feed.tokens
        feed.on_update(
            token, LiveMarketUpdate(self.now, price, 1000 + self.sequence, self.sequence)
        )

    def connect(self):
        self.service.step()
        self.feeds[-1].on_open()
        self.service.step()

    def tick(self, price, moment):
        """Prices keep arriving at the last value until this one."""
        self.at(moment - timedelta(seconds=1), self.last)
        self.now, self.last = moment, price
        self.send(price)
        self.service.step()

    def seconds(self, value):
        return DAY + timedelta(seconds=value)

    def row(self):
        row, = view(self.service)["setups"]
        return row

    def open_position(self):
        """The first candle gives the signal and the next price buys."""
        self.connect()
        self.tick(100, self.seconds(1))
        self.tick(102, self.seconds(240))
        self.tick(103, self.seconds(301))


@pytest.fixture
def world(backup, monkeypatch):
    rights = Path("historical-access.json")
    rights.write_text(json.dumps({"angelone": {
        "until": "2099-01-01T00:00:00Z", "from": "2025-01-01T00:00:00+05:30",
        "through": "2099-01-01T00:00:00+05:30", "instruments": [ABC],
        "use": True, "obtain": True, "retain": True, "backup": True,
        "convention": "IST open INR", "intervals": ["5m"],
        "exchange": {ABC: "NSE"}, "spacing_seconds": 1,
        "live": {ABC: {"exchange": 1, "divisor": 100, "quote": True}},
    }}))
    monkeypatch.setenv("KANASU_HISTORY_RIGHTS", str(rights))
    monkeypatch.setattr(named_history, "sleep", lambda _: None)
    activities = ActivityService(AppConfig(
        research_database_path="research.sqlite3", historical_database_path="history.sqlite3",
        research_artifact_root="artifacts",
    ))
    full = example()
    listing = full.listing(ABC, START)
    far = START + timedelta(days=400)
    book = Catalogue.model_validate(full.model_dump() | {
        "listings": [listing.model_copy(update={"tick": None, "lot": None, "end": far})],
        "sessions": [],
        "bindings": [b.model_copy(update={"end": far}) for b in full.bindings
                     if b.instrument == ABC],
        "membership": (), "prices": (), "coverage": (),
    })
    activities.market.current = lambda version=None: (book, 1)

    def build(world):
        return PaperService(activities, feed=world.feed, clock=lambda: world.now, loader=Now())

    value = World(build)
    monkeypatch.setattr(named_history, "fetch", value.history)
    monkeypatch.setattr(paper_history, "fetch", value.history)
    monkeypatch.setattr(paper_history, "sleep", lambda _: None)
    value.strategy, value.setup = uuid4(), uuid4()
    with backup.owner.transaction() as (db, now):
        publish(db, value.strategy, example_draft(2))
        manage(db, value.strategy, 1, uuid4(), now, Action(kind="Make reusable"),
               lambda _: (False, False))
        setup = NamedSetup(
            name="ABC 5m", revision=2, exchange="NSE", signal=ABC, interval="5m", capital=10000,
            settings=ExecutionSettings(
                resolution="5m", charges=ChargeProfile(name="Fixture zero", mode="Zero"),
                entry=Slippage(unit="Zero", amount=0), exit=Slippage(unit="Zero", amount=0),
            ),
        )
        save_setup(db, value.strategy, value.setup, setup, 2, uuid4(), now, book)
    return value


def turn_on(world):
    world.service.set_start(100000)
    world.service.switch_setup(str(world.setup), True)
    world.service.switch_all(True)


def test_everything_is_off_until_turned_on_and_money_is_set_once(world):
    row = world.row()
    assert row["name"] == "ABC 5m" and not row["on"] and row["status"] == "Off"
    assert view(world.service)["account"] == {"opened": False, "problem": ""}
    world.service.switch_setup(str(world.setup), True)
    world.service.switch_all(True)
    assert world.row()["reason"] == "Set the starting money once."
    world.service.set_start(100000)
    with pytest.raises(Conflict, match="already set"):
        world.service.set_start(5)
    assert view(world.service)["account"]["cash"] == 100000


def test_live_prices_buy_and_sell_now_sells_once(world):
    turn_on(world)
    world.open_position()
    row = world.row()
    assert row["status"] == "Holding" and row["reason"] == "", row
    assert row["position"]["quantity"] == 1 and row["position"]["entry_price"] == 103
    assert row["position"]["stop"] == 98 and row["price"] == 103 and not row["price_old"]
    money = view(world.service)["account"]
    assert money["cash"] == 100000 - 103 and money["total"] == 100000

    world.service.sell_now(str(world.setup))
    world.service.sell_now(str(world.setup))
    assert not world.row()["on"] and world.row()["selling"]
    world.tick(104, world.seconds(310))
    shown = view(world.service)
    trade, = shown["trades"]
    assert (trade["buy_price"], trade["sell_price"], trade["profit"]) == (103, 104, 1)
    assert shown["account"]["cash"] == 100001 and shown["account"]["today"] == 1
    assert world.row()["status"] == "Off" and not world.row()["selling"]
    assert any("Sell now" in item["text"] for day in shown["days"] for item in day["items"])


def test_login_needed_market_closed_and_no_prices(world):
    turn_on(world)
    world.login = False
    world.at(world.seconds(5))
    assert world.row()["reason"].startswith("Login needed")
    assert view(world.service)["connection"].startswith("Login needed")
    world.login = True
    world.at(world.seconds(90))
    world.feeds[-1].on_open()
    world.at(world.seconds(95))
    assert world.row()["reason"] == "No prices received"
    world.tick(100, world.seconds(96))
    assert world.row()["status"] == "Trading" and view(world.service)["connection"] is None
    world.now = DAY + timedelta(days=4)  # Saturday
    world.service.step()
    assert world.row()["reason"] == "Market closed" and world.feeds[-1].closed


def test_data_break_fetches_missed_candles_and_sells_a_touched_stop(world):
    turn_on(world)
    world.open_position()
    world.feeds[-1].on_lost()
    world.at(world.seconds(320))
    assert world.row()["reason"].startswith("Data interrupted")
    # The stop was touched while nothing was watched, then the price came back.
    world.prices.update({DAY + STEP: 97, DAY + 2 * STEP: 105})
    world.at(world.seconds(960))
    world.feeds[-1].on_open()
    world.at(world.seconds(961))
    world.tick(105, world.seconds(962))
    trade, = view(world.service)["trades"]
    assert trade["exit"] == "STOP_EXIT" and trade["sell_price"] == 105


def test_the_chart_keeps_each_trades_reason_stop_and_rejected_orders(world):
    turn_on(world)
    world.open_position()
    key = str(world.setup)
    world.tick(97, world.seconds(310))  # through the stop at 98
    shown = chart(world.service, key)
    trade, = shown["trades"]
    assert trade["reason"] == "Stop-loss" and trade["sell_price"] == 97
    assert shown["rejected"] == []
    # The stop stays drawn after the sale, also when nothing was kept in memory.
    world.service.levels.clear()
    candles = chart(world.service, key)["candles"]
    held = [c for c in candles if c["stop"] is not None]
    assert held and all(c["stop"] == 98 for c in held)


def test_the_chart_marks_a_rejected_order_with_its_reason(world):
    world.service.set_start(50)  # less than one share
    world.service.switch_setup(str(world.setup), True)
    world.service.switch_all(True)
    world.open_position()
    shown = chart(world.service, str(world.setup))
    order, = shown["rejected"]
    assert order["side"] == "Buy" and "Available" in order["reason"], order
    assert shown["trades"] == []


def test_todays_candles_are_asked_for_again_after_a_failed_fetch(world, monkeypatch):
    world.prices.update({DAY: 101, DAY + STEP: 101, DAY + 2 * STEP: 101})
    world.now = world.seconds(960)
    calls = []

    def once(*args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("broker not ready")
        return world.history(*args, **kwargs)

    monkeypatch.setattr(paper_history, "fetch", once)
    turn_on(world)
    world.connect()
    assert len(calls) == 2
    texts = [i["text"] for d in view(world.service)["days"] for i in d["items"]]
    assert not any("could not be fetched" in text for text in texts), texts


def test_candles_that_never_arrive_are_put_in_the_daily_list(world, monkeypatch):
    world.now = world.seconds(960)

    def never(*args, **kwargs):
        raise RuntimeError("broker not ready")

    monkeypatch.setattr(paper_history, "fetch", never)
    turn_on(world)
    world.connect()
    texts = [i["text"] for d in view(world.service)["days"] for i in d["items"]]
    assert any("could not be fetched" in text for text in texts), texts


def test_restart_keeps_switches_position_and_records_once(world):
    turn_on(world)
    world.open_position()
    world.service.close()
    world.prices.update({DAY: 102, DAY + STEP: 103, DAY + 2 * STEP: 103})
    world.now = world.seconds(1500)
    world.service = world.factory(world)
    world.connect()
    row = world.row()
    assert row["on"] and row["position"]["quantity"] == 1 and row["position"]["stop"] == 98
    assert len(view(world.service)["trades"]) == 1
    texts = [i["text"] for d in view(world.service)["days"] for i in d["items"]]
    assert any("was not watched for 20 market minutes" in text for text in texts), texts
    world.tick(97, world.seconds(1510))
    trade, = view(world.service)["trades"]
    assert trade["exit"] == "STOP_EXIT" and view(world.service)["account"]["cash"] == 99994


def test_switch_off_before_the_session_buys_nothing(world):
    turn_on(world)
    world.service.switch_all(False)
    world.service.step()
    assert not world.feeds and world.row()["reason"] == "Paper Trading is switched off."
    assert view(world.service)["orders"] == []


def test_sell_now_without_a_live_price_waits_and_sells_once(world):
    turn_on(world)
    world.open_position()
    world.feeds[-1].on_lost()
    world.service.sell_now(str(world.setup))
    world.service.sell_now(str(world.setup))
    world.at(world.seconds(330))
    assert world.row()["selling"] and world.row()["position"]
    assert view(world.service)["trades"][0]["sell_price"] is None
    world.at(world.seconds(420))
    world.feeds[-1].on_open()
    world.tick(104, world.seconds(430))
    trade, = view(world.service)["trades"]
    assert trade["sell_price"] == 104 and world.row()["position"] is None


def test_an_edited_setup_keeps_the_old_version_until_the_position_closes(world, backup):
    turn_on(world)
    world.open_position()
    book, _ = world.service.history.book()
    with backup.owner.transaction() as (db, now):
        _, item = load(db, world.strategy)
        edited = item.setups[world.setup][-1].model_copy(update={"capital": 5000})
        version = read(db, key(world.strategy))[0]
        save_setup(db, world.strategy, world.setup, edited, version, uuid4(), now, book)
    world.tick(103, world.seconds(310))
    assert "Turn off and on" in world.row()["reason"]
    world.service.switch_setup(str(world.setup), False)
    world.service.switch_setup(str(world.setup), True)
    world.tick(103, world.seconds(320))
    assert "after this position closes" in world.row()["reason"]
    runner = world.service.portfolio.runners[str(world.setup)]
    assert runner.spec["capital"] == 10000 and runner.position
    world.tick(97, world.seconds(330))
    assert not view(world.service)["setups"][0]["position"]
    world.at(world.seconds(420), 100)
    runner = world.service.portfolio.runners[str(world.setup)]
    assert runner.spec["binding"]["selection"]["setup_revision"] == 2
    assert runner.spec["capital"] == 5000
