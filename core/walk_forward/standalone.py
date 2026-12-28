"""Walk-Forward for one named setup (user_spec/M10.md): windows, parts and figures.

Fixed saved settings are run over successive in-sample and out-of-sample parts.
Each part is its own Backtest with full starting capital. Nothing here passes
or fails a strategy.
"""

from zoneinfo import ZoneInfo

from core.backtest.backtest_engine import BacktestEngine
from core.market_data.backtest_preparation import evaluable, prepared_strategy
from core.runtime.activity import observer, progress
from core.runtime.dataset_context import DatasetContext
from core.runtime.runtime_context import RuntimeContext
from core.strategies.saved_strategy import SavedStrategy

IN_SAMPLE = 300
OUT_SAMPLE = 150
PARTS = ("in", "out")


class NotEnoughData(ValueError):
    """There is no window that can be run or checked."""


def drawdown_pct(values, start):
    """Biggest percentage fall from an earlier highest value, counting the start."""
    peak, worst = start, 0.0
    for value in values:
        peak = max(peak, value)
        if peak > 0:
            worst = max(worst, (peak - value) / peak * 100)
    return worst


def windows_of(count, first):
    """Index ranges of complete windows over strategy candles first..count-1."""
    start = first
    while start + IN_SAMPLE + OUT_SAMPLE <= count:
        middle = start + IN_SAMPLE
        yield {"in": (start, middle), "out": (middle, middle + OUT_SAMPLE)}
        start += OUT_SAMPLE


def primary_ends(strategy, candles):
    """Positions of the candles that complete each strategy candle."""
    ends = [i for i, candle in enumerate(candles) if strategy.completed(candle)]
    strategy.reset()
    return ends


def run(*, binding, market, preparation_market, earlier, candles, coverage,
        capital, risk_per_trade_pct, symbol, timeframe, timezone):
    """Run every complete window. Returns figures, windows, the curve and part results."""
    warmup_calendar = preparation_market["calendar"] if preparation_market else []
    market_all = market | {"calendar": [*warmup_calendar, *market["calendar"]]}
    everything = [*earlier, *candles]
    probe = SavedStrategy(binding, market_all)
    ends = primary_ends(probe, everything)
    first = sum(end < len(earlier) for end in ends)
    history = max(probe.decision_bars(), first)
    plan = list(windows_of(len(ends), first))
    if not plan:
        raise NotEnoughData(
            f"Insufficient data to evaluate. The selected dates give {len(ends) - first} candles. "
            f"One window needs {IN_SAMPLE + OUT_SAMPLE}."
        )

    def position(primary):
        """Where the candles of this strategy candle begin."""
        return ends[primary - 1] + 1 if primary else 0

    def day(index):
        return everything[index].timestamp.astimezone(zone).date().isoformat()

    zone = ZoneInfo(timezone)
    progress(
        "Preparing windows", windows=0, total_windows=len(plan),
        window_dates=[
            f"Window {n}: in-sample {day(position(r['in'][0]))} to {day(ends[r['in'][1] - 1])}, "
            f"out-of-sample {day(position(r['out'][0]))} to {day(ends[r['out'][1] - 1])}"
            for n, r in enumerate(plan, 1)
        ],
    )
    windows, parts = [], {}
    for number, ranges in enumerate(plan, 1):
        span = f"{day(position(ranges['in'][0]))} to {day(ends[ranges['out'][1] - 1])}"
        label = f"Window {number} of {len(plan)}: {span}"
        progress(label, windows=number - 1, total_windows=len(plan))
        window = {"index": number, "status": "Checked", "reason": None}
        inputs = {}
        for part in PARTS:
            start, stop = ranges[part]
            scored = everything[position(start):ends[stop - 1] + 1]
            prior = everything[position(max(0, start - history)):position(start)]
            gaps = [
                g for g in probe.gaps
                if g[0] < scored[-1].timestamp + probe.observation_step and g[1] > scored[0].timestamp
            ]
            window[part + "_sample"] = dict(
                first=scored[0].timestamp.isoformat(), last=scored[-1].timestamp.isoformat(),
                candles=stop - start, incomplete=bool(gaps),
            )
            if probe.gaps and not evaluable(SavedStrategy(binding, market_all), prior, scored):
                window["status"] = "Not checked"
                window["reason"] = (
                    "Missing candles: the strategy could not be checked anywhere in the "
                    f"{'in-sample' if part == 'in' else 'out-of-sample'} part."
                )
            inputs[part] = (prior, scored)
        if window["status"] == "Checked":
            for part in PARTS:
                prior, scored = inputs[part]
                strategy = prepared_strategy(
                    binding, market, {"calendar": warmup_calendar}, prior
                )
                strategy.coverage = coverage
                engine = BacktestEngine(
                    strategy=strategy, initial_capital=capital,
                    runtime_context=RuntimeContext(risk_per_trade_pct=risk_per_trade_pct),
                    dataset_context=DatasetContext(symbol, timeframe, timezone),
                )
                result = keeping_stage(label, lambda: engine.run_stream(scored))
                equity = [record.equity for record in result.bar_records]
                window[part + "_sample"].update(
                    profit=equity[-1] - capital,
                    return_pct=(equity[-1] - capital) / capital * 100,
                    drawdown_pct=drawdown_pct(equity, capital),
                    trades=len(result.trades),
                )
                parts[number, part] = result
        windows.append(window)
    progress("Saving result", windows=len(plan), total_windows=len(plan))
    checked = [w for w in windows if w["status"] == "Checked"]
    if not checked:
        raise NotEnoughData(
            "Insufficient data to evaluate. Missing candles left no window that could be checked."
        )
    curve = combined_curve(
        [parts[w["index"], "out"].equity_curve for w in checked], capital
    )
    return dict(
        figures=figures(checked, curve, capital) | {"not_checked": len(windows) - len(checked)},
        windows=windows,
        curve=[[at.isoformat(), value] for at, value in curve],
        parts=parts,
    )


def keeping_stage(label, work):
    """The simulation reports its own steps; keep the window being worked on."""
    outer = observer.get()
    if not outer:
        return work()
    token = observer.set(lambda _, **counts: outer(label, **counts))
    try:
        return work()
    finally:
        observer.reset(token)


def combined_curve(curves, capital):
    """Join out-of-sample curves, each scaled to start where the previous one ended."""
    points, base = [], capital
    for curve in curves:
        scale = base / capital
        points.extend((at, value * scale) for at, value in curve)
        base = points[-1][1]
    return points


def figures(checked, curve, capital):
    """The Overview figures. They use out-of-sample parts, except efficiency."""
    out = [w["out_sample"] for w in checked]
    inside = [w["in_sample"] for w in checked]
    final = curve[-1][1]
    total = sum(p["profit"] for p in out)
    in_rate = sum(p["return_pct"] for p in inside) / sum(p["candles"] for p in inside)
    out_rate = sum(p["return_pct"] for p in out) / sum(p["candles"] for p in out)
    return dict(
        starting_capital=capital,
        final_value=final,
        combined_return_pct=(final - capital) / capital * 100,
        average_return_pct=sum(p["return_pct"] for p in out) / len(out),
        efficiency_pct=out_rate / in_rate * 100 if in_rate > 0 else None,
        worst_part_drawdown_pct=max(p["drawdown_pct"] for p in out),
        combined_drawdown_pct=drawdown_pct((value for _, value in curve), capital),
        profitable_parts=sum(p["return_pct"] > 0 for p in out),
        largest_share_pct=max(p["profit"] for p in out) / total * 100 if total > 0 else None,
        windows=len(checked),
        trades=sum(p["trades"] for p in out),
    )
