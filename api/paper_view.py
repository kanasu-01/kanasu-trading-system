"""What the Paper Trading screen shows. Reading it changes nothing."""

from datetime import timedelta

from core.market_data.reference import IST
from core.paper_trading.setup_runner import when

OLD = timedelta(seconds=60)

ASSUMPTIONS = (
    "Simulated money and orders. No real order is placed.",
    "Profit is before fees. Brokerage, taxes and other charges are not applied.",
    "Orders fill in full at the last traded price, with the setup's slippage against you.",
    "Where lot size or price step is not verified, 1 share and ₹0.01 are used.",
    "A weekday without a calendar entry is treated as open from 9:15 to 15:30.",
    "Splits, bonuses and dividends are not handled. Use Sell now before one.",
)

PRACTICE_ASSUMPTIONS = [
    "Practice plays saved candles of past days. Nothing comes from the broker.",
    "Inside each saved candle the price moves open, low, high, then close. "
    "If a stop and a target are both inside one candle, the stop is taken first.",
    "In Practice, a past weekday with nothing saved is treated as a market holiday.",
    "Practice plays one setup at a time, one whole candle after another, into later saved days.",
]


def view(service):
    with service.lock:
        now = service.clock()
        control = service.control.read()
        account = service.account
        states = service.portfolio.saved_states() if account.opened else {}
        setups = rows(service, control, states, now)
        result = dict(
            now=now.isoformat(),
            on=control["all"],
            account=money(service, setups, now),
            connection=connection(service, now),
            setups=setups,
            orders=orders(account),
            trades=trades(account),
            days=days(service, account),
            assumptions=list(ASSUMPTIONS),
        )
        if hasattr(service, "practice_state"):
            result["practice"] = service.practice_state()
            result["assumptions"] += PRACTICE_ASSUMPTIONS
        return result


def connection(service, now):
    """Market closed, Login needed, Data interrupted or No prices received, when it applies."""
    loaded = service.portfolio.ordered()
    if not loaded:
        return None
    if not service.market_open(now):
        return "Market closed"
    if service.since is None:
        return service.feed_problem or "Connecting to live prices."
    if service.heard is None or now - service.heard > OLD:
        return "No prices received"
    return None


def quote(service, key, instrument, state, now):
    """The last price of a setup, when it was seen and whether it is old."""
    if instrument in service.prices:
        price, at = service.prices[instrument]
    else:
        runner = service.portfolio.runners.get(key)
        price = runner.mark if runner else state.get("mark")
        at = runner.marked_at if runner else when(state.get("marked_at"))
    return price, at, at is None or now - at > OLD


def position(service, key, holding, state):
    runner = service.portfolio.runners.get(key)
    saved = state.get("position") or {}
    held = runner.position if runner else None
    orders_ = runner.book.active if runner else {}
    stop, target = orders_.get("Stop"), orders_.get("Target")
    return dict(
        quantity=holding.quantity,
        entry_price=held.entry_price if held else saved.get("entry_price"),
        entry_time=held.entry_time.isoformat() if held else saved.get("entry_time"),
        stop=float(stop.terms.trigger) if stop and stop.terms.trigger else None,
        target=float(target.terms.limit) if target and target.terms.limit else None,
    )


def rows(service, control, states, now):
    library = {entry["id"]: entry for entry in service.library()}
    account = service.account
    holdings = account.holdings() if account.opened else {}
    # A setup that was edited away or archived stays listed while it holds shares.
    for key, state in states.items():
        if key not in library:
            spec = state["spec"]
            library[key] = dict(
                id=key, strategy=None, strategy_name="", name=spec["name"], version=None,
                instrument=spec["instrument"], symbol=spec["symbol"],
                interval=spec["market"]["interval"], candle=spec["market"]["interval"],
                capital=spec["capital"], stoploss=True, intraday=False,
            )
    result = []
    for key, entry in library.items():
        runner = service.portfolio.runners.get(key)
        state = states.get(key, {})
        holding = holdings.get(key)
        on = key in control["on"]
        price, at, old = quote(service, key, entry["instrument"], state, now)
        profit = account.realized(key) if account.opened else 0.0
        if holding and price:
            profit += (price - holding.entry_price) * holding.quantity
        status, reason = describe(service, control, key, runner, holding, now)
        pinned = (runner and runner.spec["binding"]["selection"]["setup_revision"]) or None
        if on and pinned and entry["version"] and pinned != control["on"][key]["version"]:
            reason = (reason + " The edited setup starts after this position closes.").strip()
        elif on and entry["version"] and control["on"][key]["version"] != entry["version"]:
            reason = (reason + " Turn off and on to use the edited setup.").strip()
        result.append(dict(
            entry,
            on=on,
            selling=key in control["sell"],
            status=status,
            reason=reason,
            price=price,
            price_at=at.isoformat() if at else None,
            price_old=bool(price) and old,
            position=position(service, key, holding, state) if holding else None,
            profit=profit,
        ))
    return sorted(result, key=lambda r: (not r["on"], r["name"].lower(), r["id"]))


