"""Pinned long-cash strategies for the existing simulator and its ordered feedback."""

import json
from datetime import datetime, timedelta
from decimal import Decimal

from pydantic_core import to_jsonable_python

from core.execution.execution_feedback import ExecutionFeedbackType as Event
from core.market_data.reference import Listing, Session, IST
from core.market_data.selection import MINUTES
from core.portfolio.financial_records import Allocation, matches
from core.portfolio.paper_records import PaperChange
from core.strategies.base_strategy import BaseStrategy
from core.strategies.conditions import Evaluation
from core.strategies.library import Binding
from core.strategies.policies import Blocked, choose, restrictions, tighten
from core.strategies.signal import SignalType


def money(n):
    return Decimal(str(n))


PROCEDURE = "saved-strategy-v1"


def registered_parameters(binding, market):
    # Registered variants use canonical scalar values. Never consult mutable
    # library defaults during a replay, validation window or running session.
    fields = ("signal", "execution", "interval", "specifications", "calendar")
    if "historical_plan" in market:
        fields += ("historical_plan",)
    return {
        "configuration": json.dumps(
            {
                "binding": binding.model_dump(mode="json"),
                "market": to_jsonable_python({k: market[k] for k in fields}),
            },
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
    }


class SavedStrategy(BaseStrategy):
    record_position_levels = True

    def __init__(self, binding=None, market=None, *, params=None):
        if params is not None:
            try:
                snapshot = json.loads(params["configuration"])
                binding = Binding.model_validate(snapshot["binding"])
                market = snapshot["market"]
                if params != registered_parameters(binding, market):
                    raise Blocked("Use canonical saved strategy parameters.")
            except (KeyError, TypeError, ValueError) as exc:
                raise Blocked("Invalid saved strategy parameters.") from exc
        self.ledger = self.opening = None
        self.binding = binding.model_copy(deep=True)
        self.historical_plan = market.get("historical_plan")
        self.settings = binding.selection.execution
        self.rules, _ = binding.definition.resolve(binding.values)
        r = self.rules
        self.resolution = (
            self.settings.resolution
            if self.settings and self.settings.resolution
            else r.interval
        )
        if r.short or not r.long:
            raise Blocked(
                "Short selling requires supported borrowing and margin terms. Select long cash trades."
            )
        if r.rule or r.signal != r.execution:
            raise Blocked(
                "Separate instruments require verified contract prices and settlement support. Select the signal stock for cash execution."
            )
        if any(not p.stop for p in r.long.protections):
            raise Blocked(
                "Long cash execution requires an initial stop for every protection choice."
            )
        if (
            market["signal"] != r.signal
            or market["execution"] != r.execution
            or market["interval"] != self.resolution
            or MINUTES[r.interval] % MINUTES[self.resolution]
            and r.interval != "1d"
            or MINUTES[self.resolution] > MINUTES[r.interval]
        ):
            raise Blocked(
                "The selected market or interval differs from the saved strategy."
            )
        self.observation_step = timedelta(minutes=MINUTES[self.resolution])
        self.step = timedelta(minutes=MINUTES[r.interval])
        self.listings = [Listing.model_validate(i) for i in market["specifications"]]
        if not self.listings or any(
            i.kind != "Equity"
            or i.id != r.signal
            or i.lot != 1
            or i.multiplier not in (1, None)
            or not i.tick
            for i in self.listings
        ):
            raise Blocked("Verify supported cash terms.")
        self.sessions = [
            Session(
                start=s["opening"],
                end=s["close"],
                known=s["known"],
                phase=s["phase"],
                settlement_holiday=s.get("settlement_holiday", False),
                source=s["source"],
                exchange=self.listings[0].exchange,
                segment=self.listings[0].segment,
            )
            for s in market["calendar"]
        ]
        if not self.sessions:
            raise Blocked("Verify the trading calendar.")
        for session in self.sessions:
            if r.leave:
                end = r.leave.resolve(session)
                if end >= session.end or (end - session.start) % self.observation_step:
                    raise Blocked("Choose a session exit at an available observation.")
                if r.cutoff and r.cutoff.resolve(session) >= end:
                    raise Blocked("Entry cutoff must precede exit.")
        super().__init__(
            str(binding.selection.identity), params or binding.model_dump(mode="json")
        )
        self.reset()

    @property
    def charge_profile(self):
        return self.settings.charges if self.settings else None

    def charge_lines(self, at, side, turnover, quantity):
        at = self.terms_time(at)
        listing = next((i for i in self.listings if i.executable(at)), None)
        if listing is None:
            raise Blocked("Missing active listing for charge calculation.")
        product = "Delivery" if self.rules.style == "Positional" else "Intraday"
        day = at.astimezone(IST).date()
        paid = self.paid.get((day, side), set())
        return self.charge_profile.quote(
            listing, at, product, side, turnover, quantity, paid=paid
        )

    def unsettled(self, at):
        return sum(value for due, value in self.receivables if due is None or due > at)

    def settlement_time(self, schedule, at):
        due = dict(schedule).get(at.astimezone(IST).date())
        if due and (
            due < at
            or any(
                s.settlement_holiday
                and s.start.astimezone(IST).date() == due.astimezone(IST).date()
                for s in self.sessions
            )
        ):
            due = None
        return due

    def delivery_status(self, at):
        if self.delivery_confirmed and self.delivery_confirmed <= at:
            return "Settled"
        if not self.delivery_due:
            return "Unresolved"
        if at >= self.delivery_due:
            return "Due, awaiting confirmation"
        return "Awaiting delivery"

    def record_sale(self, listing, at, amount):
        due = self.settlement_time(listing.proceeds_release, at)
        self.receivables.append((due, max(amount, 0)))
        return due.isoformat() if due else "Unresolved"

    def require_paper_terms(self):
        if self.charge_profile and self.charge_profile.mode != "Verified":
            raise Blocked("Exploratory charges cannot authorize Paper Trading.")

    def prepare_paper(self, market):
        self.require_paper_terms()
        session = Session.model_validate(market["session"])
        if (
            self.rules.style != "Intraday"
            or session.end.isoformat() != market["eligible_until"]
        ):
            raise Blocked(
                "Paper requires supported intraday terms through session exit."
            )
        calendar = [
            {
                "opening": session.start,
                "close": session.end,
                "known": session.known,
                "source": session.source,
                "phase": session.phase,
            }
        ]
        for part in market.get("preparation", []):
            calendar.extend(part["calendar"])
        current = SavedStrategy(
            self.binding,
            dict(market, calendar=calendar, specifications=[market["listing"]]),
        )
        self.sessions, self.listings = current.sessions, current.listings
        if self.charge_profile:
            for side in ("BUY", "SELL"):
                self.charge_lines(session.start, side, 1, 1)

    def connect_account(self, ledger, now):
        self.require_paper_terms()
        history = ledger.current()
        if any(value for _, value in history.risk_limits) and not history.discrepancy:
            session = self.at(now)
            day = session.start.astimezone(IST).date().isoformat()
            if history.session_date != day and history.entries[-1].timestamp <= now:
                history = ledger.append(
                    PaperChange(
                        history.account,
                        f"{history.account.account_id}/session/{day}",
                        now,
                        "SESSION",
                    )
                )
        if (
            not history.allows_new_entries
            or history.holdings
            or history.entries[-1].reserved
            or history.available <= 0
            or history.entries[-1].timestamp > now
        ):
            raise Blocked(
                "Reconcile shared Paper balances, holdings and reservations before starting."
            )
        if history.exposures:
            raise Blocked(
                "Resolve existing contract exposure before starting cash execution."
            )
        self.ledger, self.opening = ledger, history
        self.reset()
        return history.available

    def restore_measures(self):
        self.allocation = None
        self.sequence = 0
        self.account_peak = 0
        if self.opening is None:
            return
        rows = self.opening.entries
        session = self.sessions[0]
        self.current_session = session
        self.session_start = rows[0].equity
        days = {}
        for row in rows:
            if row.kind in ("DEPOSIT", "WITHDRAW"):
                self.account_peak += row.amount
                if row.timestamp >= session.start:
                    self.session_start += row.amount
            self.account_peak = max(self.account_peak, row.equity)
            if row.timestamp < session.start:
                self.session_start = row.equity
                days[row.timestamp.astimezone(session.start.tzinfo).date()] = row.equity
            else:
                self.daily_peak = max(self.daily_peak, row.equity - self.session_start)
            if row.fill and row.allocation and row.allocation.strategy == self.name:
                if row.fill.event == "BUY":
                    if row.timestamp >= session.start:
                        self.trades += 1
                elif row.fill.net_pnl is not None:
                    self.losses = self.losses + 1 if row.fill.net_pnl < 0 else 0
                    delay = max(
                        self.rules.cooldown,
                        self.rules.stopCooldown if row.fill.event == "STOP_EXIT" else 0,
                    )
                    self.wait_until = row.timestamp + timedelta(minutes=delay)
        previous = rows[0].equity
        for amount in days.values():
            self.losing_days = self.losing_days + 1 if amount < previous else 0
            previous = amount

    def settle_paper(self, session_id, book, symbol, at, price=None):
        if not self.ledger:
            book.events.clear()
            return
        period = self.opening.account
        changes = []
        fills = iter(book.engine.executions if price is not None else ())
        for event in book.events:
            key = f"{session_id}/{event['sequence']}"
            oid = f"{session_id}/{event['order']}"
            link = f"{session_id}/{event['position']}"
            stamp = datetime.fromisoformat(event["at"])
            allocation = Allocation(
                period, self.name, str(self.binding.selection.revision), symbol, link
            )
            data = dict(
                event,
                order=oid,
                position=link,
                activity=session_id,
                account=period.account_id,
            )
            changes.append(
                PaperChange(
                    period,
                    key,
                    stamp,
                    "ORDER",
                    order_id=oid,
                    reason=json.dumps(data, allow_nan=False, sort_keys=True),
                )
            )
            if event["status"] == "Accepted" and event["reserved"]:
                changes.append(
                    PaperChange(
                        period,
                        key + "/hold",
                        stamp,
                        "RESERVE",
                        allocation,
                        oid,
                        event["reserved"],
                    )
                )
            if event["status"] == "Filled":
                fill = next(fills)
                changes.append(
                    PaperChange(
                        period, key + "/fill", stamp, "FILL", allocation, oid, fill=fill
                    )
                )
                self.allocation = allocation if fill.event == "BUY" else None
            elif event.get("released"):
                entry = next(
                    e
                    for e in self.ledger.current().entries
                    if e.order_id == oid and e.kind == "RESERVE"
                )
                changes.append(
                    PaperChange(
                        period,
                        key + "/release",
                        stamp,
                        "RELEASE",
                        target=entry.entry_id,
                    )
                )
        if self.allocation and price is not None:
            marker = book.last_update
            changes.append(
                PaperChange(
                    period,
                    f"{session_id}/value/{at.isoformat()}/{marker[1]}",
                    at,
                    "VALUE",
                    self.allocation,
                    amount=price,
                )
            )
        if changes:
            account = book.engine.portfolio_manager.snapshot()
            self.ledger.append_batch(
                changes, (account.equity, account.cash - self.reserved)
            )
        book.events.clear()

    def decision_bars(self):
        """Indicator history is measured in completed strategy candles."""
        return self.rules.review()["history"]

    def warmup_bars(self):
        """Paper and WFA load observations, including leading partial buckets."""
        width = self.step
        if self.rules.interval == "1d":
            width = min(width, max(s.end - s.start for s in self.sessions))
        factor = max(
            1,
            (width + self.observation_step - timedelta(microseconds=1))
            // self.observation_step,
        )
        return self.decision_bars() * factor

    def reset(self):
        self.paid = {}
        if self.opening:
            for order in self.opening.orders:
                if order.get("instrument") == self.rules.execution and order.get(
                    "charge_components"
                ):
                    day = datetime.fromisoformat(order["at"]).astimezone(IST).date()
                    self.paid.setdefault((day, order["side"].upper()), set()).update(
                        order["charge_components"]
                    )
        self.missing_charges = False
        self.delivery_due = self.delivery_confirmed = None
        self.receivables = []
        self.bucket = []
        self.reserved = 0.0
        self.held_sessions = 0
        self.entered = self.best = self.protection = self.open_position = None
        self.last_rejection = None
        self.uncertain = False
        self.rows = []
        self.current_session = self.last_equity = self.session_start = None
        self.losses = self.losing_days = self.trades = self.daily_peak = self.held = 0
        self.position = self.suspension = self.target = self.wait_until = None
        self.armed = True
        self.pending = self.feedback = self.context = None
        self.debug = {}
        self.restore_measures()

    def at(self, instant):
        for session in self.sessions:
            if (
                session.contains(instant)
                and session.known <= instant
                and session.continuous
            ):
                return session
        raise Blocked("Observation outside the verified calendar.")

    def prepare_observation(self, at, account, capital, fills, position=None):
        self.open_position = position
        session = self.at(at)
        if self.current_session != session:
            if self.position and self.entered < session.start:
                self.held_sessions += 1
            if self.last_equity is not None:
                self.losing_days = (
                    self.losing_days + 1 if self.last_equity < self.session_start else 0
                )
            if self.suspension == "Next session":
                self.suspension = None
            self.current_session = session
            self.session_start = (
                self.last_equity if self.last_equity is not None else capital
            )
            self.trades = self.daily_peak = 0
        for fill in fills:
            if fill.event == "BUY":
                self.trades += 1
            elif fill.net_pnl is not None:
                self.losses = self.losses + 1 if fill.net_pnl < 0 else 0
        self.last_equity = account.equity
        self.account_peak = max(self.account_peak, account.peak_equity)
        if self.opening:
            capital = self.opening.net_contributions
        profit = account.equity - self.session_start
        self.daily_peak = max(self.daily_peak, profit)
        now = min(session.end, at + self.step)
        self.held = self.held + 1 if self.position else 0
        self.context = {
            "equity": account.equity,
            "available": account.cash - self.reserved - self.unsettled(at),
            "initial": capital,
            "peak": self.account_peak,
            "dailyProfit": profit,
            "dailyPeak": self.daily_peak,
            "sessionStart": self.session_start,
            "losses": self.losses,
            "losingDays": self.losing_days,
            "drawdown": (self.account_peak - account.equity) * 100 / self.account_peak
            if self.account_peak
            else None,
            "trades": self.trades,
            "entry": self.position,
            "heldBars": self.held,
            "minutesOpen": (now - session.start).total_seconds() / 60,
            "minutesLeft": (session.end - now).total_seconds() / 60,
        }

    def completed(self, candle):
        if self.step == self.observation_step:
            return candle
        session = self.at(candle.timestamp)
        start = (
            session.start
            + ((candle.timestamp - session.start) // self.step) * self.step
        )
        end = min(start + self.step, session.end)
        if candle.timestamp == start:
            self.bucket = []
        if (
            self.bucket
            and self.bucket[-1].timestamp + self.observation_step != candle.timestamp
        ):
            raise Blocked("Missing execution observation")
        self.bucket.append(candle)
        if candle.timestamp + self.observation_step < end:
            return None
        bars, self.bucket = self.bucket, []
        if bars[0].timestamp != start:
            return None
        from core.entities.candle import Candle

        return Candle(
            start,
            bars[0].open,
            max(b.high for b in bars),
            min(b.low for b in bars),
            bars[-1].close,
            sum(b.volume for b in bars),
        )

    def append(self, candle):
        at = candle.timestamp
        session = self.at(at)
        self.rows.append(
            {
                "state": "Complete",
                "session": session.start.isoformat(),
                "breakBefore": bool(
                    self.rows
                    and self.rows[-1]["session"] == session.start.isoformat()
                    and at != self.last_bar + self.step
                ),
                "open": candle.open,
                "high": candle.high,
                "low": candle.low,
                "close": candle.close,
                "volume": candle.volume,
            }
        )
        self.last_bar = at

    def on_new_candle(self, series):
        if self.context is None:
            raise Blocked("Missing account observation.")
        for i in range(len(self.rows), len(series)):
            self.append(series[i])
        at = series[-1].timestamp
        now = min(at + self.step, self.current_session.end)
        r = self.rules
        side = r.long
        evaluation = Evaluation(self.rows, self.context)
        entry = evaluation.read(side.entry)
        exit_rule = evaluation.read(side.exit)
        self.debug = {
            "revision": self.binding.selection.revision,
            "entry": entry.result,
            "exit": exit_rule.result,
            "entry_inputs": list(entry.inputs),
            "exit_inputs": list(exit_rule.inputs),
            "account": self.context.copy(),
            "target": self.target,
            "feedback": self.feedback,
            "rejected": self.last_rejection,
            "ambiguous_stop_first": self.uncertain,
            "held_sessions": self.held_sessions,
        }
        self.feedback = self.last_rejection = None
        self.uncertain = False
        fresh = self.armed
        if entry.result is not None:
            self.armed = not entry.result
        forced = False
        try:
            _, breaches = restrictions(
                [
                    v
                    for v in r.limits
                    if v.measure
                    not in ("Allocation", "Risk per trade", "Minimum reward/risk")
                ],
                evaluation,
            )
            forced = self.breach(breaches)
        except Blocked as exc:
            self.debug["risk"] = str(exc)
            if self.position is None:
                return None
        if self.position is not None:
            self.adjust(evaluation, series[-1])
            if (
                r.maxCandles
                and self.held >= r.maxCandles
                or r.maxMinutes
                and now >= self.entered + timedelta(minutes=r.maxMinutes)
                or r.maxSessions
                and self.held_sessions >= r.maxSessions
                and now + self.step >= self.current_session.end
                or r.style == "Intraday"
                and self.entered < self.current_session.start
            ):
                self.debug["holding_limit"] = True
                forced = True
            if r.leave and now >= r.leave.resolve(self.current_session):
                self.debug["scheduled"] = r.leave.resolve(
                    self.current_session
                ).isoformat()
                forced = True
            return SignalType.SELL if forced or exit_rule.result else None
        if (
            not entry.result
            or not (fresh or side.repeat)
            or self.pending
            or self.suspension
        ):
            self.debug["blocked"] = self.suspension or "No eligible entry"
            return None
        try:
            self.timing(evaluation, now)
            protection = choose(side.protections, evaluation)
            stop, target = self.levels(
                protection, evaluation, money(series[-1].close), at
            )
            caps, breaches = restrictions(r.limits, evaluation)
            self.breach(breaches)
            if breaches:
                raise Blocked("Risk restriction")
            size = choose(side.sizes, evaluation)
            if size.method == "Skip":
                raise Blocked("Skip by sizing rule")
            self.pending = (evaluation, protection, size, caps, now)
            self.debug.update(
                size=side.sizes.index(size) + 1,
                protection=side.protections.index(protection) + 1,
                estimated_stop=float(stop),
                estimated_target=float(target) if target else None,
            )
            return SignalType.BUY
        except (ValueError, ArithmeticError) as exc:
            self.debug["blocked"] = str(exc)
            return None

    def adjust(self, evaluation, candle, *, position=None):
        # Only the next observation may act on a level derived from this bar.
        between_decisions = position is not None
        if not between_decisions:
            position = self.open_position
        if not position or not self.protection:
            return
        # Exclude any earlier high from a bar in which a resting order filled.
        high = (
            candle.high
            if self.entered < candle.timestamp
            or (
                self.entered == candle.timestamp
                and self.rules.long.entryOrder.kind == "MKT"
            )
            else candle.close
        )
        self.best = max(self.best, money(high))
        candidates = []
        item = next((i for i in self.listings if i.executable(candle.timestamp)), None)
        if item:
            for rule in self.protection.adjustments:
                # Only price-based adjustments can advance between completed
                # strategy candles. Indicator and condition inputs stay pinned.
                if between_decisions and (rule.when or rule.amount.op != "number"):
                    continue
                try:
                    candidates.append(
                        rule.candidate(
                            evaluation, money(self.position), self.best, item.tick
                        )
                    )
                except (ValueError, ArithmeticError) as exc:
                    self.debug.setdefault("unavailable_adjustments", []).append(
                        str(exc)
                    )
        previous = position.stop_price
        position.stop_price = float(tighten(money(previous), candidates))
        self.debug.update(previous_stop=previous, active_stop=position.stop_price)

    def observe_protection(self, candle, position):
        if not self.protection or not self.protection.adjustments:
            return
        self.adjust(Evaluation(self.rows[-1:]), candle, position=position)

    def terms_time(self, now):
        # A positional closing signal can submit for the following session.
        # Estimate with the just-closed listing and recheck at the next open.
        if (
            self.rules.style == "Positional"
            and self.current_session
            and now == self.current_session.end
        ):
            return now - timedelta(microseconds=1)
        return now

    def timing(self, evaluation, now):
        if self.terms_time(now) != now:
            if self.rules.cutoff or self.wait_until and now < self.wait_until:
                raise Blocked("Entry cutoff or cooldown")
            return
        session = self.at(now)
        if (
            self.wait_until
            and now < self.wait_until
            or self.rules.cutoff
            and now >= self.rules.cutoff.resolve(session)
        ):
            raise Blocked("Entry cutoff or cooldown")
        if not choose(self.rules.schedules, evaluation).permits(session, now, None):
            raise Blocked("Outside entry schedule")

    def breach(self, breaches):
        self.debug["breaches"] = breaches
        priority = [
            None,
            "Next session",
            "Manual resume",
            "Close and suspend",
            "Terminate",
        ]
        for _, action in breaches:
            if action in priority and priority.index(action) > priority.index(
                self.suspension
            ):
                self.suspension = action
        return self.suspension in ("Close and suspend", "Terminate")

    def levels(self, protection, evaluation, price, at):
        item = next((i for i in self.listings if i.executable(at)), None)
        if not item:
            raise Blocked("Check trading status.")
        stop, target = protection.levels(evaluation, price, item.tick)
        evaluation.context["rewardRisk"] = (
            float((target - price) / (price - stop)) if target else None
        )
        return stop, target

    def price_entry(self, at, price, account, charges):
        if not self.pending or at < self.pending[-1]:
            raise Blocked("Missed entry observation")
        if self.ledger:
            current = self.ledger.current()
            if (
                current.account != self.opening.account
                or not current.permits_entry(self.reserved)
                or current.holdings
                or not matches(current.entries[-1].reserved, self.reserved)
                or not matches(current.available + self.reserved, account.cash)
            ):
                raise Blocked("Shared Paper funds changed. Review account recovery.")
        evaluation, protection, size, caps, _ = self.pending
        self.timing(evaluation, at)
        entry = money(price)
        at = self.terms_time(at)
        stop, target = self.levels(protection, evaluation, entry, at)
        actual, breaches = restrictions(self.rules.limits, evaluation)
        if breaches or choose(self.rules.long.sizes, evaluation) != size:
            raise Blocked("Entry settings invalidated by fill price.")
        for k, limit in actual.items():
            caps[k] = min(caps.get(k, limit), limit)
        if self.missing_charges:
            raise Blocked("Unresolved exit charges. Verify the schedule.")
        available = money(account.cash) - money(self.unsettled(at))
        if self.charge_profile and size.method == "Quantity":
            units = int(size.amount)
            required = entry * units + money(
                charges(price * units, units, at).total_cost
            )
            if required > available:
                raise Blocked(
                    f"Order needs ₹{required:,.2f}. Available ₹{available:,.2f} including reservation. Short ₹{required - available:,.2f}."
                )
        qty = size.quantity(
            entry=entry,
            stop=stop,
            equity=money(account.equity),
            available=available,
            lot=1,
            multiplier=Decimal(1),
            unit_funds=entry,
            costs=lambda n: (
                money(charges(n * price, n, at).total_cost),
                money(charges(n * float(stop), n, at, "SELL").total_cost),
            ),
            **caps,
        )
        if (
            self.rules.long.protectionOrder.offset
            * next(i.tick for i in self.listings if i.executable(at))
            >= stop
        ):
            raise Blocked("Protective limit must be positive.")
        self.protection = protection
        self.target = float(target) if target else None
        return float(stop), qty, size.method == "Quantity"

    def on_execution_feedback(self, feedback):
        self.pending = None
        self.feedback = feedback.event_type.value
        if feedback.event_type == Event.ENTRY_ACCEPTED:
            self.position = feedback.fill_price
            self.entered = feedback.timestamp
            self.best = money(self.position)
            self.held_sessions = 1
            self.held = 0
        else:
            self.target = self.position = self.protection = self.entered = None
            self.held_sessions = self.held = 0
            if feedback.event_type != Event.ENTRY_REJECTED:
                delay = self.rules.cooldown
                if feedback.event_type == Event.PROTECTIVE_EXIT:
                    delay = max(delay, self.rules.stopCooldown)
                self.wait_until = feedback.timestamp + timedelta(minutes=delay)

    def get_debug_state(self):
        return self.debug
