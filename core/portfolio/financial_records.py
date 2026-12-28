"""Ordered financial facts shared by historical evidence and Paper Trading.

The journal records the effects of confirmed fills. Only PortfolioManager
changes holdings, settles trades and values the portfolio during recovery.
"""

from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal
from math import fsum, isclose, isfinite
from typing import Annotated

from pydantic import Field

from core.portfolio.obligations import RiskState
from core.entities.position import Position
from core.execution.brokerage_model import BrokerageResult
from core.execution.execution_feedback import ConfirmedExecution
from core.execution.order import WorkingOrder
from core.portfolio.portfolio_manager import PortfolioManager


def require(condition, message):
    if not condition:
        raise ValueError(message)


def number(value):
    return type(value) in (int, float) and isfinite(value)


def matches(value, expected):
    return number(value) and isclose(value, expected, abs_tol=1e-7, rel_tol=1e-12)


def identifier(value):
    return type(value) is str and bool(value.strip()) and value == value.strip()


def check_owner(owner_id):
    # The protected application has exactly one persistent owner (owner.id).
    if type(owner_id) is not int or owner_id != 1:
        raise PermissionError("Financial account access denied")


@dataclass(frozen=True)
class Account:
    owner_id: int
    environment: str
    evaluation_id: str  # Evidence, scored evaluation, or shared account period.

    def __post_init__(self):
        check_owner(self.owner_id)
        require(self.environment in ("BACKTEST", "IS", "OOS", "PAPER"), "Unknown account")
        require(identifier(self.evaluation_id), "Missing evaluation or period")

    @property
    def account_id(self):
        return f"{self.owner_id}/{self.environment}/{self.evaluation_id}"


@dataclass(frozen=True)
class Allocation:
    """Origin of a position or commitment. Never a strategy capital balance."""

    account: Account
    strategy: str
    revision: str
    symbol: str
    trade_id: str
    # A named Paper setup owns its lot, even beside another setup of one strategy.
    setup: Annotated[str | None, Field(exclude_if=lambda value: value is None)] = None

    def __post_init__(self):
        require(all(map(identifier, (self.strategy, self.revision, self.symbol, self.trade_id)))
                and (self.setup is None or identifier(self.setup)),
                "Incomplete financial attribution")


@dataclass(frozen=True)
class Entry:
    account: Account
    sequence: int
    timestamp: datetime
    kind: str
    amount: float  # Signed cash, commitment or valuation change, according to kind.
    cash: float
    equity: float
    reserved: float
    allocation: Allocation | None = None
    order_id: str | None = None
    fill: ConfirmedExecution | None = None
    mark: float | None = None
    linked_entry: str | None = None
    reason: str | None = None

    @property
    def entry_id(self):
        return f"{self.account.account_id}/{self.sequence}"


@dataclass(frozen=True)
class Holding:
    allocation: Allocation
    quantity: int
    entry_price: float
    entry_time: datetime
    mark: float
    marked_at: datetime


