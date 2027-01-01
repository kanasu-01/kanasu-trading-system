"""Prepare verified historical observations before the scored Backtest period."""

from datetime import datetime, timedelta

from core.market_data.admission import CheckedHistory, backtest, selected_market
from core.market_data.historical_coverage import TimeRange
from core.market_data.historical_retrieval import IncompleteHistoricalCoverageError
from core.market_data.reference import IST
from core.market_data.selection import MINUTES
from core.research.activities import Conflict
from core.research.models.dataset import PriceAdjustmentBasis
from core.research.reproducibility import dataset_fingerprint
from core.runtime.dataset_context import DatasetContext
from core.strategies.saved_strategy import SavedStrategy


class PreparationUnavailable(Conflict):
    def __init__(self, start, end, reason):
        self.start, self.end = start, end
        super().__init__(reason)


def verify_calendar_days(sessions, first, last):
    covered = {s.start.astimezone(IST).date() for s in sessions}
    for offset in range((last - first).days + 1):
        day = first + timedelta(days=offset)
        if day.weekday() < 5 and day not in covered:
            raise Conflict(f"Verify the trading calendar for {day} in Market Data.")


def preparation_start(book, market, request, strategy):
    """Find preceding complete primary buckets from the actual session calendar."""
    item = strategy.listings[0]
    required = strategy.decision_bars()
    if not required:
        return None
    width = timedelta(minutes=MINUTES[strategy.rules.interval])
    first = datetime.fromisoformat(market["calendar"][0]["start"])
    at = request.start
    if first < at:
        raise Conflict("Scored observations precede the selected period.")
    spans = sorted(
        (
            session for session in book.sessions
            if session.continuous
            and not session.instrument
            and (session.exchange, session.segment) == (item.exchange, item.segment)
            and session.known <= session.start < at
        ),
        key=lambda session: session.start,
        reverse=True,
    )
    for session in spans:
        end = min(session.end, at)
        # A session-final short bucket is complete. A bucket cut by test start is not.
        count, partial = divmod(end - session.start, width)
        count += bool(partial and end == session.end)
        required -= count
        if required <= 0:
            return session.start if session.start < at else None
    raise Conflict("The historical calendar has too few sessions for indicator preparation.")


def provider_for(registry, key):
    providers = {
        part.provider for part in registry.provider_bindings
        if part.instrument_id == key
    }
    if len(providers) != 1:
        raise Conflict("Verify an unambiguous historical provider for this instrument.")
    return providers.pop()


def observations(retrieval, context, period, key, provider, market):
    token = selected_market.set(market)
    try:
        data = retrieval.retrieve(
            context, period, instrument_id=key, provider=provider,
            price_adjustment_basis=PriceAdjustmentBasis.RAW,
        )
    except IncompleteHistoricalCoverageError as exc:
        raise Conflict("Historical observations are missing from the verified source.") from exc
    finally:
        selected_market.reset(token)
    return tuple(data.candles)


def verify_tariff_coverage(strategy, market):
    if not strategy.charge_profile:
        raise Conflict("Choose a transaction charge profile for a new Backtest.")
    for session in market["calendar"]:
        at = datetime.fromisoformat(session["start"])
        for side in ("BUY", "SELL"):
            strategy.charge_lines(at, side, 1, 1)


def prepare_standalone(store, request, binding, market, source):
    context = DatasetContext(request.symbol, request.timeframe, request.timezone)
    period = TimeRange(request.start, request.end)
    strategy = SavedStrategy(binding, market)
    book, _ = store.current(market["version"])
    start = preparation_start(book, market, request, strategy)
    preparation = None
    if start:
        prep_period = TimeRange(start, request.start)
        back = request.model_copy(update={"start": start, "end": request.start})
        try:
            listing = strategy.listings[0]
            calendar = (
                s for s in book.sessions if not s.instrument
                and (s.exchange, s.segment) == (listing.exchange, listing.segment)
                and (s.continuous or s.phase == "Holiday")
            )
            verify_calendar_days(
                calendar, start.astimezone(IST).date(), request.start.astimezone(IST).date()
            )
            verified = backtest(store, back, defer_fill_terms=market.get("defer_fill_terms", False))
            if verified["version"] != market["version"] or (
                {c["source"] for c in verified["data"]} != {c["source"] for c in market["data"]}
            ):
                raise Conflict("Indicator preparation must use the same market release and source.")
            candles = CheckedHistory(source, verified, store).retrieve(context, prep_period)
            complete_preparation(binding, market, verified, candles)
        except (Conflict, ValueError, IncompleteHistoricalCoverageError) as exc:
            raise PreparationUnavailable(start, request.start, f"Check earlier indicator history in Market Data. {exc}") from exc
        preparation = {
            "market": verified, "start": start.isoformat(), "end": request.start.isoformat(),
            "digest": dataset_fingerprint(context, prep_period, candles),
        }
    try:
        candles = CheckedHistory(source, market, store).retrieve(context, period)
    except IncompleteHistoricalCoverageError as exc:
        raise Conflict("Recover missing historical candles for the selected dates in Market Data.") from exc
    return preparation, dataset_fingerprint(context, period, candles)


