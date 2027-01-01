"""Paper Trading on saved prices of past days (M11 section 11).

The trading service is the Paper Trading one, with its own records. Only its clock,
its prices and its candles come from the saved file. Nothing here connects to the broker.
One setup is practised at a time, one whole candle after another (M11 11.7, 11.9).
It runs independently of real Paper Trading.
"""

import sqlite3
from bisect import bisect_right
from concurrent.futures import Future
from contextlib import closing, contextmanager
from datetime import datetime, time, timedelta
from pathlib import Path
from threading import Lock
from time import monotonic

from api.paper_history import PaperHistory
from api.practice_candles import AllSavedCandles
from api.paper_service import PaperService
from core.logging.events import emit
from core.market_data.live_market_update import LiveMarketUpdate
from core.market_data.reference import IST
from core.market_data.selection import MINUTES
from core.paper_trading.portfolio import PaperPortfolio
from core.paper_trading.practice import STEP, price_path
from core.paper_trading.shared_account import SharedAccount
from core.research.activities import Conflict

SPEEDS = (0, 0.5, 1, 2, 4)  # real time, then the Historical Replay speeds
CANDLE_SECONDS = 0.6  # one candle at speed 1, as in Historical Replay
AFTER_CLOSE = timedelta(minutes=2)  # lets the day finish as a real one does
LONG_AGO = datetime(2000, 1, 1, tzinfo=IST)
SHOWN = timedelta(seconds=30)  # after a candle ends: enough to close it and fill its order
EARLY = timedelta(minutes=1)  # a practice day starts just before the market opens
HOLIDAY_REACH = 8  # days; no market closure is this long
class PracticeRecords:
    """Practice keeps its switches, list and money in a folder of its own."""

    def __init__(self, research_path):
        folder = Path(research_path).resolve().parent / "paper_practice"
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.path = folder / "practice.sqlite3"

    @contextmanager
    def connection(self, write=False):
        with closing(sqlite3.connect(self.path, timeout=15)) as db, db:
            if write:
                db.execute("BEGIN IMMEDIATE")
            yield db


class PracticeDesk:
    """Practice is made when it is first opened, so it costs nothing until then."""

    def __init__(self, activities):
        self.activities, self.service, self.lock = activities, None, Lock()

    def open(self):
        with self.lock:
            if not self.service:
                service = PracticeService(
                    self.activities, self.activities.config.historical_database_path,
                )
                service.start()
                self.service = service
            return self.service

    def close(self):
        with self.lock:
            if self.service:
                self.service.close()
                self.service = None


def practice_of(app):
    desk = getattr(app.state, "practice", None)
    if desk is None:
        raise Conflict("Practice is not running. Check System & Services.")
    return desk.open()


class Inline:
    """Prepare a setup at once. A replayed clock must not run ahead of it."""

    def submit(self, function, *args):
        future = Future()
        try:
            future.set_result(function(*args))
        except Exception as error:  # noqa: BLE001 - reported as an executor would
            future.set_exception(error)
        return future

    def shutdown(self, **kwargs):
        pass


class PracticeFeed:
    def __init__(self, tokens, on_update):
        self.tokens, self.on_update = set(tokens), on_update

    def subscribe(self, tokens):
        self.tokens |= set(tokens)

    def close(self):
        self.tokens = set()


class PracticeHistory(PaperHistory):
    waits = ()  # saved candles do not change by asking again

    def __init__(self, service, saved):
        super().__init__(service)
        self.saved_candles = saved
        self.traded = {}

    def day_sessions(self, book, listing, day):
        """A weekday inside the saved history with no candles was a market holiday.

        Without this, a holiday the calendar does not list looks like missing candles.
        """
        if listing.symbol not in self.traded:
            self.traded[listing.symbol] = set(self.saved_candles.days({listing.symbol}))
        days = self.traded[listing.symbol]
        # Only between nearby saved days: a longer stretch with nothing is unsaved.
        if day not in days and all(
            any(day + side * timedelta(n) in days for n in range(1, HOLIDAY_REACH))
            for side in (-1, 1)
        ):
            return []
        return super().day_sessions(book, listing, day)

    def listing(self, instrument, at):
        # Today's list of stocks also serves the past days being played.
        item = super().listing(instrument, datetime.now(IST))
        return item.model_copy(update={"start": min(item.start, LONG_AGO)})

    def token(self, instrument, at):
        return instrument

    def candles(self, instrument, resolution, slots, now):
        """Only candles that had ended by the practice time."""
        symbol = self.listing(instrument, now).symbol
        if not self.saved_candles.intervals(symbol, resolution):
            raise Conflict(f"No saved {resolution} or smaller candles for {symbol}.")
        return self.saved_candles.slots(
            symbol, resolution, [slot for slot in slots if slot[1] <= now]
        )


