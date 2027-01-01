"""All setups on the one shared account, handled one event at a time.

No threads and no network: the caller supplies prices and candles in the order
they arrive, so money and orders are settled in that order.
"""

import json
import time

from core.config.execution_config import ExecutionConfig
from core.paper_trading.setup_runner import SetupRunner, when
from core.runtime.runtime_context import RuntimeContext

SAVE_SECONDS = 10
MOST_HELD = 10  # stocks one setup may hold at once, unless the owner changes it


def setup_of(key):
    """A several-stock setup trades each stock under "setup~instrument"."""
    return key.partition("~")[0]


def state_key(key):
    return "setup/" + key


def lasting(state):
    """The part of a saved state that must reach disk at once."""
    book = dict(state["book"], last_update=None)
    own = dict(state["own"], last=0)
    return json.dumps(dict(state, mark=None, marked_at=None, book=book, own=own), sort_keys=True)


class PaperPortfolio:
    def __init__(self, account, risk_per_trade_pct=1.0):
        self.account = account
        self.runtime_context = RuntimeContext(
            execution_config=ExecutionConfig(), risk_per_trade_pct=risk_per_trade_pct
        )
        self.runners = {}
        self.problems = {}
        self.saved = {}
        self.on = set()
        self.limits = {}  # most stocks held at once, by several-stock setup
        self.day = dict(date=None, value=None)

    # ------------------------------------------------- values

    def stored_states(self):
        """Setup states that survived a restart, as saved, by setup."""
        return {
            key.removeprefix("setup/"): body
            for key, body in self.account.store.states().items()
            if key.startswith("setup/")
        }

    def saved_states(self):
        return {key: json.loads(body) for key, body in self.stored_states().items()}

    def position_value(self, holding):
        runner = self.runners.get(holding.allocation.setup)
        price = (runner and runner.mark) or holding.mark
        return holding.quantity * price

    def holdings_value(self, excluding=None):
        return sum(
            self.position_value(h)
            for key, h in self.account.holdings().items() if key != excluding
        )

    def total_value(self):
        return self.account.cash + self.holdings_value()

    def roll_day(self, at):
        """Fix the start-of-day value from the last known prices."""
        if not self.account.opened:
            return
        day = at.date().isoformat()
        if self.day["date"] == day:
            return
        stored = self.account.store.states().get("day")
        self.day = json.loads(stored) if stored else dict(date=None, value=None)
        if self.day["date"] != day:
            self.day = dict(date=day, value=self.total_value())
            self.account.commit([], {"day": json.dumps(self.day)})

    def ordered(self, instrument=None):
        """Setups in the order they were turned on, and their stocks in the list's order."""
        return sorted(
            (
                r for r in self.runners.values()
                if instrument is None or r.spec["instrument"] == instrument
            ),
            key=lambda r: (r.spec["order"], r.spec.get("rank", 0), r.key),
        )

    # ------------------------------------------------- one operation

    def run(self, runner, at, operation):
        """Apply one event to one setup and save its money, orders and state together."""
        key = runner.key
        try:
            self.roll_day(at)
            runner.limit = (self.limits.get(setup_of(key), MOST_HELD) if "~" in key else None)
            runner.sync(
                self.account, self.holdings_value(excluding=key), self.day["value"], at
            )
            restriction = self.account.problem or None
            if restriction != runner.book.restriction:
                runner.book.restriction = restriction
                if restriction:
                    runner.cancel_entry(max(at, self.account.last_at), restriction)
            operation()
            self.save(runner)
            self.problems.pop(key, None)
        except Exception as error:  # noqa: BLE001 - one setup never stops the others
            # Nothing unsaved is trusted. The setup is rebuilt from what was saved.
            self.runners.pop(key, None)
            self.saved.pop(key, None)
            self.account.load()
            self.problems[key] = str(error) or type(error).__name__

    def finished(self, runner):
        return runner.key not in self.on and not runner.position and not runner.waiting_entry

    def retire(self, runner, changes=()):
        """Drop a setup that holds nothing, keeping what its limits have counted."""
        limits = json.dumps(runner.limits(), allow_nan=False, sort_keys=True)
        self.account.commit(
            list(changes), {state_key(runner.key): None, "limits/" + runner.key: limits}
        )
        self.saved.pop(runner.key, None)
        self.runners.pop(runner.key, None)

    def save(self, runner, force=False):
        changes = runner.take_changes()
        if self.finished(runner):
            self.retire(runner, changes)
            return
        state = runner.state()
        core = lasting(state)
        previous = self.saved.get(runner.key)
        if force or changes or not previous or previous[0] != core or (
            time.monotonic() - previous[1] >= SAVE_SECONDS
        ):
            body = json.dumps(state, allow_nan=False, sort_keys=True)
            self.account.commit(changes, {state_key(runner.key): body})
            self.saved[runner.key] = (core, time.monotonic())

    # ------------------------------------------------- events

    def add(self, spec, candles, gaps, at, *, state=None):
        """Start a setup, or restore it and catch up on what it did not watch.

        candles are the completed observation candles up to now, in order.
        """
        if state:
            last = when(state["last_completed"])
            history = [c for c in candles if last and c.timestamp <= last]
            missed = [c for c in candles if not last or c.timestamp > last]
        else:
            history, missed = candles, []
        try:
            runner = SetupRunner(spec, self.runtime_context, ())
            for start, end in gaps:
                runner.add_gap(start, end)
            for candle in history:
                runner.processor.last_completed = candle.timestamp
                primary = runner.strategy.completed(candle)
                if primary:
                    runner.processor.series.append(primary)
                    runner.strategy.append(primary)
            if state:
                runner.restore(state)
            elif limits := self.account.store.states().get("limits/" + runner.key):
                runner.apply_limits(json.loads(limits))
        except Exception as error:  # noqa: BLE001 - shown as this setup's reason
            self.problems[spec["setup"]] = str(error) or type(error).__name__
            return None
        self.runners[runner.key] = runner
        if missed:
            def rebuild():
                runner.interrupt(max(at, self.account.last_at), "Kanasu was not watching")
                runner.catch_up(missed)

            self.run(runner, at, rebuild)
        else:
            self.run(runner, at, lambda: None)
        return self.runners.get(spec["setup"])

    def on_tick(self, instrument, update):
        for runner in self.ordered(instrument):
            self.run(runner, update.timestamp, lambda r=runner: r.on_tick(update))

    def on_candle(self, runner, candle, at):
        self.run(runner, at, lambda: runner.on_candle(candle))

    def interrupt(self, instrument, at, reason):
        for runner in self.ordered(instrument):
            self.run(runner, at, lambda r=runner: r.interrupt(
                max(at, self.account.last_at), reason
            ))

    def catch_up(self, runner, candles, gaps, at):
        def rebuild():
            for start, end in gaps:
                runner.add_gap(start, end)
            runner.catch_up(candles)

        self.run(runner, at, rebuild)

    def end_session(self, runner, session, at):
        self.run(runner, at, lambda: runner.end_session(session))

    def switch(self, on, at):
        """Apply the switches. Turning off cancels waiting purchases and keeps protection."""
        turned_off = self.on - on
        self.on = set(on)
        for runner in self.ordered():
            if runner.key in turned_off or runner.key not in on:
                if runner.waiting_entry or not runner.position:
                    self.run(runner, at, lambda r=runner: r.cancel_entry(
                        max(at, self.account.last_at), "Switched off"
                    ))

    def sell_now(self, key, at):
        runner = self.runners.get(key)
        if runner and runner.position:
            def request():
                runner.sell_requested = True

            self.run(runner, at, request)
            return True
        return False