def prepare_market(service, request, binding):
    rules, _ = binding.definition.resolve(binding.values)
    if rules.signal != request.instrument_id:
        raise Conflict("The selected instrument differs from the saved strategy's signal instrument.")
    if rules.rule or rules.execution != request.instrument_id:
        raise Conflict("The selected contract route needs verified execution and settlement support.")
    retrieval = service.binding[1]
    context = DatasetContext(request.symbol, request.timeframe, request.timezone)
    period = TimeRange(request.start, request.end)
    provider = provider_for(retrieval.registry, request.instrument_id)
    market = backtest(service.market, request, provider=provider, native=True)
    strategy = SavedStrategy(binding, market)
    verify_tariff_coverage(strategy, market)
    book, _ = service.market.current(market["version"])
    start = preparation_start(book, market, request, strategy)
    prep = None
    if start:
        history_request = request.model_copy(update={"start": start, "end": request.start})
        prep_period = TimeRange(start, request.start)
        try:
            source = backtest(service.market, history_request, provider=provider, native=True)
            if source["version"] != market["version"]:
                raise Conflict("Market references changed. Check readiness again.")
            prepared = observations(
                retrieval, context, prep_period, request.instrument_id, provider, source
            )
            complete_preparation(binding, market, source, prepared)
        except (Conflict, ValueError) as exc:
            raise PreparationUnavailable(
                start, request.start, f"Indicator preparation {start.isoformat()} to {request.start.isoformat()} "
                f"at {request.timeframe} is unavailable. {exc}"
            ) from exc
        prep = {
            "start": start.isoformat(), "end": request.start.isoformat(),
            "market": source, "digest": dataset_fingerprint(context, prep_period, prepared),
        }
    candles = observations(retrieval, context, period, request.instrument_id, provider, market)
    return market | {
        "historical_plan": {
            "test": market,
            "digest": dataset_fingerprint(context, period, candles),
            "warmup": prep,
        },
    }


def complete_preparation(binding, test, warmup, candles):
    return prepared_strategy(binding, test, warmup, candles).prepared_backtest_history


def prepared_strategy(binding, test, warmup, candles):
    strategy = SavedStrategy(binding, test | {
        "calendar": [*warmup["calendar"], *test["calendar"]],
    })
    completed = [primary for candle in candles if (primary := strategy.completed(candle))]
    # With disclosed gaps the strategy rebuilds during the run instead.
    if not (strategy.gaps or strategy.short_history) and len(completed) < strategy.decision_bars():
        raise Conflict(
            f"Indicator preparation requires {strategy.decision_bars()} complete strategy "
            f"candles. Verified {len(completed)}."
        )
    strategy.reset()
    strategy.prepared_backtest_history = tuple(completed)
    return strategy


def evaluable(strategy, warmup, test):
    """Some scored candle has the required consecutive preparation behind it."""
    run, last, required = 0, None, strategy.decision_bars()
    found = False
    for scored, candles in ((False, warmup), (True, test)):
        for candle in candles:
            primary = strategy.completed(candle)
            if not primary:
                continue
            if last and strategy.gap_between(last + strategy.step, primary.timestamp + strategy.step):
                run = 0
            if scored and run >= required:
                found = True
            run, last = run + 1, primary.timestamp
    strategy.reset()
    return found
