"""Paper Trading switches and view. These replace Start for qualified Study results."""

from datetime import date as Day
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from api.paper_chart import chart
from api.paper_view import view
from api.practice_service import practice_of
from core.research.activities import Conflict

router = APIRouter()


class Switch(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    on: bool


class StockLimit(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    stocks: int = Field(ge=1, le=600)


class StartMoney(BaseModel):
    model_config = ConfigDict(extra="forbid")
    amount: float = Field(gt=0, le=10**12, allow_inf_nan=False)


class Practice(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["start", "pause", "continue", "next", "stop"]
    setup: UUID | None = None
    date: Day | None = None
    speed: float = 1
    money: float = Field(default=100000, gt=0, le=10**12, allow_inf_nan=False)


def paper(request: Request):
    service = getattr(request.app.state, "paper", None)
    if service is None:
        raise Conflict("Paper Trading is not running. Check System & Services.")
    return service


@router.get("/view")
def read(request: Request):
    return view(paper(request))


@router.post("/start-money")
def start_money(request: Request, body: StartMoney):
    paper(request).set_start(body.amount)
    return view(paper(request))


@router.post("/switch")
def switch(request: Request, body: Switch):
    paper(request).switch_all(body.on)
    return view(paper(request))


@router.post("/setups/{setup}/switch")
def switch_setup(request: Request, setup: UUID, body: Switch):
    paper(request).switch_setup(str(setup), body.on)
    return view(paper(request))


@router.post("/setups/{setup}/limit")
def stock_limit(request: Request, setup: UUID, body: StockLimit):
    paper(request).set_limit(str(setup), body.stocks)
    return view(paper(request))


@router.post("/setups/{setup}/sell")
def sell(request: Request, setup: UUID):
    paper(request).sell_now(str(setup))
    return view(paper(request))


@router.get("/chart")
def price_chart(request: Request, setup: UUID, back: int = 0, stock: str = ""):
    # A setup with several stocks draws one of them.
    key = f"{setup}~{stock}" if stock else str(setup)
    return chart(paper(request), key, back=back)


# Practice has its own addresses, so a request for it can never reach the real account.


@router.get("/practice/view")
def read_practice(request: Request):
    return view(practice_of(request.app))


@router.get("/practice/chart")
def practice_chart(request: Request, setup: UUID, back: int = 0):
    return chart(practice_of(request.app), str(setup), live=False, back=back)


@router.post("/practice")
def practice(request: Request, body: Practice):
    service = practice_of(request.app)
    command = body.model_dump()
    command["setup"] = body.setup and str(body.setup)
    service.practice(**command)
    return view(service)
