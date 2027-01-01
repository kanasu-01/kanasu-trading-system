"""One named setup trading the shared Paper account.

The existing saved strategy, order book and candle processor make every decision.
This module supplies them the shared money, records their orders in the ledger and
saves what a restart needs.
"""

import json
from dataclasses import replace
from datetime import datetime
from decimal import Decimal
from uuid import uuid4

from core.entities.position import Position
from core.execution.instructions import Instruction
from core.execution.order import WorkingOrder
from core.portfolio.financial_records import Allocation
from core.portfolio.paper_records import PaperChange
from core.risk.drawdown_risk_manager import DrawdownRiskManager
from core.runtime.dataset_context import DatasetContext
from core.runtime.paper_candle_processor import PaperCandleProcessor
from core.strategies.conditions import Evaluation
from core.strategies.library import Binding
from core.strategies.saved_strategy import SavedStrategy
from core.market_data.reference import IST
from core.paper_trading.candles import DayIndex

STRATEGY_FIELDS = (
    "armed", "suspension", "losses", "trades", "held", "held_sessions", "target", "position",
    "daily_peak", "last_equity", "session_start", "account_peak", "uncertain",
    "delivery_assumed", "feedback", "last_rejection",
)
STRATEGY_TIMES = ("wait_until", "entered", "delivery_due", "delivery_confirmed")
BOOK_FIELDS = ("serial", "sequence", "link", "obligation", "restriction")
BOOK_TIMES = ("effective_at", "previous", "expired_session")
# What a setup's own limits have counted. Kept when it is turned off and on again.
LIMIT_FIELDS = ("losses", "trades", "losing_days", "daily_peak", "last_equity",
                "session_start", "account_peak", "suspension")


def stamp(value):
    return value.isoformat() if value else None


def when(value):
    return datetime.fromisoformat(value).astimezone(IST) if value else None


def decimal(value):
    return None if value is None else str(value)


class SetupGuard(DrawdownRiskManager):
    """The existing daily and weekly loss guard, measured on this setup's own results."""

    def __init__(self, measure):
        super().__init__()
        self.measure = measure

    def update_equity_period(self, timestamp, carried_equity):
        super().update_equity_period(timestamp, self.measure())

    def observe_equity(self, equity):
        super().observe_equity(self.measure())


class SharedStrategy(SavedStrategy):
    """A saved strategy whose money is shared and whose limits count its own results."""

    runner = None

    def prepare_observation(self, at, account, capital, fills, position=None):
        super().prepare_observation(at, account, capital, fills, position)
        own = self.runner.own
        lost = max(0, own["peak"] - self.runner.total())
        peak = account.equity + lost
        today = self.runner.today_result()
        self.context.update(
            dailyProfit=today,
            dailyPeak=own["day_peak"],
            sessionStart=account.equity - today,
            losingDays=own["losing_days"],
            peak=peak,
            drawdown=lost * 100 / peak if peak else None,
        )

    def settle_paper(self, session_id, book, symbol, at, price=None):
        self.runner.record(book)


