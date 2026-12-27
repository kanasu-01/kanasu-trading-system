"""Typed historical Backtest plans and saved configuration records."""

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import Field, model_validator

from api.models.backtest_models import BacktestRunRequest
from api.models.common_models import StrictApiModel
from core.market_data.reference import Index
from core.research.activities import encode
from core.strategies.library import Selection


class SetupDates(StrictApiModel):
    strategy: UUID | None = None
    setup: UUID | None = None
    version: int | None = Field(None, ge=1)
    first: date | None = None
    last: date | None = None


class StartSetup(SetupDates):
    strategy: UUID
    setup: UUID
    version: int = Field(ge=1)
    first: date
    last: date

    @model_validator(mode="after")
    def ordered(self):
        if self.first > self.last:
            raise ValueError("From date must be on or before To date.")
        return self


class Universe(StrictApiModel):
    index: Index | None = None
    group: str | None = Field(None, max_length=180)
    revision: int | None = Field(None, ge=1)
    exchange: Literal["NSE", "BSE"] | None = None
    segment: str | None = Field(None, max_length=32)

    @model_validator(mode="after")
    def exact(self):
        if sum(map(bool, (self.index, self.group, self.segment))) != 1 or (
            bool(self.group) != bool(self.revision)
            or bool(self.exchange) != bool(self.segment)
        ):
            raise ValueError("Choose historical membership, a saved group revision or a segment.")
        return self


class Plan(StrictApiModel):
    study: str = Field(min_length=1, max_length=180)
    universe: Universe | None = None
    tests: list[BacktestRunRequest] = Field(min_length=1, max_length=5000)

    @model_validator(mode="after")
    def valid(self):
        if any(not isinstance(test.strategy_params, Selection) for test in self.tests):
            raise ValueError("Choose exact saved strategy revisions.")
        if len({encode(test.model_dump(mode="json")) for test in self.tests}) != len(self.tests):
            raise ValueError("Choose each Backtest combination once.")
        if any(t.start.utcoffset() is None or t.end.utcoffset() is None for t in self.tests):
            raise ValueError("Supply exact exchange time boundaries.")
        return self


class Submission(StrictApiModel):
    plan: Plan
    preview: str = Field(pattern=r"^[a-f0-9]{64}$")
    selected: list[int] = Field(min_length=1, max_length=5000)


class SavedPlan(StrictApiModel):
    id: UUID
    name: str = Field(min_length=1, max_length=96, pattern=r"^\S.*$")
    description: str = Field("", max_length=1000)
    created: datetime
    updated: datetime
    plan: Plan


class BacktestConfigurations(StrictApiModel):
    plans: list[SavedPlan] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def distinct(self):
        if len({item.id for item in self.plans}) != len(self.plans):
            raise ValueError("Configuration identities must be unique.")
        return self


class SaveResultParameters(StrictApiModel):
    name: str = Field(min_length=1, max_length=96, pattern=r"^\S.*$")
    version: int | None = Field(None, ge=0)
