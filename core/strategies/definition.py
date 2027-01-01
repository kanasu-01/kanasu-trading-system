"""Saved strategy inputs, resolution and readable review. No execution here."""

from datetime import datetime
from decimal import Decimal, DecimalException
from typing import Literal

from pydantic import Field, StrictInt, model_validator

from core.execution.instructions import Instruction, ProtectionTerms
from core.market_data.reference import Interval, Record, Rule, Text
from core.market_data.selection import related
from core.strategies.conditions import Expression
from core.strategies.policies import Moment, Protection, Restriction, Schedule, Size


class Parameter(Record):
    # Keep incomplete values as entered until validation or finalization.
    name: str = Field("", max_length=180)
    description: str = Field("", max_length=512)
    kind: str = Field("", max_length=32)
    default: str = Field("", max_length=180)
    minimum: str | Decimal | None = None
    maximum: str | Decimal | None = None
    step: str | Decimal | None = None
    choices: tuple[str, ...] = ()
    configurable: bool = True
    optimize: bool = False
    candidates: tuple[str, ...] = ()
    below: str = ""

    def parse(self, raw):
        if not self.name or not raw:
            raise ValueError("Complete the name and value of each parameter.")
        if self.kind == "Choice":
            if not all(self.choices) or raw not in self.choices:
                raise ValueError("Choose a permitted alternative.")
            return raw
        if self.kind == "Yes/No":
            if raw not in ("Yes", "No"):
                raise ValueError("Choose Yes or No.")
            return raw == "Yes"
        if self.kind == "Time":
            if len(raw) != 5:
                raise ValueError("Enter a time as HH:MM.")
            try:
                stamp = datetime.strptime(raw, "%H:%M")
            except ValueError as exc:
                raise ValueError("Enter a time as HH:MM.") from exc
            return stamp.hour * 60 + stamp.minute
        if self.kind not in ("Whole", "Percent", "Decimal"):
            raise ValueError("Check parameter type.")
        try:
            n, lo, hi, step = [
                Decimal(v) if v is not None else None
                for v in (raw, self.minimum, self.maximum, self.step)
            ]
            for value in (n, lo, hi, step):
                if value is not None and (
                    not value.is_finite()
                    or abs(value) > 10**15
                    or value.as_tuple().exponent < -10
                ):
                    raise ValueError("Check parameter precision.")
            if (
                lo is not None
                and n < lo
                or hi is not None
                and n > hi
                or step is not None
                and (step <= 0 or (n - (lo or 0)) % step)
                or self.kind == "Whole"
                and n % 1
            ):
                raise ValueError("Check the parameter range and increment.")
            return int(n) if self.kind == "Whole" else float(n)
        except DecimalException as exc:
            raise ValueError("Check numeric values and increments.") from exc


class Direction(Record):
    entryOrder: Instruction = Instruction()
    exitOrder: Instruction = Instruction()
    protectionOrder: ProtectionTerms = ProtectionTerms()
    entry: Expression
    exit: Expression
    repeat: bool = False
    sizes: tuple[Size, ...] = Field(min_length=1, max_length=64)
    protections: tuple[Protection, ...] = Field((), max_length=64)
    protectionEnabled: bool = Field(True, exclude_if=lambda enabled: enabled)

    @model_validator(mode="after")
    def valid(self):
        if self.entry.unit != "condition" or self.exit.unit != "condition":
            raise ValueError("Complete the entry and exit conditions.")
        if any(
            not row.when for rows in (self.sizes, self.protections) for row in rows[:-1]
        ):
            raise ValueError("Place the unconditional choice last.")
        if self.sizes[-1].when:
            raise ValueError("Choose a fallback size or Skip.")
        if self.protectionEnabled and not self.protections:
            raise ValueError("Add protection or explicitly disable linked protection.")
        if not self.protectionEnabled and self.protections:
            raise ValueError("Remove protection choices when linked protection is disabled.")
        if any(s.method == "Risk" for s in self.sizes) and (
            not self.protectionEnabled or any(not p.stop for p in self.protections)
        ):
            raise ValueError("Risk sizing requires an initial stop.")
        return self


