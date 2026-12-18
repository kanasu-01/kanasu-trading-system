"""Causal chart and strategy calculations, version 1.

EMA starts at the first complete arithmetic mean. Wilder uses alpha=1/n.
True range starts with high-low. DMI starts with the first change. Bands
use population deviation. OBV starts at zero. No forward filling.
"""

import itertools
from math import sqrt
from typing import Annotated, Literal

from pydantic import Field, model_validator

from core.market_data.reference import Interval, Record, Text

VERSION = "Kanasu indicators v1"
DEFAULTS = {
    "SMA": (20,),
    "EMA": (20,),
    "Supertrend": (10, 3),
    "ADX": (14,),
    "RSI": (14,),
    "MACD": (12, 26, 9),
    "Stochastic": (14, 3, 3),
    "Bollinger": (20, 2),
    "ATR": (14,),
    "VWAP": (),
    "OBV": (),
    "Volume MA": (20,),
}
SOURCES = {"SMA", "EMA", "RSI", "MACD", "Bollinger"}


class Study(Record):
    name: str
    params: tuple[float, ...] = Field(max_length=3)
    source: Literal["open", "high", "low", "close"] = "close"

    @model_validator(mode="after")
    def valid(self):
        if self.name not in DEFAULTS or len(self.params) != len(DEFAULTS[self.name]):
            raise ValueError("Unsupported indicator or settings")
        if self.name not in SOURCES and self.source != "close":
            raise ValueError("Unsupported price input")
        for i, n in enumerate(self.params):
            multiplier = i == 1 and self.name in ("Supertrend", "Bollinger")
            if not 0 < n <= 1000 or (not multiplier and not n.is_integer()):
                raise ValueError("Use positive whole periods or a positive multiplier")
        if self.name == "MACD" and self.params[0] >= self.params[1]:
            raise ValueError("Fast period must be shorter than slow")
        return self


def sma(values, period):
    return sum(values[-period:]) / period if len(values) >= period else None


def moving(values, n, alpha=None):
    out = []
    window = []
    last = None
    for v in values:
        if v is None:
            window.clear()
            last = None
        elif alpha is not None and last is not None:
            last += alpha * (v - last)
        else:
            window.append(v)
            if len(window) > n:
                window.pop(0)
            last = sma(window, n)
        out.append(last)
    return out


def wilder(values, n):
    return moving(values, n, 1 / n)


def ema(values, n):
    return moving(values, n, 2 / (n + 1))