class PracticeService(PaperService):
    def __init__(self, activities, saved_path):
        saved = AllSavedCandles(saved_path, activities.market)
        records = PracticeRecords(activities.config.research_database_path)
        self.now = datetime.now(IST)
        super().__init__(
            activities, history=PracticeHistory(activities, saved), feed=self._open,
            clock=lambda: self.now, loader=Inline(),
            records=(records.connection, records.path),
        )
        self.saved_candles = saved
        self.ledger_base = records.path
        self.risk_per_trade = activities.config.risk_per_trade_pct
        self.state, self.speed, self.sequence = "ready", 1, 0
        self.due = 0.0
        self.dates, self.index, self.money = [], 0, 100000.0
        self.setup, self.run = None, 0
        self.paths = {}
        self._clear()  # A new run of Kanasu starts Practice from zero.

    def library(self):
        """Practice plays one stock, so setups with several stocks are not offered."""
        return [entry for entry in super().library() if not entry.get("members")]

    # ------------------------------------------------- the player

    def loop(self):
        checked = 0.0
        while not self.stop.wait(0.1):
            try:
                with self.lock:
                    started = monotonic()
                    if self.state == "playing":
                        if started >= self.due:
                            self._next_candle()
                            # Rest at least as long as the work took, so that
                            # real Paper Trading is never crowded out.
                            took = monotonic() - started
                            self.due = monotonic() + max(self._wait(), took)
                    elif started >= checked:
                        self.step()
                        checked = started + 0.5
            except Exception:  # noqa: BLE001 - shown in Diagnostics, as in Paper Trading
                self.logger.exception("Practice step failed")
                emit("runtime_error", "ERROR", service="Paper Trading")
                self.stop.wait(5)

    def _wait(self):
        """Seconds until the next candle. In real time it is the candle's own length."""
        if self.speed:
            return CANDLE_SECONDS / self.speed
        return self._width().total_seconds()

    def _width(self):
        entry = next((e for e in self.library() if e["id"] == self.setup), None)
        return timedelta(minutes=MINUTES[entry["candle"]] if entry else 1)

    def advance(self, seconds):
        """Move the practice clock, giving each price at its own time."""
        with self.lock:
            target = self.now + timedelta(seconds=seconds)
            while self.state == "playing" and self.now < target:
                before, self.now = self.now, min(target, self.now + STEP)
                self._play(before, self.now)
                self.step()
                if self.now >= self._day_end():
                    self._next_day()
                    return

    def _open(self, on_open, on_update, on_lost, tokens):
        feed = PracticeFeed(tokens, on_update)
        on_open()
        return feed

    def _play(self, after, upto):
        if not self.feed:
            return
        for instrument in sorted(self.feed.tokens):
            times, prices = self._path(instrument, upto)
            first, last = bisect_right(times, after), bisect_right(times, upto)
            for at, price, volume in prices[first:last]:
                self.sequence += 1
                self.feed.on_update(instrument, LiveMarketUpdate(at, price, volume, self.sequence))

    def _path(self, instrument, now):
        day = now.astimezone(IST).date()
        if (instrument, day) not in self.paths:
            symbol = self.history.listing(instrument, now).symbol
            path = []
            # The smallest saved candles give the closest picture of the day.
            for size in reversed(self.saved_candles.intervals(symbol, "1h")):
                candles = self.saved_candles.candles(symbol, size, day, day)
                if candles:
                    path = price_path(candles, timedelta(minutes=MINUTES[size]))
                    break
            self.paths[instrument, day] = ([p[0] for p in path], path)
        return self.paths[instrument, day]

    def _morning(self, day):
        return datetime.combine(day, time(9, 15), IST) - EARLY

    def _day_end(self):
        day = self.now.astimezone(IST).date()
        ends = [
            s.end for s in self._sessions(None, day)
        ]
        closing = max(ends, default=datetime.combine(day, time(15, 30), IST))
        return closing + AFTER_CLOSE

    def _next_day(self):
        if self.index + 1 >= len(self.dates):
            self.state = "finished"
            self.control.note(self.now, "Practice finished.")
            return
        self.index += 1
        self.now = self._morning(self.dates[self.index])
        self.paths.clear()
        self.step()

    # ------------------------------------------------- the owner's controls

    def practice(self, action, setup=None, date=None, speed=1, money=100000.0):
        with self.lock:
            if speed not in SPEEDS:
                raise Conflict("Choose one of the listed speeds.")
            running = self.state in ("playing", "paused")
            if action == "start":
                self._start(setup, date, speed, money)
            elif action == "pause" and running:
                self.state = "paused"
            elif action == "continue" and running:
                self.state, self.speed = "playing", speed
                self.due = 0.0  # a new speed counts from now
            elif action == "next" and running:
                self.state = "playing"
                self._next_candle()
                if self.state == "playing":
                    self.state = "paused"
            elif action == "stop" and running:
                self.state = "stopped"

    def _next_candle(self):
        """Play to the end of the next candle of the setup."""
        width = self._width()
        for _ in range(2):
            day = self.index
            opening = datetime.combine(self.now.astimezone(IST).date(), time(9, 15), IST)
            passed = max(timedelta(), self.now - opening - SHOWN)
            target = opening + (passed // width + 1) * width + SHOWN
            self.advance((target - self.now).total_seconds())
            # A step that only closed the day goes on to the next day's first candle.
            if self.index == day or self.state != "playing":
                return

    def _start(self, setup, date, speed, money):
        """Always from zero: new virtual money and no earlier records."""
        entry = next((e for e in self.library() if e["id"] == setup), None)
        if not entry:
            raise Conflict("Choose a current named setup.")
        # Practice plays on through the later saved days until it is stopped.
        dates = [d for d in self._saved_days(entry["symbol"]) if date and d >= date]
        if not dates:
            raise Conflict("Choose a date that has saved candles.")
        if not 0 < money <= 1e12:
            raise Conflict("Enter a starting amount above zero.")
        self._clear()
        control = self.control.read()
        control.update(all=True, on={})  # one setup at a time
        self.control.write(control)
        self.dates, self.index, self.speed, self.money = dates, 0, speed, money
        self.setup, self.run = setup, self.run + 1
        self.now = self._morning(dates[0])
        self.set_start(money)
        self.switch_setup(setup, True)
        self.state = "playing"
        self.due = 0.0
        self.control.note(self.now, "Practice started.")
        self.step()

    def _clear(self):
        self._close_feed()
        self.account.store.path.unlink(missing_ok=True)
        self.account = SharedAccount(self.ledger_base)
        self.account.load()
        self.portfolio = PaperPortfolio(self.account, risk_per_trade_pct=self.risk_per_trade)
        for store in (self.loading, self.failed, self.builders, self.built,
                      self.waiting, self.prices, self.tokens, self.paths, self.levels):
            store.clear()
        self.ended.clear()
        self.history.traded.clear()  # candles may have been saved since
        self.day = self.stepped = self.feed_retry = None
        self.feed_problem = ""
        with self.control.connection(True) as db:
            db.execute("DELETE FROM paper_journal")
        control = self.control.read()
        control["sell"], control["watched"] = [], None
        self.control.write(control)

    def _saved_days(self, symbol):
        return [day for day in self.saved_candles.days({symbol}) if day.weekday() < 5]

    def practice_state(self):
        days, setups = {}, []
        for entry in self.library():
            symbol = entry["symbol"]
            if symbol not in days:
                days[symbol] = self._saved_days(symbol)
            known = days[symbol]
            setups.append(dict(
                {k: entry[k] for k in ("id", "name", "symbol", "candle", "instrument")},
                first=known[0] if known else None, last=known[-1] if known else None,
            ))
        return dict(
            state=self.state, speed=self.speed, speeds=list(SPEEDS), money=self.money,
            setup=self.setup, date=self.dates[0] if self.dates else None, run=self.run,
            setups=setups,
        )
