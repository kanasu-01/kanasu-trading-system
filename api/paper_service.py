"""Paper Trading in the background: switches, live prices, candles and recovery.

One thread does all trading, so money and orders are settled in the order events
arrive. The price socket only queues what it receives. No real order is placed.
"""

import json
from bisect import bisect_left
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta
from queue import Empty, SimpleQueue
from threading import Event, RLock, Thread
from uuid import UUID

from core.app.session_manager import provider
from core.broker.angelone_config import AngelOneConfig
from core.logging.events import emit
from core.logging.logger import get_logger
from core.market_data.reference import IST
from core.market_data.selection import MINUTES
from core.paper_trading.candles import GRACE, CandleBuilder, day_slots
from core.paper_trading.control import PaperControl
from core.paper_trading.portfolio import PaperPortfolio, setup_of
from core.paper_trading.setup_runner import new_activity, when
from core.paper_trading.shared_account import SharedAccount
from core.paper_trading.tick_feed import AngelOneTickFeed
from core.research.activities import Conflict
from core.security.store import security_store
from core.strategies.library import Binding, Selection, identities, load

TICK_AGE = timedelta(seconds=60)          # an older price is old and never trades
BEFORE_OPEN = timedelta(minutes=15)       # connect and prepare ahead of the session
CLOSING_TAIL = timedelta(seconds=10)      # listen on, so that the day's last candle is completed
SETTLE = timedelta(seconds=60)            # history can lag a candle that just ended
SILENT = timedelta(minutes=2)             # no price at all means the connection is dead
ASLEEP = timedelta(seconds=120)           # a longer pause means nothing was watched
RETRY = timedelta(seconds=60)
DAILY_RETRY = timedelta(minutes=15)       # ask again for a daily candle still missing
DAILY_SPACING = timedelta(seconds=1)      # one stock at a time, and not in a rush
BLOCKED = (Conflict, ValueError, LookupError, OSError)


def angelone_feed(on_open, on_update, on_lost, tokens):
    """Log in without a button press. A disconnected provider stays disconnected."""
    config = AngelOneConfig.load_from_env()
    provider.get_broker(config=config)
    auth, feed_token = provider.tokens()
    feed = AngelOneTickFeed(config, auth, feed_token, on_open, on_update, on_lost)
    feed.start(tokens)
    return feed


def stock_keys(key, entry):
    """The keys a switched-on setup trades under: itself, or one for each of its stocks."""
    stocks = (entry or {}).get("stocks")
    return [f"{key}~{instrument}" for instrument in stocks] if stocks else [key]


def clock_time(at):
    return at.astimezone(IST).strftime("%d %b %H:%M")


