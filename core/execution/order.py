from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from enum import Enum

from core.execution.instructions import Instruction


class OrderSide(Enum):
    BUY = "BUY"
    SELL = "SELL"


class OrderType(Enum):
    MARKET = "MARKET"
    LIMIT = "LIMIT"


@dataclass
class Order:
    symbol: str
    side: OrderSide
    quantity: int
    order_type: OrderType = OrderType.MARKET
    price: float | None = None


@dataclass
class WorkingOrder:
    identity: str
    purpose: str
    buy: bool
    terms: Instruction
    quantity: int
    link: str
    reserved: float = 0
    active: bool = False
    triggered: bool = False
    filled: int = 0
    turnover: Decimal = Decimal(0)
    fills: dict = field(default_factory=dict)

    @property
    def remaining(self):
        return self.quantity - self.filled

    @property
    def average(self):
        return self.turnover / self.filled if self.filled else None

    def confirm(self, key, price, quantity, lot=1):
        value = Decimal(str(price))
        if key in self.fills:
            if self.fills[key] != (value, quantity):
                raise ValueError("Conflicting fill")
            return False
        if (
            not value.is_finite()
            or value <= 0
            or type(quantity) != int
            or not 0 < quantity <= self.remaining
            or lot <= 0
            or quantity % lot
        ):
            raise ValueError("Invalid fill quantity or price")
        self.fills[key] = (value, quantity)
        self.filled += quantity
        self.turnover += quantity * value
        return True

    def validate_listing(self, listing, instrument, at, *, pre_expiry=None, band=None):
        """Check supplied exchange terms without authorizing an unsupported product."""
        if listing.id != instrument:
            raise ValueError("Cannot transfer an order to a different contract")
        if listing.cutoff and at >= listing.cutoff:
            if listing.settlement == "Physical":
                raise ValueError(
                    "Trading ended. Outstanding physical obligation requires reconciliation."
                )
            raise ValueError(
                "Trading ended. Verify official cash settlement evidence separately."
            )
        if (
            not listing.executable(at)
            or self.quantity <= 0
            or self.quantity % listing.lot
        ):
            raise ValueError(
                "Check the active listing, quantity and historical lot size"
            )
        if listing.settlement == "Physical" and (
            not pre_expiry or pre_expiry >= listing.cutoff
        ):
            raise ValueError("Physical delivery requires an earlier compulsory exit")
        self.terms.check(self.buy, listing.tick, price_band=band)
        return bool(pre_expiry and at >= pre_expiry)

    def match(self, observed, tick, beyond, *, extreme=None):
        """Return (reference, newly triggered, ambiguous). A range is unordered."""
        terms = self.terms
        terms.check(self.buy, tick)
        price = Decimal(str(observed))
        if not price.is_finite() or price <= 0:
            raise ValueError("Missing tradable price")
        new = False
        if terms.trigger and not self.triggered:
            movement = Decimal(str(extreme)) if extreme is not None else price
            if movement < terms.trigger if self.buy else movement > terms.trigger:
                return None, False, False
            new = True
            price = terms.trigger if extreme is not None else price
        if terms.limit:
            margin = tick if beyond and tick is not None else Decimal(0)
            limit = terms.limit - margin if self.buy else terms.limit + margin
            within = price < limit if self.buy else price > limit
            if not within and (price != limit or (beyond and tick is None)):
                return None, new, new and extreme is not None
            if extreme is not None and not new:
                price = terms.limit
        return price, new, False


class OrderHistory:
    """Verify replayed transitions within one attempt, in recorded event order."""

    def __init__(self):
        self.last = {}
        self.sequence = 0
        self.at = None

    def receive(self, event):
        if "charge_components" in event:
            values = [Decimal(v) for v in event["charge_components"].values()]
            if (
                any(not v.is_finite() or v < 0 for v in values)
                or float(sum(values)) != event["charges"]
            ):
                raise ValueError("Charges do not reconcile")
        oid = event["order"]
        previous = self.last.get(oid)
        status = event["status"]
        if (status == "Filled") != ("price" in event):
            raise ValueError("Only a confirmed fill may record an execution price")
        at = datetime.fromisoformat(event["at"])
        if event["sequence"] != self.sequence + 1 or (self.at and at < self.at):
            raise ValueError("Missing or out-of-order transition")
        if previous is None:
            if status != "Requested":
                raise ValueError("Missing order request")
            if event["purpose"] == "Entry":
                if event["position"] != oid or event["side"] != "Buy":
                    raise ValueError("Incorrect opening order")
            else:
                origin = self.last.get(event["position"])
                if (
                    not origin
                    or origin["purpose"] != "Entry"
                    or origin["status"] not in ("Filled", "Outstanding")
                    or event["side"] != "Sell"
                    or origin["filled"] != event["quantity"]
                    or any(
                        origin[k] != event[k]
                        for k in ("instrument", "strategy", "revision")
                    )
                ):
                    raise ValueError("Unmatched protection or exit")
        else:
            immutable = (
                "position",
                "purpose",
                "side",
                "kind",
                "validity",
                "strategy",
                "revision",
                "instrument",
            )
            if any(event[k] != previous[k] for k in immutable):
                raise ValueError("Order identity changed")
            prior = previous["status"]
            if prior == "Requested":
                allowed = ("Active", "Accepted", "Rejected")
            elif prior == "Accepted":
                allowed = ("Active", "Rejected", "Expired", "Cancelled")
            elif prior in ("Filled", "Outstanding"):
                allowed = ("Outstanding",)
            elif prior in ("Rejected", "Expired", "Cancelled"):
                allowed = ()
            else:
                allowed = (
                    "Updated",
                    "Triggered",
                    "Warning",
                    "Filled",
                    "Rejected",
                    "Expired",
                    "Cancelled",
                )
            sized_at_fill = (
                status == "Updated" and event.get("sized_at_fill") is True
                and event["purpose"] == "Entry" and not previous["quantity"]
                and event["quantity"] > 0 and not event["reserved"]
            )
            if status not in allowed or (
                prior != "Requested" and previous["quantity"] != event["quantity"]
                and not sized_at_fill
            ):
                raise ValueError("Invalid order transition")
        if (
            event["quantity"] != event["filled"] + event["remaining"]
            or min(event["filled"], event["remaining"]) < 0
            or (status == "Filled" and (event["remaining"] or not event["filled"]))
        ):
            raise ValueError("Incorrect confirmed balance")
        if terms := event.get("fill_terms"):
            tick = Decimal(terms["tick"])
            lot = terms["lot"]
            if (
                status != "Filled" or type(lot) is not int or lot <= 0
                or event["filled"] % lot or not tick.is_finite() or tick <= 0
                or Decimal(str(event["price"])) % tick
                or datetime.fromisoformat(terms["effective_from"]) > at
            ):
                raise ValueError("Fill does not match its recorded trading terms")
        self.at = at
        self.sequence += 1
        self.last[oid] = event
