"""Typed, causal expressions shared by saved strategies and their review.

A column is evaluated once for each continuous block of completed observations.
No missing input is converted to zero or a negative signal.
"""

from __future__ import annotations

import operator
from dataclasses import dataclass
from math import isfinite

from pydantic import Field, StrictFloat, StrictInt, model_validator

from core.market_data.indicators import Study, lines
from core.market_data.reference import Record, Text

COMPARE = {
    ">": operator.gt,
    "<": operator.lt,
    ">=": operator.ge,
    "<=": operator.le,
    "=": operator.eq,
    "!=": operator.ne,
}
ARITHMETIC = {
    "+": operator.add,
    "-": operator.sub,
    "*": operator.mul,
    "/": operator.truediv,
}
CROSS = ("crosses above", "crosses below")
OUTPUTS = {
    "ADX": ("ADX", "+DI", "-DI"),
    "MACD": ("MACD", "Signal", "Histogram"),
    "Bollinger": ("Middle", "Upper", "Lower"),
    "Stochastic": ("%K", "%D"),
}
UNITS = {
    "open": "price",
    "close": "price",
    "high": "price",
    "low": "price",
    "volume": "volume",
    "interest": "contracts",
    "equity": "money",
    "available": "money",
    "rewardRisk": "ratio",
    "entry": "price",
    "dailyProfit": "money",
    "drawdown": "percent",
    "losses": "count",
    "trades": "count",
    "losingDays": "count",
    "minutesOpen": "minutes",
    "minutesLeft": "minutes",
    "heldBars": "count",
}
CONTEXT = frozenset(UNITS) - {"open", "high", "low", "close", "volume", "interest"}


def combine(kind, values):
    """An unknown input can be ignored only when the outcome is already certain."""
    decisive = kind == "Any"
    if decisive in values:
        return decisive
    return None if None in values else not decisive


def check_units(left, right):
    if left != right and "number" not in (left, right):
        raise ValueError(f"Cannot compare or combine {left} and {right}")
    return right if left == "number" else left


def arithmetic(op, a, b):
    if a is None or b is None or (op == "/" and b == 0):
        return None
    value = ARITHMETIC[op](a, b)
    return value if isfinite(value) else None


def preparation(study, output):
    p = [int(v) for v in study.params]
    if not p:
        return 1
    if study.name == "MACD":
        return p[1] + (p[2] - 1 if output else 0)
    if study.name == "Stochastic":
        return sum(p[: 2 + output]) - 1 - output
    if study.name == "ADX":
        return p[0] + 1 if output else 2 * p[0]
    return p[0] + int(study.name == "RSI")


