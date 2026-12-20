"""Effective-dated charge schedules for simulated transactions."""

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from enum import Enum
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ChargeBasis(Enum):
    VALUE = "value"
    QUANTITY = "quantity"
    ORDER = "order"
    PRIOR_CHARGES = "prior_charges"
    DAILY = "daily"


@dataclass(frozen=True)
class ChargeRule:
    __pydantic_config__ = ConfigDict(extra="forbid", allow_inf_nan=False)
    component: str
    basis: ChargeBasis
    rate: Decimal
    cap: Decimal | None = None
    increment: Decimal = Decimal("0.01")
    taxable: tuple[str, ...] = ()
    minimum: Decimal | None = None

    def __post_init__(self):
        amounts = (
            (self.rate, self.increment)
            if self.cap is None
            else (self.rate, self.increment, self.cap)
        )
        if self.minimum is not None:
            amounts += (self.minimum,)
        if (
            not self.component.strip()
            or len(self.component) > 80
            or any(
                not n.is_finite()
                or len(n.as_tuple().digits) > 24
                or abs(n.as_tuple().exponent) > 12
                for n in amounts
            )
            or len(set(self.taxable)) != len(self.taxable)
            or (self.taxable and self.basis != ChargeBasis.PRIOR_CHARGES)
            or any(not amount.is_finite() or amount < 0 for amount in amounts)
            or (
                self.minimum is not None
                and self.cap is not None
                and self.minimum > self.cap
            )
            or not self.increment
        ):
            raise ValueError("Invalid charge rule")

    def calculate(self, basis: Decimal) -> Decimal:
        amount = basis * self.rate
        if self.minimum is not None:
            amount = max(amount, self.minimum)
        if self.cap is not None:
            amount = min(amount, self.cap)
        return (
            (amount / self.increment).to_integral_value(rounding=ROUND_HALF_UP)
            * self.increment
        ).quantize(self.increment)


@dataclass(frozen=True)
class ChargeSchedule:
    __pydantic_config__ = ConfigDict(extra="forbid", allow_inf_nan=False)
    source: str
    effective_from: date
    effective_until: date | None
    exchange: str
    segment: str
    product: str
    side: str
    rules: tuple[ChargeRule, ...]

    @model_validator(mode="before")
    @classmethod
    def open_ended(cls, value):
        if isinstance(value, dict) and "effective_until" not in value:
            return dict(value, effective_until=None)
        return value

    def __post_init__(self):
        seen = set()
        for rule in self.rules:
            if not set(rule.taxable) <= seen:
                raise ValueError("Unknown taxable component")
            seen.add(rule.component)
        if (
            self.side not in ("BUY", "SELL")
            or not 0 < len(self.rules) <= 32
            or len(self.source) > 180
            or not all(
                value.strip()
                for value in (
                    self.source,
                    self.exchange,
                    self.segment,
                    self.product,
                    self.side,
                )
            )
            or self.effective_until is not None
            and self.effective_until <= self.effective_from
            or len({rule.component.casefold() for rule in self.rules})
            != len(self.rules)
        ):
            raise ValueError("Invalid charge schedule")

    def order_total(
        self, value: Decimal, quantity: int, *, paid=()
    ) -> dict[str, Decimal]:
        """Calculate cumulative charges for confirmed parts of one order.

        Callers settle the difference from previously recorded charges. The
        value uses the charging base for this schedule, such as premium.
        """
        if (
            not value.is_finite()
            or value < 0
            or type(quantity) is not int
            or quantity < 0
        ):
            raise ValueError("Invalid confirmed execution")
        if not quantity:
            if value:
                raise ValueError("Value without confirmed quantity")
            return {rule.component: Decimal(0) for rule in self.rules}

        charges: dict[str, Decimal] = {}
        for rule in self.rules:
            bases = {
                ChargeBasis.VALUE: value,
                ChargeBasis.QUANTITY: Decimal(quantity),
                ChargeBasis.ORDER: Decimal(1),
                ChargeBasis.DAILY: Decimal(rule.component not in paid),
                ChargeBasis.PRIOR_CHARGES: sum(
                    (charges[k] for k in (rule.taxable or charges)), Decimal(0)
                ),
            }
            if rule.basis == ChargeBasis.DAILY and rule.component in paid:
                charges[rule.component] = Decimal(0)
            else:
                charges[rule.component] = rule.calculate(bases[rule.basis])
        return charges


def select_schedule(
    schedules: tuple[ChargeSchedule, ...],
    day: date,
    *,
    exchange: str,
    segment: str,
    product: str,
    side: str,
) -> ChargeSchedule:
    matches = [
        schedule
        for schedule in schedules
        if (schedule.exchange, schedule.segment, schedule.product, schedule.side)
        == (exchange, segment, product, side)
        and schedule.effective_from <= day
        and (schedule.effective_until is None or day < schedule.effective_until)
    ]
    if len(matches) != 1:
        raise ValueError("Charge schedule is missing or ambiguous")
    return matches[0]


class ChargeProfile(BaseModel):
    """Immutable research selection. Verified terms come from market evidence."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)
    name: str = Field(min_length=1, max_length=80, pattern=r"^[\w .-]+$")
    mode: Literal["Verified", "Specified", "Estimated", "Zero"]
    schedules: tuple[ChargeSchedule, ...] = Field((), max_length=200)

    @model_validator(mode="after")
    def validate_profile(self):
        if not self.name.strip() or bool(self.schedules) != (
            self.mode in ("Specified", "Estimated")
        ):
            raise ValueError("Only research overrides supply their own schedules")
        for schedule in self.schedules:
            if not schedule.rules or not any(r.rate for r in schedule.rules):
                raise ValueError("Choose Zero explicitly for zero costs")
        return self

    def quote(self, listing, at, product, side, value, quantity, *, paid=()):
        if self.mode == "Zero":
            return {}, "Explicit zero-cost research"
        terms = listing.tariffs if self.mode == "Verified" else self.schedules
        schedule = select_schedule(
            terms,
            at.astimezone(ZoneInfo("Asia/Kolkata")).date(),
            exchange=listing.exchange,
            segment=listing.segment,
            product=product,
            side=side,
        )
        return schedule.order_total(
            Decimal(str(value)), quantity, paid=paid
        ), schedule.source


class ProfileLibrary(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    profiles: tuple[ChargeProfile, ...] = Field(max_length=100)
