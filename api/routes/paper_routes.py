"""Paper Trading switches and view. These replace Start for qualified Study results."""

from uuid import UUID

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from api.paper_view import view
from core.research.activities import Conflict

router = APIRouter()


class Switch(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    on: bool


class StartMoney(BaseModel):
    model_config = ConfigDict(extra="forbid")
    amount: float = Field(gt=0, le=10**12, allow_inf_nan=False)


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


@router.post("/setups/{setup}/sell")
def sell(request: Request, setup: UUID):
    paper(request).sell_now(str(setup))
    return view(paper(request))
