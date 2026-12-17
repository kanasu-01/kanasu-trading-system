"""Controlled provider observations. No network or real credentials."""

import json
from datetime import timedelta
from queue import Queue
from uuid import uuid4

import pytest

from api.live_service import Watch, provider
from core.market_data.live_candle_pipeline import LiveCandlePipeline
from core.market_data.live_distribution import (
    Channel,
    Distribution,
    Interest,
    Stream,
    quote,
)
from core.market_data.live_market_update import LiveMarketUpdate
from core.research.activities import Conflict
from tests.market_data import test_history
from tests.market_data.test_history import MIN
from tests.market_reference import ABC, CASH, END, START, example

rights = test_history.rights
service = test_history.service

ONE = Channel(1, "one")
SEC = timedelta(seconds=1)
SESSION = example().sessions[0]


def message(seq=1, at=START, price=10000, volume=5, **extra):
    return {
        "subscription_mode": 2,
        "exchange_type": 1,
        "token": "one",
        "sequence_number": seq,
        "exchange_timestamp": int(at.timestamp() * 1000),
        "last_traded_price": price,
        "volume_trade_for_the_day": volume,
        "closed_price": 8000,
    } | extra


def test_last_consumer_and_capacity():
    hub = Distribution(1)
    view = hub.add(CASH, ONE, "view", Interest("Chart"))
    fills = Interest("Paper", queue=Queue())
    assert hub.add(CASH, ONE, "paper", fills) is view
    with pytest.raises(Conflict):
        hub.add(CASH, Channel(1, "one", 3), "depth", Interest("Depth"))
    hub.release("view")
    assert view.accept(message(), START, SESSION)
    assert fills.queue.get_nowait().price == 100
    assert list(hub.streams) == [ONE]
    hub.release("paper")
    assert not hub.streams


def test_order_volume_and_retransmission():
    s = Stream(CASH, ONE)
    assert s.accept(message(), START, SESSION)
    assert not s.accept(message(), START + SEC, SESSION)
    assert s.latest["received"] == START
    assert s.accept(message(2, price=10100, volume=7), START, SESSION)
    assert not s.accept(message(), START + SEC, SESSION)
    assert s.accept(message(3, START + MIN, 10200, 12), START + MIN, SESSION)
    assert s.completed == {
        "start": START,
        "end": START + MIN,
        "open": 100,
        "close": 101,
        "low": 100,
        "high": 101,
        "volume": 7,
        "interest": None,
        "source": "Angel One live",
    }
    assert s.accept(message(4, START + 2 * MIN, 10100, 15), START + 2 * MIN, SESSION)
    assert s.completed["volume"] == 5
    assert not s.accept(message(4, START + 2 * MIN, 9999, 15), START + 2 * MIN, SESSION)
    assert s.problem == "Conflicting observation"
    assert not s.accept(
        message(4, START + 2 * MIN, 10100, 15), START + 2 * MIN, SESSION
    )
    assert not s.confirmed
    assert s.accept(message(5, START + 3 * MIN, 10000, 20), START + 3 * MIN, SESSION)
    assert s.completed["start"] == START + MIN


def test_stale_stops_execution_and_recovery_does_not_replay():
    s = Stream(CASH, ONE)
    paper = Interest("Paper", queue=Queue())
    s.interests["sim"] = paper
    s.accept(message(), START, SESSION)
    assert paper.queue.get_nowait().price == 100
    s.advance(START + 61 * SEC)
    assert paper.stopped and s.problem == "Stale"
    assert paper.queue.get_nowait() is None
    assert not s.accept(message(2, START + SEC, 8000), START + 70 * SEC, SESSION)
    assert s.problem == "Delayed"
    assert s.latest["price"] == 100
    assert s.accept(message(3, START + 80 * SEC), START + 80 * SEC, SESSION)
    assert paper.queue.empty() and s.confirmed
    assert s.completed is None


def test_unknown_volume_and_rejected_corrupt_fields():
    s = Stream(CASH, ONE)
    assert s.accept(message(volume=None), START, SESSION)
    assert s.latest["volume"] is None and not s.forming
    assert s.latest["percent"] == 25
    for change in (
        {"token": "x"},
        {"exchange_type": 2},
        {"subscription_mode": 3},
        {"last_traded_price": -100},
        {"sequence_number": True},
    ):
        with pytest.raises(ValueError):
            quote(message() | change, ONE, START)
    with pytest.raises(ValueError):
        quote(message(at=START + SEC), ONE, START)
    q = quote(
        message(
            subscription_mode=3,
            best_5_buy_data=[{"price": 9900, "quantity": 8}],
            best_5_sell_data=[{"price": 10100, "quantity": 3}],
            open_interest=200,
        ),
        Channel(1, "one", 3),
        START,
    )
    assert (q["bid"], q["ask"], q["interest"], q["ask_quantity"]) == (99, 101, 200, 3)