def describe(service, control, key, runner, holding, now):
    """(status, reason). Status is Off, Holding, Waiting to buy, Trading or Not traded."""
    on = key in control["on"]
    account = service.account
    status = "Holding" if holding else "Off"
    if key in control["sell"]:
        return status, "Selling at the next live price."
    if not on:
        return status, "Switched off. Its stop and exit rules stay active." if holding else ""
    if not control["all"]:
        return status, "Paper Trading is switched off."
    status = "Holding" if holding else "Not traded"
    if not account.opened:
        return status, account.problem or "Set the starting money once."
    if account.problem:
        return status, account.problem
    if key in service.failed:
        return status, service.failed[key][0]
    if not runner:
        return status, "Preparing earlier candles."
    instrument = runner.spec["instrument"]
    if not service.market_open(now, instrument):
        return status, "Market closed"
    if service.since is None:
        return status, service.feed_problem or "Connecting to live prices."
    seen = service.prices.get(instrument)
    if not seen or now - seen[1] > OLD:
        return status, "No prices received"
    if holding:
        return status, ""
    return ("Waiting to buy" if runner.waiting_entry else "Trading"), ""


def money(service, setups, now):
    account = service.account
    if not account.opened:
        return dict(opened=False, problem=account.problem)
    today = now.astimezone(IST).date()
    reserved, unsettled = account.reserved(), account.unsettled(today)
    total = service.portfolio.total_value()
    start = service.portfolio.day
    return dict(
        opened=True,
        problem=account.problem,
        starting=account.capital,
        cash=account.cash,
        unsettled=unsettled,
        reserved=reserved,
        available=account.cash - reserved - unsettled,
        total=total,
        today=total - start["value"] if start["date"] == today.isoformat() else 0.0,
        old=any(s["position"] and s["price_old"] for s in setups),
    )


def names(account):
    return {o["setup"]: (o["setup_name"], o["symbol"]) for o in account.history.orders}


def orders(account):
    """The latest state of every order, newest first."""
    if not account.opened:
        return []
    latest = {}
    for event in account.history.orders:
        latest[event["order"]] = event
    fields = (
        "order", "at", "setup", "setup_name", "symbol", "side", "purpose", "kind",
        "status", "reason",
    )
    return [
        dict(
            {k: event.get(k) for k in fields},
            quantity=event.get("quantity"),
            price=event.get("price"),
            limit=event.get("limit"),
            trigger=event.get("trigger"),
        )
        for event in list(latest.values())[::-1][:200]
    ]


def why_sold(order, event):
    """Why a position was sold, in the owner's words."""
    purpose = order.get("purpose")
    if purpose == "Stop" or event == "STOP_EXIT":
        return "Stop-loss"
    if purpose == "Target" or event == "TARGET_EXIT":
        return "Target"
    if purpose == "Exit":
        return "Signal"
    reason = order.get("reason") or ""
    return "Session exit" if reason == "Scheduled square-off" else reason or None


def trades(account):
    """One row for each buy, with its sale when it has one, newest first."""
    if not account.opened:
        return []
    known, rows_ = names(account), {}
    placed = {event["order"]: event for event in account.history.orders}
    for entry in account.history.entries:
        fill = entry.fill
        if not fill:
            continue
        key = entry.allocation.trade_id
        name, symbol = known.get(entry.allocation.setup, ("Setup", ""))
        row = rows_.setdefault(key, dict(
            id=key, setup=entry.allocation.setup, setup_name=name, symbol=symbol,
            quantity=0, bought_at=None, buy_price=None, sold_at=None, sell_price=None,
            exit=None, reason=None, profit=None,
        ))
        if fill.event == "BUY":
            row.update(quantity=fill.quantity, bought_at=entry.timestamp.isoformat(),
                       buy_price=fill.price)
        else:
            row.update(sold_at=entry.timestamp.isoformat(), sell_price=fill.price,
                       exit=fill.event, profit=(row["profit"] or 0) + fill.net_pnl,
                       reason=why_sold(placed.get(entry.order_id, {}), fill.event))
    return list(rows_.values())[::-1][:200]


def days(service, account):
    """Each day's switch changes, breaks, orders and trades, newest first."""
    items = [(note["at"], note["text"]) for note in service.control.journal()]
    if account.opened:
        for event in account.history.orders:
            if event["status"] not in ("Accepted", "Rejected", "Cancelled", "Expired", "Filled"):
                continue
            text = (
                f"{event['setup_name']} ({event['symbol']}): {event['side']} order "
                f"{event['status'].lower()}"
            )
            if event["status"] == "Filled":
                text += f", {event['filled']} at ₹{event['price']:,.2f}"
            elif event["status"] != "Accepted" and event.get("reason"):
                text += f". {event['reason']}"
            items.append((event["at"], text + "."))
    result = {}
    for at, text in sorted(items, key=lambda item: when(item[0]), reverse=True)[:300]:
        stamp = when(at)
        result.setdefault(stamp.date().isoformat(), []).append(
            dict(at=stamp.isoformat(), text=text)
        )
    return [dict(day=day, items=entries) for day, entries in result.items()]
