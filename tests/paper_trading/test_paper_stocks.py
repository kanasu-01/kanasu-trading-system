"""One switch for a setup with several stocks (M11 2.10, 2.11 and 4.5)."""

import json
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import pytest

from api import named_history, paper_history
from api.activity_service import ActivityService
from api.paper_chart import chart
from api.paper_service import PaperService
from api.paper_view import health, view
from api.practice_service import PracticeService
from core.config.app_config import AppConfig
from core.entities.candle import Candle
from core.execution.charge_schedule import ChargeProfile
from core.execution.instructions import ExecutionSettings, Slippage
from core.market_data.live_market_update import LiveMarketUpdate
from core.market_data.reference import Catalogue
from core.research.activities import Conflict
from core.strategies.library import Action, NamedSetup, Stock, manage, save_setup
from tests import test_backup
from tests.market_reference import ABC, START, example
from tests.paper_trading.test_paper_service import DAY, STEP, Now, World
from tests.strategies.test_library import example_draft, publish

backup = test_backup.env
XYZ = "XYZ"


class Two(World):
    """Every price is given to each subscribed stock at the same time."""

    def send(self, price):
        feed = self.feeds[-1]
        for token in sorted(feed.tokens):
            self.sequence += 1
            feed.on_update(
                token, LiveMarketUpdate(self.now, price, 1000 + self.sequence, self.sequence)
            )

    def history(self, listing, mapping, interval, period, exchange, **options):
        rows, at = [], period.start
        while at < period.end:
            if at.date() < DAY.date() or at in self.prices:
                rows.append(Candle(at, 100, 100, 100, 100, 1000))
            at += STEP
        return rows


@pytest.fixture
def world(backup, monkeypatch):
    full = example()
    listing = full.listing(ABC, START)
    far = START + timedelta(days=400)
    first = listing.model_copy(update={"tick": None, "lot": None, "end": far})
    second = first.model_copy(update={"id": XYZ, "symbol": "XYZ", "name": "XYZ", "isin": None})
    mine = [b.model_copy(update={"end": far}) for b in full.bindings if b.instrument == ABC]
    other = [b.model_copy(update={"id": b.id + "-x", "instrument": XYZ, "token": b.token + "9"})
             for b in mine]
    book = Catalogue.model_validate(full.model_dump() | {
        "listings": [first, second], "sessions": [], "bindings": [*mine, *other],
        "membership": (), "prices": (), "coverage": (),
    })
    both = [ABC, XYZ]
    rights = Path("historical-access.json")
    rights.write_text(json.dumps({"angelone": {
        "until": "2099-01-01T00:00:00Z", "from": "2025-01-01T00:00:00+05:30",
        "through": "2099-01-01T00:00:00+05:30", "instruments": both,
        "use": True, "obtain": True, "retain": True, "backup": True,
        "convention": "IST open INR", "intervals": ["5m"],
        "exchange": {key: "NSE" for key in both}, "spacing_seconds": 1,
        "live": {key: {"exchange": 1, "divisor": 100, "quote": True} for key in both},
    }}))
    monkeypatch.setenv("KANASU_HISTORY_RIGHTS", str(rights))
    monkeypatch.setattr(named_history, "sleep", lambda _: None)
    activities = ActivityService(AppConfig(
        research_database_path="research.sqlite3", historical_database_path="history.sqlite3",
        research_artifact_root="artifacts",
    ))
    activities.market.current = lambda version=None: (book, 1)

    def build(world):
        return PaperService(activities, feed=world.feed, clock=lambda: world.now, loader=Now())

    value = Two(build)
    value.activities = activities
    monkeypatch.setattr(named_history, "fetch", value.history)
    monkeypatch.setattr(paper_history, "fetch", value.history)
    monkeypatch.setattr(paper_history, "sleep", lambda _: None)
    value.strategy, value.setup = uuid4(), uuid4()
    with backup.owner.transaction() as (db, now):
        publish(db, value.strategy, example_draft(2))
        manage(db, value.strategy, 1, uuid4(), now, Action(kind="Make reusable"),
               lambda _: (False, False))
        setup = NamedSetup(
            name="Both 5m", revision=2, exchange="NSE", signal=ABC, interval="5m", capital=10000,
            settings=ExecutionSettings(
                resolution="5m", charges=ChargeProfile(name="Fixture zero", mode="Zero"),
                entry=Slippage(unit="Zero", amount=0), exit=Slippage(unit="Zero", amount=0),
            ),
            stocks=(Stock(instrument=ABC, symbol="ABC"), Stock(instrument=XYZ, symbol="XYZ")),
        )
        save_setup(db, value.strategy, value.setup, setup, 2, uuid4(), now, book)
    return value


def turn_on(world, most=None):
    key = str(world.setup)
    world.service.set_start(100000)
    if most:
        world.service.set_limit(key, most)
    world.service.switch_setup(key, True)
    world.service.switch_all(True)


def stocks(world):
    return {stock["symbol"]: stock for stock in world.row()["stocks"]}


def test_one_switch_watches_every_stock_and_sell_now_sells_them_all(world):
    key = str(world.setup)
    row = world.row()
    assert row["symbol"] == "2 stocks" and row["status"] == "Off" and row["limit"] == 10
    turn_on(world)
    world.open_position()
    row = world.row()
    assert row["status"] == "Holding" and row["held"] == 2 and row["reason"] == "", row
    for stock in stocks(world).values():
        assert stock["position"]["quantity"] == 1 and stock["position"]["entry_price"] == 103
    money = view(world.service)["account"]
    assert money["cash"] == 100000 - 206

    drawn = chart(world.service, f"{key}~{XYZ}")
    assert drawn["candles"] and {t["symbol"] for t in drawn["trades"]} == {"XYZ"}

    world.service.sell_now(key)
    world.service.sell_now(key)
    assert not world.row()["on"] and world.row()["selling"]
    world.tick(104, world.seconds(310))
    shown = view(world.service)
    assert sorted((t["symbol"], t["profit"]) for t in shown["trades"]) == [("ABC", 1), ("XYZ", 1)]
    assert world.row()["status"] == "Off" and world.row()["held"] == 0
    assert world.row()["profit"] == 2


def test_the_limit_stops_the_later_stock_of_the_list_and_survives_a_restart(world):
    turn_on(world, most=1)
    world.open_position()
    row = world.row()
    assert row["held"] == 1 and row["limit"] == 1, row
    held = stocks(world)
    assert held["ABC"]["position"] and not held["XYZ"]["position"]
    refused = [o for o in view(world.service)["orders"] if o["status"] == "Rejected"]
    assert refused and {o["symbol"] for o in refused} == {"XYZ"}
    assert "Its limit is 1" in refused[0]["reason"]

    world.service.close()
    world.service = world.factory(world)
    world.service.step()
    again = world.row()
    assert again["on"] and again["held"] == 1 and again["limit"] == 1
    assert len([t for t in view(world.service)["trades"]]) == 1
    with pytest.raises(Conflict):
        world.service.set_limit(str(world.setup), 0)


def test_practice_does_not_offer_a_setup_with_several_stocks(world):
    practice = PracticeService(world.activities, world.activities.config.historical_database_path)
    assert practice.library() == []


def test_the_status_list_follows_the_named_setups(world):
    assert health(world.service) == ("Inactive", "Paper Trading is switched off")
    turn_on(world)
    world.open_position()
    assert health(world.service) == ("Operational", "1 named setup on · 2 holding")
    world.feeds[-1].on_lost()
    world.at(world.seconds(320))
    state, detail = health(world.service)
    assert state == "Degraded" and "Data interrupted" in detail, detail
