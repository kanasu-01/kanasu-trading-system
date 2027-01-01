"""One Start that tests every stock of a named setup, and the table of the results."""

import logging
from datetime import datetime
from math import fsum
from statistics import median
from uuid import UUID, uuid5

from fastapi import APIRouter, Request

from api import backtest_application as backtests
from api.backtest_workflow import setup_request
from api.models.common_models import StrictApiModel
from api.routes.activities import workers
from core.market_data import nse_lists
from core.market_data.reference import IST
from core.research.activities import Conflict, configuration

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/backtesting")


# ------------------------------------------------------------- choosing stocks

def listed_stock(row, dates):
    listed = dates.get(row.symbol)
    return dict(instrument=row.id, symbol=row.symbol, listed=listed and listed.isoformat())


def equities(book):
    return [i for i in book.listings if i.exchange == "NSE" and i.kind == "Equity"]


def catalogue(service):
    book, _ = service.market.current()
    if not book:
        raise Conflict("Load verified historical market records in Market Data.")
    return book


@router.get("/stocks/nifty50")
def nifty_50(request: Request):
    """NSE's current NIFTY 50, matched to Kanasu's instruments, with the date it was read."""
    book = catalogue(workers(request))
    members, dates = nse_lists.nifty_50(), nse_lists.listing_dates()
    by_symbol = {}
    for row in equities(book):
        by_symbol.setdefault(row.symbol, []).append(row)
    stocks, missing = [], []
    for symbol, isin in members:
        rows = by_symbol.get(symbol, [])
        rows = [r for r in rows if r.isin == isin] or [r for r in rows if not r.isin]
        if len(rows) == 1:
            stocks.append(listed_stock(rows[0], dates))
        else:
            missing.append(symbol)
    if not stocks:
        raise Conflict("Update the instrument list in Market Data.")
    return dict(date=datetime.now(IST).date().isoformat(), stocks=stocks, missing=missing)


class Chosen(StrictApiModel):
    instruments: list[str]


@router.post("/stocks/listed")
def listed(request: Request, body: Chosen):
    """Listing dates for stocks picked by hand."""
    known = {row.id: row for row in equities(catalogue(workers(request)))}
    if not body.instruments or any(i not in known for i in body.instruments):
        raise Conflict("Choose NSE stocks from the instrument list.")
    dates = nse_lists.listing_dates()
    return [listed_stock(known[i], dates) for i in body.instruments]


# ---------------------------------------------------------------- one Start

def start(service, request_id, body, setup, *, walk_forward=False):
    """Queue one Backtest or Walk-Forward per stock. Repeating the same Start adds nothing."""
    run, inputs = str(request_id), body.model_dump(mode="json")
    existing = service.store.group(run)
    if existing:
        first_saved = configuration(existing[0])
        if (first_saved.get("named_setup") != inputs
                or bool(first_saved.get("walk_forward")) != walk_forward):
            raise Conflict("This request already belongs to another operation.")
        return reply(run, existing[0]["id"])
    current = service.market.current()
    ready, skipped = [], []
    for stock in setup.stocks:
        try:
            request, version = setup_request(
                service, body, instrument=stock.instrument, current=current
            )
            ready.append((stock, request, version))
        except (Conflict, ValueError) as exc:
            skipped.append(dict(instrument=stock.instrument, symbol=stock.symbol, reason=str(exc)))
    if not ready:
        raise Conflict(skipped[0]["reason"])
    software = backtests.GitSoftwareIdentityProvider().resolve()
    first = None
    for order, (stock, request, version) in enumerate(ready):
        key = str(uuid5(request_id, stock.instrument))
        first = first or key
        service.submit(
            key, request, named_setup=inputs, market_version=version, software=software,
            walk_forward=walk_forward,
            group=dict(
                id=run, order=order, name=setup.name, instrument=stock.instrument,
                symbol=stock.symbol, listed=stock.listed and stock.listed.isoformat(),
                stock_list=setup.stock_list,
                list_date=setup.list_date and setup.list_date.isoformat(),
                skipped=skipped,
            ),
        )
    return reply(run, first)


def reply(run, activity):
    return dict(activity=activity, run=run)


# ------------------------------------------------------------------ results

ACTIVE_STATES = ("queued", "preparing", "running", "finalizing", "stopping")


def heading(rows):
    payload = configuration(rows[0])
    group, inputs = payload["group"], payload["named_setup"]
    states = [row["state"] for row in rows]
    waiting = sum(state in ACTIVE_STATES for state in states)
    # A Walk-Forward result is kept under the identity of its activity.
    walked = bool(payload.get("walk_forward"))
    results = [
        row["id"] if walked else row["evidence"]
        for row in rows
        if (row["state"] == "completed" if walked else row["evidence"])
    ]
    return dict(
        id=group["id"], name=group["name"], stock_list=group["stock_list"],
        list_date=group["list_date"], first=inputs["first"], last=inputs["last"],
        started=rows[0]["created"], stocks=len(rows) + len(group["skipped"]),
        finished=len(rows) - waiting + len(group["skipped"]),
        done=states.count("completed"),
        waiting=waiting,
        failed=sum(state in ("failed", "interrupted") for state in states) + len(group["skipped"]),
        stopped=states.count("cancelled"),
        results=results,
    )


