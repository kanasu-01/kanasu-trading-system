"""Owner views have renewable leases. Simulations retain independent interests."""

import json
import os
import time
from datetime import datetime, timedelta
from queue import Empty, Queue, SimpleQueue
from threading import Thread
from uuid import UUID

from pydantic import Field

from core.app.session_manager import provider
from core.broker.angelone_config import AngelOneConfig
from core.market_data.angelone_verified_websocket import VerifiedSmartWebSocketV2
from core.market_data.archive import rights
from core.market_data.collection import Collection, calendar, load, resolve
from core.market_data.history_plan import mapping
from core.market_data.live_distribution import Channel, Distribution, Interest
from core.market_data.reference import IST, Record, Text
from core.research.activities import Conflict, encode, fingerprint, now


class Watch(Record):
    view: UUID
    instruments: tuple[Text, ...] = Field((), max_length=100)
    depth: bool = False


def session_status(book, item, at):
    sessions = [
        r
        for r in book.sessions
        if r.exchange == item.exchange
        and r.segment == item.segment
        and r.instrument in (None, item.id)
        and r.known <= at
        and r.start.astimezone(IST).date() == at.date()
    ]
    try:
        return book.session(item, at).phase
    except ValueError:
        return next(
            (r.phase for r in sessions if r.contains(at) and not r.continuous),
            "Closed" if sessions else "Unknown",
        )


def channel_for(book, key, at, depth=False):
    item = book.listing(key, at)
    if not item.active(at):
        raise Conflict("Inactive listing.")
    binding = mapping(book, key, at, at + timedelta(microseconds=1))
    exchange = {
        ("NSE", False): 1,
        ("NSE", True): 2,
        ("BSE", False): 3,
        ("BSE", True): 4,
    }[item.exchange, bool(item.underlying)]
    grant = rights("angelone")
    live = grant.get("live", {})
    default = (
        os.environ.get("ANGELONE_EXCHANGE", "NSE") == "NSE"
        and exchange == 1
        and item.kind == "Equity"
        and item.symbol == "RELIANCE"
        and binding.token == "2885"
    )
    if not isinstance(live, dict):
        raise Conflict("Verify live permissions.")
    access = live.get(key, {})
    if (not default or depth or access) and (
        not isinstance(access, dict)
        or access.get("exchange") != exchange
        or access.get("divisor") != 100
        or access.get("quote") is not True
        or (depth and access.get("depth") is not True)
    ):
        raise Conflict("Verify live permissions, exchange and price scale.")
    seconds = access.get("freshness_seconds", 60)
    if type(seconds) != int or not 1 <= seconds <= 300:
        raise Conflict("Verify freshness limit.")
    return item, Channel(exchange, binding.token, 3 if depth else 2), seconds


