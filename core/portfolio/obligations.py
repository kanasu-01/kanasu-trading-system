"""Verified financial terms for the common journal. Quantities are units, not lots."""

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, model_validator

from core.execution.instructions import Slippage
from core.market_data.reference import Listing, Price, Record, Session, Text

Money = Annotated[Decimal, Field(ge=0, max_digits=24, decimal_places=10)]
Percent = Annotated[Decimal, Field(gt=0, le=100)]


class Contract(Record):
    listing: Listing
    product: Literal["Intraday", "Future", "Option"]
    side: Literal["Long", "Short"]
    quantity: int = Field(gt=0, strict=True)
    price: Price
    margin: Money
    charges: Money
    source: Text
    estimated: bool = False
    short_authority: Text | None = None
    exit_by: AwareDatetime | None = None

    def validate_open(self, at, paper):
        item = self.listing
        if (
            not item.executable(at)
            or self.quantity % item.lot
            or self.price % item.tick
        ):
            raise ValueError("Check listing, lot and tick at execution")
        if item.kind != ("Equity" if self.product == "Intraday" else self.product):
            raise ValueError("Incorrect financial product")
        if self.side == "Short" and not self.short_authority:
            raise ValueError("Verify short permission and applicable borrowing")
        if self.estimated and paper:
            raise ValueError("Estimated margin is for historical exploration only")
        if self.requires_margin and not self.margin:
            raise ValueError("Missing required margin")
        if item.settlement == "Physical" and not (
            self.exit_by and at < self.exit_by < item.cutoff
        ):
            raise ValueError("Physical delivery requires a pre-expiry exit")

    @property
    def requires_margin(self):
        return self.product != "Option" or self.side == "Short"

    @property
    def units(self):
        return (
            self.quantity
            * (self.listing.multiplier or Decimal(1))
            * (1 if self.side == "Long" else -1)
        )

    @property
    def premium(self):
        return self.price * self.units if self.product == "Option" else Decimal(0)

    @property
    def required(self):
        return self.margin + self.charges + max(0, self.premium)

    def expiry_value(self, at: datetime, official: Decimal):
        item = self.listing
        if not item.cutoff or at < item.cutoff or item.settlement != "Cash":
            raise ValueError("Verify cutoff and cash settlement eligibility")
        if item.kind == "Future":
            return official
        return max(
            Decimal(0),
            (official - item.strike)
            if item.side == "Call"
            else (item.strike - official),
        )


class ContractEvent(Record):
    kind: Literal["Mark", "Daily", "Exit", "Expiry", "Unresolved", "Margin"]
    source: Text
    price: Money | None = None
    margin: Money | None = None
    charges: Money = Decimal(0)
    liquidation_required: bool = False

    @model_validator(mode="after")
    def valid(self):
        if (self.kind in ("Margin", "Unresolved")) != (self.price is None):
            raise ValueError("Verify event price")
        if self.kind == "Margin" and self.margin is None:
            raise ValueError("Supply current margin")
        if self.kind in ("Margin", "Mark", "Unresolved") and self.charges:
            raise ValueError("Charge needs a financial transaction")
        return self


class ExitObservation(Record):
    """A supplied execution opportunity is distinct from an accounting mark."""

    source: Text
    session: Session
    observed: AwareDatetime
    bid: Price | None = None
    ask: Price | None = None
    last: Price | None = None
    slippage: Slippage
    charges: Money

    @model_validator(mode="after")
    def valid(self):
        if self.bid and self.ask and self.bid > self.ask:
            raise ValueError("Crossed quote")
        return self


class RiskLimits(Record):
    daily_amount: Price | None = None
    daily_percent: Percent | None = None
    drawdown: Percent | None = None
    completed: int | None = Field(None, gt=0, strict=True)
    positions: int | None = Field(None, gt=0, strict=True)
    utilization: Percent | None = None
    suspended: bool = False

    @model_validator(mode="after")
    def valid(self):
        if self.daily_amount and self.daily_percent:
            raise ValueError("Choose one daily loss basis")
        return self


class RiskState:
    """Session counters and latched restrictions reconstructed from ordered events."""

    def __init__(self, capital):
        self.limits = RiskLimits()
        self.session = None
        self.opening = self.peak = capital
        self.flows = self.completed = 0
        self.loss = self.drawdown = self.manual = False

    def begin(self, session, equity):
        if self.session != session:
            if self.session and session < self.session:
                raise ValueError("Out-of-order account session")
            self.session = session
            self.opening = equity
            self.flows = self.completed = 0
            self.loss = False

    def assess(self, equity, positions, committed, *, resume=False):
        self.peak = max(self.peak, equity)
        limits = self.limits
        if resume:
            self.drawdown = self.manual = False
        self.manual |= limits.suspended
        loss = self.opening + self.flows - equity
        self.loss |= bool(
            limits.daily_amount
            and loss >= float(limits.daily_amount)
            or limits.daily_percent
            and (
                self.opening <= 0
                or loss * 100 >= self.opening * float(limits.daily_percent)
            )
        )
        self.drawdown |= bool(
            limits.drawdown
            and (
                self.peak <= 0
                or (self.peak - equity) * 100 >= self.peak * float(limits.drawdown)
            )
        )
        checks = {
            "Manual suspension": self.manual,
            "Daily loss": self.loss,
            "Drawdown": self.drawdown,
            "Daily completed trades": limits.completed
            and self.completed >= limits.completed,
            "Open positions": limits.positions and positions >= limits.positions,
            "Capital utilization": limits.utilization
            and committed * 100 >= equity * float(limits.utilization),
            "Non-positive equity": equity <= 0,
        }
        return tuple(name for name, hit in checks.items() if hit)


class Distribution(Record):
    kind: Literal[
        "Split", "Bonus", "Dividend", "Payment", "Rename", "Contract adjustment"
    ]
    source: Text
    identity: Text
    numerator: int = Field(1, gt=0, strict=True)
    denominator: int = Field(1, gt=0, strict=True)
    amount: Price | None = None
    symbol: Text | None = None
    replacement: Listing | None = None