def saved_runs(service, walk_forward):
    """The Backtest runs or the Walk-Forward runs, newest first."""
    groups = (service.store.group(run) for run in service.store.groups(limit=-1))
    return [
        heading(rows) for rows in groups
        if bool(configuration(rows[0]).get("walk_forward")) == walk_forward
    ]


def run_rows(service, run, walk_forward):
    rows = service.store.group(str(run))
    if not rows or bool(configuration(rows[0]).get("walk_forward")) != walk_forward:
        raise Conflict("Choose a saved run.")
    return rows


def with_skipped(rows, stocks):
    return stocks + [
        dict(instrument=s["instrument"], symbol=s["symbol"], state="not tested",
             activity=None, evidence=None, reason=s["reason"], figures=None)
        for s in configuration(rows[0])["group"]["skipped"]
    ]


def stock_item(row, group):
    return dict(
        instrument=group["instrument"], symbol=group["symbol"], state=row["state"],
        activity=row["id"], evidence=row["evidence"], reason=row["reason"], figures=None,
    )


def walk_figures(result):
    """One stock's row, from its saved Walk-Forward."""
    windows = result["windows"]
    kept = (
        "combined_return_pct", "average_return_pct", "efficiency_pct", "worst_part_drawdown_pct",
        "profitable_parts", "windows", "not_checked", "trades",
    )
    return {name: result["figures"][name] for name in kept} | dict(
        first=windows[0]["in_sample"]["first"][:10],
        last=windows[-1]["out_sample"]["last"][:10],
        incomplete_candles=bool((result.get("coverage") or {}).get("gaps")),
    )


def walk_table(service, run):
    rows = run_rows(service, run, True)
    stocks = []
    for row in rows:
        item = stock_item(row, configuration(row)["group"])
        # A Walk-Forward result is kept under the same identity as its activity.
        if row["state"] == "completed":
            try:
                item["figures"] = walk_figures(service.walk_forward.load(row["id"]))
                item["evidence"] = row["id"]
            except Exception:
                logger.exception("A saved Walk-Forward of a stock could not be opened")
                item["reason"] = "The saved result could not be verified."
        stocks.append(item)
    stocks = with_skipped(rows, stocks)
    tested = [s["figures"] for s in stocks if s["figures"]]
    returns = [f["combined_return_pct"] for f in tested]
    totals = dict(
        tested=len(tested),
        in_profit=sum(value > 0 for value in returns),
        trades=sum(f["trades"] for f in tested),
        average_return_pct=fsum(returns) / len(returns) if returns else None,
        median_return_pct=median(returns) if returns else None,
        windows=sum(f["windows"] for f in tested),
        profitable_windows=sum(f["profitable_parts"] for f in tested),
    )
    return heading(rows) | dict(rows=stocks, totals=totals)


@router.get("/runs")
def runs(request: Request):
    return saved_runs(workers(request), False)


@router.get("/runs/{run}")
def table(request: Request, run: UUID):
    service = workers(request)
    rows = run_rows(service, run, False)
    stocks, returns = [], []
    for row in rows:
        payload = configuration(row)
        item = stock_item(row, payload["group"])
        if row["evidence"]:
            try:
                figures = dict(backtests.stock_figures(row["evidence"]))
                trade_returns = figures.pop("returns")
                returns.extend(trade_returns)
                figures["average_return_pct"] = (
                    fsum(trade_returns) / len(trade_returns) if trade_returns else None
                )
                item["figures"] = figures
            except Exception:
                logger.exception("A saved result of a stock could not be verified")
                item["reason"] = "The saved result could not be verified."
        stocks.append(item)
    stocks = with_skipped(rows, stocks)
    tested = [s["figures"] for s in stocks if s["figures"]]
    totals = dict(
        tested=len(tested),
        in_profit=sum(f["profit"] > 0 for f in tested),
        trades=len(returns),
        average_return_pct=fsum(returns) / len(returns) if returns else None,
        median_return_pct=median(returns) if returns else None,
    )
    return heading(rows) | dict(rows=stocks, totals=totals)


@router.post("/runs/{run}/stop")
def stop(request: Request, run: UUID):
    """End the remaining tests. Finished ones are kept."""
    store = workers(request).store
    rows = store.group(str(run))
    if not rows:
        raise Conflict("Choose a saved run.")
    # Waiting tests first, so the queue does not move on while the running one stops.
    for row in sorted(rows, key=lambda r: r["state"] != "queued"):
        if row["state"] in ACTIVE_STATES:
            store.cancel(row["id"])
    return heading(store.group(str(run)))
