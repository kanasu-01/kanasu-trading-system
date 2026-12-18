"""Explicit Save on logout. Only the two existing, non-secret input forms."""

import json
from typing import Annotated, Literal

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from core.security.store import security_store
from core.market_data.indicators import Preferences

router = APIRouter(prefix="/api/inputs")
Workspace = Literal["backtest", "paper", "charts"]
Text = Annotated[str, Field(max_length=96, pattern=r"^[a-zA-Z0-9_+./: -]*$")]


class Inputs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int = Field(ge=0)
    selectedStrategy: Text
    selectedSymbol: Text
    selectedInstrument: str | None = Field(None, max_length=180)


class BacktestInputs(Inputs):
    selectedTimeframe: Text
    selectedTimezone: Text
    startValue: Text
    endValue: Text
    initialCapital: Text
    fastPeriod: Text
    slowPeriod: Text


@router.get("/{workspace}")
def saved(workspace: Workspace):
    with security_store().transaction() as (db, _):
        row = db.execute(
            "SELECT * FROM inputs WHERE workspace=?", (workspace,)
        ).fetchone()
        if row:
            return {"version": row["version"], "values": json.loads(row["payload"])}
        return {"version": 0, "values": {}}


def save(workspace, inputs):
    with security_store().transaction() as (db, _):
        current = db.execute(
            "SELECT version FROM inputs WHERE workspace=?", (workspace,)
        ).fetchone()
        if (current[0] if current else 0) != inputs.version:
            return JSONResponse(
                {
                    "code": "conflict",
                    "message": "Saved inputs changed elsewhere. Keep editing or load the latest saved inputs.",
                },
                409,
            )
        db.execute(
            "REPLACE INTO inputs VALUES(?,?,?)",
            (
                workspace,
                inputs.version + 1,
                inputs.model_dump_json(exclude={"version"},exclude_none=True),
            ),
        )
        return {"version": inputs.version + 1}


@router.put("/backtest")
def save_backtest(inputs: BacktestInputs):
    return save("backtest", inputs)


@router.put("/paper")
def save_paper(inputs: Inputs):
    return save("paper", inputs)


@router.put("/charts")
def save_charts(inputs: Preferences):
    return save("charts", inputs)
