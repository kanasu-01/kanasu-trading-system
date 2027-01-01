"""The price chart of one setup, for real Paper Trading and Practice (M11 7.6, 7.7).

It shows the candles the setup itself has, so its indicators and levels are
calculated from the same numbers its rules use. Reading it changes no trading.
Scrolling back asks for earlier candles (7.9): saved ones are used first, and real
Paper Trading downloads the missing ones. The rules never see them.
"""

import sqlite3
from datetime import timedelta
from time import monotonic

from api.paper_service import BLOCKED
from api.paper_view import trades
from core.market_data.indicators import lines as study_lines
from core.paper_trading.portfolio import setup_of
from core.paper_trading.setup_runner import when
from core.strategies.conditions import (
    ARITHMETIC, COMPARE, CROSS, OUTPUTS, Evaluation,
)

SHOWN = 400  # candles sent to the screen, besides those asked for by scrolling back
MOST_EARLIER = 20000
STEP = 250  # how many more the screen asks for each time (7.9)
ON_PRICE = ("SMA", "EMA", "Supertrend", "Bollinger", "VWAP")


def rule_expressions(rules):
    """Every expression the setup's rules read."""
    for side in (rules.long, rules.short):
        if not side:
            continue
        found = [side.entry, side.exit]
        found += [size.when for size in side.sizes]
        for row in side.protections:
            found.append(row.when)
            found += [level.amount for level in (row.stop, row.target) if level]
            for step in row.adjustments:
                found += [step.when, step.amount]
        yield from (e for e in found if e is not None)
    yield from (row.when for row in (*rules.schedules, *rules.limits) if row.when)


def walk(expression):
    yield expression
    for argument in expression.args:
        yield from walk(argument)


def pane(expression):
    """Where a value is drawn: with the prices, or in a panel of its own."""
    if expression.study:
        name = expression.study.name
        if name in ON_PRICE:
            return "price"
        return "Volume" if name == "Volume MA" else name
    if expression.op in ("open", "high", "low", "close"):
        return "price"
    if expression.op == "volume":
        return "Volume"
    if expression.op in (*ARITHMETIC, "highest", "lowest"):
        return next(filter(None, map(pane, expression.args)), None)
    return None  # a number, or something that is not a candle value


def plan(rules):
    """What to draw: indicators, highest and lowest levels, and fixed levels."""
    studies, windows, fixed = {}, {}, {}
    for root in rule_expressions(rules):
        for node in walk(root):
            if node.study:
                studies[node.study] = pane(node)
            elif node.op in ("highest", "lowest") and pane(node):
                windows[node.describe()] = (node, pane(node))
            elif node.op in (*COMPARE, *CROSS):
                for number, other in (node.args, node.args[::-1]):
                    if number.op == "number" and pane(other):
                        fixed[pane(other), number.value] = None
    return studies, windows, fixed


def study_name(study, output):
    title = f"{study.name} {', '.join(f'{p:g}' for p in study.params)}".strip()
    if study.source != "close":
        title += f" of {study.source}"
    return f"{title} {OUTPUTS[study.name][output]}" if study.name in OUTPUTS else title


def blocks(rows, since):
    """Unbroken stretches, split where the rules start their indicators again."""
    start = 0
    for i, row in enumerate(rows):
        if i and (row.get("breakBefore") or i == since):
            yield start, rows[start:i]
            start = i
    if rows:
        yield start, rows[start:]


def drawn(rules, rows, since=0):
    """One column of values for each line, as long as the candles."""
    studies, windows, fixed = plan(rules)
    result = []
    for study, where in studies.items():
        columns = None
        for start, block in blocks(rows, since):
            part = study_lines(block, study)
            columns = columns or [[None] * len(rows) for _ in part]
            for column, values in zip(columns, part):
                column[start:start + len(values)] = values
        for output, column in enumerate(columns or []):
            result.append(dict(name=study_name(study, output), pane=where, values=column))
    for name, (node, where) in windows.items():
        column = []
        for _, block in blocks(rows, since):
            read = Evaluation(block)
            column += [read.read(node, len(block) - 1 - i).result for i in range(len(block))]
        result.append(dict(name=name, pane=where, values=column))
    for where, value in fixed:
        result.append(dict(name=f"{value:g}", pane=where, values=[value] * len(rows)))
    return result