def test_verified_session_short_final_only_once():
    pipe = LiveCandlePipeline("1h", START.time(), session_end=END)
    pipe.begin_connection()
    candles = []
    for i in range(375):
        bar = pipe.on_update(LiveMarketUpdate(START + i * MIN, 100 + i, i + 1, i + 1))
        if bar:
            candles.append(bar)
    assert len(candles) == 6
    assert pipe.advance_time(END - SEC) is None
    bar = pipe.advance_time(END)
    assert (bar.timestamp, bar.open, bar.high, bar.low, bar.close, bar.volume) == (
        END - 15 * MIN,
        460,
        474,
        460,
        474,
        15,
    )
    assert pipe.advance_time(END) is None


def test_day_reset_and_session_close():
    s = Stream(CASH, ONE)
    s.accept(message(3, END - MIN, volume=200), END - MIN, SESSION)
    s.advance(END)
    assert s.completed["end"] == END
    tomorrow = START + timedelta(days=1)
    session = SESSION.model_copy(
        update={"start": tomorrow, "end": END + timedelta(days=1)}
    )
    assert s.accept(message(1, tomorrow, volume=1), tomorrow, session)
    assert s.latest["volume"] == 1


class Socket:
    def __init__(self):
        self.sent = []
        self.removed = []

    def subscribe(self, correlation, mode, tokens):
        self.sent.extend(tokens[0]["tokens"])

    def unsubscribe(self, correlation, mode, tokens):
        self.removed.extend(tokens[0]["tokens"])

    def close_connection(self):
        self.closed = True


def test_combined_feed_and_different_clocks(service, rights, monkeypatch):
    grant = json.loads(rights.read_text())
    grant["angelone"]["live"] = {
        k: {"exchange": 1, "quote": True, "divisor": 100, "freshness_seconds": 10}
        for k in (CASH, ABC)
    }
    rights.write_text(json.dumps(grant))
    monkeypatch.setattr(provider, "status", lambda: {"authentication": "Authenticated"})
    monkeypatch.setattr(provider, "tokens", lambda: (None, None))
    monkeypatch.setattr(provider, "received", lambda at: None)
    hub = service.service.live
    first = Watch(view=uuid4(), instruments=[CASH, ABC, "N50"])
    second = Watch(view=uuid4(), instruments=[CASH])
    assert "N50" in hub.watch(first, START)["errors"]
    hub.watch(second, START)
    transport = hub.socket = Socket()
    hub.connected = True
    hub.maintain(START)
    assert transport.sent == ["one", "provider-abc"]
    hub.receive(transport, message(), START)
    hub.receive(
        transport, message(at=START + 9 * SEC, token="provider-abc"), START + 9 * SEC
    )
    hub.maintain(START + 11 * SEC)
    assert [r["state"] for r in hub.status(START + 11 * SEC)["rows"]] == [
        "Stale",
        "Receiving",
    ]
    hub.watch(Watch(view=first.view), START + 12 * SEC)
    hub.maintain(START + 12 * SEC)
    assert transport.removed == ["provider-abc"]
    hub.close()
    hub.receive(transport, message(2, START + 13 * SEC), START + 13 * SEC)
    row = hub.status(START + 13 * SEC)["rows"][0]
    assert row["state"] == "Disconnected" and row["latest"]["exchange_time"] == START
    hub.maintain(START + 35 * SEC)
    assert not hub.streams


def test_reconnect_can_reset_sequence_but_not_volume_or_time():
    s = Stream(CASH, ONE)
    assert s.accept(message(42), START, SESSION)
    s.interrupt("Disconnected")
    assert not s.accept(message(42), START + SEC, SESSION)
    assert not s.accept(message(1, START + SEC, volume=2), START + SEC, SESSION)
    assert s.accept(message(1, START + 2 * SEC, volume=8), START + 2 * SEC, SESSION)
    assert s.latest["volume"] == 8
    assert not s.accept(message(50, START + SEC), START + 3 * SEC, SESSION)