@dataclass(frozen=True)
class FinancialHistory:
    account: Account
    entries: tuple[Entry, ...]
    holdings: tuple[Holding, ...]
    realized_pnl: float
    unrealized_pnl: float
    archived: bool = False
    discrepancy: str | None = None
    orders: tuple[dict, ...] = ()

    commitments: float = 0
    margin: float = 0
    restrictions: tuple[str, ...] = ()
    obligations: tuple = ()
    net_contributions: float = 0
    exposures: tuple = ()
    valuation_issues: tuple[str, ...] = ()
    risk_limits: tuple = ()
    session_start: float = 0
    peak: float = 0
    completed_today: int = 0
    external_flows: float = 0
    session_date: str | None = None

    def summary(self):
        last = self.entries[-1]
        lots = [
            (h.allocation, h.quantity * h.mark, "Equity", h.marked_at)
            for h in self.holdings
        ]
        lots.extend(self.exposures)
        long = fsum(value for _, value, _, _ in lots if value > 0)
        short = -fsum(value for _, value, _, _ in lots if value < 0)
        consolidated = {}
        for h in self.holdings:
            symbol = h.allocation.symbol
            value, quantity = consolidated.get(symbol, (0, 0))
            consolidated[symbol] = (
                value + h.entry_price * h.quantity,
                quantity + h.quantity,
            )
        daily_net = last.equity - self.session_start - self.external_flows
        drawdown = (
            (self.peak - last.equity) * 100 / self.peak if self.peak > 0 else None
        )
        used = (
            last.reserved
            + self.commitments
            + sum(h.quantity * h.mark for h in self.holdings)
        )
        measurements = {
            "daily_amount": max(0, -daily_net),
            "daily_percent": max(0, -daily_net) * 100 / self.session_start
            if self.session_start > 0
            else None,
            "drawdown": drawdown,
            "positions": len(lots),
            "completed": self.completed_today,
            "utilization": used * 100 / last.equity if last.equity > 0 else None,
        }
        utilization = {}
        for name, limit in self.risk_limits:
            if name not in measurements or limit is None:
                continue
            current = measurements[name]
            if self.valuation_issues and name not in ("positions", "completed"):
                current = None
            utilization[name] = {
                "actual": current,
                "remaining": max(0, float(limit) - current)
                if current is not None
                else None,
                "status": "Unknown"
                if current is None
                else "Reached"
                if current >= float(limit)
                else "Within limit",
            }
        return dict(
            measured_limits=utilization,
            consolidated={
                symbol: {"quantity": q, "average": cost / q}
                for symbol, (cost, q) in consolidated.items()
            },
            daily_net=daily_net,
            drawdown_percent=drawdown,
            account=self.account.account_id,
            as_of=last.timestamp.isoformat(),
            initial=self.entries[0].equity,
            contributed=self.net_contributions,
            cash=last.cash,
            available=self.available,
            withdrawable=max(0, self.available)
            if not self.discrepancy and not self.valuation_issues
            else None,
            reserved=last.reserved,
            margin=self.margin,
            utilization=100 * self.margin / last.equity if last.equity > 0 else None,
            shortfall=max(0, -self.available),
            equity=last.equity,
            realized=self.realized_pnl,
            unrealized=self.unrealized_pnl,
            net=last.equity - self.net_contributions,
            long=long,
            short=short,
            gross_exposure=long + short,
            net_exposure=long - short,
            positions=[
                dict(
                    symbol=a.symbol,
                    strategy=a.strategy,
                    revision=a.revision,
                    product=product,
                    exposure=value,
                    marked_at=stamp.isoformat(),
                )
                for a, value, product, stamp in lots
            ],
            restrictions=self.restrictions,
            pending=[reason for _, reason in self.obligations],
            valuation=self.valuation_issues,
            limits=dict(self.risk_limits),
            peak=self.peak,
            session_start=self.session_start,
            completed_today=self.completed_today,
        )

    @property
    def available(self):
        last = self.entries[-1]
        return last.cash - last.reserved - self.commitments

    @property
    def allows_new_entries(self):
        return self.permits_entry(0)

    def permits_entry(self, reserved):
        # The journal releases the matching hold and checks capacity again at fill.
        return (
            self.account.environment == "PAPER"
            and not self.archived
            and not self.discrepancy
            and (
                not self.restrictions
                or (
                    self.restrictions == ("Capital utilization",)
                    and reserved > 0
                    and matches(self.entries[-1].reserved, reserved)
                )
            )
        )