def row(candle, session="", after_gap=False):
    return dict(
        state="Complete", session=session, breakBefore=after_gap, open=candle.open,
        high=candle.high, low=candle.low, close=candle.close, volume=candle.volume,
    )


def setup_candles(strategy, sessions, slots, found):
    """(start, session, candle or None) for every candle of the setup in the slots.

    A candle with any smaller part missing is left out, as the rules leave it out.
    """
    groups = {}
    for at, _ in slots:
        session = next(s for s in sessions if s.start <= at < s.end)
        start = session.start + (at - session.start) // strategy.step * strategy.step
        groups.setdefault((start, session.start), []).append(at)
    result = []
    for (start, opening), parts in sorted(groups.items()):
        bars = [found[at] for at in parts if at in found]
        candle = None
        if len(bars) == len(parts):
            whole = strategy.step == strategy.observation_step
            candle = bars[0] if whole else strategy.combine(start, bars)
        result.append((start, opening.isoformat(), candle))
    return result


def older(service, runner, before, count):
    """Up to count candles before the setup's own: (start, row), for the chart only."""
    held = service.older.get(runner.key)
    # One that brought nothing further back is tried again after a minute.
    if held and held["asked"] == (before, count) and (
        held["more"] or monotonic() - held["at"] < 60
    ):
        return held
    strategy = runner.strategy
    try:
        sessions, slots, found = service.history.earlier(
            runner.spec["instrument"], strategy.rules, strategy.resolution,
            before, count, service.clock(),
        )
    except (*BLOCKED, RuntimeError, sqlite3.Error):
        sessions, slots, found = [], [], {}
    rows, missing = [], False
    for start, session, candle in setup_candles(strategy, sessions, slots, found):
        if candle is None:
            missing = True
            continue
        rows.append((start, row(candle, session, missing and bool(rows))))
        missing = False
    held = service.older[runner.key] = dict(
        asked=(before, count), rows=rows[-count:], gap_after=missing,
        # A few missing candles must not end the scrolling back.
        more=len(rows) > count - STEP, at=monotonic(),
    )
    return held


def forming(service, runner):
    """(start, row) of the candle now being built from prices, or None."""
    strategy = runner.strategy
    builder = service.builders.get((runner.spec["instrument"], strategy.resolution))
    if not builder or not builder.slot or not builder.bar:
        return None
    start = builder.slot[0]
    pieces = []
    if strategy.step != strategy.observation_step:
        # Smaller candles make up one candle of the setup.
        opening = next(
            (s.start for s in strategy.sessions if s.start <= start < s.end), start
        )
        start = opening + (start - opening) // strategy.step * strategy.step
        pieces = [c for c in strategy.bucket if c.timestamp >= start]
    opened, high, low, close = builder.bar
    traded = None
    if builder.before is not None and builder.volume is not None:
        traded = max(0, builder.volume - builder.before)
    last = runner.processor.series[-1] if len(runner.processor.series) else None
    if last and last.timestamp >= start:
        return None
    return start, dict(
        state="Complete", session="", breakBefore=False,
        open=pieces[0].open if pieces else opened,
        high=max([high, *(p.high for p in pieces)]),
        low=min([low, *(p.low for p in pieces)]), close=close,
        volume=None if traded is None else traded + sum(p.volume for p in pieces),
    )


