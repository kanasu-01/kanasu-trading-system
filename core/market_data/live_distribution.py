"""A single authenticated stream with independent interests and quote clocks."""

from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from queue import Full, Queue
from threading import RLock

from core.market_data.live_candle_pipeline import LiveCandlePipeline
from core.market_data.live_market_update import LiveMarketUpdate
from core.market_data.reference import IST
from core.research.activities import Conflict


@dataclass(frozen=True)
class Channel:
    exchange: int
    token: str
    mode: int = 2

    def tokens(self):
        return [{"exchangeType": self.exchange, "tokens": [self.token]}]


@dataclass
class Interest:
    name: str
    expires: datetime | None = None
    queue: Queue | None = None
    stopped: bool = False

    def stop(self):
        if self.stopped:
            return
        self.stopped = True
        if self.queue is not None:
            try:
                self.queue.put_nowait(None)
            except Full:
                pass


def number(value):
    return type(value) is int and 0 <= value < 2**63


def quote(message, channel, receipt):
    if (
        message.get("exchange_type"),
        message.get("token"),
        message.get("subscription_mode"),
    ) != (channel.exchange, channel.token, channel.mode):
        raise ValueError("Unexpected subscription")

    def price(name):
        raw = message.get(name)
        return raw / 100 if number(raw) and raw else None

    stamp = message.get("exchange_timestamp")
    seq = message.get("sequence_number")
    last = price("last_traded_price")
    if not number(stamp) or not number(seq) or not last:
        raise ValueError("Invalid quote")
    at = datetime.fromtimestamp(stamp / 1000, IST)
    if at > receipt:
        raise ValueError("Future observation")
    volume = message.get("volume_trade_for_the_day")
    oi = message.get("open_interest")
    prev = price("closed_price")
    result = {
        "price": last,
        "exchange_time": at,
        "received": receipt,
        "sequence": seq,
        "volume": volume if number(volume) else None,
        "interest": oi if number(oi) else None,
        "previous": prev,
        "change": round(last - prev, 8) if prev else None,
        "percent": round((last - prev) * 100 / prev, 4) if prev else None,
        "open": price("open_price_of_the_day"),
        "high": price("high_price_of_the_day"),
        "low": price("low_price_of_the_day"),
    }
    if result["low"] and result["high"] and result["low"] > result["high"]:
        raise ValueError("Invalid range")
    if channel.mode == 3:
        for key, side in (("bid", "buy"), ("ask", "sell")):
            rows = message.get(f"best_5_{side}_data") or []
            if rows:
                row = rows[0]
                if (
                    number(row.get("price"))
                    and row["price"]
                    and number(row.get("quantity"))
                    and row["quantity"]
                ):
                    result[key] = row["price"] / 100
                    result[key + "_quantity"] = row["quantity"]
        if result.get("bid", 0) > result.get("ask", float("inf")):
            raise ValueError("Crossed quote")
    return result