def test_stream_reconnect_and_expired_credentials(service, monkeypatch):
    from threading import Event
    from types import SimpleNamespace

    from api import live_service

    hub = service.service.live
    hub.book = example()
    stream = hub.add(CASH, ONE, "view", Interest("Market Data"))
    credentials = {"authentication": "Authenticated"}
    monkeypatch.setattr(provider, "status", lambda: credentials)
    monkeypatch.setattr(provider, "tokens", lambda: ("test", "test"))
    monkeypatch.setattr(provider, "bind", lambda s: True)
    monkeypatch.setattr(provider, "received", lambda t: None)
    monkeypatch.setattr(
        live_service.AngelOneConfig,
        "load_from_env",
        lambda: SimpleNamespace(api_key="test", client_id="test"),
    )

    class Transport(Socket):
        def __init__(self, *args, **kwargs):
            super().__init__()
            self.ready = Event()
            self.done = Event()

        def connect(self):
            self.on_open(None)
            self.ready.set()
            self.done.wait(5)

        def close_connection(self):
            self.done.set()

    monkeypatch.setattr(live_service, "VerifiedSmartWebSocketV2", Transport)
    hub.maintain(START)
    first = hub.socket
    assert first.ready.wait(2)
    hub.maintain(START)
    assert first.sent == ["one"]
    hub.receive(first, message(), START)
    first.on_close(None)
    assert stream.problem == "Disconnected" and hub.retry > 0
    hub.retry = 0
    hub.maintain(START + SEC)
    second = hub.socket
    assert second.ready.wait(2)
    hub.maintain(START + SEC)
    assert second.sent == ["one"]
    hub.receive(first, message(2, START + SEC), START + SEC)
    assert not stream.confirmed
    hub.receive(second, message(2, START + 2 * SEC), START + 2 * SEC)
    assert stream.confirmed
    credentials["authentication"] = "Authentication required"
    hub.maintain(START + 3 * SEC)
    assert second.done.is_set()
    assert hub.status(START + 3 * SEC)["rows"][0]["state"] == "Authentication required"
    assert not stream.confirmed


def test_retained_live_candles_never_fill_provider_archive(service):
    from tests.market_data.test_collection import enable
    from tests.market_data.test_history import check

    enable(service, instruments=[], index="NIFTY 50")
    hub = service.service.live
    hub.book = example()
    stream = Stream(CASH, ONE)
    stream.accept(message(), START, SESSION)
    stream.accept(message(2, START + MIN, volume=9), START + MIN, SESSION)
    hub.retain(stream)
    hub.flush()
    with service.store.connection() as db:
        (raw,) = db.execute("SELECT body FROM live_records").fetchone()
        assert json.loads(raw)["bar"]["source"] == "Angel One live"
    assert check(service.archive)["verified"] == 0


def test_managed_paper_and_browser_share_a_real_adapter_clock(service, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from datetime import datetime
    from threading import Event

    import pytz

    from api import live_service
    from core.broker.angelone_config import AngelOneConfig
    from core.market_data.angelone_live_candle_feed import AngelOneLiveCandleFeed

    class Clock(datetime):
        @classmethod
        def now(cls, tz):
            return START.astimezone(tz)

    hub = service.service.live
    monkeypatch.setattr(live_service, "datetime", Clock)
    monkeypatch.setattr(provider, "live", hub, raising=False)
    monkeypatch.setattr(provider, "bind", lambda adapter: True)
    monkeypatch.setattr(provider, "tokens", lambda: ("test", "test"))
    monkeypatch.setattr(provider, "received", lambda stamp: None)
    feed = AngelOneLiveCandleFeed(
        AngelOneConfig("test", "test", "test", symbol_token_map={"RELIANCE": "one"}),
        "test",
        "test",
        "RELIANCE",
        "1m",
        START.time(),
    )
    view = hub.add(CASH, ONE, "view", Interest("Market Data"))
    ready = Event()
    delivered = Event()
    add = hub.add

    def notify(*args, **kwargs):
        result = add(*args, **kwargs)
        ready.set()
        return result

    monkeypatch.setattr(hub, "add", notify)
    with ThreadPoolExecutor(1) as pool:
        task = pool.submit(
            feed.subscribe, lambda candle: None, lambda event, opens: delivered.set()
        )
        try:
            assert ready.wait(3)
            assert len(view.interests) == 2
            hub.release("view")
            hub.socket = Socket()
            hub.sent.add(ONE)
            hub.connected = True
            hub.receive(hub.socket, message(), START)
            assert delivered.wait(3)
            feed.advance_time((START + SEC).astimezone(pytz.timezone("Asia/Kolkata")))
            assert feed.connected
        finally:
            feed.close()
        task.result(timeout=3)
    assert not hub.streams and not feed.connected