class LiveService(Distribution):
    def __init__(self, service):
        configured = os.getenv("KANASU_LIVE_CAPACITY", "100")
        limit = (
            min(1000, int(configured))
            if configured.isascii() and configured.isdigit() and len(configured) < 8
            else 0
        )
        super().__init__(limit)
        self.service = service
        self.worker = Thread(target=self.loop, name="kanasu-live")
        self.socket = None
        self.connected = False
        self.sent = set()
        self.events = SimpleQueue()
        self.book = None
        self.retry = 0
        self.delay = 1
        self.fault = ""
        self.auth_token = self.feed_token = None
        self.last_saved = {}
        self.last_attempt = {}
        with service.store.connection(True) as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS live_records(id TEXT PRIMARY KEY,body TEXT,digest TEXT)"
            )

    def record(self, key, state, bar=None):
        self.events.put({"at": now(), "instrument": key, "state": state, "bar": bar})

    def flush(self):
        if self.events.empty():
            return
        rows = []
        try:
            with self.service.store.connection(True) as db:
                for _ in range(500):
                    if self.events.empty():
                        break
                    rows.append(self.events.get())
                for row in rows:
                    raw = json.dumps(row, default=str, sort_keys=True)
                    key = (
                        fingerprint(raw)
                        if not row["bar"]
                        else fingerprint(
                            encode([row["instrument"], str(row["bar"]["start"])])
                        )
                    )
                    db.execute(
                        "INSERT OR IGNORE INTO live_records VALUES(?,?,?)",
                        (key, raw, fingerprint(raw)),
                    )
        except Exception:
            for row in rows:
                self.events.put(row)
            raise

    def watch(self, request, at=None):
        at = at or datetime.now(IST)
        owner = str(request.view)
        errors = {}
        book, _ = self.service.market.current()
        wanted = {}
        for key in request.instruments:
            try:
                if not book:
                    raise Conflict("Load verified listings.")
                item, channel, seconds = channel_for(book, key, at, request.depth)
                wanted[channel] = (item, seconds)
            except ValueError as e:
                errors[key] = (
                    str(e) if isinstance(e, Conflict) else "Check listing and mapping."
                )
        with self.lock:
            self.book = book
            for channel, stream in list(self.streams.items()):
                if channel not in wanted:
                    stream.interests.pop(owner, None)
                    if not stream.interests:
                        del self.streams[channel]
            for channel, (item, seconds) in wanted.items():
                try:
                    self.add(
                        item.id,
                        channel,
                        owner,
                        Interest("Market Data", at + timedelta(seconds=30)),
                        seconds,
                        item.tick,
                    )
                except Conflict as e:
                    errors[item.id] = str(e)
        with self.service.store.connection() as db:
            recent = []
            for raw, digest in db.execute(
                "SELECT body,digest FROM live_records WHERE json_extract(body,'$.bar') IS NULL ORDER BY rowid DESC LIMIT 12"
            ):
                if fingerprint(raw) != digest:
                    raise Conflict("Check live activity records.")
                recent.append(json.loads(raw))
        return self.status(at) | {"errors": errors, "recent": recent}

    def paper(self, adapter):
        channel = Channel(1, adapter.token)
        book, _ = self.service.market.current()
        at = datetime.now(IST)
        key = adapter.symbol
        item = None
        if book:
            candidates = [
                b.instrument
                for b in book.bindings
                if b.provider == "angelone"
                and b.token == adapter.token
                and b.contains(at)
                and b.known <= at
            ]
            matches = [
                book.listing(k, at)
                for k in candidates
                if book.listing(k, at).exchange == "NSE"
                and book.listing(k, at).kind == "Equity"
            ]
            if (
                len(matches) != 1
                or matches[0].symbol != key
                or not matches[0].active(at)
            ):
                raise ConnectionError("Verify exact live identity.")
            item = matches[0]
            key = item.id
        interest = Interest("Paper Trading", queue=Queue(512))
        with self.lock:
            self.book = book
            stream = self.add(
                key, channel, adapter, interest, tick=item.tick if item else None
            )
            if stream.problem and stream.started:
                stream.started = at
            adapter._shared = self
        try:
            while not interest.stopped and not self.service.stop.is_set():
                try:
                    update = interest.queue.get(timeout=0.5)
                except Empty:
                    continue
                if not update or interest.stopped:
                    break
                if (datetime.now(IST) - update.timestamp).total_seconds() > min(
                    60, stream.freshness
                ):
                    raise ConnectionError("Stale update.")
                adapter.shared_update(update)
            if interest.stopped and adapter in stream.interests:
                raise ConnectionError("Live stream requires reconciliation.")
        finally:
            self.release(adapter)
            adapter._shared = None
            adapter._notify_disconnect()

    def status(self, at=None):
        at = at or datetime.now(IST)
        auth = provider.status()["authentication"]
        rows = []
        with self.lock:
            for stream in self.streams.values():
                state = stream.state(at)
                phase = "Unknown"
                if self.book:
                    try:
                        phase = session_status(
                            self.book, self.book.listing(stream.key, at), at
                        )
                    except ValueError:
                        pass
                if auth != "Authenticated":
                    state = auth
                elif not self.connected:
                    state = "Recovering" if self.retry else "Disconnected"
                elif phase not in ("Regular", "Special", "Muhurat"):
                    state = phase
                rows.append(
                    {
                        "instrument": stream.key,
                        "uses": [i.name for i in stream.interests.values()],
                        "phase": phase,
                        "state": state,
                        "confirmed": stream.confirmed,
                        "latest": stream.latest,
                        "forming": stream.forming,
                        "completed": stream.completed,
                        "limit": stream.freshness,
                    }
                )
            affected = [
                r["instrument"]
                for r in rows
                if "Paper Trading" in r["uses"] and r["state"] != "Receiving"
            ]
            return {
                "restricted": affected,
                "authentication": auth,
                "connected": self.connected,
                "rows": rows,
                "notice": self.fault,
                "capacity": self.limit,
            }

    def receive(self, socket, msg, at=None):
        at = at or datetime.now(IST)
        if not isinstance(msg, dict):
            return
        if (
            type(msg.get("exchange_type")) is not int
            or type(msg.get("subscription_mode")) is not int
            or not isinstance(msg.get("token"), str)
        ):
            return
        channel = Channel(
            msg.get("exchange_type"), msg.get("token"), msg.get("subscription_mode")
        )
        with self.lock:
            if (
                socket is not self.socket
                or not self.connected
                or channel not in self.sent
            ):
                return
            stream = self.streams.get(channel)
            if not stream:
                return
            try:
                session = None
                if self.book:
                    item = self.book.listing(stream.key, at)
                    session = self.book.session(item, at)
                    if (
                        not item.active(at)
                        or mapping(
                            self.book, item.id, at, at + timedelta(microseconds=1)
                        ).token
                        != channel.token
                    ):
                        raise ValueError()
                elif not any(i.queue for i in stream.interests.values()):
                    raise ValueError()
                previous = stream.problem
                if stream.accept(msg, at, session):
                    provider.received(stream.latest["exchange_time"])
                    self.delay = 1
                if previous != stream.problem:
                    self.record(stream.key, stream.problem or "Receiving")
            except (ValueError, TypeError, OverflowError, OSError, AttributeError):
                if stream.problem != "Check session, identity or quote":
                    stream.interrupt("Check session, identity or quote")
                    self.record(stream.key, stream.problem)

    def close(self):
        with self.lock:
            old, self.socket = self.socket, None
            self.connected = False
            self.sent.clear()
            self.auth_token = self.feed_token = None
            if old:
                for stream in self.streams.values():
                    stream.interrupt("Disconnected")
                self.record(None, "Disconnected")
        if old:
            try:
                old.close_connection()
            except Exception:  # noqa: BLE001 - provider exceptions can contain credentials
                self.fault = "Check provider disconnect."

    def connect(self):
        config = AngelOneConfig.load_from_env()
        self.auth_token, self.feed_token = provider.tokens()
        if not provider.bind(self):
            raise ConnectionError()
        sock = VerifiedSmartWebSocketV2(
            self.auth_token,
            config.api_key,
            config.client_id,
            self.feed_token,
            max_retry_attempt=0,
        )
        sock.input_request_dict = {}
        self.socket = sock
        self.connecting_since = time.monotonic()

        def opened(*args):
            with self.lock:
                if sock is self.socket:
                    self.connected = True
                    self.fault = ""
                    self.retry = 0
                    provider.received(None)
                    self.record(None, "Connected")
                else:
                    sock.close_connection()

        def ended(*args):
            if sock is self.socket:
                self.retry = time.monotonic() + self.delay
                self.delay = min(self.delay * 2, 60)
                self.close()

        sock.on_open = opened
        sock.on_data = lambda _, msg: self.receive(sock, msg)
        sock.on_close = sock.on_error = ended

        def run():
            try:
                sock.connect()
            except Exception:  # noqa: BLE001 - do not expose SDK errors
                self.fault = "Stream interrupted. Check provider access."
            finally:
                ended()

        Thread(target=run, name="kanasu-stream", daemon=True).start()

    def maintain(self, at):
        with self.lock:
            for s in list(self.streams.values()):
                for owner, i in list(s.interests.items()):
                    if i.expires and i.expires <= at:
                        self.release(owner)
            active = bool(self.streams)
        if not active:
            if self.socket:
                self.close()
            return
        if provider.status()["authentication"] != "Authenticated":
            self.close()
            with self.lock:
                for s in self.streams.values():
                    s.interrupt("Authentication required")
            return
        if self.socket and provider.tokens() != (self.auth_token, self.feed_token):
            self.close()
        if not self.socket and time.monotonic() >= self.retry:
            self.connect()
        if not self.connected:
            if self.socket and time.monotonic() - self.connecting_since > 30:
                self.retry = time.monotonic() + self.delay
                self.close()
            return
        with self.lock:
            for channel in self.sent - self.streams.keys():
                self.socket.unsubscribe("kanasu988", channel.mode, channel.tokens())
                self.sent.remove(channel)
            for channel, s in self.streams.items():
                if self.book:
                    try:
                        listing = self.book.listing(s.key, at)
                        phase = session_status(self.book, listing, at)
                    except ValueError:
                        phase = "Unknown"
                    if phase not in ("Regular", "Special", "Muhurat"):
                        if phase != "Unknown":
                            s.advance(at)
                        if channel in self.sent:
                            self.socket.unsubscribe(
                                "kanasu988", channel.mode, channel.tokens()
                            )
                            self.sent.discard(channel)
                        if phase != s.problem:
                            s.interrupt(phase)
                            self.record(s.key, phase)
                        continue
                if channel not in self.sent:
                    if time.monotonic() < self.last_attempt.get(channel, 0):
                        continue
                    try:
                        self.socket.subscribe(
                            "kanasu988", channel.mode, channel.tokens()
                        )
                        self.sent.add(channel)
                        s.started = at
                        s.problem = ""
                    except Exception:  # noqa: BLE001 - preserve other subscriptions
                        self.last_attempt[channel] = time.monotonic() + 30
                        s.interrupt("Subscription refused")
                        continue
                before = s.problem
                try:
                    s.advance(at)
                except ValueError:
                    s.interrupt("Check session and observation time")
                if (
                    not s.confirmed
                    and s.started
                    and (at - s.started).total_seconds() > s.freshness
                    and not s.problem
                ):
                    s.interrupt("No verified quote")
                if before != s.problem:
                    self.record(s.key, s.problem)
                if (
                    s.problem in ("Stale", "No verified quote", "Delayed")
                    and s.started
                    and (at - s.started).total_seconds() > max(s.freshness, 30)
                ):
                    # Renew this instrument only. A quiet or refused stream must
                    # not tear down the transport used by other instruments.
                    try:
                        self.socket.unsubscribe(
                            "kanasu988", channel.mode, channel.tokens()
                        )
                        self.sent.discard(channel)
                    except Exception:  # noqa: BLE001 - isolate SDK errors by subscription
                        s.interrupt("Subscription renewal failed")
                    s.started = at
            ready = [
                s
                for s in self.streams.values()
                if s.completed and self.last_saved.get(s.key) != s.completed["start"]
            ]
        for s in ready:
            self.retain(s)

    def retain(self, s):
        bar = s.completed
        self.last_saved[s.key] = bar["start"]
        with self.service.store.connection() as db:
            config = load(db)
            if config["state"] != "enabled" or not self.book:
                return
            selection = Collection.model_validate(config["plan"])
            if bar["start"].date() < selection.first:
                return
            windows, _, _ = resolve(
                db, self.book, selection, calendar(bar["start"].date()), bar["end"]
            )
        grant = rights("angelone")
        if (
            s.key in windows
            and grant.get("retain") is True
            and grant.get("backup") is True
            and s.key in grant.get("instruments", [])
            and "1m" in selection.intervals
        ):
            self.record(s.key, "Completed", bar)

    def loop(self):
        try:
            while not self.service.stop.wait(0.5):
                try:
                    self.maintain(datetime.now(IST))
                    self.flush()
                except Exception:  # noqa: BLE001 - isolate provider and storage failures
                    self.fault = (
                        "Live monitoring interrupted. Check provider and storage."
                    )
                    self.close()
                    self.service.stop.wait(2)
        finally:
            self.close()
            while not self.events.empty():
                self.flush()
