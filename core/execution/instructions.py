"""Saved order terms and per-activity price assumptions."""

from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from typing import Literal

from pydantic import Field, model_validator

from core.execution.charge_schedule import ChargeProfile
from core.market_data.reference import Interval, Price, Record


class Instruction(Record):
    kind: Literal["MKT", "L", "SL-M", "SL"] = "MKT"
    validity: Literal["DAY", "IOC", "GTC"] = "DAY"
    limit: Price | None = None
    trigger: Price | None = None

    @model_validator(mode="after")
    def prices(self):
        if (self.kind in ("L", "SL")) != (self.limit is not None):
            raise ValueError("Supply a limit only for limit and stop-limit orders.")
        if self.kind.startswith("SL") != (self.trigger is not None):
            raise ValueError("Supply a trigger only for stop orders.")
        return self

    def check(self, buy, tick=None, *, price_band=None):
        if (
            self.limit
            and self.trigger
            and (self.limit < self.trigger if buy else self.limit > self.trigger)
        ):
            raise ValueError(
                "A buy limit must be at least its trigger and a sell limit at most its trigger."
            )
        if tick and any(p and p % tick for p in (self.trigger, self.limit)):
            raise ValueError(f"Order prices must use the current tick of {tick}.")

        if price_band:
            floor, ceiling = price_band
            if any(p and not floor <= p <= ceiling for p in (self.trigger, self.limit)):
                raise ValueError("Order price outside the verified price band.")

    def describe(self):
        prices = "".join(
            f" · {name} ₹{price}"
            for name, price in (("trigger", self.trigger), ("limit", self.limit))
            if price
        )
        return f"{self.kind} · {self.validity}{prices}"


class ProtectionTerms(Record):
    kind: Literal["SL-M", "SL"] = "SL-M"
    offset: int = Field(0, ge=0, le=100000, strict=True)
    validity: Literal["DAY", "GTC"] = "DAY"
    targetValidity: Literal["DAY", "GTC"] = "DAY"

    @model_validator(mode="after")
    def valid(self):
        if self.offset and self.kind != "SL":
            raise ValueError("Only stop-limit protection accepts a limit offset.")
        return self


class Slippage(Record):
    unit: Literal["Percent", "Points", "Ticks", "Zero"] = "Percent"
    amount: Decimal = Field(Decimal("0.05"), ge=0, max_digits=16, decimal_places=8)

    @model_validator(mode="after")
    def valid(self):
        if (
            (self.unit == "Zero") != (self.amount == 0)
            or (self.unit == "Ticks" and self.amount % 1)
            or (self.unit == "Percent" and self.amount >= 100)
        ):
            raise ValueError(
                "Check slippage. Use whole ticks or select Zero for zero slippage."
            )
        return self

    def price(self, reference, buy, tick, limit):
        adjustment = (
            self.amount
            * {"Percent": reference / 100, "Ticks": tick, "Zero": 0, "Points": 1}[
                self.unit
            ]
        )
        value = reference + adjustment if buy else reference - adjustment
        value = (value / tick).to_integral_value(
            rounding=ROUND_CEILING if buy else ROUND_FLOOR
        ) * tick
        if limit:
            value = min(limit, value) if buy else max(limit, value)
        if value <= 0:
            raise ValueError("Slippage produces an invalid execution price.")
        return float(value)


class ExecutionSettings(Record):
    charges: ChargeProfile | None = Field(None, exclude_if=lambda v: v is None)
    resolution: Interval | None = None
    confirmation: Literal["Beyond", "Touch"] = "Beyond"
    entry: Slippage = Slippage()
    exit: Slippage = Slippage()
    liquidate: bool = False