class SetupRunner:
    def __init__(self, spec, runtime_context, history):
        """spec is the saved, JSON-safe description of what was turned on."""
        self.spec = spec
        self.key = spec["setup"]
        self.symbol = spec["symbol"]
        self.changes = []
        self.holds = {}
        self.realized = 0.0
        self.sell_requested = False
        self.limit = None  # most stocks its several-stock setup may hold at once
        self._index = None
        self.day_value = 0.0
        self.own = dict(date=None, start=0.0, last=0.0, peak=0.0, day_peak=0.0, losing_days=0)
        self.mark = None
        self.marked_at = None
        self.account = None
        self.strategy = SharedStrategy(
            params=None,
            binding=Binding.model_validate(spec["binding"]),
            market=spec["market"],
        )
        self.strategy.runner = self
        self.processor = PaperCandleProcessor(
            strategy=self.strategy,
            runtime_context=runtime_context,
            dataset_context=DatasetContext(self.symbol, self.strategy.resolution, "Asia/Kolkata"),
            initial_capital=spec["capital"],
            session_id=spec["activity"],
            history_bars=history,
        )
        self.engine = self.processor.execution_engine
        self.engine.drawdown_manager = SetupGuard(self.guard_equity)
        self.book = self.engine.orders

    # ------------------------------------------------- what this setup owns

    @property
    def position(self):
        return self.engine.portfolio_manager.position_book.get_position(self.symbol)

    @property
    def waiting_entry(self):
        return self.book.active.get("Entry")

    @property
    def last_completed(self):
        return self.processor.last_completed

    def total(self):
        """This setup's own result since it was first turned on."""
        position = self.position
        open_result = (
            (self.mark - position.entry_price) * position.quantity
            if position and self.mark else 0
        )
        return self.realized + open_result

    def today_result(self):
        return self.total() - self.own["start"]

    def guard_equity(self):
        return self.day_value + self.today_result()

    def roll_day(self, at):
        own, day = self.own, at.astimezone(IST).date().isoformat()
        if own["date"] != day:
            if own["date"]:
                own["losing_days"] = own["losing_days"] + 1 if own["last"] < own["start"] else 0
            own.update(date=day, start=own["last"], day_peak=0.0)

    def observe_results(self):
        total = self.total()
        self.own.update(
            last=total,
            peak=max(self.own["peak"], total),
            day_peak=max(self.own["day_peak"], total - self.own["start"]),
        )

    # ------------------------------------------------- shared money

    def sync(self, account, others_value, day_value, at):
        """Give the existing engine the shared account exactly as it stands."""
        self.account = account
        self.day_value = day_value
        self.realized = account.realized(self.key)
        self.roll_day(at)
        held = account.holdings().get(self.key)
        position = self.position
        if (held.quantity if held else 0) != (position.quantity if position else 0):
            raise ValueError("This setup's saved position differs from the account.")
        manager = self.engine.portfolio_manager
        # Money set aside by others is still the account's, but this setup cannot spend it.
        aside = account.reserved(excluding=self.key)
        manager.cash = account.cash - aside
        manager.contributions = account.capital
        manager.contract_values = {"other setups": others_value + aside}
        manager.realized_pnl = self.realized
        manager._recalculate_accounting()
        manager.peak_equity = max(manager.peak_equity, manager.equity)
        self.engine.risk_manager.account_capital = account.capital
        # Sizing rules use the account. The capital written in the setup is for Backtest.
        self.processor.initial_capital = account.capital
        unsettled = account.unsettled(at.astimezone(IST).date())
        self.strategy.receivables = [(None, unsettled)] if unsettled else []

    # ------------------------------------------------- events

    def on_tick(self, update):
        """One new live price."""
        self.mark, self.marked_at = update.price, update.timestamp
        self.sell_requested = self.sell_requested and bool(self.position)
        if self.processor.recovering:
            return
        self.drop_missed_entry(update.timestamp)
        if not self.in_session(update.timestamp):
            return
        marker = (update.timestamp, update.sequence)
        if (self.book.effective_at and update.timestamp < self.book.effective_at) or (
            self.book.last_update and marker <= self.book.last_update
        ):
            return
        if self.sell_requested and self.position and "Mandatory" not in self.book.active:
            self.book.request_exit(update.timestamp, self.symbol, "Sell now")
        if (sale := self.processor.late_sale) is not None:
            if not self.position:
                self.processor.late_sale = None
            elif not {"Exit", "Mandatory"} & set(self.book.active):
                # A daily candle that arrived late called for a sale.
                self.book.request_exit(update.timestamp, self.symbol, "Exit", sale)
        self.processor.on_live_market_update(update, False)
        self.observe_results()

    def on_candle(self, candle):
        """One completed candle that was watched from start to end."""
        if not self.marked_at or self.marked_at < candle.timestamp:
            self.mark, self.marked_at = candle.close, candle.timestamp
        daily = self.strategy.resolution == "1d"
        if daily:
            # An order from this close waits for the next session, however late the
            # candle arrived after it.
            session = self.strategy.at(candle.timestamp)
            self.drop_missed_entry(session.end)
            if not self.book.session or self.book.session.start < session.start:
                self.book.session = session
        self.processor.on_live_completed_candle(candle)
        if daily:
            self.book.after_close.clear()
        self.observe_results()

    def interrupt(self, at, reason):
        """A data break. Waiting purchases expire and nothing fills on missed prices.

        One from a daily close waits until the next session has opened.
        """
        self.processor.recovering = True
        if not self.before_its_open(at):
            self.cancel_entry(at, reason)

    def before_its_open(self, at):
        closed = self.book.expired_session
        return (
            self.strategy.resolution == "1d" and closed is not None
            and not any(s.continuous and closed < s.start <= at for s in self.strategy.sessions)
        )

    def drop_missed_entry(self, at):
        """A purchase from a daily close is for the next session only."""
        closed = self.book.expired_session
        if (
            self.strategy.resolution == "1d" and self.waiting_entry and closed is not None
            and any(s.continuous and closed < s.start and s.end <= at
                    for s in self.strategy.sessions)
        ):
            self.cancel_entry(
                max(at, self.account.last_at), "Its session passed while Kanasu was not running."
            )

    def missed_daily(self):
        """The newest daily candle that is still missing and still stops signals."""
        strategy = self.strategy
        if strategy.resolution != "1d" or not strategy.gaps:
            return None
        start, end = max(strategy.gaps)
        later = sum(1 for candle in self.processor.series if candle.timestamp >= end)
        return start if later <= strategy.decision_bars() else None

    def resume(self):
        """Prices are arriving again. Missed candles still follow through catch_up."""
        self.processor.recovering = False

    def cancel_entry(self, at, reason):
        if self.waiting_entry:
            self.book.close(self.waiting_entry, at, "Cancelled", reason)
            self.strategy.pending = None
            self.record(self.book)

    def catch_up(self, candles):
        """Rebuild from missed candles. Only an already touched stop may act later."""
        if candles:
            first = candles[0].timestamp
            if self.book.link and self.position and "Stop" not in self.book.active:
                if self.strategy.protection_tick:
                    self.book.protect(first, self.symbol, self.strategy.protection_tick)
        self.processor.apply_live_reconciliation_candles(candles)
        self.record(self.book)

    def add_gap(self, start, end):
        """Candles that could not be fetched. Indicators restart after them."""
        if (start, end) not in self.strategy.gaps:
            self.strategy.gaps.append((start, end))
            self.strategy.skips.append((start, end))

    def end_session(self, session):
        self.book.expire(session.end, "Session ended")
        self.record(self.book)

    def session_index(self):
        """This setup's sessions by day, built again only if its calendar is replaced."""
        if self._index is None or self._index.source is not self.strategy.sessions:
            self._index = DayIndex(self.strategy.sessions)
        return self._index

    def sessions_on(self, day):
        return self.session_index().of.get(day, ())

    def in_session(self, at):
        return any(
            s.continuous and s.known <= at and s.contains(at)
            for s in self.sessions_on(at.astimezone(IST).date())
        )

    # ------------------------------------------------- ledger records

    def check_room(self):
        """Refuse a purchase when the setup already has as many stocks as it may hold."""
        if self.limit is None:
            return
        stem = self.key.partition("~")[0] + "~"
        taken = set(self.account.holdings()) | {
            entry.allocation.setup for entry in self.account.reservations().values()
        }
        count = sum(1 for key in taken if key != self.key and key.startswith(stem))
        if count >= self.limit:
            raise ValueError(
                f"The setup already has {count} stocks held or being bought. "
                f"Its limit is {self.limit}."
            )

    def reserve_estimate(self, event_at):
        """Set money aside when a purchase is accepted, or reject it with the reason."""
        entry, strategy, book = self.waiting_entry, self.strategy, self.book
        try:
            self.check_room()
            listing_at = strategy.terms_time(event_at)
            tick = book.terms_at(listing_at)
            signal = next(
                e["signal"] for e in reversed(book.events)
                if e["order"] == entry.identity and e.get("signal")
            )
            reference = entry.terms.limit or entry.terms.trigger or Decimal(str(signal))
            price = book.price(reference, entry, tick)
            quantity = book.entry_quantity(entry, event_at, listing_at, price)
            needed = price * quantity
            manager = self.engine.portfolio_manager
            available = manager.cash - strategy.unsettled(event_at)
            if needed > available:
                raise ValueError(
                    f"Order needs ₹{needed:,.2f}. Available ₹{available:,.2f}."
                )
            self.holds[entry.identity] = needed
        except (ValueError, ArithmeticError) as error:
            book.close(entry, event_at, "Rejected", str(error))
        finally:
            strategy.protection = strategy.target = None

    def record(self, book):
        """Turn the order book's new events into ledger changes."""
        entry = self.waiting_entry
        if entry and entry.identity not in self.holds and self.account:
            accepted = next(
                (e for e in book.events
                 if e["order"] == entry.identity and e["status"] == "Accepted"), None,
            )
            if accepted:
                self.reserve_estimate(datetime.fromisoformat(accepted["at"]))
        if not book.events:
            return
        fills = iter(self.engine.executions)
        period = self.account.account
        activity = self.spec["activity"]
        latest = max(self.account.last_at, *(c.at for c in self.changes), self.account.last_at)
        released = set()
        for event in book.events:
            key = f"{activity}/{event['sequence']}"
            oid = f"{activity}/{event['order']}"
            at = max(datetime.fromisoformat(event["at"]), latest)
            latest = at
            allocation = Allocation(
                period, self.strategy.name, str(self.strategy.binding.selection.revision),
                self.symbol, f"{activity}/{event['position']}", self.key,
            )
            data = dict(
                event, at=at.isoformat(), order=oid,
                position=allocation.trade_id, activity=activity, account=period.account_id,
                setup=self.key, setup_name=self.spec["name"], symbol=self.symbol,
            )
            self.changes.append(PaperChange(
                period, key, at, "ORDER", order_id=oid,
                reason=json.dumps(data, allow_nan=False, sort_keys=True),
            ))
            held = self.holds.get(event["order"])
            if event["status"] == "Accepted" and held:
                self.changes.append(PaperChange(
                    period, key + "/hold", at, "RESERVE", allocation, oid, float(held),
                ))
            elif event["status"] == "Filled":
                fill = replace(next(fills), timestamp=at)
                self.holds.pop(event["order"], None)
                self.changes.append(PaperChange(
                    period, key + "/fill", at, "FILL", allocation, oid, fill=fill,
                ))
            elif event["status"] in ("Cancelled", "Expired", "Rejected"):
                if self.holds.pop(event["order"], None) and oid not in released:
                    released.add(oid)
                    self.changes.append(self.release(oid, key + "/release", at))
        book.events.clear()

    def release(self, oid, key, at):
        reserve = self.account.reservations().get(oid)
        if reserve:
            target = reserve.entry_id
        else:
            # Set aside earlier in this same batch: its ledger number is predictable.
            raise ValueError("The money set aside for this order is not recorded.")
        return PaperChange(self.account.account, key, at, "RELEASE", target=target)

    def take_changes(self):
        changes, self.changes = self.changes, []
        return changes

    # ------------------------------------------------- restart

    def limits(self):
        strategy = self.strategy
        return dict(
            strategy={k: getattr(strategy, k) for k in LIMIT_FIELDS},
            current_session=stamp(strategy.current_session and strategy.current_session.start),
            guard={
                k: (v.isoformat() if k == "_equity_current_date" and v else v)
                for k, v in vars(self.engine.drawdown_manager).items() if k != "measure"
            },
            own=dict(self.own),
        )

    def apply_limits(self, saved):
        """Continue the counts of an earlier run of this setup, with fresh indicators."""
        for key, value in saved["strategy"].items():
            setattr(self.strategy, key, value)
        self.strategy.current_session = next(
            (s for s in self.strategy.sessions if s.start == when(saved["current_session"])), None
        )
        self.restore_guard(saved["guard"])
        self.own = dict(saved["own"])

    def restore_guard(self, saved):
        guard = self.engine.drawdown_manager
        for key, value in saved.items():
            if key == "_equity_current_date" and value:
                value = datetime.fromisoformat(value).date()
            elif key == "_equity_current_week" and value:
                value = tuple(value)
            setattr(guard, key, value)

    def state(self):
        strategy, book = self.strategy, self.book
        protections = strategy.rules.long.protections
        pending = None
        if strategy.pending:
            evaluation, protection, size, caps, now = strategy.pending
            pending = dict(
                protection=protections.index(protection) if protection else None,
                size=strategy.rules.long.sizes.index(size),
                caps={k: str(v) for k, v in caps.items()},
                now=stamp(now),
                context=evaluation.context,
            )
        position = self.position
        orders = {o.identity: o for o in book.active.values()}
        entry = getattr(book, "entry", None)
        if entry and book.link:
            orders[entry.identity] = entry
        return dict(
            spec=self.spec,
            strategy=dict(
                {k: getattr(strategy, k) for k in STRATEGY_FIELDS},
                **{k: stamp(getattr(strategy, k)) for k in STRATEGY_TIMES},
                best=decimal(strategy.best),
                protection_tick=decimal(strategy.protection_tick),
                protection=(protections.index(strategy.protection)
                            if strategy.protection else None),
                current_session=stamp(
                    strategy.current_session and strategy.current_session.start
                ),
                pending=pending,
            ),
            book=dict(
                {k: getattr(book, k) for k in BOOK_FIELDS},
                **{k: stamp(getattr(book, k)) for k in BOOK_TIMES},
                session=stamp(book.session and book.session.start),
                last_update=(
                    [stamp(book.last_update[0]), book.last_update[1]]
                    if book.last_update else None
                ),
                after_close=sorted(book.after_close),
                active={purpose: o.identity for purpose, o in book.active.items()},
                entry=entry.identity if entry and book.link else None,
                orders={
                    key: dict(
                        identity=o.identity, purpose=o.purpose, buy=o.buy,
                        terms=o.terms.model_dump(mode="json"), quantity=o.quantity,
                        link=o.link, reserved=o.reserved, active=o.active,
                        triggered=o.triggered, filled=o.filled, turnover=str(o.turnover),
                        fills={k: [str(p), q] for k, (p, q) in o.fills.items()},
                    )
                    for key, o in orders.items()
                },
            ),
            position=position and dict(
                entry_price=position.entry_price, quantity=position.quantity,
                entry_time=stamp(position.entry_time), entry_index=position.entry_index,
                stop_price=position.stop_price,
                entry_transaction_cost=position.entry_transaction_cost,
            ),
            guard=self.limits()["guard"],
            holds={k: str(v) for k, v in self.holds.items()},
            own=self.own,
            mark=self.mark,
            marked_at=stamp(self.marked_at),
            sell_requested=self.sell_requested,
            late_sale=self.processor.late_sale,
            last_completed=stamp(self.last_completed),
        )

    def restore(self, state):
        strategy, book, saved = self.strategy, self.book, state["strategy"]
        for candle in list(self.processor.series)[len(strategy.rows):]:
            strategy.append(candle)
        sessions = {s.start: s for s in strategy.sessions}
        protections = strategy.rules.long.protections
        for key in STRATEGY_FIELDS:
            setattr(strategy, key, saved[key])
        for key in STRATEGY_TIMES:
            setattr(strategy, key, when(saved[key]))
        strategy.best = saved["best"] and Decimal(saved["best"])
        strategy.protection_tick = saved["protection_tick"] and Decimal(saved["protection_tick"])
        strategy.protection = (
            None if saved["protection"] is None else protections[saved["protection"]]
        )
        strategy.current_session = sessions.get(when(saved["current_session"]))
        if pending := saved["pending"]:
            strategy.pending = (
                Evaluation(strategy.rows[strategy.since:], pending["context"]),
                None if pending["protection"] is None else protections[pending["protection"]],
                strategy.rules.long.sizes[pending["size"]],
                {k: Decimal(v) for k, v in pending["caps"].items()},
                when(pending["now"]),
            )
        stored = state["book"]
        for key in BOOK_FIELDS:
            setattr(book, key, stored[key])
        for key in BOOK_TIMES:
            setattr(book, key, when(stored[key]))
        book.session = sessions.get(when(stored["session"]))
        book.last_update = stored["last_update"] and (
            when(stored["last_update"][0]), stored["last_update"][1]
        )
        book.after_close = set(stored["after_close"])
        orders = {
            key: WorkingOrder(
                identity=o["identity"], purpose=o["purpose"], buy=o["buy"],
                terms=Instruction.model_validate(o["terms"]), quantity=o["quantity"],
                link=o["link"], reserved=o["reserved"], active=o["active"],
                triggered=o["triggered"], filled=o["filled"],
                turnover=Decimal(o["turnover"]),
                fills={k: (Decimal(p), q) for k, (p, q) in o["fills"].items()},
            )
            for key, o in stored["orders"].items()
        }
        book.active = {purpose: orders[key] for purpose, key in stored["active"].items()}
        if stored["entry"]:
            book.entry = orders[stored["entry"]]
        if held := state["position"]:
            manager = self.engine.portfolio_manager
            manager.position_book.add_position(self.symbol, Position(
                symbol=self.symbol, direction="LONG",
                entry_time=when(held["entry_time"]), entry_price=held["entry_price"],
                entry_transaction_cost=held["entry_transaction_cost"],
                quantity=held["quantity"], stop_price=held["stop_price"],
                entry_index=held["entry_index"],
            ))
            manager._mark_prices[self.symbol] = state["mark"] or held["entry_price"]
        self.restore_guard(state["guard"])
        self.holds = {k: Decimal(v) for k, v in state["holds"].items()}
        self.own = dict(state["own"])
        self.mark, self.marked_at = state["mark"], when(state["marked_at"])
        self.sell_requested = state["sell_requested"]
        self.processor.late_sale = state.get("late_sale")
        self.processor.last_completed = when(state["last_completed"])


def new_activity(key):
    return f"paper-{key}-{uuid4().hex[:8]}"
