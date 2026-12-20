"""One chronological order lifecycle for saved strategies and simulated fills."""

from datetime import timedelta
from decimal import Decimal

from core.execution.execution_feedback import ExecutionFeedbackType as Event
from core.execution.instructions import Instruction, Slippage
from core.execution.order import WorkingOrder
from core.strategies.policies import Blocked
from core.market_data.reference import IST


class OrderBook:
    def __init__(self, engine):
        self.engine = engine
        self.strategy = engine.strategy
        self.side = self.strategy.rules.long
        self.settings = self.strategy.settings
        self.active = {}
        self.events = []
        self.serial = 0
        self.sequence = 0
        self.link = None
        self.session = None
        self.last_update = None
        self.obligation = None
        self.restriction = None
        self.effective_at = None
        self.previous = None
        self.expired_session = None
        self.after_close = set()
        self.beyond = not self.settings or self.settings.confirmation == "Beyond"

    def terms_at(self, at):
        self.strategy.at(at)
        listing = next((x for x in self.strategy.listings if x.executable(at)), None)
        if not listing:
            raise Blocked("Verify execution instrument and active listing.")
        self.listing = listing
        return listing.tick

    def record(self, o, at, status, reason="", **extra):
        self.sequence += 1
        if self.strategy.charge_profile:
            profile = self.strategy.charge_profile
            state = self.engine.portfolio_manager.snapshot()
            pending = self.strategy.unsettled(at)
            extra.update(
                charge_mode=profile.mode,
                charge_profile=profile.name,
                charges_enabled=profile.mode != "Zero",
                cash=state.cash,
                equity=state.equity,
                outstanding_proceeds=pending,
                available_funds=state.cash - self.strategy.reserved - pending,
                realized_net=state.realized_pnl,
                unrealized_net=state.unrealized_pnl,
                position_value=state.position_value,
            )
        self.events.append(
            dict(
                sequence=self.sequence,
                order=o.identity,
                position=o.link,
                at=at.isoformat(),
                purpose=o.purpose,
                side="Buy" if o.buy else "Sell",
                kind=o.terms.kind,
                validity=o.terms.validity,
                trigger=float(o.terms.trigger) if o.terms.trigger else None,
                limit=float(o.terms.limit) if o.terms.limit else None,
                quantity=o.quantity,
                filled=o.filled,
                remaining=o.remaining,
                reserved=o.reserved,
                status=status,
                reason=reason,
                average=float(o.average) if o.filled else None,
                working=0
                if status
                in ("Expired", "Rejected", "Cancelled", "Filled", "Outstanding")
                else o.remaining,
                slippage_unit=self.slip(o).unit,
                slippage_amount=str(self.slip(o).amount),
                scheduled_close=bool(self.settings and self.settings.liquidate),
                charges_enabled=extra.pop(
                    "charges_enabled",
                    self.engine.runtime_context.execution_config.brokerage_enabled,
                ),
                strategy=self.strategy.name,
                revision=self.strategy.binding.selection.revision,
                exchange=self.strategy.listings[0].exchange,
                product=self.strategy.rules.style,
                instrument=self.strategy.rules.execution,
                confirmation="Beyond" if self.beyond else "Touch",
                execution_interval=self.strategy.resolution,
                primary_interval=self.strategy.rules.interval,
                **extra,
            )
        )

    def create(self, purpose, at, terms, quantity, *, signal=None):
        self.serial += 1
        key = f"O{self.serial}"
        o = WorkingOrder(
            key, purpose, purpose == "Entry", terms, quantity, self.link or key
        )
        self.record(
            o,
            at,
            "Requested",
            signal=signal,
            signal_at=at.isoformat() if signal is not None else None,
        )
        if (
            self.strategy.rules.style == "Positional"
            and self.session
            and at == self.session.end
        ):
            self.after_close.add(key)
        self.active[purpose] = o
        return o

    def close(self, o, at, status, reason="", **facts):
        del self.active[o.purpose]
        released = o.reserved
        if o.buy:
            self.strategy.reserved = 0
            if status != "Filled":
                self.strategy.pending = None
                self.strategy.protection = self.strategy.target = None
                self.strategy.last_rejection = reason
        o.reserved = 0
        self.record(o, at, status, reason, released=released, **facts)

    def cancel_all(self, at, reason):
        for o in list(self.active.values()):
            self.close(o, at, "Cancelled", reason)

    def submit(self, signal, candle, symbol):
        s = self.strategy
        at = min(candle.timestamp + s.step, s.at(candle.timestamp).end)
        self.effective_at = at
        self.trail(at, symbol)
        if not signal:
            return
        if signal.value == "BUY":
            if self.link or "Entry" in self.active:
                raise Blocked("Duplicate entry decision")
            size = s.pending[2]
            o = self.create(
                "Entry",
                at,
                self.side.entryOrder,
                int(size.amount) if size.method == "Quantity" else 0,
                signal=candle.close,
            )
            try:
                if self.restriction:
                    raise Blocked(self.restriction)
                estimate_at = s.terms_time(at)
                tick = self.terms_at(estimate_at)
                o.terms.check(True, tick)
                estimate = float(o.terms.limit or o.terms.trigger or candle.close)
                account = self.engine.portfolio_manager.snapshot()
                stop, qty, fixed = s.price_entry(
                    at, estimate, account, self.engine._charges
                )
                maximum = self.engine.risk_manager.calculate_position_size_for_equity(
                    account_equity=account.equity, entry_price=estimate, stop_price=stop
                )
                if (
                    not maximum
                    or (fixed and qty > maximum)
                    or not self.engine.drawdown_manager.can_trade()
                ):
                    raise Blocked("Risk limit at submission")
                o.quantity = min(qty, maximum)
                o.validate_listing(self.listing, s.rules.execution, estimate_at)
                value = o.quantity * estimate
                o.reserved = (
                    value
                    + self.engine._charges(value, o.quantity, estimate_at).total_cost
                )
                s.reserved = o.reserved
                s.target = s.protection = None
                self.record(o, at, "Accepted", signal=candle.close)
            except (ValueError, ArithmeticError) as exc:
                self.close(o, at, "Rejected", str(exc))
        elif self.link:
            required = (
                s.debug.get("scheduled")
                or s.debug.get("holding_limit")
                or s.suspension in ("Close and suspend", "Terminate")
            )
            purpose = "Exit"
            if required:
                purpose = (
                    "Scheduled square-off"
                    if s.debug.get("scheduled")
                    else "Holding limit"
                    if s.debug.get("holding_limit")
                    else s.suspension
                )
            self.request_exit(at, symbol, purpose, candle.close)

    def require_exit(self, at, symbol, reason):
        """Accept a full-liquidation decision without calculating margin here."""
        if not reason:
            raise Blocked("Missing compulsory exit reason")
        self.restriction = reason
        self.effective_at = at
        if "Entry" in self.active:
            self.close(self.active["Entry"], at, "Cancelled", reason)
        if self.link:
            self.obligation = reason
            self.request_exit(at, symbol, reason)
            self.outstanding(at)

    def request_exit(self, at, symbol, purpose, signal=None):
        pos = self.engine._get_open_position(symbol)
        if not pos or "Mandatory" in self.active:
            return
        if purpose == "Exit" and "Exit" in self.active:
            return
        if purpose != "Exit" and "Exit" in self.active:
            self.close(self.active["Exit"], at, "Cancelled", "Compulsory exit")
        if purpose != "Exit":
            self.obligation = purpose
        terms = self.side.exitOrder if purpose == "Exit" else Instruction()
        o = self.create(
            "Exit" if purpose == "Exit" else "Mandatory",
            at,
            terms,
            pos.quantity,
            signal=signal,
        )
        try:
            terms.check(False, self.terms_at(self.strategy.terms_time(at)))
        except ValueError as exc:
            self.close(o, at, "Rejected", str(exc))
            return
        self.record(o, at, "Accepted", purpose, signal=signal)

    def stop_terms(self, level, tick):
        p = self.side.protectionOrder
        trigger = Decimal(str(level))
        return Instruction(
            kind=p.kind,
            trigger=trigger,
            validity=p.validity,
            limit=trigger - p.offset * tick if p.kind == "SL" else None,
        )

    def protect(self, at, symbol, tick):
        pos = self.engine._get_open_position(symbol)
        if not pos:
            return
        if "Stop" not in self.active:
            stop = self.create(
                "Stop", at, self.stop_terms(pos.stop_price, tick), pos.quantity
            )
            stop.active = True
            self.record(stop, at, "Active", "Waiting for stop trigger")
        if self.strategy.target and "Target" not in self.active:
            target = self.create(
                "Target",
                at,
                Instruction(
                    kind="L",
                    limit=self.strategy.target,
                    validity=self.side.protectionOrder.targetValidity,
                ),
                pos.quantity,
            )
            target.active = True
            self.record(target, at, "Active", "Waiting for target confirmation")

    def observe_protection(self, candle, symbol, *, live=False):
        stop = self.active.get("Stop")
        if not stop or stop.triggered or not self.strategy.position:
            return
        # Existing orders have already used this price. Any tighter stop
        # takes effect only for the next observation, including equal-time ticks.
        self.strategy.observe_protection(candle, self.engine._get_open_position(symbol))
        at = (
            candle.timestamp
            if live
            else min(
                candle.timestamp + self.strategy.observation_step, self.session.end
            )
        )
        self.trail(at, symbol, live=live)

    def trail(self, at, symbol, *, live=False):
        stop = self.active.get("Stop")
        if stop and not stop.triggered:
            level = self.engine._get_open_position(symbol).stop_price
            if Decimal(str(level)) > stop.terms.trigger:
                stop.terms = self.stop_terms(
                    level, self.terms_at(at if live else at - timedelta(microseconds=1))
                )
                self.record(stop, at, "Updated", "Trailing stop tightened")

    def expire(self, at, reason):
        if self.expired_session == at:
            return
        self.expired_session = at
        for o in list(self.active.values()):
            if o.terms.validity != "GTC" and o.identity not in self.after_close:
                self.close(o, at, "Expired", reason)
        self.after_close.clear()
        if self.link and self.strategy.rules.style == "Intraday":
            self.obligation = "Failed square-off"
            self.outstanding(at)

    def outstanding(self, at):
        if (
            self.obligation
            and self.link
            and not any(
                e["status"] == "Outstanding" and e["at"] == at.isoformat()
                for e in self.events
            )
        ):
            self.record(
                self.entry,
                at,
                "Outstanding",
                self.obligation + " · exposure remains open",
                open_quantity=self.entry.filled,
            )

    def slip(self, o):
        cfg = self.engine.runtime_context.execution_config
        if self.settings:
            slip = self.settings.entry if o.buy else self.settings.exit
        elif cfg.slippage_enabled and cfg.slippage_pct:
            slip = Slippage(amount=Decimal(str(cfg.slippage_pct)) * 100)
        else:
            slip = Slippage(unit="Zero", amount=0)
        return slip

    def price(self, reference, o, tick):
        return self.slip(o).price(reference, o.buy, tick, o.terms.limit)

    def process(self, candle, symbol, index, *, update=None, final=False):
        at = candle.timestamp
        # Candle already validates finite OHLC and range consistency.
        if candle.low <= 0:
            raise Blocked("Invalid observation")
        s = self.strategy
        rules = s.rules
        engine = self.engine
        engine._reset_execution_diagnostics()
        session = s.at(at)
        if self.effective_at and at < self.effective_at:
            raise Blocked("Observation precedes order eligibility")
        if not update:
            if (at - session.start) % s.observation_step or (
                self.previous is not None
                and (
                    at <= self.previous
                    or (
                        self.session == session
                        and at != self.previous + s.observation_step
                    )
                )
            ):
                raise Blocked("Missing or misaligned execution observation")
            self.previous = at
        tick = self.terms_at(at)
        if self.session and session != self.session:
            self.expire(self.session.end, "Session ended")
        self.session = session
        engine.drawdown_manager.update_equity_period(
            at, engine.portfolio_manager.snapshot().equity
        )
        entry = self.active.get("Entry")
        if entry:
            try:
                s.timing(s.pending[0], at)
                if (
                    self.restriction
                    or s.suspension
                    or not engine.drawdown_manager.can_trade()
                ):
                    raise Blocked("Entry restricted by risk controls")
            except ValueError as error:
                self.close(entry, at, "Cancelled", str(error))
        liquidation = final and self.settings and self.settings.liquidate
        if liquidation and "Entry" in self.active:
            self.close(self.active["Entry"], at, "Cancelled", "End-of-test liquidation")
        if self.link:
            self.protect(at, symbol, tick)
            if (
                not self.obligation
                and rules.leave
                and at >= rules.leave.resolve(session)
            ):
                self.obligation = "Scheduled square-off"
            if (
                not self.obligation
                and rules.maxMinutes
                and at >= s.entered + timedelta(minutes=rules.maxMinutes)
            ):
                self.obligation = "Holding limit"
            if self.obligation or liquidation:
                self.request_exit(at, symbol, self.obligation or "End of Backtest")
        feedback = []
        for intrabar in [False] if update else [False, True]:
            if not self.active:
                break
            matches = []
            for purpose in ("Stop", "Mandatory", "Exit", "Target", "Entry"):
                o = self.active.get(purpose)
                if not o:
                    continue
                if o.validate_listing(self.listing, rules.execution, at):
                    raise Blocked("Pre-expiry exit required.")
                if not o.active:
                    o.active = True
                    self.record(
                        o,
                        at,
                        "Active",
                        "Waiting for trigger"
                        if o.terms.trigger
                        else "Waiting for eligible price",
                    )
                quote = (update.ask if o.buy else update.bid) if update else None
                observed = quote or candle.open
                extreme = None
                if intrabar:
                    observed = candle.low if o.buy else candle.high
                    extreme = candle.high if o.buy else candle.low
                reference, new, uncertain = o.match(
                    observed, tick, self.beyond, extreme=extreme
                )
                if new:
                    o.triggered = True
                    self.record(
                        o, at, "Triggered", reference=float(extreme or observed)
                    )
                if uncertain:
                    self.record(
                        o, at, "Uncertain", "Cannot establish price order after trigger"
                    )
                    raise Blocked(
                        "Unresolved stop-limit sequence. Use finer execution data."
                    )
                if reference is not None:
                    source = (
                        ("Ask" if o.buy else "Bid")
                        if quote
                        else "Last traded price"
                        if update
                        else "Range"
                        if intrabar
                        else "Open"
                    )
                    matches.append((o, reference, source))
                elif o.terms.validity == "IOC" and (not o.terms.trigger or o.triggered):
                    self.close(o, at, "Cancelled", "Immediate attempt unfilled")
            if not matches:
                continue
            o, reference, source = matches[0]
            if intrabar and len(matches) > 1:
                s.uncertain = True
                self.record(
                    o,
                    at,
                    "Warning",
                    "Unknown sequence · conservative priority",
                    competing=[x.identity for x, _, _ in matches],
                )
            price = self.price(reference, o, tick)
            if o.buy:
                result = engine._open_long(
                    symbol=symbol,
                    candle=candle,
                    reference_price=float(reference),
                    stop_price=None,
                    entry_index=index,
                    requested_quantity=o.quantity,
                    require_stop_below_fill=True,
                    use_current_equity_sizing=True,
                    observe_equity_risk=True,
                    model_price=price,
                )[0]
                feedback.append(result)
                if result.event_type == Event.ENTRY_REJECTED:
                    self.close(
                        o,
                        at,
                        "Rejected",
                        s.last_rejection or result.rejection_reason.value,
                    )
                    break
                self.link = o.identity
                self.entry = o
            else:
                reason, diagnostic = {
                    "Target": ("TAKE_PROFIT", "TARGET_EXIT"),
                    "Stop": ("STOP_LOSS", "STOP_EXIT"),
                }.get(o.purpose, ("STRATEGY_EXIT", "SELL"))
                if engine._get_open_position(symbol).quantity != o.remaining:
                    raise Blocked("Exit quantity needs reconciliation")
                feedback.append(
                    engine._exit_long(
                        symbol=symbol,
                        candle=candle,
                        reference_price=float(reference),
                        exit_reason=reason,
                        event_type=Event.PROTECTIVE_EXIT
                        if o.purpose == "Stop"
                        else Event.STRATEGY_EXIT,
                        diagnostic_event=diagnostic,
                        observe_equity_risk=True,
                        model_price=price,
                    )
                )
            fill = engine.executions[-1]
            economics = {}
            if s.charge_profile:
                value = price * fill.quantity
                if s.missing_charges:
                    lines, source_name = {}, "Unresolved exit charges"
                    economics.update(incomplete=True)
                else:
                    lines, source_name = s.charge_lines(
                        at, "BUY" if o.buy else "SELL", value, fill.quantity
                    )
                s.paid.setdefault(
                    (at.astimezone(IST).date(), "BUY" if o.buy else "SELL"), set()
                ).update(lines)
                economics.update(
                    charge_source=source_name,
                    charge_components={k: str(v) for k, v in lines.items()},
                    slippage_impact=abs(float(reference) - price) * fill.quantity,
                )
                if not o.buy:
                    economics.update(
                        net_result=fill.net_pnl,
                        gross_result=(price - float(self.entry.average))
                        * fill.quantity,
                    )
                    if s.rules.style == "Positional":
                        s.delivery_due = s.delivery_confirmed = None
                        due = s.settlement_time(self.listing.proceeds_due, at)
                        economics["proceeds_due"] = (
                            due.isoformat() if due else "Unresolved"
                        )
                        if not due:
                            economics["incomplete"] = True
                        economics["proceeds_release"] = s.record_sale(
                            self.listing, at, value - fill.charges.total_cost
                        )
                elif s.rules.style == "Positional":
                    s.delivery_due = s.settlement_time(self.listing.delivery_due, at)
                    s.delivery_confirmed = s.settlement_time(
                        self.listing.delivery_confirmed, at
                    )
                    economics["delivery_confirmed"] = (
                        s.delivery_confirmed.isoformat()
                        if s.delivery_confirmed
                        else "Unresolved"
                    )
                    if not s.delivery_confirmed:
                        economics["incomplete"] = True
                    economics["delivery_due"] = (
                        s.delivery_due.isoformat() if s.delivery_due else "Unresolved"
                    )
            o.confirm(o.identity, price, fill.quantity)
            self.close(
                o,
                at,
                "Filled",
                self.obligation if o.purpose == "Mandatory" else o.purpose,
                reference=float(reference),
                source=source,
                price=price,
                charges=fill.charges.total_cost,
                brokerage=fill.charges.brokerage,
                taxes=fill.charges.taxes,
                slippage=float(abs(Decimal(str(price)) - reference)),
                event=fill.event,
                **economics,
            )
            if o.buy:
                self.protect(at, symbol, tick)
                if intrabar and (
                    candle.low <= self.active["Stop"].terms.trigger
                    or (
                        "Target" in self.active
                        and candle.high >= self.active["Target"].terms.limit
                    )
                ):
                    self.record(
                        o,
                        at,
                        "Uncertain",
                        "Unknown order of entry and protective prices",
                    )
                    raise Blocked(
                        "Unresolved same-candle protection. Use finer execution data."
                    )
            else:
                self.cancel_all(at, "Position closed")
                self.link = self.obligation = None
                break
        return tuple(feedback)