def lines(rows, spec):
    """Each call covers one continuous stretch. Return one column per line."""
    name = spec.name
    p = [int(x) for x in spec.params]
    n = p[0] if p else 0
    x = [r[spec.source] for r in rows]
    volume = [r.get("volume") for r in rows]
    if name == "SMA":
        return [moving(x, n)]
    if name == "EMA":
        return [ema(x, n)]
    if name == "Volume MA":
        return [moving(volume, n)]
    if name == "Bollinger":
        mid = moving(x, n)
        width = [
            None
            if m is None
            else spec.params[1]
            * sqrt(sum((v - m) ** 2 for v in x[i - n + 1 : i + 1]) / n)
            for i, m in enumerate(mid)
        ]
        return [mid] + [
            [None if w is None else m + sign * w for m, w in zip(mid, width)]
            for sign in (1, -1)
        ]
    if name == "MACD":
        macd = [
            a - b if b is not None else None for a, b in zip(ema(x, n), ema(x, p[1]))
        ]
        signal = ema(macd, p[2])
        return [
            macd,
            signal,
            [a - b if b is not None else None for a, b in zip(macd, signal)],
        ]
    if name == "RSI":
        changes = [b - a for a, b in itertools.pairwise(x)]
        gains = wilder([max(0, v) for v in changes], n)
        losses = wilder([max(0, -v) for v in changes], n)
        return [
            [None]
            + [
                100 * g / (g + l) if g is not None and g + l else None
                for g, l in zip(gains, losses)
            ]
        ]
    if name == "OBV":
        balance = 0
        out = []
        for i, v in enumerate(volume):
            if v is None:
                balance = None
            elif i and balance is not None:
                balance += v * ((x[i] > x[i - 1]) - (x[i] < x[i - 1]))
            out.append(balance)
        return [out]
    h = [r["high"] for r in rows]
    l = [r["low"] for r in rows]
    if name == "VWAP":
        total = value = 0
        out = []
        for i, r in enumerate(rows):
            if r["session"] and (not i or r["session"] != rows[i - 1]["session"]):
                total = value = 0
                ready = r.get("opening", False)
            if not r["session"] or volume[i] is None:
                ready = False
            if ready:
                total += volume[i]
                value += (h[i] + l[i] + x[i]) / 3 * volume[i]
            out.append(value / total if ready and total else None)
        return [out]
    if name == "Stochastic":
        raw = []
        for i, v in enumerate(x):
            a = max(0, i + 1 - n)
            bottom = min(l[a : i + 1])
            span = max(h[a : i + 1]) - bottom
            raw.append(100 * (v - bottom) / span if i + 1 >= n and span else None)
        k = moving(raw, p[1])
        return [k, moving(k, p[2])]
    tr = [max(a, prev) - min(b, prev) for a, b, prev in zip(h, l, [x[0]] + x[:-1])]
    if name == "ADX":
        up = [b - a for a, b in itertools.pairwise(h)]
        down = [a - b for a, b in itertools.pairwise(l)]
        ranges = wilder(tr[1:], n)

        def di(u, d):
            moves = wilder([a if a > 0 and a > b else 0 for a, b in zip(u, d)], n)
            return [None] + [100 * m / r if r else None for m, r in zip(moves, ranges)]

        plus, minus = di(up, down), di(down, up)
        dx = [
            100 * abs(a - b) / (a + b) if a is not None and a + b else None
            for a, b in zip(plus, minus)
        ]
        return [wilder(dx, n), plus, minus]
    atr = wilder(tr, n)
    if name == "ATR":
        return [atr]
    # Supertrend starts on the upper band. Carry bands until a close crosses.
    upper = lower = None
    rising = False
    out = []
    for i, a in enumerate(atr):
        if a is None:
            out.append(None)
            continue
        mid = (h[i] + l[i]) / 2
        u, d = mid + a * spec.params[1], mid - a * spec.params[1]
        if upper is None or u < upper or x[i - 1] > upper:
            upper = u
        if lower is None or d > lower or x[i - 1] < lower:
            lower = d
        rising = x[i] >= lower if rising else x[i] > upper
        out.append(lower if rising else upper)
    return [out]


def calculate(rows, studies):
    """Break at unresolved gaps. Volume-dependent lines never bridge unknown inputs."""
    start = 0
    for r in rows:
        r["values"] = [[] for _ in studies]
    for end in range(len(rows) + 1):
        if (
            end < len(rows)
            and rows[end]["state"] != "Incomplete"
            and not rows[end].get("breakBefore")
        ):
            continue
        if start < end:
            block = rows[start:end]
            computed = {}
            for j, s in enumerate(studies):
                if s not in computed:
                    computed[s] = list(zip(*lines(block, s)))
                for row, values in zip(block, computed[s]):
                    row["values"][j] = values
        start = end + int(end < len(rows) and rows[end]["state"] == "Incomplete")
    return rows


class DisplayStudy(Study):
    color: str = Field(pattern=r"^#[a-fA-F0-9]{6}$")
    visible: bool = True


class ChartStyle(Record):
    kind: Literal["Candlestick", "Bar", "Line", "Area"] = "Candlestick"
    interval: Interval = "1m"
    studies: tuple[DisplayStudy, ...] = Field((), max_length=32)
    volume: bool = False
    oi: bool = False
    zones: bool = True
    markers: bool = True
    signals: bool = True
    fast: bool = True
    slow: bool = True
    sizes: tuple[Annotated[float, Field(gt=0, le=10000)], ...] = Field(
        (), max_length=36
    )


class Preferences(Record):
    version: int = Field(ge=0)
    instrument: Text | None = None
    defaults: ChartStyle | None = None
    views: dict[Literal["Market", "Replay", "Backtest", "Paper"], ChartStyle] = Field(
        default_factory=dict
    )
    templates: dict[Text, tuple[DisplayStudy, ...]] = Field(
        default_factory=dict, max_length=100
    )

    @model_validator(mode="after")
    def templates_valid(self):
        if any(len(items) > 32 for items in self.templates.values()):
            raise ValueError("Too many indicators")
        return self