class Journal:
    """Transaction-local builder. Only immutable histories leave the store."""

    def __init__(self, account, at, capital):
        require(number(capital) and capital > 0, "Invalid opening capital")
        self.account = account
        self.portfolio = PortfolioManager(capital)
        self.entries: list[Entry] = []
        self.positions: dict[str, Allocation] = {}
        self.reservations: dict[str, Entry] = {}
        self.marks = {}
        self.orders = set()
        self.trades = set()
        self.partial_orders = {}
        self.completed = set()
        self.reversed = set()
        self.contracts = {}
        self.obligations = {}
        self.stale = {}
        self.dividends = {}
        self.actions = set()
        self.risk = RiskState(capital)
        self.restrictions = ()

        self._record(at, "OPENING", capital)

    def history(self, *, archived=False, discrepancy=None):
        holdings = tuple(
            Holding(self.positions[symbol], position.quantity, position.entry_price,
                    position.entry_time, *self.marks[symbol])
            for symbol, position in self.portfolio.position_book.positions.items()
        )
        return FinancialHistory(
            self.account,
            tuple(self.entries),
            holdings,
            self.portfolio.realized_pnl,
            self.portfolio.unrealized_pnl,
            archived,
            discrepancy,
            commitments=self.portfolio.cash - self.portfolio.available,
            margin=sum(self.portfolio.margin.values()),
            restrictions=self.restrictions,
            obligations=tuple(self.obligations.items()),
            valuation_issues=tuple(self.stale.values()),
            risk_limits=tuple(self.risk.limits.model_dump(mode="json").items()),
            session_start=self.risk.opening,
            peak=self.risk.peak,
            completed_today=self.risk.completed,
            external_flows=self.risk.flows,
            session_date=self.risk.session.isoformat() if self.risk.session else None,
            net_contributions=self.portfolio.contributions,
            exposures=tuple(
                (a, float(c.terms.units * c.mark), c.terms.product, c.at)
                for a, c in self.contracts.items()
            ),
        )

    @property
    def reserved(self):
        return fsum(row.amount for row in self.reservations.values())

    @property
    def available(self):
        return self.portfolio.available - self.reserved

    def assess(self, *, resume=False):
        p = self.portfolio
        used = self.reserved + p.position_value + p.cash - p.available
        self.restrictions = self.risk.assess(
            p.equity, len(self.positions) + len(self.contracts), used, resume=resume
        )
        if self.available < -1e-7:
            self.restrictions += ("Margin shortfall",)
        if self.stale:
            self.restrictions += ("Incomplete valuation",)
        if self.obligations:
            self.restrictions += ("Unresolved obligation",)

    def check_capacity(self, amount):
        require(
            not self.restrictions and amount <= self.available,
            "Insufficient funds or restricted account",
        )
        limits = self.risk.limits
        if limits.positions:
            require(
                len(self.positions) + len(self.contracts) + len(self.reservations)
                < limits.positions,
                "Open position limit",
            )
        if limits.utilization:
            p = self.portfolio
            require(
                (p.position_value + p.cash - self.available + amount) * 100
                <= p.equity * float(limits.utilization),
                "Capital utilization limit",
            )

    def _record(self, at, kind, amount, allocation=None, order_id=None, *, pending_cost=0, **facts):
        require(isinstance(at, datetime) and (not self.entries or at >= self.entries[-1].timestamp),
                "Out of order financial record")
        require(all(number(v) for v in (amount, self.portfolio.cash, self.portfolio.equity,
                                        self.portfolio.total_pnl, self.reserved)),
                "Non-finite financial record")
        require(allocation is None or allocation.account == self.account, "Wrong financial account")
        self.assess()
        self.entries.append(Entry(
            self.account, len(self.entries) + 1, at, kind, amount,
            self.portfolio.cash + pending_cost, self.portfolio.equity + pending_cost,
            self.reserved, allocation, order_id, **facts,
        ))

    def reserve(self, at, order_id, allocation, amount):
        require(identifier(order_id) and order_id not in self.orders, "Duplicate order")
        require(
            number(amount) and 0 < amount <= self.available,
            "Insufficient available cash",
        )
        require(allocation.account == self.account and allocation.trade_id not in self.trades
                and all(e.allocation.trade_id != allocation.trade_id
                        for e in self.reservations.values()), "Invalid reservation reference")
        self.check_capacity(amount)
        self.orders.add(order_id)
        self._record(at, "RESERVE", amount, allocation, order_id)
        row = self.entries[-1]
        # A commitment changes available cash only.
        self.entries[-1] = replace(row, reserved=fsum((self.reserved, amount)))
        self.reservations[order_id] = self.entries[-1]
        self.assess()

    def release(self, at, target, reason=None):
        row = self.reservations.get(target.order_id)
        require(row == target, "Reservation unavailable")
        del self.reservations[row.order_id]
        self._record(at, "REVERSAL" if reason else "RELEASE", -row.amount,
                     row.allocation, row.order_id, linked_entry=row.entry_id, reason=reason)

    def position_key(self, allocation):
        # A shared Paper account can hold independent lots in one instrument.
        if self.account.environment == "PAPER":
            key = (allocation.strategy, allocation.revision, allocation.symbol)
            return key + (allocation.setup,) if allocation.setup else key
        return allocation.symbol

    def reverse(self, at, target, reason):
        require(identifier(reason) and target.entry_id not in self.reversed,
                "Missing reason or already reversed")
        if target.kind == "RESERVE":
            self.release(at, target, reason)
        else:
            # A charge correction never cancels a fill or changes its price.
            require(target.kind == "CHARGE" and target.account == self.account,
                    "Unsupported reversal")
            allocation = target.allocation
            self.portfolio.reverse_charge(
                self.position_key(allocation),
                -target.amount,
                open_entry=self.positions.get(self.position_key(allocation))
                == allocation,
            )
            self._record(at, "REVERSAL", -target.amount, allocation, target.order_id,
                         linked_entry=target.entry_id, reason=reason)
        self.reversed.add(target.entry_id)

    def settle(self, fill: ConfirmedExecution, allocation: Allocation, order_id: str | None = None):
        require(isinstance(fill, ConfirmedExecution) and allocation.account == self.account
                and fill.symbol == allocation.symbol
                and (identifier(order_id) if self.account.environment == "PAPER" else order_id is None),
                "Invalid execution reference")
        qty, price, charges = fill.quantity, fill.price, fill.charges
        cost = charges.total_cost
        require(type(qty) is int and qty > 0 and number(price) and price > 0
                and number(fill.reference_price) and fill.reference_price > 0
                and all(number(c) and c >= 0 for c in (cost, charges.brokerage, charges.taxes))
                and matches(cost, charges.brokerage + charges.taxes), "Invalid execution or charges")
        symbol, at = self.position_key(allocation), fill.timestamp
        reservation = self.reservations.get(order_id)
        if reservation:
            require(fill.event == "BUY" and reservation.allocation == allocation,
                    "Wrong reservation")
            self.release(at, reservation)
        elif order_id is not None:
            require(order_id not in self.orders, "Duplicate order")
            self.orders.add(order_id)

        if fill.event == "BUY":
            require(fill.net_pnl is None and allocation.trade_id not in self.trades
                    and all(row.allocation.trade_id != allocation.trade_id
                            for row in self.reservations.values()), "Duplicate or invalid trade")
            self.check_capacity(price * qty + cost)
            self.trades.add(allocation.trade_id)
            # Recovery has no authority to invent a protective price or bar index.
            self.portfolio.open_position(Position(symbol, at, price, cost, qty, None, "LONG", None))
            self.positions[symbol] = allocation
            self.marks[symbol] = (price, at)
            amount = -price * qty
        else:
            require(fill.event in ("SELL", "STOP_EXIT", "TARGET_EXIT") and self.positions.get(symbol) == allocation,
                    "Unmatched exit")
            position = self.portfolio.position_book.get_position(symbol)
            require(qty == position.quantity and matches(
                fill.net_pnl, (price - position.entry_price) * qty
                - position.entry_transaction_cost - cost), "Unreconciled exit")
            self.portfolio.close_position(symbol, price, cost)
            self.stale.pop(allocation, None)
            self.risk.completed += 1
            self.completed.add(allocation.trade_id)
            del self.positions[symbol]
            del self.marks[symbol]
            amount = price * qty

        # PortfolioManager settles atomically including costs. Show both legs
        # without deducting the charge again, even for a same-candle exit.
        self._record(at, fill.event, amount, allocation, order_id, pending_cost=cost, fill=fill)
        if cost:
            self._record(at, "CHARGE", -cost, allocation, order_id,
                         linked_entry=self.entries[-1].entry_id)

    def confirm_part(
        self, order: WorkingOrder, allocation, key, at, price, qty, charges, linked=()
    ):
        """Reconcile explicit partial feedback. Never split a simulated fill.

        The existing cost model is charged on cumulative turnover, so a fixed
        fee or brokerage cap applies once to the whole order. Each financial
        row keeps the time and incremental cost of that confirmation.
        """
        oid = order.identity
        symbol = self.position_key(allocation)
        require(
            allocation.account == self.account
            and allocation.trade_id == order.link
            and identifier(key)
            and identifier(oid),
            "Incorrect confirmation origin",
        )
        prior = self.partial_orders.get(oid)
        require(
            prior is None or (prior[0] == allocation and prior[1] is order),
            "Wrong confirmation order",
        )
        if key in order.fills:
            require(
                prior and order.fills[key] == (Decimal(str(price)), qty),
                "Conflicting confirmation",
            )
            return
        require(
            at >= self.entries[-1].timestamp
            and number(price)
            and price > 0
            and type(qty) is int
            and 0 < qty <= order.remaining,
            "Invalid confirmation",
        )
        position = self.portfolio.position_book.get_position(symbol)
        reserve = self.reservations.get(oid)
        if order.buy:
            require(
                reserve
                and reserve.allocation == allocation
                and (
                    (
                        not prior
                        and not position
                        and allocation.trade_id not in self.trades
                    )
                    or (
                        prior
                        and self.positions.get(symbol) == allocation
                        and position.quantity == order.filled
                    )
                ),
                "Missing or conflicting entry commitment",
            )
        else:
            require(
                self.positions.get(symbol) == allocation
                and order.remaining == position.quantity
                and (prior or oid not in self.orders),
                "Incorrect reduction",
            )
        require(
            all(o.link == order.link and not o.buy and o is not order for o in linked),
            "Incorrect linked protection",
        )
        from core.execution.charge_schedule import ChargeSchedule

        def cumulative(value, units):
            if not isinstance(charges, ChargeSchedule):
                return charges(float(value))
            lines = charges.order_total(value, units)
            brokerage = sum(v for k, v in lines.items() if k.casefold() == "brokerage")
            total = sum(lines.values())
            return BrokerageResult(
                float(brokerage), float(total - brokerage), float(total)
            )

        before = (
            cumulative(order.turnover, order.filled)
            if order.filled
            else BrokerageResult(0, 0, 0)
        )
        after = cumulative(
            order.turnover + Decimal(str(price)) * qty, order.filled + qty
        )
        delta = BrokerageResult(
            *(
                round(getattr(after, k) - getattr(before, k), 10)
                for k in ("brokerage", "taxes", "total_cost")
            )
        )
        cost = delta.total_cost
        require(
            number(cost) and cost >= 0 and matches(cost, delta.brokerage + delta.taxes),
            "Invalid order charges",
        )
        if order.buy:
            held = reserve.amount * (order.remaining - qty) / order.remaining
            require(
                price * qty + cost + held <= self.available + reserve.amount,
                "Insufficient available cash",
            )
            self.release(at, reserve)
            if held:
                self._record(at, "RESERVE", held, allocation, oid)
                self.entries[-1] = replace(
                    self.entries[-1], reserved=self.reserved + held
                )
                self.reservations[oid] = self.entries[-1]
            order.reserved = held
            if prior:
                self.portfolio.complete_entry(symbol, qty, price, cost)
            else:
                self.portfolio.open_position(
                    Position(symbol, at, price, cost, qty, None, "LONG", None)
                )
                self.trades.add(allocation.trade_id)
                self.positions[symbol] = allocation
        else:
            realized = self.portfolio.realized_pnl
            self.portfolio.close_position(symbol, price, cost, confirmed_quantity=qty)
        self.orders.add(oid)
        self.partial_orders[oid] = (allocation, order)
        order.confirm(key, price, qty)
        position = self.portfolio.position_book.get_position(symbol)
        for other in linked:
            other.quantity = other.filled + (position.quantity if position else 0)
        if position:
            self.marks[symbol] = (price, at)
        else:
            self.stale.pop(allocation, None)
            self.risk.completed += 1
            self.completed.add(allocation.trade_id)
            del self.positions[symbol], self.marks[symbol]
        event = (
            "BUY"
            if order.buy
            else {"Stop": "STOP_EXIT", "Target": "TARGET_EXIT"}.get(
                order.purpose, "SELL"
            )
        )
        fill = ConfirmedExecution(
            event,
            allocation.symbol,
            at,
            price,
            price,
            qty,
            delta,
            None if order.buy else self.portfolio.realized_pnl - realized,
        )
        self._record(
            at,
            event,
            price * qty * (-1 if order.buy else 1),
            allocation,
            oid,
            pending_cost=cost,
            fill=fill,
        )
        if cost:
            self._record(
                at,
                "CHARGE",
                -cost,
                allocation,
                oid,
                linked_entry=self.entries[-1].entry_id,
            )

    def value(self, at, allocation, price):
        require(
            self.positions.get(self.position_key(allocation)) == allocation
            and number(price)
            and price > 0,
            "Invalid position or mark",
        )
        self.stale.pop(allocation, None)
        self.marks[self.position_key(allocation)] = (price, at)
        previous = self.portfolio.position_value
        self.portfolio.mark_to_market({self.position_key(allocation): price})
        self._record(at, "VALUATION", self.portfolio.position_value - previous,
                     allocation, mark=price)