class RuleLogic(Record):
    style: Literal["Intraday", "Positional"]
    long: Direction | None = None
    short: Direction | None = None
    schedules: tuple[Schedule, ...] = Field(min_length=1, max_length=64)
    cutoff: Moment | None = None
    leave: Moment | None = None
    cooldown: StrictInt = Field(0, ge=0, le=525600)
    stopCooldown: StrictInt = Field(0, ge=0, le=525600)
    maxMinutes: StrictInt | None = Field(None, gt=0)
    maxCandles: StrictInt | None = Field(None, gt=0)
    maxSessions: StrictInt | None = Field(None, gt=0)
    limits: tuple[Restriction, ...] = Field((), max_length=64)

    @model_validator(mode="after")
    def valid(self):
        if not (self.long or self.short):
            raise ValueError("Choose a direction.")
        if any(side and not side.protectionEnabled for side in (self.long, self.short)):
            if self.short or self.style != "Positional":
                raise ValueError("Disabling linked protection requires a positional long strategy.")
            if self.leave or self.maxMinutes or self.maxCandles or self.maxSessions:
                raise ValueError("Remove the session exit and holding limits for an exit-signal-only strategy.")
            if any(size.method not in ("Quantity", "Capital", "Skip") for size in self.long.sizes):
                raise ValueError(
                    "Choose fixed quantity or fixed money (Capital) for a strategy without linked protection."
                )
            if any(
                r.measure in ("Risk per trade", "Minimum reward/risk")
                or r.response in ("Close and suspend", "Terminate")
                for r in self.limits
            ):
                raise ValueError("Remove stop-dependent limits and limits that close positions.")
        if self.style == "Intraday" and (
            not self.cutoff or not self.leave
        ):
            raise ValueError(
                "Intraday requires an intraday interval, cutoff and session exit."
            )
        for side, buy in ((self.long, True), (self.short, False)):
            if side:
                side.entryOrder.check(buy)
                side.exitOrder.check(not buy)
                if self.style == "Intraday" and "GTC" in (
                    side.entryOrder.validity,
                    side.exitOrder.validity,
                    side.protectionOrder.validity,
                    side.protectionOrder.targetValidity,
                ):
                    raise ValueError("GTC requires a positional strategy.")
        if self.cutoff and self.leave and self.cutoff.basis == self.leave.basis:
            sign = -1 if self.leave.basis == "Before close" else 1
            if sign * (self.leave.minutes - self.cutoff.minutes) <= 0:
                raise ValueError("Cutoff must precede the exit.")
        if any(not s.when for s in self.schedules[:-1]):
            raise ValueError("Put the fallback schedule last.")
        return self

    def inspect(self, evaluation):
        readings = {}
        entries = {}
        for label, side in (("Long", self.long), ("Short", self.short)):
            if side:
                for kind, rule in (("entry", side.entry), ("exit", side.exit)):
                    reading = evaluation.read(rule)
                    readings[label + " " + kind] = {
                        "result": reading.result,
                        "inputs": reading.inputs,
                        "rule": rule.describe(),
                    }
                    if kind == "entry":
                        entries[label] = reading.result
        selected = [label for label, value in entries.items() if value]
        direction = (
            "Unavailable"
            if None in entries.values()
            else "Conflict"
            if len(selected) > 1
            else selected[0]
            if selected
            else "None"
        )
        return {"direction": direction, "conditions": readings}

    def review(self):
        history = 1

        def text(expr):
            nonlocal history
            history = max(history, expr.history)
            return expr.describe()

        def when(row):
            return "if " + text(row.when) if row.when else "unconditional"

        def moment(m):
            return (
                f"{m.minutes // 60:02}:{m.minutes % 60:02} IST"
                if m.basis == "IST"
                else f"{m.minutes} minutes {m.basis.lower()}"
            )

        lines = self.market_summary()
        for name, side in (("Long", self.long), ("Short", self.short)):
            if side is None:
                continue
            lines.extend(
                [
                    f"{name} entry {text(side.entry)}",
                    f"{name} exit {text(side.exit)}",
                    "Next eligible candle" if side.repeat else "Require a fresh signal",
                ]
            )
            terms = side.protectionOrder
            lines.extend(
                [
                    f"{'Buy' if name == 'Long' else 'Sell'} entry · {side.entryOrder.describe()}",
                    f"{'Sell' if name == 'Long' else 'Buy'} exit · {side.exitOrder.describe()}",
                    f"Linked stop {terms.kind} · {terms.validity} · {terms.offset} ticks beyond trigger · Target limit {terms.targetValidity} where enabled"
                    if side.protectionEnabled else "Linked protection disabled",
                ]
            )
            for i, row in enumerate(side.protections, 1):
                levels = [
                    f"{label} {v.basis} {text(v.amount)}" if v else label + " disabled"
                    for label, v in (("Stop", row.stop), ("Target", row.target))
                ]
                lines.append(f"Protection {i} · {', '.join(levels)} · {when(row)}")
                for adjustment in row.adjustments:
                    lines.append(
                        f"Adjust stop · {adjustment.basis} {text(adjustment.amount)} after {adjustment.activation} favourable points · {when(adjustment)}"
                    )
            for i, row in enumerate(side.sizes, 1):
                lines.append(
                    f"Size {i} · {row.method} {row.amount or ''} · {when(row)}"
                )
        for i, row in enumerate(self.schedules, 1):
            windows = ", ".join(
                f"{moment(w.start)} to {moment(w.end)}" for w in row.windows
            )
            days = ", ".join(
                ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"][d]
                for d in row.weekdays
            )
            lines.append(
                f"Schedule {i} · {days} · {row.expiry} expiry filter · {windows} · {when(row)}"
            )
        for label, t in (("Cutoff", self.cutoff), ("Session exit", self.leave)):
            if t:
                lines.append(label + " · " + moment(t))
        lines.append(
            f"Wait {self.cooldown} minutes after exit, {self.stopCooldown} after a stop"
        )
        for label, limit in (
            ("minutes", self.maxMinutes),
            ("completed candles", self.maxCandles),
            ("trading sessions", self.maxSessions),
        ):
            if limit:
                lines.append(f"Maximum holding · {limit} {label}")
        for row in self.limits:
            activation = f" after {row.activation}" if row.activation else ""
            lines.append(
                f"{row.measure} · {row.threshold} {row.unit}{activation} · {row.response} · {when(row)}"
            )
        return {"summary": lines, "history": history}


