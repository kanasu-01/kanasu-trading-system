"""Start and reopen Walk-Forward for a named setup (user_spec/M10.md)."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Request

from api import stock_runs, walk_forward_application
from api.backtest_workflow import chosen_setup, setup_request
from api.models.backtesting_workflow import StartSetup
from api.routes.activities import Identity, describe, workers
from core.research.activities import Conflict, configuration

router = APIRouter(prefix="/api/walk-forward")


@router.post("/start", status_code=202)
def start(request: Request, body: StartSetup, request_id: Identity):
    service = workers(request)
    if len((setup := chosen_setup(body)).stocks) > 1:
        try:
            return stock_runs.start(service, request_id, body, setup, walk_forward=True)
        except ValueError as exc:
            raise Conflict(str(exc)) from exc
    key = str(request_id)
    inputs = body.model_dump(mode="json")
    if existing := service.store.existing(key):
        payload = configuration(existing)
        if payload.get("named_setup") != inputs or not payload.get("walk_forward"):
            raise Conflict("This request already belongs to another operation.")
        return describe(existing, service)
    try:
        resolved, market_version = setup_request(service, body)
        row = service.submit(
            key, resolved, named_setup=inputs, market_version=market_version, walk_forward=True
        )
        return describe(row, service)
    except ValueError as exc:
        raise Conflict(str(exc)) from exc


@router.get("/runs")
def runs(request: Request):
    return stock_runs.saved_runs(workers(request), True)


@router.get("/runs/{run}")
def table(request: Request, run: UUID):
    return stock_runs.walk_table(workers(request), run)


@router.get("/results")
def results(request: Request):
    store = workers(request).walk_forward
    return [walk_forward_application.list_row(item) for item in store.all()]


@router.get("/results/{key}")
def result(request: Request, key: UUID):
    return workers(request).walk_forward.load(str(key))


@router.get("/results/{key}/{window}/{part}")
def part(request: Request, key: UUID, window: int, part: Literal["in", "out"]):
    return walk_forward_application.part_result(
        workers(request).walk_forward, str(key), window, part
    )