@dataclass
class Stream:
    key: str
    channel: Channel
    freshness: int = 60
    interests: dict = field(default_factory=dict)
    latest: dict | None = None
    confirmed: bool = False
    problem: str = ""
    pipeline: LiveCandlePipeline | None = None
    session: object = None
    completed: dict | None = None
    forming: datetime | None = None
    started: datetime | None = None
    tick: Decimal | None = None
    last_interest: int | None = None
    new_epoch: bool = False
    # A bounded display window only. These observations never drive execution.
    recent: deque = field(default_factory=lambda: deque(maxlen=420))
    preview: dict | None = None

    def observe(self, quote, session):
        stamp = quote["exchange_time"]
        start = stamp.replace(second=0, microsecond=0)
        price = quote["price"]
        row = self.preview
        if row is None or start != row["start"]:
            if row and not row["has_volume"] and row["end"] <= start:
                self.recent.append(row)
            row = {
                "start": start,
                "end": min(start + timedelta(minutes=1), session.end),
                "open": price,
                "high": price,
                "low": price,
                "volume": None,
                "partial": self.new_epoch
                or (
                    stamp != start
                    and (
                        not self.latest
                        or self.latest["exchange_time"] < start - timedelta(minutes=1)
                    )
                ),
                "has_volume": quote["volume"] is not None,
            }
            self.preview = row
        row.update(
            high=max(row["high"], price),
            low=min(row["low"], price),
            close=price,
            interest=quote["interest"],
        )
        if quote["volume"] is not None and not row["partial"]:
            prev = self.latest
            if (
                prev
                and prev["volume"] is not None
                and prev["exchange_time"].date() == stamp.date()
            ):
                if row["volume"] is not None or prev["exchange_time"] < start:
                    row["volume"] = (
                        (row["volume"] or 0) + quote["volume"] - prev["volume"]
                    )
            elif stamp == session.start:
                row["volume"] = quote["volume"]

    def interrupt(self, reason):
        self.preview = None
        self.problem = reason
        self.new_epoch = True
        self.confirmed = False
        if self.pipeline:
            self.pipeline.mark_disconnected()
        self.forming = None
        for interest in self.interests.values():
            if interest.queue is not None:
                interest.stop()

    def state(self, at):
        if self.problem:
            return self.problem
        if not self.confirmed:
            return "Waiting for quote"
        if (at - self.latest["exchange_time"]).total_seconds() > self.freshness:
            return "Stale"
        return "Receiving"

    def candle(self, bar):
        if bar:
            self.completed = {
                "start": bar.timestamp,
                "end": min(bar.timestamp + timedelta(minutes=1), self.session.end),
                "open": bar.open,
                "high": bar.high,
                "low": bar.low,
                "close": bar.close,
                "volume": bar.volume,
                "interest": self.last_interest,
                "source": "Angel One live",
            }
            self.recent.append(self.completed)

    def accept(self, msg, receipt, session=None):
        q = quote(msg, self.channel, receipt)
        stamp = q["exchange_time"]
        if session and not session.contains(stamp):
            return False
        if self.tick and Decimal(str(q["price"])) % self.tick:
            raise ValueError("Off tick")
        old = self.latest
        if old and old["exchange_time"].date() == stamp.date():
            restarted = self.new_epoch and stamp > old["exchange_time"]
            if stamp < old["exchange_time"] or (
                not restarted and q["sequence"] < old["sequence"]
            ):
                return False
            if not restarted and q["sequence"] == old["sequence"]:
                if {**old, "received": receipt} != q:
                    self.interrupt("Conflicting observation")
                return False
            if (
                old["volume"] is not None
                and q["volume"] is not None
                and q["volume"] < old["volume"]
            ):
                self.interrupt("Volume conflict")
                return False
        if old and stamp < old["exchange_time"]:
            return False
        if (receipt - stamp).total_seconds() > self.freshness:
            self.interrupt("Delayed")
            return False
        if self.confirmed and self.state(receipt) == "Stale":
            self.interrupt("Stale")
        if q["volume"] is not None:
            update = LiveMarketUpdate(
                stamp,
                q["price"],
                q["volume"],
                q["sequence"],
                q.get("bid"),
                q.get("ask"),
            )
            if session:
                if self.session != session:
                    self.session = session
                    self.pipeline = LiveCandlePipeline(
                        "1m",
                        session.start.astimezone(IST).time(),
                        session_end=session.end.astimezone(IST),
                    )
                if not self.pipeline.connected:
                    self.pipeline.begin_connection()
                self.candle(self.pipeline.on_update(update))
                self.forming = stamp.replace(second=0, microsecond=0)
                self.last_interest = q["interest"]
        elif any(i.queue for i in self.interests.values()):
            self.interrupt("Volume unavailable")
            return False
        if session:
            self.observe(q, session)
        self.new_epoch = False
        self.confirmed = True
        self.problem = ""
        self.latest = q
        for interest in self.interests.values():
            if interest.queue is not None and not interest.stopped:
                try:
                    interest.queue.put_nowait(update)
                except Full:
                    interest.stop()
        return True

    def advance(self, at):
        # A worker may wake just after the close. Assess the final candle at
        # the verified boundary, without extending the eligibility of prices.
        boundary = min(at, self.session.end) if self.session else at
        if self.state(boundary) == "Stale":
            self.interrupt("Stale")
        if self.pipeline and self.pipeline.connected and self.forming:
            end = min(self.session.end, self.forming + timedelta(minutes=1))
            if at >= end and end == self.session.end:
                self.candle(self.pipeline.advance_time(end.astimezone(IST)))
                self.forming = None


class Distribution:
    def __init__(self, limit):
        self.lock = RLock()
        self.streams = {}
        self.limit = limit

    def add(self, key, channel, owner, interest, freshness=60, tick=None):
        with self.lock:
            if channel not in self.streams:
                if len(self.streams) >= self.limit:
                    raise Conflict(
                        "Subscription capacity reached. Existing feeds retained."
                    )
                self.streams[channel] = Stream(key, channel, freshness, tick=tick)
            stream = self.streams[channel]
            if stream.key != key:
                raise Conflict("Conflicting provider identity.")
            if interest.queue is None:
                stream.freshness = (
                    min(freshness, 60)
                    if any(i.queue for i in stream.interests.values())
                    else freshness
                )
            else:
                stream.freshness = min(stream.freshness, freshness)
            stream.interests[owner] = interest
            return stream

    def release(self, owner):
        with self.lock:
            for channel, stream in list(self.streams.items()):
                removed = stream.interests.pop(owner, None)
                if removed:
                    removed.stop()
                if not stream.interests:
                    del self.streams[channel]
