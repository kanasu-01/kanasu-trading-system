"""Strategy policy decisions. Actual orders, balances and fills belong to execution."""

from collections.abc import Callable
from datetime import datetime, time
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from typing import Annotated, Literal

from pydantic import Field, StrictInt, model_validator

from core.market_data.reference import IST, Price, Record, Session
from core.strategies.conditions import Expression


class Blocked(ValueError):
    """A required decision could not be authorized."""


class MissingFillTerms(RuntimeError):
    """A standalone simulation cannot price or size an eligible fill."""


class Conditional(Record):
    when: Expression | None = None

    @model_validator(mode="after")
    def condition(self):
        if self.when and self.when.unit != "condition":
            raise ValueError("A comparison or condition group is required")
        return self


def match(rule, evaluation):
    if not rule.when:
        return True
    result = evaluation.read(rule.when).result
    if result is None:
        raise Blocked("Required condition unavailable: " + rule.when.describe())
    return result


def choose(rules, evaluation):
    for rule in rules:
        if match(rule, evaluation):
            return rule
    raise Blocked("No matching rule. Skip this entry.")


class Moment(Record):
    basis: Literal["IST", "After open", "Before close"]
    minutes: StrictInt = Field(ge=0, lt=1440)

    def resolve(self, session):
        if self.basis == "IST":
            stamp = datetime.combine(
                session.start.astimezone(IST).date(),
                time(self.minutes // 60, self.minutes % 60),
                IST,
            )
            if not session.continuous or not session.start <= stamp <= session.end:
                raise Blocked("Outside this session")
            return stamp
        if self.basis == "Before close" and self.minutes == 0 and session.continuous:
            return session.end
        return session.schedule(self.minutes, before_close=self.basis == "Before close")


class Window(Record):
    start: Moment
    end: Moment

    @model_validator(mode="after")
    def ordered(self):
        if self.start.basis == self.end.basis:
            sign = -1 if self.start.basis == "Before close" else 1
            if sign * (self.end.minutes - self.start.minutes) <= 0:
                raise ValueError("Window end must follow its start")
        return self


class Schedule(Conditional):
    weekdays: tuple[Annotated[StrictInt, Field(ge=0, le=6)], ...] = Field(
        tuple(range(7)), min_length=1, max_length=7
    )
    expiry: Literal["All", "Only", "Exclude"] = "All"
    windows: tuple[Window, ...] = Field(min_length=1, max_length=24)

    def permits(self, session: Session, at, expiry_day: bool | None):
        if (
            not session.continuous
            or not session.contains(at)
            or at.astimezone(IST).weekday() not in self.weekdays
        ):
            return False
        if self.expiry != "All":
            if expiry_day is None:
                raise Blocked("Verify actual contract expiry")
            if expiry_day != (self.expiry == "Only"):
                return False
        periods = sorted(
            (w.start.resolve(session), w.end.resolve(session)) for w in self.windows
        )
        previous = session.start
        for start, end in periods:
            if start < previous or end <= start:
                raise Blocked("Overlapping or invalid entry windows")
            previous = end
        return any(start <= at < end for start, end in periods)


def to_step(price, tick, up):
    """The closest valid price at or above (up), or at or below, this price."""
    return (price / tick).to_integral_value(ROUND_CEILING if up else ROUND_FLOOR) * tick


class Level(Record):
    basis: Literal["Price", "Points", "Percent", "R"]
    amount: Expression

    @model_validator(mode="after")
    def compatible(self):
        if self.amount.unit not in (
            ("number", "price") if self.basis in ("Price", "Points") else ("number",)
        ):
            raise ValueError("Choose a compatible protective level")
        if self.amount.value is not None and self.amount.value <= 0:
            raise ValueError("Protective values must be positive")
        return self

    def price(self, evaluation, entry, sign, tick, risk=None):
        amount = evaluation.read(self.amount).result
        if amount is None or amount <= 0:
            raise Blocked("Protective value unavailable")
        n = Decimal(str(amount))
        if self.basis == "R":
            if not risk:
                raise Blocked("A risk multiple requires an initial stop")
            n *= risk
        elif self.basis == "Percent":
            n *= entry / 100
        price = n if self.basis == "Price" else entry + sign * n
        if self.basis in ("Percent", "R") and tick is not None and tick > 0:
            # Towards the buy price, so the risk is never more than was set.
            price = to_step(price, tick, up=sign < 0)
        if price <= 0 or (tick is not None and (tick <= 0 or price % tick)) or sign * (price - entry) <= 0:
            raise Blocked("Check protective level, tick and side of entry")
        return price


class Adjustment(Conditional):
    basis: Literal["Points", "Percent", "Price", "Lock"]
    amount: Expression
    activation: Decimal = Field(default=0, ge=0, le=10**12)

    @model_validator(mode="after")
    def compatible(self):
        if self.amount.unit not in (
            ("number",) if self.basis == "Percent" else ("number", "price")
        ):
            raise ValueError("Choose a compatible stop adjustment.")
        if self.amount.value is not None and (
            self.amount.value < 0 or self.amount.value == 0 and self.basis != "Lock"
        ):
            raise ValueError("Only a break-even lock can use zero.")
        return self

    def candidate(self, evaluation, entry, best, tick, short=False):
        sign = -1 if short else 1
        if (best - entry) * sign < self.activation or not match(self, evaluation):
            return None
        value = evaluation.read(self.amount).result
        if value is None or value < 0 or value == 0 and self.basis != "Lock":
            raise Blocked("Stop adjustment unavailable.")
        amount = Decimal(str(value))
        if self.basis == "Lock":
            price = entry + sign * amount
        elif self.basis == "Price":
            price = amount
        else:
            distance = amount if self.basis == "Points" else best * amount / 100
            price = best - sign * distance
            if self.basis == "Percent" and tick > 0:
                # Towards the current price, so the risk is never more than was set.
                price = to_step(price, tick, up=sign > 0)
        if price <= 0 or price % tick or (best - price) * sign < 0:
            raise Blocked("Check adjusted stop price and tick.")
        return price


class Protection(Conditional):
    adjustments: tuple[Adjustment, ...] = Field((), max_length=64)
    stop: Level | None = None
    target: Level | None = None

    @model_validator(mode="after")
    def dependencies(self):
        if self.adjustments and not self.stop:
            raise ValueError("Adjustments require an initial stop.")
        if self.stop and self.stop.basis == "R":
            raise ValueError("An initial stop cannot depend on itself")
        if self.target and self.target.basis == "R" and not self.stop:
            raise ValueError("A target in R needs an initial stop")
        for e in (
            self.when,
            self.stop and self.stop.amount,
            self.target and self.target.amount,
        ):
            if e and "rewardRisk" in e.describe():
                raise ValueError(
                    "Cannot use reward-to-risk to define initial protection"
                )
        return self

    def levels(self, evaluation, entry, tick, short=False):
        sign = -1 if short else 1
        stop = self.stop.price(evaluation, entry, -sign, tick) if self.stop else None
        risk = abs(entry - stop) if stop else None
        target = (
            self.target.price(evaluation, entry, sign, tick, risk)
            if self.target
            else None
        )
        return stop, target


def tighten(current, adjustments, short=False):
    valid = [p for p in (current, *adjustments) if p is not None and p > 0]
    return (min if short else max)(valid, default=None)


class Size(Conditional):
    method: Literal["Quantity", "Capital", "Equity %", "Available %", "Risk", "Skip"]
    amount: Price | None = None

    @model_validator(mode="after")
    def valid(self):
        if (self.method == "Skip") != (self.amount is None):
            raise ValueError("Enter the amount for this method")
        if self.method == "Quantity" and self.amount % 1:
            raise ValueError("Enter whole shares or lots")
        if self.method.endswith("%") and self.amount > 100:
            raise ValueError("Percentage exceeds 100")
        return self

    def quantity(
        self,
        *,
        entry: Decimal,
        stop: Decimal | None,
        equity: Decimal,
        available: Decimal,
        lot: int,
        multiplier: Decimal,
        unit_funds: Decimal,
        costs: Callable[[int], tuple[Decimal, Decimal]],
        capital_cap=None,
        risk_cap=None,
    ):
        """Costs returns entry and estimated exit charges for the proposed units.
        Caller supplies verified cash/premium or margin requirement per unit.
        """
        if self.method == "Skip":
            raise Blocked("Skip by sizing rule")
        if (
            not unit_funds
            or min(lot, entry, multiplier, unit_funds, equity, available) <= 0
        ):
            raise Blocked("Verify capital, margin and contract terms")
        budget = available
        if self.method == "Capital":
            budget = min(budget, self.amount)
        elif self.method.endswith("%"):
            base = equity if self.method == "Equity %" else available
            budget = min(budget, base * self.amount / 100)
        if capital_cap is not None:
            budget = min(budget, capital_cap)
        if self.method == "Risk":
            risk_cap = self.amount if risk_cap is None else min(risk_cap, self.amount)
        if risk_cap is not None and (not stop or stop <= 0 or stop == entry):
            raise Blocked("Verify initial stop distance")

        def allowed(n):
            units = n * lot
            buy, sell = costs(units)
            if min(buy, sell) < 0:
                raise Blocked("Verify estimated costs")
            return unit_funds * units + buy <= budget and (
                risk_cap is None
                or abs(entry - stop) * multiplier * units + buy + sell <= risk_cap
            )

        if self.method == "Quantity":
            if not allowed(int(self.amount)):
                raise Blocked("Fixed quantity exceeds a limit")
            return int(self.amount) * lot
        low, high = 0, int(budget // (unit_funds * lot))
        while low < high:
            mid = (low + high + 1) // 2
            if allowed(mid):
                low = mid
            else:
                high = mid - 1
        if not low:
            if self.method == "Capital" and unit_funds * lot > self.amount:
                raise Blocked(
                    f"One share or lot costs ₹{unit_funds * lot:,.2f}, "
                    f"more than the ₹{self.amount:,.2f} set for one trade."
                )
            raise Blocked("Less than one share or lot")
        return low * lot


class Restriction(Conditional):
    measure: Literal[
        "Daily loss",
        "Overall loss",
        "Drawdown",
        "Daily profit",
        "Trades",
        "Losses",
        "Losing days",
        "Risk per trade",
        "Allocation",
        "Minimum reward/risk",
        "Profit retreat",
    ]
    unit: Literal["Amount", "Percent", "Count", "Ratio"]
    threshold: Price
    activation: Price | None = None
    response: Literal[
        "Block", "Close and suspend", "Next session", "Manual resume", "Terminate"
    ] = "Block"

    @model_validator(mode="after")
    def valid(self):
        count = self.measure in ("Trades", "Losses", "Losing days")
        allowed = (
            ("Count",)
            if count
            else ("Ratio",)
            if self.measure == "Minimum reward/risk"
            else ("Amount", "Percent")
        )
        if self.unit not in allowed or (count and self.threshold % 1):
            raise ValueError("Check restriction unit and threshold")
        if (self.measure == "Profit retreat") != (self.activation is not None):
            raise ValueError("Specify activation only for profit retreat")
        return self

    def value(self, state):
        def get(key):
            v = state.get(key)
            if v is None:
                raise Blocked("Unavailable risk input: " + key)
            return Decimal(str(v))

        m = self.measure
        limit = self.threshold
        if m == "Profit retreat":
            peak = get("dailyPeak")
            if peak < self.activation:
                return False
            return get("dailyProfit") <= peak - (
                peak * limit / 100 if self.unit == "Percent" else limit
            )
        if self.unit == "Percent":
            basis = get(
                {
                    "Daily loss": "sessionStart",
                    "Daily profit": "sessionStart",
                    "Overall loss": "initial",
                    "Drawdown": "peak",
                }.get(m, "equity")
            )
            if basis <= 0:
                raise Blocked("Invalid percentage basis")
            limit *= basis / 100
        if m in ("Risk per trade", "Allocation"):
            return limit
        if m == "Minimum reward/risk":
            return get("rewardRisk") < limit
        if m in ("Drawdown", "Overall loss"):
            return (
                get("peak" if m == "Drawdown" else "initial") - get("equity") >= limit
            )
        if m in ("Daily loss", "Daily profit"):
            return get("dailyProfit") * (-1 if m == "Daily loss" else 1) >= limit
        return (
            get(
                {"Losses": "losses", "Trades": "trades", "Losing days": "losingDays"}[m]
            )
            >= limit
        )


def restrictions(rules, evaluation):
    caps = {}
    breaches = []
    for rule in rules:
        if match(rule, evaluation):
            value = rule.value(evaluation.context)
            if isinstance(value, Decimal):
                key = "capital_cap" if rule.measure == "Allocation" else "risk_cap"
                caps[key] = min(caps.get(key, value), value)
            elif value:
                breaches.append((rule.measure, rule.response))
    return caps, breaches
