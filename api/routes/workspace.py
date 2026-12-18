"""Explicit Save on logout. Preserve original saved inputs separately from unfinished drafts."""

import json
from typing import Literal

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import Field

from core.market_data.indicators import Preferences
from core.security.store import security_store
from core.security.workspace import BacktestValues, Inputs

router = APIRouter(prefix="/api/inputs")
Workspace = Literal["backtest", "paper", "charts"]


class BacktestInputs(BacktestValues):
    version: int = Field(ge=0)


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
        if workspace == "backtest":
            from core.research.activities import Conflict
            from core.security.workspace import read

            _, draft = read(db, "workspace/backtest")
            if draft and draft.values is not None:
                raise Conflict(
                    "Review the current draft before replacing saved inputs."
                )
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
                inputs.model_dump_json(exclude={"version"}, exclude_none=True),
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