class Expression(Record):
    op: Text
    args: tuple[Expression, ...] = Field((), max_length=32)
    value: StrictFloat | None = None
    study: Study | None = None
    output: StrictInt = Field(0, ge=0)
    offset: StrictInt = Field(0, ge=0, le=10000)
    length: StrictInt = Field(1, ge=1, le=10000)

    @model_validator(mode="after")
    def valid(self):
        op, args = self.op, self.args
        if (self.value is not None) != (op == "number") or (self.study is not None) != (
            op == "indicator"
        ):
            raise ValueError("Select a value matching the operand")
        if self.output and not self.study:
            raise ValueError("Only indicators have outputs")
        if self.study and self.output >= len(
            OUTPUTS.get(self.study.name, (self.study.name,))
        ):
            raise ValueError("Choose a supported indicator output")
        if op in ("All", "Any"):
            if not args or any(a.unit != "condition" for a in args):
                raise ValueError("Each group needs complete conditions")
        elif op in (*COMPARE, *CROSS, *ARITHMETIC):
            if len(args) != 2 or any(a.unit == "condition" for a in args):
                raise ValueError("Choose two numeric operands")
            if op == "/" and args[1].value == 0:
                raise ValueError("Division by zero")
        elif op in ("highest", "lowest"):
            if len(args) != 1 or args[0].unit == "condition":
                raise ValueError("Choose one observation for the lookback")
        elif op not in (*UNITS, "number", "indicator") or args:
            raise ValueError("Unsupported operand or unexpected nested value")
        if op not in ("highest", "lowest") and self.length != 1:
            raise ValueError("Select highest or lowest before setting the length")
        if self.offset and (
            op in CONTEXT or op == "number" or self.unit == "condition"
        ):
            raise ValueError("Select a candle value for an offset")
        if self.depth > 16:
            raise ValueError("Simplify deeply nested rules")
        if (
            op in CROSS or self.offset or op in ("highest", "lowest")
        ) and self.uses_context:
            raise ValueError("Use candle observations for history comparisons")
        if op in ("highest", "lowest") and args[0].uses_window:
            raise ValueError("Choose one lookback for this calculation")
        if self.history > 20000:
            raise ValueError("This rule requires too many earlier observations")
        _ = self.unit  # Validate dimensional compatibility before saving.
        return self

    @property
    def depth(self):
        return 1 + max((a.depth for a in self.args), default=0)

    @property
    def uses_context(self):
        return self.op in CONTEXT or any(a.uses_context for a in self.args)

    @property
    def uses_window(self):
        return self.op in ("highest", "lowest") or any(a.uses_window for a in self.args)

    @property
    def unit(self):
        op = self.op
        if op in ("All", "Any"):
            return "condition"
        if self.study:
            return {
                "ADX": "oscillator",
                "Stochastic": "oscillator",
                "RSI": "oscillator",
                "Volume MA": "volume",
                "OBV": "volume",
            }.get(self.study.name, "price")
        if not self.args:
            return UNITS.get(op, "number")
        if len(self.args) == 1:
            return self.args[0].unit
        a, b = (e.unit for e in self.args)
        if op == "*":
            if "number" not in (a, b):
                raise ValueError("Multiply by a number")
            return check_units(a, b)
        if op == "/" and a == b:
            return "number"
        if op == "/" and b != "number":
            raise ValueError("Use matching units or divide by a number")
        unit = check_units(a, b)
        return "condition" if op in (*COMPARE, *CROSS) else unit

    @property
    def history(self):
        n = (
            preparation(self.study, self.output)
            if self.study
            else max((a.history for a in self.args), default=1)
        )
        return n + self.length - 1 + self.offset + int(self.op in CROSS)

    def describe(self):
        if self.study:
            s = self.study
            title = OUTPUTS[s.name][self.output] if s.name in OUTPUTS else ""
            text = f"{s.name} {title} ({', '.join([s.source, *(f'{n:g}' for n in s.params)])})"
        elif self.op in ("highest", "lowest"):
            text = f"{self.op} {self.args[0].describe()} over {self.length} candles"
        elif self.args:
            join = {"Any": "OR", "All": "AND"}.get(self.op, self.op)
            text = "(" + f" {join} ".join(a.describe() for a in self.args) + ")"
        else:
            text = str(self.value) if self.op == "number" else self.op
        return text + (f" ending {self.offset} candle(s) ago" if self.offset else "")


@dataclass(frozen=True)
class Reading:
    result: bool | float | None
    inputs: tuple[float | bool | None, ...] = ()


class Evaluation:
    """Use only the supplied prefix. Context belongs to the current decision."""

    def __init__(self, rows, context=None):
        self.rows = rows
        self.context = context or {}
        self.columns = {}
        self.first = 0
        for i, row in enumerate(rows):
            if row.get("breakBefore"):
                self.first = i
            if row["state"] != "Complete":
                self.first = i + 1

    def read(self, expr, ago=0):
        ago += expr.offset
        i = len(self.rows) - 1 - ago
        if i < self.first:
            return Reading(None)
        op = expr.op
        if op == "number":
            return Reading(expr.value)
        if op in UNITS:
            v = (
                (self.context.get(op) if not ago else None)
                if op in CONTEXT
                else self.rows[i].get(op)
            )
            return Reading(v if v is not None and isfinite(v) else None)
        if expr.study:
            if expr.study not in self.columns:
                self.columns[expr.study] = lines(self.rows[self.first :], expr.study)
            v = self.columns[expr.study][expr.output][i - self.first]
            return Reading(v if v is not None and isfinite(v) else None)
        if op in ("highest", "lowest"):
            if i - self.first + 1 < expr.length:
                return Reading(None)
            values = tuple(
                self.read(expr.args[0], ago + n).result for n in range(expr.length)
            )
            return Reading(
                None if None in values else (max if op == "highest" else min)(values)
            )
        values = tuple(self.read(a, ago).result for a in expr.args)
        if op in ("All", "Any"):
            return Reading(combine(op, values), values)
        a, b = values
        if op in ARITHMETIC:
            return Reading(arithmetic(op, a, b), values)
        if op in CROSS:
            prev = tuple(self.read(e, ago + 1).result for e in expr.args)
            if None in prev + values:
                return Reading(None, prev + values)
            x, y = prev
            return Reading(
                (x <= y and a > b) if op == CROSS[0] else (x >= y and a < b),
                prev + values,
            )
        return Reading(None if None in values else COMPARE[op](a, b), values)