class PaperService:
    def __init__(self, activities, *, history=None, feed=None, clock=None, loader=None,
                 records=None, fetcher=None):
        from api.paper_history import PaperHistory

        config = activities.config
        # (database connection, ledger base path). Practice passes its own files.
        connection, ledger = records or (
            activities.store.connection, config.research_database_path,
        )
        self.control = PaperControl(connection)
        self.account = SharedAccount(ledger)
        self.portfolio = PaperPortfolio(self.account, risk_per_trade_pct=config.risk_per_trade_pct)
        self.history = history or PaperHistory(activities)
        self.open_feed = feed or angelone_feed
        self.clock = clock or (lambda: datetime.now(IST))
        self.loader = loader or ThreadPoolExecutor(1, "kanasu-paper-load")
        self.fetcher = fetcher or loader or ThreadPoolExecutor(1, "kanasu-paper-daily")
        self.daily = {}  # daily candles asked for after the close, by stock and start
        self.fetching = None  # the one request now out
        self.fetched_at = None
        self.awaited = {}  # setups waiting for a daily candle
        self.openings = {}  # the next session's opening, by stock and day
        self.logger = get_logger(__name__)
        self.lock = RLock()
        self.events = SimpleQueue()
        self.stop = Event()
        self.thread = Thread(target=self.loop, name="kanasu-paper")
        self.loading = {}
        self.failed = {}
        self.builders = {}
        self.built = {}
        self.levels = {}  # stop and target after each candle, for the chart
        self.older = {}  # earlier candles loaded by scrolling back, for the chart only
        self.ended = set()
        self.waiting = {}
        self.prices = {}
        self.tokens = {}
        self.feed = None
        self.generation = 0
        self.since = None
        self.heard = None
        self.feed_retry = None
        self.feed_problem = ""
        self.day = None
        self.stepped = None
        self.account.load()

    # ------------------------------------------------- lifetime

    def start(self):
        self.thread.start()

    def close(self):
        self.stop.set()
        if self.thread.is_alive():
            self.thread.join()
        self.loader.shutdown(wait=False, cancel_futures=True)
        if self.fetcher is not self.loader:
            self.fetcher.shutdown(wait=False, cancel_futures=True)
        with self.lock:
            self._close_feed()
            self._save_all()

    def loop(self):
        while not self.stop.wait(0.5):
            try:
                self.step()
            except Exception:  # noqa: BLE001 - Paper Trading must keep watching positions
                self.logger.exception("Paper Trading step failed")
                emit("runtime_error", "ERROR", service="Paper Trading")
                self.stop.wait(5)

    # ------------------------------------------------- owner commands

    def set_start(self, amount):
        with self.lock:
            now = self.clock()
            if self.account.opened:
                raise Conflict("The starting money is already set.")
            try:
                self.account.open(amount, now)
            except ValueError as exc:
                raise Conflict(str(exc)) from exc
            self.control.note(now, f"Starting money set to ₹{self.account.capital:,.2f}.")

    def switch_all(self, on):
        with self.lock:
            now = self.clock()
            control = self.control.read()
            if control["all"] == on:
                return
            control["all"] = on
            self.control.write(control, [(now, None, f"Paper Trading turned {'on' if on else 'off'}.")])
            self.failed.clear()
            self._apply(control, now)

    def switch_setup(self, key, on):
        with self.lock:
            now = self.clock()
            control = self.control.read()
            if on == (key in control["on"]):
                return
            if on:
                entry = next((s for s in self.library() if s["id"] == key), None)
                if not entry:
                    raise Conflict("Choose a current named setup.")
                control["order"] += 1
                chosen = control["on"][key] = dict(
                    strategy=entry["strategy"], version=entry["version"],
                    order=control["order"], name=entry["name"],
                )
                if entry.get("members"):
                    chosen["stocks"] = [stock["instrument"] for stock in entry["members"]]
                control["sell"] = [k for k in control["sell"] if setup_of(k) != key]
                for part in [k for k in self.portfolio.runners if setup_of(k) == key]:
                    runner = self.portfolio.runners[part]
                    runner.sell_requested = False
                    runner.spec["order"] = control["order"]
                for part in [k for k in self.failed if setup_of(k) == key]:
                    del self.failed[part]
                name = entry["name"]
            else:
                name = control["on"].pop(key)["name"]
            self.control.write(control, [(now, key, f"{name} turned {'on' if on else 'off'}.")])
            self._apply(control, now)

    def sell_now(self, key):
        """Turn the setup off and sell at the next live price. Repeating changes nothing."""
        with self.lock:
            now = self.clock()
            control = self.control.read()
            holdings = self.account.holdings() if self.account.opened else {}
            held = [k for k in holdings if setup_of(k) == key]
            if not held:
                raise Conflict("This setup has no open position.")
            pending = [k for k in held if k not in control["sell"]]
            if not pending:
                return
            name = control["on"].pop(key, {}).get("name") or self._name(key)
            control["sell"] += pending
            self.control.write(control, [(now, key, f"{name}: Sell now requested and turned off.")])
            self._apply(control, now)
            for part in pending:
                self.portfolio.sell_now(part, now)

    def set_limit(self, key, most):
        """How many stocks a several-stock setup may hold at once."""
        with self.lock:
            now = self.clock()
            entry = next((s for s in self.library() if s["id"] == key), None)
            if not entry or not entry.get("members"):
                raise Conflict("Choose a current named setup with several stocks.")
            if not 1 <= most <= 600:
                raise Conflict("Enter a number of stocks from 1 to 600.")
            control = self.control.read()
            limits = control.setdefault("limits", {})
            if limits.get(key) == most:
                return
            limits[key] = most
            self.control.write(control, [
                (now, key, f"{entry['name']}: holds at most {most} stocks at once.")
            ])
            self.portfolio.limits = dict(limits)

    def _apply(self, control, now):
        effective = {
            part for key, entry in control["on"].items() for part in stock_keys(key, entry)
        } if control["all"] else set()
        if effective != self.portfolio.on:
            self.portfolio.switch(effective, now)

    def _name(self, key):
        states = self.portfolio.saved_states() if self.account.opened else {}
        return next(
            (state["spec"]["name"] for k, state in states.items() if setup_of(k) == key), "Setup"
        )

    # ------------------------------------------------- one turn of the loop

    def step(self):
        with self.lock:
            now = self.clock()
            control = self.control.read()
            if not self.account.opened:
                self._close_feed()
                return
            self._new_day(now)
            self._watched(control, now)
            self.portfolio.limits = dict(control.get("limits", {}))
            self._apply(control, now)
            self._load(control, now)
            self._connect(now)
            self._events(now)
            self._candles(now)
            self._session_ends(now)
            self._requests(control, now)

    def _save_all(self):
        for runner in self.portfolio.ordered():
            self.portfolio.run(runner, self.clock(),
                               lambda r=runner: self.portfolio.save(r, force=True))

    def _new_day(self, now):
        """Start each day from what is saved, with that day's trading hours."""
        day = now.astimezone(IST).date()
        if self.day and self.day != day:
            self._save_all()
            self.portfolio.runners.clear()
            self.portfolio.saved.clear()
            for store in (self.builders, self.built, self.failed, self.waiting, self.prices,
                          self.daily, self.awaited, self.openings):
                store.clear()
            self.ended.clear()
        self.day = day
        self.portfolio.roll_day(now)

    def _watched(self, control, now):
        """After a stop or a sleeping PC, say which positions were not watched."""
        previous = self.stepped
        if previous is None and control["watched"]:
            previous = when(control["watched"])
        if previous and now - previous > ASLEEP:
            if self.stepped:
                self._lost(now)
            self._report_unwatched(previous, now)
        self.stepped = now
        if not control["watched"] or now - when(control["watched"]) >= timedelta(seconds=30):
            control["watched"] = now.isoformat()
            self.control.write(control)

    def _report_unwatched(self, start, end):
        states = self.portfolio.saved_states()
        for key in self.account.holdings():
            spec = states.get(key, {}).get("spec")
            if not spec:
                continue
            try:
                sessions = self.history.sessions(
                    spec["instrument"], max(start, end - timedelta(days=30)).astimezone(IST).date(),
                    end.astimezone(IST).date(),
                )
            except BLOCKED:
                continue
            missed = sum(
                (max(timedelta(), min(end, s.end) - max(start, s.start)) for s in sessions),
                timedelta(),
            )
            if missed >= ASLEEP:
                self.control.note(end, (
                    f"{spec['name']} ({spec['symbol']}) was not watched for "
                    f"{int(missed.total_seconds() // 60)} market minutes between "
                    f"{clock_time(start)} and {clock_time(end)}."
                ), key)

    # ------------------------------------------------- loading setups

    def _load(self, control, now):
        saved = self.portfolio.stored_states()
        needed = self.portfolio.on | set(saved)
        for runner in self.portfolio.ordered():
            entry = control["on"].get(setup_of(runner.key))
            pinned = runner.spec["binding"]["selection"]["setup_revision"]
            if (entry and entry["version"] != pinned
                    and not runner.position and not runner.waiting_entry):
                self.portfolio.retire(runner)
                saved.pop(runner.key, None)
        def turn(key):
            entry = control["on"].get(setup_of(key), {})
            stocks, instrument = entry.get("stocks") or [], key.partition("~")[2]
            rank = stocks.index(instrument) if instrument in stocks else 0
            return entry.get("order", 0), rank, key

        for key in sorted(needed - set(self.portfolio.runners) - set(self.loading), key=turn):
            if key in self.portfolio.problems:
                self.failed[key] = (self.portfolio.problems.pop(key), now + RETRY)
            if key in self.failed and self.failed[key][1] > now:
                continue
            self.loading[key] = self.loader.submit(
                self._prepare, key, control["on"].get(setup_of(key)),
                json.loads(saved[key]) if key in saved else None, now,
            )
        for key, future in list(self.loading.items()):
            if not future.done():
                continue
            del self.loading[key]
            try:
                prepared = future.result()
            except BLOCKED as exc:
                self.failed[key] = (str(exc) or "Check this setup.", now + RETRY)
                continue
            except Exception:  # noqa: BLE001 - shown for this setup only
                self.logger.exception("Paper setup could not be prepared")
                self.failed[key] = ("Kanasu could not prepare this setup.", now + RETRY)
                continue
            if key not in self.portfolio.on and not prepared["state"]:
                continue
            self._add(control, prepared, now)

    def _prepare(self, key, entry, state, now):
        """Runs on the loading thread and changes nothing."""
        if state:
            spec = dict(state["spec"])
            selection = spec["binding"]["selection"]
            binding = spec["binding"]
            anchor = (when(state["last_completed"]) or now).date()
        else:
            strategy, setup_id = UUID(entry["strategy"]), UUID(setup_of(key))
            member = key.partition("~")[2] or None  # one stock of a several-stock setup
            with security_store().transaction() as (db, _):
                _, item = load(db, strategy)
                if not item or item.state != "Current":
                    raise Conflict("Select a current strategy setup.")
                setup = item.setup_at(setup_id, entry["version"])
                if member:
                    setup = setup.single(member)
                resolved = Selection(
                    identity=strategy, revision=setup.revision, setup=setup_id,
                    setup_revision=entry["version"], execution=setup.settings,
                    instrument=member,
                ).bind(db)
            binding = resolved.model_dump(mode="json")
            anchor = now.astimezone(IST).date()
            spec = dict(
                setup=key, name=setup.name, instrument=setup.signal, capital=setup.capital,
                activity=new_activity(key), order=entry["order"],
            )
            if member:
                spec["rank"] = entry["stocks"].index(member)
        rules, _ = Binding.model_validate(binding).definition.resolve(binding["values"])
        selection = binding["selection"]
        resolution = (selection.get("execution") or {}).get("resolution") or rules.interval
        instrument = spec["instrument"]
        listing = self.history.listing(instrument, now)
        sessions = self.history.calendar(instrument, rules, anchor, now.astimezone(IST).date())
        if rules.leave:
            # A shortened session cannot hold an exit time it ends before.
            sessions = [s for s in sessions if self._fits(rules.leave, s, resolution)]
        if not sessions:
            raise Conflict("Verify the trading calendar.")
        market = dict(
            signal=instrument, execution=instrument, interval=resolution, defer_fill_terms=True,
            specifications=[listing.model_dump(mode="json")],
            calendar=[
                dict(opening=s.start.isoformat(), close=s.end.isoformat(), phase=s.phase,
                     known=min(s.known, s.start).isoformat(), source=s.source,
                     settlement_holiday=s.settlement_holiday)
                for s in sessions
            ],
        )
        spec.update(binding=binding, market=market, symbol=listing.symbol)
        ended = [
            slot
            for day in sorted({s.start.astimezone(IST).date() for s in sessions})
            for slot in day_slots(sessions, resolution, day)
            if slot[1] <= now - GRACE
        ]
        if state and resolution == "1d" and ended:
            completed, (start, end) = when(state["last_completed"]), ended[-1]
            if (not completed or start > completed) and self.awaiting(instrument, end, now):
                ended.pop()  # asked for one stock at a time, and may still be acted on
        candles = self.history.starting(
            instrument, resolution, ended, now, self.clock, SETTLE
        )
        if not candles and not state:
            raise Conflict("No earlier candles are available to prepare the indicators.")
        gaps = [slot for slot in ended if slot[0] not in candles]
        # A candle that only just ended may still arrive.
        while gaps and ended and gaps[-1] == ended[-1] and gaps[-1][1] > now - SETTLE:
            gaps.pop()
            ended.pop()
        today = now.astimezone(IST).date()
        lost = [slot for slot in gaps if slot[0].astimezone(IST).date() == today]
        return dict(
            spec=spec, resolution=resolution, state=state, gaps=gaps, lost=lost,
            none_today=bool(lost) and not any(
                start.astimezone(IST).date() == today for start in candles
            ),
            candles=[candles[start] for start, _ in ended if start in candles],
            token=self.history.token(instrument, now),
        )

    @staticmethod
    def _fits(leave, session, resolution):
        try:
            end = leave.resolve(session)
        except ValueError:
            return False
        return end < session.end and not (end - session.start) % timedelta(
            minutes=MINUTES[resolution]
        )

    def _add(self, control, prepared, now):
        spec, state = prepared["spec"], prepared["state"]
        key = spec["setup"]
        if setup_of(key) in control["on"]:
            spec["order"] = control["on"][setup_of(key)]["order"]
        if state:
            state = dict(state, spec=spec)
        self.tokens[spec["instrument"]] = prepared["token"]
        runner = self.portfolio.add(spec, prepared["candles"], prepared["gaps"], now, state=state)
        if runner:
            self.failed.pop(key, None)
            if lost := prepared["lost"]:
                self.control.note(now, (
                    f"{spec['name']}: {len(lost)} candle(s) from "
                    f"{clock_time(lost[0][0])} could not be fetched."
                ), key)
                if prepared["none_today"]:
                    emit("history_failed", "ERROR", service="Paper Trading",
                         transition="Action Required")
            builder = (spec["instrument"], prepared["resolution"])
            if builder not in self.builders:
                self.builders[builder] = CandleBuilder(prepared["resolution"])
                self.built[builder] = {}
                # A new subscription is followed from now, not from the connection's start.
                self.builders[builder].reset(
                    now if self.since and self.feed and spec["instrument"] in self.tokens else None
                )
        elif key in self.portfolio.problems:
            self.failed[key] = (self.portfolio.problems.pop(key), now + RETRY)

    def _requests(self, control, now):
        for key in list(control["sell"]):
            runner = self.portfolio.runners.get(key)
            if key not in self.account.holdings():
                control["sell"].remove(key)
                self.control.write(control)
            elif runner and not runner.sell_requested:
                self.portfolio.sell_now(key, now)

    # ------------------------------------------------- live prices

    def _sessions(self, instrument, day, resolution=None):
        """One day's sessions of the watched setups."""
        found = {}
        for runner in self.portfolio.ordered(instrument):
            if resolution in (None, runner.strategy.resolution):
                found.update((s.start, s) for s in runner.sessions_on(day))
        return list(found.values())

    def market_open(self, now, instrument=None, lead=timedelta(), tail=timedelta()):
        day = now.astimezone(IST).date()
        return any(
            s.start - lead <= now < s.end + tail
            for runner in self.portfolio.ordered(instrument)
            for s in runner.sessions_on(day)
        )

    def _connect(self, now):
        instruments = {r.spec["instrument"] for r in self.portfolio.ordered()}
        if not instruments or not self.market_open(now, lead=BEFORE_OPEN, tail=CLOSING_TAIL):
            self._finish_candles(now)  # before closing the feed discards what is being built
            self._close_feed()
            return
        wanted = {self.tokens[i] for i in instruments}
        if self.feed is None:
            if self.feed_retry and now < self.feed_retry:
                return
            self.generation += 1
            generation = self.generation
            try:
                self.feed = self.open_feed(
                    lambda: self.events.put((generation, "open", None, None)),
                    lambda token, update: self.events.put((generation, "price", token, update)),
                    lambda: self.events.put((generation, "lost", None, None)),
                    wanted,
                )
            except KeyError:
                self.feed_problem = "Login needed: configure Angel One on this PC."
                self.feed_retry = now + RETRY
            except (RuntimeError, ValueError, OSError):
                self.feed_problem = "Login needed: check Angel One in System & Services."
                self.feed_retry = now + RETRY
            return
        self.feed.subscribe(wanted)
        for (instrument, _), builder in self.builders.items():
            if self.since and builder.since is None and instrument in instruments:
                builder.reset(now)
        if self.since and self.market_open(now) and self.market_open(now - TICK_AGE):
            if now - (self.heard or self.since) > SILENT:
                self._lost(now)

    def _close_feed(self):
        if self.feed:
            self.feed.close()
            self.feed = None
        self.generation += 1
        self.since = self.heard = None
        for builder in self.builders.values():
            builder.reset(None)

    def _lost(self, now):
        """A data break: waiting purchases expire and the missed candles are fetched later."""
        if self.since is None and self.feed is None:
            return
        watching = self.market_open(now)
        self._close_feed()
        self.feed_retry = now + timedelta(seconds=5)
        self.feed_problem = "Data interrupted. Reconnecting."
        if watching:
            self.control.note(now, "Live data stopped. Kanasu is reconnecting.")
            for instrument in {r.spec["instrument"] for r in self.portfolio.ordered()}:
                self.portfolio.interrupt(instrument, now, "Live data stopped")

    def _events(self, now):
        while True:
            try:
                generation, kind, token, update = self.events.get_nowait()
            except Empty:
                return
            if generation != self.generation:
                continue
            if kind == "lost":
                self._lost(now)
            elif kind == "open":
                self.since, self.heard, self.feed_problem = now, None, ""
                for builder in self.builders.values():
                    builder.reset(now)
                for runner in self.portfolio.ordered():
                    runner.resume()
            else:
                self._price(token, update, now)

    def _price(self, token, update, now):
        update = replace(update, timestamp=update.timestamp.astimezone(IST))
        self.heard = now
        if not -timedelta(seconds=5) <= now - update.timestamp <= TICK_AGE:
            return
        for instrument, wanted in self.tokens.items():
            if wanted != token:
                continue
            self.prices[instrument] = (update.price, update.timestamp)
            for (stock, resolution), builder in self.builders.items():
                if stock == instrument:
                    today = self._sessions(instrument, update.timestamp.date(), resolution)
                    for candle in builder.add(update, today):
                        self.built[stock, resolution][candle.timestamp] = candle
            # A price just after a candle's end must not send it to be fetched from history.
            self._finish_candles(now, instrument)
            for runner in self.portfolio.ordered(instrument):
                self._advance(runner, max(now, update.timestamp))
            self.portfolio.on_tick(instrument, update)

    # ------------------------------------------------- candles

    def _finish_candles(self, now, instrument=None):
        """Keep every live candle whose time is over."""
        for key, builder in self.builders.items():
            if instrument in (None, key[0]):
                for candle in builder.due(now):
                    self.built[key][candle.timestamp] = candle

    def _candles(self, now):
        self._finish_candles(now)
        for runner in self.portfolio.ordered():
            self._advance(runner, now)

    def _note_levels(self, runner, start):
        stop, target = runner.book.active.get("Stop"), runner.book.active.get("Target")
        if stop or target:
            self.levels.setdefault(runner.key, {})[start] = (
                float(stop.terms.trigger) if stop and stop.terms.trigger else None,
                float(target.terms.limit) if target and target.terms.limit else None,
            )

    def _advance(self, runner, now):
        """Give a setup every candle that has ended, in order.

        A candle followed live may trade. A missed one only rebuilds the setup.
        """
        self.awaited.pop(runner.key, None)
        last = runner.last_completed
        if last is None or runner.key not in self.portfolio.runners:
            return
        strategy = runner.strategy
        key = (runner.spec["instrument"], strategy.resolution)
        index = runner.session_index()
        days = [
            day for day in index.days[bisect_left(index.days, last.astimezone(IST).date()):]
            if any(s.end > last and s.start <= now for s in index.of[day])
        ]
        missed = []
        for day in days:
            for start, end in day_slots(index.of[day], strategy.resolution, day):
                if start <= last or end > now or strategy.skipped(start, end):
                    continue
                candle = self.built.get(key, {}).get(start)
                fetched = False
                if candle is None:
                    if end > now - GRACE:
                        break
                    instrument = runner.spec["instrument"]
                    if strategy.resolution != "1d" or not self.awaiting(instrument, end, now):
                        missed.append((start, end))
                        continue
                    # A daily candle not followed live can still be acted on at the next open.
                    if missed and not self._recover(runner, missed, now):
                        return
                    missed = []
                    self.awaited[runner.key] = start
                    if end > now - SETTLE:
                        return
                    candle = self._daily(instrument, (start, end), now)
                    if candle is None:
                        return
                    del self.awaited[runner.key]
                    fetched = True
                if missed and not self._recover(runner, missed, now):
                    return
                missed = []
                self.portfolio.on_candle(runner, candle, now if fetched else end)
                if runner.key not in self.portfolio.runners:
                    return
                self._note_levels(runner, candle.timestamp)
        if missed:
            self._recover(runner, missed, now)

    def _recover(self, runner, missed, now):
        """Fetch candles that were not followed live. False means try again shortly."""
        if runner.key in self.waiting and now < self.waiting[runner.key]:
            return False
        instrument, found, ask = runner.spec["instrument"], {}, missed
        if runner.strategy.resolution == "1d":
            # One asked for since the close is not asked for again here.
            jobs = {slot: self.daily.get((instrument, slot[0])) for slot in missed}
            found = {s[0]: job["candle"] for s, job in jobs.items() if job and job["candle"]}
            ask = [slot for slot, job in jobs.items() if not job]
        if ask:
            try:
                found.update(
                    self.history.candles(instrument, runner.strategy.resolution, ask, now)
                )
            except BLOCKED:
                pass
        unavailable = [slot for slot in missed if slot[0] not in found]
        if any(end > now - SETTLE for _, end in unavailable):
            self.waiting[runner.key] = now + timedelta(seconds=5)
            return False
        self.waiting.pop(runner.key, None)
        if unavailable:
            self.control.note(now, (
                f"{runner.spec['name']}: {len(unavailable)} candle(s) from "
                f"{clock_time(unavailable[0][0])} could not be fetched."
            ), runner.key)
        self.portfolio.catch_up(
            runner, [found[start] for start, _ in missed if start in found], unavailable, now
        )
        return runner.key in self.portfolio.runners

    # ------------------------------------------------- daily candles not followed live

    def next_open(self, instrument, after):
        day = after.astimezone(IST).date()
        if (instrument, day) not in self.openings:
            try:
                sessions = self.history.sessions(
                    instrument, day + timedelta(days=1), day + timedelta(days=15)
                )
            except BLOCKED:
                return None
            self.openings[instrument, day] = min(
                (s.start for s in sessions if s.continuous), default=None
            )
        return self.openings[instrument, day]

    def awaiting(self, instrument, end, now):
        """True while the session after a daily candle has not opened."""
        opening = self.next_open(instrument, end)
        return opening is not None and now < opening

    def _take_daily(self, now):
        if not self.fetching or not self.fetching[1].done():
            return
        key, future = self.fetching
        self.fetching, self.fetched_at = None, now
        try:
            found = future.result()
        except Exception:  # noqa: BLE001 - asked again later
            self.logger.warning("A daily candle request failed")
            found = {}
        self.daily[key] = dict(tried=now, candle=found.get(key[1]))

    def _daily(self, instrument, slot, now):
        """The candle if it has arrived. Asks one stock at a time, slowly."""
        self._take_daily(now)
        key = (instrument, slot[0])
        job = self.daily.get(key)
        if job and job["candle"]:
            return job["candle"]
        if (
            not self.fetching
            and (not job or now - job["tried"] >= DAILY_RETRY)
            and (not self.fetched_at or now - self.fetched_at >= DAILY_SPACING)
        ):
            self.fetching = key, self.fetcher.submit(
                self.history.candles, instrument, "1d", [slot], now
            )
            self._take_daily(now)
        return self.daily.get(key, {}).get("candle")

    def _session_ends(self, now):
        today = now.astimezone(IST).date()
        for runner in self.portfolio.ordered():
            for session in list(runner.sessions_on(today)):
                mark = (runner.key, session.start)
                if now >= session.end + SETTLE + GRACE and mark not in self.ended:
                    self.ended.add(mark)
                    self.portfolio.end_session(runner, session, session.end)
                    if runner.key not in self.portfolio.runners:
                        break

    # ------------------------------------------------- what the owner sees

    def library(self):
        """Every current named setup, at its latest version."""
        try:
            book, _ = self.history.book()
            symbols = {item.id: item.symbol for item in book.listings}
        except BLOCKED:
            symbols = {}
        result = []
        with security_store().transaction() as (db, _):
            for identity in identities(db):
                _, strategy = load(db, identity)
                if not strategy or strategy.state != "Current":
                    continue
                for key, versions in strategy.setups.items():
                    setup = versions[-1]
                    definition = strategy.at(setup.revision)
                    try:
                        _, rules, _ = setup.bind(definition)
                        stoploss = not rules.long or rules.long.protectionEnabled
                        intraday = rules.style == "Intraday"
                    except ValueError:
                        stoploss, intraday = True, False
                    several = len(setup.stocks) > 1
                    entry = dict(
                        id=str(key), strategy=str(identity), strategy_name=strategy.name,
                        name=setup.name, version=len(versions),
                        instrument=setup.signal, symbol=symbols.get(setup.signal, setup.signal),
                        interval=setup.interval,
                        candle=setup.settings.resolution or setup.interval,
                        capital=setup.capital, stoploss=stoploss, intraday=intraday,
                    )
                    if several:
                        entry["symbol"] = setup.stock_list or f"{len(setup.stocks)} stocks"
                        entry["members"] = [
                            dict(instrument=stock.instrument, symbol=stock.symbol)
                            for stock in setup.stocks
                        ]
                    result.append(entry)
        return result