class Rules(RuleLogic):
    signal: Text
    execution: Text | None = None
    rule: Rule | None = None
    interval: Interval

    @model_validator(mode="after")
    def bound(self):
        if bool(self.execution) == bool(self.rule):
            raise ValueError("Choose an execution instrument or a contract rule.")
        if self.style == "Intraday" and self.interval == "1d":
            raise ValueError("Intraday requires an intraday interval, cutoff and session exit.")
        return self

    def check_roles(self, book):
        if not book:
            raise ValueError("Verify market reference records before saving.")
        items = {r.id: r for r in book.listings}
        signal = items.get(self.signal)
        if not signal:
            raise ValueError("Choose a listed signal instrument.")
        if self.rule:
            if (
                signal.kind == "Option"
                or self.rule.underlying != (signal.underlying or signal.id)
                or signal.kind == "Future"
                and self.rule.kind != "Option"
            ):
                raise ValueError("Check the underlying and contract type.")
        elif self.execution not in items or not related(signal, items[self.execution]):
            raise ValueError("Choose a related instrument. An index is observation-only.")

    def instruments(self, book, at):
        signal = book.listing(self.signal, at)
        actual = (
            book.resolve(self.rule, at)[0]
            if self.rule
            else book.listing(self.execution, at)
        )
        if not related(signal, actual):
            raise ValueError("Incompatible instrument roles.")
        return signal, actual

    def market_summary(self):
        trade = self.execution
        if self.rule:
            r = self.rule
            trade = " ".join(str(v) for v in (
                r.underlying, r.kind, r.side, r.date_of_expiry or r.expiry,
                r.steps, (r.strike or r.money) if r.side else None, r.timing,
            ) if v)
        return [f"{self.style} · {self.interval} · Observe {self.signal}", f"Trade {trade}"]


class ContractRule(Rule):
    underlying: None = None


ExecutionMode = Literal["Same instrument", "Separate instrument", "Contract rule"]


class ReusableRules(RuleLogic):
    execution_mode: ExecutionMode
    rule: ContractRule | None = None

    @model_validator(mode="after")
    def relationship(self):
        if bool(self.rule) != (self.execution_mode == "Contract rule"):
            raise ValueError("Choose the execution relationship and applicable contract rule.")
        return self

    def market_summary(self):
        return [f"{self.style} · {self.execution_mode}", "The named setup supplies market and timeframe."]


def allowed_fields():
    schema = Rules.model_json_schema()
    return {
        "parameter",
        *schema["properties"],
        *(k for t in schema["$defs"].values() for k in t.get("properties", {})),
    }


FIELDS = allowed_fields()


