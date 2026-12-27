"""Versioned owner inputs. Mutations share the owner transaction and backup."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from core.execution.instructions import ExecutionSettings
from core.research.activities import Conflict

Identifier = Annotated[
    str, Field(min_length=1, max_length=180, pattern=r"^[\w./:+ -]+$")
]
Page = Literal[
    "/",
    "/backtest",
    "/wfa",
    "/paper",
    "/market",
    "/strategies",
    "/portfolio",
    "/account",
    "/settings",
    "/settings/system",
    "/settings/system/logs",
    "/control-panel",
    "/replay",
]


class Fields(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Startup(Fields):
    mode: Literal["default", "last", "custom"] = "default"
    page: Page = "/"

    @model_validator(mode="after")
    def valid(self):
        if self.mode != "custom" and self.page != "/":
            raise ValueError("Choose a page only for custom startup")
        return self


class ResultListView(Fields):
    """How the owner last arranged Past Results."""

    query: str = Field("", max_length=128)
    strategy: str = Field("", max_length=128)
    sort: Literal["name", "dates", "run", "trades", "drawdown", "profit"] = "run"
    down: bool = True
    page: int = Field(0, ge=0, le=100_000)


class Location(Fields):
    page: Page
    evidence: Identifier | None = None
    attempt: UUID | None = None

    @model_validator(mode="after")
    def valid(self):
        if (
            self.evidence
            and self.page not in ("/backtest", "/replay")
            or self.attempt
            and self.page != "/wfa"
        ):
            raise ValueError("Selection is not valid for this page")
        return self


class ResearchChoices(Fields):
    selections: dict[Identifier, list[Identifier]] = Field(
        default_factory=dict, max_length=500
    )
    query: str = Field("", max_length=128)

    @model_validator(mode="after")
    def distinct(self):
        ids = [x for trials in self.selections.values() for x in trials]
        if len(ids) > 5000 or len(set(ids)) != len(ids):
            raise ValueError("Check selected trials")
        return self


class Snapshot(Fields):
    values: dict | None
    saved: float = Field(ge=0)
    base: int = Field(ge=0)
    request: UUID


def read(db, key):
    row = db.execute(
        "SELECT version,payload FROM inputs WHERE workspace=?", (key,)
    ).fetchone()
    if row is None:
        return 0, None
    return row[0], Snapshot.model_validate_json(row[1])


def change(db, key, *, version, request, now, inputs, base=0):
    """A clear advances the version too, so a stale editor can't revive a draft."""
    current, old = read(db, key)
    values = (
        inputs.model_dump(mode="json", exclude_none=True)
        if inputs is not None
        else None
    )
    if old and old.request == request:
        if current == version + 1 and values == old.values and base == old.base:
            return current, old
        raise Conflict("This save has already been used. Check the latest saved work.")
    if version != current:
        raise Conflict(
            "Changed elsewhere. Keep editing or review the latest saved work."
        )
    item = Snapshot(values=values, saved=now, request=request, base=base)
    db.execute(
        "REPLACE INTO inputs VALUES(?,?,?)", (key, current + 1, item.model_dump_json())
    )
    return current + 1, item


def finish(db, key, *, version, request, now, base, finalize):
    """Validate and finalize only the requested draft in this same transaction."""
    current, item = read(db, key)
    if (
        item
        and item.request == request
        and item.values is None
        and current == version + 1
        and item.base == base
    ):
        return current
    if current != version or not item or item.values is None or item.base != base:
        raise Conflict("Review the changed draft and original revision before saving.")
    finalize(db, item.values)
    return change(
        db, key, version=version, request=request, now=now, inputs=None, base=base
    )[0]


Text = Annotated[str, Field(max_length=96, pattern=r"^[a-zA-Z0-9_+./: -]*$")]


class Selections(BaseModel):
    model_config = ConfigDict(extra="forbid")
    selectedStrategy: Text
    selectedSymbol: Text
    selectedInstrument: str | None = Field(None, max_length=180)


class Inputs(Selections):
    version: int = Field(ge=0)


class BacktestValues(Selections):
    execution: ExecutionSettings | None = Field(None, exclude_if=lambda v: v is None)
    overrides: dict[Identifier, Text] | None = Field(None, max_length=100)
    selectedTimeframe: Text
    selectedTimezone: Text
    startValue: Text
    endValue: Text
    initialCapital: Text
    fastPeriod: Text
    slowPeriod: Text
