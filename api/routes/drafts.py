"""Only typed, non-secret inputs can be stored. No execution requests."""

import json
from typing import Generic, Literal, TypeVar
from uuid import UUID

from fastapi import APIRouter
from pydantic import Field

from core.execution.charge_schedule import ProfileLibrary
from core.research.activities import Conflict
from core.security.store import security_store
from api.models.backtesting_workflow import BacktestConfigurations, SetupDates
from core.security.workspace import (
    BacktestValues,
    Fields,
    Location,
    ResearchChoices,
    ResultListView,
    Startup,
    change,
    read,
)

router = APIRouter(prefix="/api/workspace")
T = TypeVar("T")


class Update(Fields, Generic[T]):
    request: UUID
    version: int = Field(ge=0, strict=True)
    base: int = Field(0, ge=0, strict=True)
    values: T


def original(db):
    row = db.execute(
        "SELECT version,payload FROM inputs WHERE workspace='backtest'"
    ).fetchone()
    return (row[0], json.loads(row[1])) if row else (0, {})


def view(db, name):
    version, item = read(db, "workspace/" + name)
    base, baseline = original(db) if name == "backtest" else (0, {})
    has = item is not None and item.values is not None
    if has and item.base != base:
        raise Conflict("The original inputs changed. Review the saved configuration.")
    return {
        "version": version,
        "base": base,
        "saved": item.saved if has else None,
        "values": item.values if has else baseline,
    }


@router.get("/{name}")
def load(name: Literal["backtest", "wfa", "startup", "location", "charges", "backtest-plans", "backtest-setup", "backtest-results", "walk-forward-setup", "walk-forward-results"]):
    with security_store().transaction() as (db, _):
        return view(db, name)


def update(name, body):
    with security_store().transaction() as (db, now):
        base = original(db)[0] if name == "backtest" else 0
        if body.base != base:
            raise Conflict("The saved inputs have changed. Load the latest version.")
        change(
            db,
            "workspace/" + name,
            version=body.version,
            request=body.request,
            now=now,
            inputs=body.values,
            base=base,
        )
        return view(db, name)


@router.put("/backtest")
def backtest(body: Update[BacktestValues | None]):
    return update("backtest", body)


@router.put("/wfa")
def wfa(body: Update[ResearchChoices | None]):
    return update("wfa", body)


@router.put("/charges")
def charges(body: Update[ProfileLibrary]):
    with security_store().transaction() as (db, now):
        current = view(db, "charges")
        prior = ProfileLibrary.model_validate(
            current["values"] or {"profiles": []}
        ).profiles
        profiles = body.values.profiles
        if profiles[: len(prior)] != prior:
            raise Conflict("Keep existing versions and append a new profile.")
        change(
            db,
            "workspace/charges",
            version=body.version,
            request=body.request,
            now=now,
            inputs=body.values,
        )
        return view(db, "charges")


@router.put("/backtest-plans")
def backtest_plans(body: Update[BacktestConfigurations]):
    return update("backtest-plans", body)


@router.put("/backtest-setup")
def backtest_setup(body: Update[SetupDates | None]):
    return update("backtest-setup", body)


@router.put("/backtest-results")
def backtest_results(body: Update[ResultListView]):
    return update("backtest-results", body)


@router.put("/walk-forward-setup")
def walk_forward_setup(body: Update[SetupDates | None]):
    return update("walk-forward-setup", body)


@router.put("/walk-forward-results")
def walk_forward_results(body: Update[ResultListView]):
    return update("walk-forward-results", body)


@router.put("/startup")
def startup(body: Update[Startup]):
    return update("startup", body)


@router.put("/location")
def location(body: Update[Location]):
    return update("location", body)
