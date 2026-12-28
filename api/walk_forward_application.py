"""Run one accepted Walk-Forward from its saved inputs and reopen its results."""

from datetime import datetime

from pydantic import TypeAdapter

from api.backtest_application import _result_response, _standalone_facts
from core.backtest.backtest_result import BacktestResult
from core.backtest.bar_record import BarRecord
from core.entities.trade import Trade
from core.market_data.admission import CheckedHistory
from core.market_data.historical_coverage import TimeRange
from core.research.activities import now
from core.research.reproducibility import (
    decode_stable_backtest_result_bytes,
    stable_backtest_result_bytes,
)
from core.runtime.dataset_context import DatasetContext
from core.strategies.library import Binding
from core.walk_forward import standalone


def execute(store, key, request, payload, source):
    """Simulate every complete window over the accepted prices and save the result once.

    source holds the accepted test prices; payload holds the accepted inputs.
    """
    context = DatasetContext(request.symbol, request.timeframe, request.timezone)
    binding = Binding.model_validate(payload["binding"])
    candles = source.retrieve(context, TimeRange(request.start, request.end))
    preparation = payload.get("preparation")
    earlier = []
    if preparation:
        earlier = CheckedHistory(
            source.source, preparation["market"], source.market, digest=preparation["digest"]
        ).retrieve(
            context,
            TimeRange(
                datetime.fromisoformat(preparation["start"]),
                datetime.fromisoformat(preparation["end"]),
            ),
        )
    outcome = standalone.run(
        binding=binding,
        market=source.evidence,
        preparation_market=preparation and preparation["market"],
        earlier=list(earlier),
        candles=list(candles),
        coverage=payload.get("coverage"),
        capital=request.initial_capital,
        risk_per_trade_pct=payload["risk"],
        symbol=request.symbol,
        timeframe=request.timeframe,
        timezone=request.timezone,
    )
    parts = outcome.pop("parts")
    assumptions = []
    for part in parts.values():
        assumptions += [
            text for text in _standalone_facts(part)["assumptions"] if text not in assumptions
        ]
    rules, _ = binding.definition.resolve(binding.values)
    summary = outcome | dict(
        strategy_id=request.strategy_id,
        strategy=binding.definition.name,
        symbol=request.symbol,
        interval=rules.interval,
        timeframe=request.timeframe,
        timezone=request.timezone,
        capital=request.initial_capital,
        risk=payload["risk"],
        binding=payload["binding"],
        setup=payload["named_setup"],
        coverage=payload.get("coverage"),
        assumptions=assumptions,
        software=payload["software"],
        clean=payload["clean"],
    )
    store.save(
        key,
        now(),
        summary,
        {identity: stable_backtest_result_bytes(result) for identity, result in parts.items()},
    )


def list_row(result):
    """The fields the shared Past Results list reads."""
    figures = result["figures"]
    requested = (result.get("coverage") or {}).get("requested", {})
    return dict(
        evidence_id=result["id"],
        attempt_id=result["id"],
        symbol=result["symbol"],
        timeframe=result["interval"],
        strategy_id=result["strategy_id"],
        created_at=result["created"],
        status="completed",
        summary=dict(
            strategy=result["strategy"],
            first=requested.get("from"),
            last=requested.get("to"),
            trades=figures["trades"],
            drawdown_pct=figures["combined_drawdown_pct"],
            profit=figures["final_value"] - figures["starting_capital"],
            before_fees=True,
            incomplete_candles=bool((result.get("coverage") or {}).get("gaps")),
        ),
    )


def part_result(store, key, window, part):
    """One part of one window, in the same shape as a saved Backtest."""
    saved = store.load(key)
    payload = decode_stable_backtest_result_bytes(store.part(key, window, part))
    result = BacktestResult(
        trades=[Trade(**trade) for trade in payload["trades"]],
        bar_records=TypeAdapter(list[BarRecord]).validate_python(payload["bar_records"]),
        session_id=key[:8],
        initial_capital=payload["initial_capital"],
    )
    return _result_response(
        result=result,
        attempt_id=key,
        evidence_id=f"{key}/{window}/{part}",
        evidence_status="ACCEPTED",
        strategy_id=saved["strategy_id"],
        strategy_params=saved["binding"],
        dataset_context=DatasetContext(saved["symbol"], saved["timeframe"], saved["timezone"]),
        start=result.bar_records[0].timestamp,
        end=result.bar_records[-1].timestamp,
    )