def why_not(service, key, control, account):
    if not account.opened:
        return account.problem or "Set the starting money once."
    if key in service.failed:
        return service.failed[key][0]
    if setup_of(key) in control["on"] and control["all"]:
        return "Preparing earlier candles."
    return "Switch this setup on in Controls to see its live chart."


def recorded_levels(orders, trades, starts, width, levels):
    """Stops and targets of every trade, from its order records.

    What was seen live is kept. The records fill the rest, so the lines of a sold
    trade stay after a restart.
    """
    steps = {}
    for event in orders:
        field = {"Stop": "trigger", "Target": "limit"}.get(event.get("purpose"))
        if field and event.get(field):
            steps.setdefault((event["position"], event["purpose"]), []).append(
                (when(event["at"]), event[field])
            )
    for trade in trades:
        bought, sold = when(trade["bought_at"]), when(trade["sold_at"])
        for start in starts:
            if start + width <= bought or (sold and start > sold):
                continue
            if levels.get(start, (None, None)) != (None, None):
                continue
            found = []
            for purpose in ("Stop", "Target"):
                history = steps.get((trade["id"], purpose), [])
                earlier = [price for at, price in history if at < start + width]
                found.append(earlier[-1] if earlier else None)
            levels[start] = tuple(found)
    return levels


def chart(service, key, live=True, back=0):
    """live adds the candle still being formed. Practice shows whole candles only.

    back is how many candles before the setup's own the screen has asked for.
    """
    back = min(max(back, 0), MOST_EARLIER)
    with service.lock:
        runner = service.portfolio.runners.get(key)
        control = service.control.read()
        account = service.account
        placed = (
            [e for e in account.history.orders if e["setup"] == key]
            if account.opened else []
        )
        result = dict(
            setup=key, message="", candles=[], lines=[], back=back, more=True,
            trades=[t for t in trades(account) if t["setup"] == key],
            rejected=[
                dict(at=e["at"], side=e["side"], reason=e["reason"])
                for e in placed if e["status"] == "Rejected"
            ],
        )
        if not runner:
            result["message"] = why_not(service, key, control, account)
            return result
        series = list(runner.processor.series)
        rows = list(runner.strategy.rows[: len(series)])
        rows += [row(c) for c in series[len(rows):]]
        starts = [c.timestamp for c in series]
        partial = forming(service, runner) if live else None
        if partial:
            starts.append(partial[0])
            rows.append(partial[1])
        rules, since = runner.strategy.rules, runner.strategy.since
        width = runner.strategy.step
        levels = dict(service.levels.get(key, {}))
        active = runner.book.active
        stop, target = active.get("Stop"), active.get("Target")
        if starts:
            levels[starts[-1]] = (
                float(stop.terms.trigger) if stop and stop.terms.trigger else None,
                float(target.terms.limit) if target and target.terms.limit else None,
            )
    # Loaded and calculated outside the lock, so reading a chart never holds up trading.
    if back and series:
        held = older(service, runner, series[0].timestamp, back)
        earlier = held["rows"]
        result["more"] = held["more"]
        if earlier:
            if held["gap_after"]:
                rows[0] = dict(rows[0], breakBefore=True)
            starts = [start for start, _ in earlier] + starts
            rows = [values for _, values in earlier] + rows
            since = since + len(earlier) if since else 0
    columns = drawn(rules, rows, since)
    levels = recorded_levels(placed, result["trades"], starts, width, levels)
    first = max(0, len(rows) - SHOWN - back)
    for i in range(first, len(rows)):
        start, values = starts[i], rows[i]
        stop_at, target_at = levels.get(start, (None, None))
        result["candles"].append(dict(
            start=start.isoformat(), end=(start + width).isoformat(),
            open=values["open"], high=values["high"], low=values["low"],
            close=values["close"], volume=values.get("volume"),
            forming=bool(partial) and i == len(rows) - 1,
            stop=stop_at, target=target_at,
        ))
    result["lines"] = [dict(line, values=line["values"][first:]) for line in columns]
    return result