def substitute(tree, values=None, depth=0, kinds=None, field="", parent=None):
    if depth > 48:
        raise ValueError("Simplify nested rules.")
    if isinstance(tree, dict):
        if tree.keys() - FIELDS:
            raise ValueError("Unexpected strategy field.")
        if "parameter" in tree:
            key = tree["parameter"]
            if len(tree) != 1 or not isinstance(key, str):
                raise ValueError("Invalid parameter reference.")
            if values is not None:
                if key not in values:
                    raise ValueError("Missing named parameter.")
                kind = kinds[key]
                if field in (
                    "offset",
                    "length",
                    "maxCandles",
                    "maxSessions",
                    "maxMinutes",
                    "cooldown",
                    "stopCooldown",
                    "steps",
                    "output",
                ):
                    valid = kind == "Whole"
                elif field == "minutes":
                    valid = kind == (
                        "Time" if parent.get("basis") == "IST" else "Whole"
                    )
                elif field == "repeat":
                    valid = kind == "Yes/No"
                elif field == "params":
                    valid = kind in ("Whole", "Decimal")
                elif field in (
                    "amount",
                    "threshold",
                    "value",
                    "strike",
                    "activation",
                    "trigger",
                    "limit",
                ):
                    valid = kind in ("Whole", "Decimal", "Percent")
                else:
                    valid = kind == "Choice"
                if not valid:
                    raise ValueError(f"Parameter {key} has the wrong type for {field}.")
                return values[key]
        return {
            k: substitute(v, values, depth + 1, kinds, k, tree) for k, v in tree.items()
        }
    if isinstance(tree, list):
        return [substitute(v, values, depth + 1, kinds, field, parent) for v in tree]
    if isinstance(tree, str) and len(tree) > 180:
        raise ValueError("Strategy value too long.")
    return tree


class Draft(Record):
    name: str = Field("", max_length=180)
    description: str = Field("", max_length=2000)
    category: str = Field("Unclassified", max_length=96)
    rules: dict = Field(default_factory=dict)
    parameters: tuple[Parameter, ...] = Field((), max_length=100)
    execution_mode: ExecutionMode | None = Field(None, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def safe(self):
        substitute(self.rules)
        return self

    def resolve(self, selected=None, overrides=None):
        if not self.name:
            raise ValueError("Enter a strategy name.")
        params = {p.name: p for p in self.parameters}
        if len(params) != len(self.parameters):
            raise ValueError("Use unique parameter names.")
        if selected is not None and selected.keys() != params.keys():
            raise ValueError("Incompatible parameter set.")
        if overrides and any(
            k not in params or not params[k].configurable for k in overrides
        ):
            raise ValueError("Only configurable parameters may be overridden.")
        for p in self.parameters:
            p.parse(p.default)
            for v in p.candidates:
                p.parse(v)
            if (
                p.optimize
                and not p.candidates
                and p.kind not in ("Whole", "Decimal", "Percent")
            ):
                raise ValueError("List the permitted alternatives for this value.")
            if p.optimize and (
                not p.configurable
                or not p.candidates
                and (p.minimum is None or p.maximum is None or not p.step)
            ):
                raise ValueError(
                    "Provide configurable alternatives or a range and increment."
                )
        effective = (
            {k: p.default for k, p in params.items()}
            if selected is None
            else dict(selected)
        )
        effective.update(overrides or {})
        parsed = {k: p.parse(effective[k]) for k, p in params.items()}
        for k, p in params.items():
            if p.below and (
                p.below not in params
                or p.kind not in ("Whole", "Decimal", "Percent", "Time")
                or params[p.below].kind != p.kind
                or parsed[k] >= parsed[p.below]
            ):
                raise ValueError(
                    f"{k} must be less than {p.below} with matching types."
                )
        rules = substitute(self.rules, parsed, kinds={k: p.kind for k, p in params.items()})
        if self.execution_mode:
            return ReusableRules.model_validate(rules | {"execution_mode": self.execution_mode}), effective
        return Rules.model_validate(rules), effective

    def alternatives(self):
        from itertools import product
        from math import prod

        options = {}
        for p in self.parameters:
            if not p.optimize:
                continue
            if p.candidates:
                options[p.name] = tuple(dict.fromkeys(p.candidates))
            else:
                low, high, step = map(Decimal, (p.minimum, p.maximum, p.step))
                size = int((high - low) // step) + 1
                if size > 4096:
                    raise ValueError(
                        "Narrow the range to preview up to 4096 combinations."
                    )
                options[p.name] = [str(low + i * step) for i in range(size)]
        if not options:
            return None
        count = prod(map(len, options.values()))
        if count > 4096:
            return {"total": count, "excluded": None, "examples": []}
        examples = []
        excluded = 0
        for values in product(*options.values()):
            candidate = dict(zip(options, values))
            try:
                self.resolve(overrides=candidate)
            except ValueError:
                excluded += 1
                if len(examples) < 10:
                    examples.append(candidate)
        return {"total": count, "excluded": excluded, "examples": examples}

    def logic(self):
        return self.model_dump(mode="json", include={"rules", "parameters", "execution_mode"})
