"""Ordered financial facts shared by historical evidence and Paper Trading.

The journal records the effects of confirmed fills. Only PortfolioManager
changes holdings, settles trades and values the portfolio during recovery.
"""

from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal
from math import fsum, isclose, isfinite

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

    def __post_init__(self):
        require(all(map(identifier, (self.strategy, self.revision, self.symbol, self.trade_id))),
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

    @property
    def available(self):
        last = self.entries[-1]
        return last.cash - last.reserved

    @property
    def allows_new_entries(self):
        return self.account.environment == "PAPER" and not self.archived and not self.discrepancy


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
        self._record(at, "OPENING", capital)

    def history(self, *, archived=False, discrepancy=None):
        holdings = tuple(
            Holding(self.positions[symbol], position.quantity, position.entry_price,
                    position.entry_time, *self.marks[symbol])
            for symbol, position in self.portfolio.position_book.positions.items()
        )
        return FinancialHistory(self.account, tuple(self.entries), holdings,
                                self.portfolio.realized_pnl, self.portfolio.unrealized_pnl,
                                archived, discrepancy)

    @property
    def reserved(self):
        return fsum(row.amount for row in self.reservations.values())

    def _record(self, at, kind, amount, allocation=None, order_id=None, *, pending_cost=0, **facts):
        require(isinstance(at, datetime) and (not self.entries or at >= self.entries[-1].timestamp),
                "Out of order financial record")
        require(all(number(v) for v in (amount, self.portfolio.cash, self.portfolio.equity,
                                        self.portfolio.total_pnl, self.reserved)),
                "Non-finite financial record")
        require(allocation is None or allocation.account == self.account, "Wrong financial account")
        self.entries.append(Entry(
            self.account, len(self.entries) + 1, at, kind, amount,
            self.portfolio.cash + pending_cost, self.portfolio.equity + pending_cost,
            self.reserved, allocation, order_id, **facts,
        ))

    def reserve(self, at, order_id, allocation, amount):
        require(identifier(order_id) and order_id not in self.orders, "Duplicate order")
        require(number(amount) and 0 < amount <= self.portfolio.cash - self.reserved,
                "Insufficient available cash")
        require(allocation.account == self.account and allocation.trade_id not in self.trades
                and all(e.allocation.trade_id != allocation.trade_id
                        for e in self.reservations.values()), "Invalid reservation reference")
        self.orders.add(order_id)
        self._record(at, "RESERVE", amount, allocation, order_id)
        row = self.entries[-1]
        # A commitment changes available cash only.
        self.entries[-1] = replace(row, reserved=fsum((self.reserved, amount)))
        self.reservations[order_id] = self.entries[-1]

    def release(self, at, target, reason=None):
        row = self.reservations.get(target.order_id)
        require(row == target, "Reservation unavailable")
        del self.reservations[row.order_id]
        self._record(at, "REVERSAL" if reason else "RELEASE", -row.amount,
                     row.allocation, row.order_id, linked_entry=row.entry_id, reason=reason)

    def position_key(self, allocation):
        # A shared Paper account can hold independent lots in one instrument.
        if self.account.environment == "PAPER":
            return (allocation.strategy, allocation.revision, allocation.symbol)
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
            require(price * qty + cost <= self.portfolio.cash - self.reserved,
                    "Insufficient available cash")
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
        before = (
            charges(float(order.turnover)) if order.filled else BrokerageResult(0, 0, 0)
        )
        after = charges(float(order.turnover) + price * qty)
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
                price * qty + cost + held
                <= self.portfolio.cash - self.reserved + reserve.amount,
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
        self.marks[self.position_key(allocation)] = (price, at)
        previous = self.portfolio.position_value
        self.portfolio.mark_to_market({self.position_key(allocation): price})
        self._record(at, "VALUATION", self.portfolio.position_value - previous,
                     allocation, mark=price)
