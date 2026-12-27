from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from core.market_data.backtest_preparation import evaluable
from core.backtest.backtest_engine import BacktestEngine
from core.config.execution_config import ExecutionConfig
from core.entities.candle import Candle
from core.execution.charge_schedule import ChargeProfile
from core.execution.instructions import ExecutionSettings
from core.research.activities import Conflict
from core.research.financial_history import historical_journal
from core.research.reproducibility import decode_stable_backtest_result_bytes, stable_backtest_result_bytes
from core.portfolio.financial_records import Account
from core.runtime.dataset_context import DatasetContext
from core.runtime.runtime_context import RuntimeContext
from core.strategies.library import Action, Selection, manage
from core.strategies.policies import MissingFillTerms
from core.strategies.saved_strategy import Blocked, SavedStrategy
from tests import test_backup
from tests.market_reference import ABC, START, example
from tests.strategies.test_library import example_draft, publish

backup = test_backup.env


def market():
    book = example()
    item = book.listing(ABC, START)
    s = book.session(item, START)
    return {
        "signal": ABC,
        "execution": ABC,
        "interval": "5m",
        "specifications": [item.model_dump(mode="json")],
        "calendar": [
            {
                "opening": s.start,
                "close": s.end,
                "phase": s.phase,
                "source": s.source,
                "known": s.known,
            }
        ],
    }


def bars(*prices):
    return [
        Candle(START + timedelta(minutes=i * 5), *p, 1000) for i, p in enumerate(prices)
    ]


def run(binding, candles, capital=100000, *, evidence=None):
    evidence = evidence if evidence is not None else market()
    engine = BacktestEngine(
        SavedStrategy(binding, evidence),
        capital,
        RuntimeContext(
            execution_config=ExecutionConfig(
                slippage_enabled=False, brokerage_enabled=False
            )
        ),
        DatasetContext("ABC", evidence["interval"], "Asia/Kolkata"),
    )
    return engine.run(candles)


def bind(backup, stop="Points", size=3):
    item = uuid4()
    draft = example_draft(2)
    side = draft.rules["long"]
    side["sizes"][0]["amount"] = size
    side["protections"][0] = {
        "stop": {
            "basis": stop,
            "amount": {"op": "number", "value": 98 if stop == "Price" else 5},
        },
        "target": {"basis": "R", "amount": {"op": "number", "value": 2}},
    }
    selection = Selection(identity=item, revision=1)
    with backup.owner.transaction() as (db, _):
        publish(db, item, draft)
        return selection.bind(db)


prior = [(100, 101, 99, 100), (100, 102, 99, 101)]


def test_exit_signal_only_carries_position_and_serializes_no_stop(backup):
    binding = bind(backup, size=10)
    binding.definition.rules.update(style="Positional", interval="15m", leave=None, cutoff=None)
    binding.definition.rules["schedules"] = [{"windows": [
        {"start": {"basis": "After open", "minutes": 0},
         "end": {"basis": "Before close", "minutes": 0}},
    ]}]
    sma = [
        {"op": "indicator", "study": {"name": "SMA", "params": [period], "source": "close"}}
        for period in (21, 50)
    ]
    binding.definition.rules["long"].update(
        protectionEnabled=False, protections=[],
        entry={"op": "crosses above", "args": sma},
        exit={"op": "crosses below", "args": sma},
    )
    binding = binding.model_copy(update={"selection": binding.selection.model_copy(update={
        "setup": uuid4(), "setup_revision": 1,
        "execution": ExecutionSettings(charges=ChargeProfile(name="Test zero", mode="Zero")),
    })})
    opens = [START + timedelta(days=n) for n in range(4)]
    entry_day, later = opens[-2:]
    evidence = market() | {"defer_fill_terms": True, "interval": "15m"}
    current, = evidence["calendar"]
    evidence["calendar"] = [
        current | {"opening": day, "close": day + timedelta(minutes=375), "known": day}
        for day in opens
    ]
    listing, = evidence["specifications"]
    due = later + timedelta(days=1)
    listing.update(
        end=(later + timedelta(days=2)).isoformat(),
        delivery_due=[(entry_day.date(), later)],
        delivery_confirmed=[(entry_day.date(), later)],
        proceeds_due=[(later.date(), due)],
        proceeds_release=[(later.date(), due)],
    )
    series = []
    for day, closes in zip(opens, ([100] * 25, [100] * 25, [100] + [110] * 24, [50] * 25), strict=True):
        series.extend(
            Candle(day + timedelta(minutes=15*n), value, value+1, 1, value, 1000)
            for n, value in enumerate(closes)
        )
    result = run(binding, series, evidence=evidence)
    (trade,) = result.trades
    assert trade.quantity == 10 and trade.stop_price is None
    assert trade.entry_time == entry_day + timedelta(minutes=30)
    assert trade.exit_time == later + timedelta(minutes=45) and trade.exit_reason == "STRATEGY_EXIT"
    payload = decode_stable_backtest_result_bytes(stable_backtest_result_bytes(result))
    assert payload["trades"][0]["stop_price"] is None
    assert all(
        event["purpose"] not in ("Stop", "Target", "Mandatory")
        for bar in payload["bar_records"] for event in bar["decision_snapshot"]["orders"]
    )
    held = run(binding, series[:75], evidence=evidence)
    assert not held.trades and held.bar_records[-1].position_size == 10

    # Every settlement term missing: next session of the run, or pending at its end.
    for field in ("delivery_due", "delivery_confirmed", "proceeds_due", "proceeds_release"):
        listing[field] = []
    assumed = run(binding, series, evidence=evidence)
    buy, sell = [
        event for bar in assumed.bar_records
        for event in bar.decision_snapshot["orders"] if event["status"] == "Filled"
    ]
    assert buy["delivery_due"] == buy["delivery_confirmed"] == later.isoformat()
    assert buy["settlement_assumed"] and sell["settlement_assumed"]
    assert sell["proceeds_release"] == "Unresolved" and "incomplete" not in sell
    assert assumed.bar_records[-1].decision_snapshot["outstanding_proceeds"] == 10 * sell["price"]
    across = run(binding, [*series, Candle(later + timedelta(days=1), 50, 51, 49, 50, 1000)],
                 evidence=evidence | {"calendar": [*evidence["calendar"], current | {
                     "opening": later + timedelta(days=1),
                     "close": later + timedelta(days=1, minutes=375), "known": later,
                 }]})
    assert across.bar_records[-1].decision_snapshot["outstanding_proceeds"] == 0
    historical_journal(
        Account(1, "BACKTEST", "assumed"),
        decode_stable_backtest_result_bytes(stable_backtest_result_bytes(assumed)),
        str(binding.selection.identity), "1", "ABC",
    )


@pytest.mark.parametrize("lot,tick,assumed", [
    (None, None, ["lot size", "price step"]), (None, "0.05", ["lot size"]), (1, None, ["price step"]),
])
def test_standalone_assumes_only_the_missing_terms(backup, lot, tick, assumed):
    binding = bind(backup)
    evidence = market() | {"defer_fill_terms": True}
    evidence["specifications"][0].update(lot=lot, tick=tick)
    result = run(binding, bars(*prior, (102, 104, 101, 102)), evidence=evidence)
    (entry,) = [e for e in result.bar_records[-1].decision_snapshot["orders"] if e["status"] == "Filled"]
    assert entry["fill_terms"]["assumed"] == assumed and entry["filled"] == 3
    assert Decimal(entry["fill_terms"]["tick"]) == Decimal(tick or "0.01")


def test_standalone_profit_is_before_fees_whatever_the_setup_saved(backup):
    binding = bind(backup, size=10)
    binding = binding.model_copy(update={"selection": binding.selection.model_copy(update={
        "execution": ExecutionSettings(
            charges=ChargeProfile(name="Verified history", mode="Verified"),
            entry={"unit": "Zero", "amount": 0}, exit={"unit": "Zero", "amount": 0},
        ),
    })})
    evidence = market() | {"defer_fill_terms": True}
    candles = [
        Candle(START + timedelta(minutes=i * 5), *p, 1000)
        for i, p in enumerate((*prior, (1400, 1401, 1399, 1400), (1400, 1430, 1399, 1420)))
    ]
    binding.definition.rules["long"]["protections"][0] = {
        "stop": {"basis": "Points", "amount": {"op": "number", "value": 5}},
        "target": {"basis": "Points", "amount": {"op": "number", "value": 20}},
    }
    result = run(binding, candles, evidence=evidence)
    (trade,) = result.trades
    assert (trade.entry_price, trade.exit_price) == (1400, 1420)
    assert trade.pnl == trade.gross_pnl == 200 and trade.transaction_cost == 0
    assert result.bar_records[0].decision_snapshot["standalone"]["before_fees"]


def gapped(evidence, *indexes):
    step = timedelta(minutes=5)
    return evidence | {"defer_fill_terms": True, "gaps": [
        {"start": (START + i * step).isoformat(), "end": (START + (i + 1) * step).isoformat()}
        for i in indexes
    ]}


flat = (100, 100.5, 99.5, 100)


def level(close):
    return (close, close + 0.5, close - 0.5, close)


def test_gap_restarts_indicators_and_waits_for_a_fresh_signal(backup):
    binding = bind(backup, stop="Price")
    assert SavedStrategy(binding, market()).decision_bars() == 2
    # Index 4 is missing. The next two candles only rebuild the indicator.
    candles = bars(*[flat] * 5, level(101), level(102), level(103), level(99), level(105))
    result = run(binding, [c for i, c in enumerate(candles) if i != 4], evidence=gapped(market(), 4))
    after = result.bar_records[4:]
    assert [bar.signal for bar in after] == [None, None, None, None, "BUY"]
    assert all("rebuilding" in bar.decision_snapshot for bar in after[:2])
    assert not any("rebuilding" in bar.decision_snapshot for bar in after[2:])


def test_gap_carries_the_position_and_never_fills_inside_it(backup):
    binding = bind(backup)
    held = (102, 103, 101, 102)
    candles = bars(*[flat] * 3, level(101), held, held, (102, 120, 101, 118), held)
    kept = [c for i, c in enumerate(candles) if i != 6]  # The target print is inside the gap.
    result = run(binding, kept, evidence=gapped(market(), 6))
    assert [bar.position_size for bar in result.bar_records] == [0, 0, 0, 0, 3, 3, 3]
    assert not result.trades
    with pytest.raises(Blocked, match="Missing or misaligned"):
        run(binding, kept)


def test_pending_entry_is_cancelled_by_a_gap(backup):
    binding = bind(backup)
    candles = bars(*[flat] * 3, level(101), level(102), level(102))
    result = run(binding, [c for i, c in enumerate(candles) if i != 4], evidence=gapped(market(), 4))
    assert result.bar_records[3].signal == "BUY"
    assert not any(bar.executions for bar in result.bar_records)
    assert any(
        event["status"] == "Cancelled" and event["reason"].startswith("Candle gap")
        for event in result.bar_records[-1].decision_snapshot["orders"]
    )


def test_gaps_that_leave_nothing_to_evaluate_are_not_a_zero_trade_result(backup):
    binding = bind(backup, stop="Price")
    candles = bars(*[flat] * 7)
    assert evaluable(SavedStrategy(binding, gapped(market(), 6)), [], candles[:6])
    # Every second candle is missing, so the two-candle indicator never rebuilds.
    kept = [candles[i] for i in (0, 2, 4, 6)]
    assert not evaluable(SavedStrategy(binding, gapped(market(), 1, 3, 5)), [], kept)


def test_standalone_uses_terms_at_each_fill_and_records_them_for_replay(backup):
    binding = bind(backup, stop="Price")
    candle_series = bars(*prior, (102.05, 105, 101, 102.05), (96.15, 97, 95, 96.15))
    entry, exit = (bar.timestamp for bar in candle_series[-2:])
    evidence = market() | {"defer_fill_terms": True}
    original, = evidence["specifications"]
    undated = original | {"end": entry.isoformat(), "lot": None, "tick": None}
    old = original | {"start": entry.isoformat(), "known": entry.isoformat(),
                      "end": exit.isoformat(), "lot": 3}
    new = original | {"start": exit.isoformat(), "known": exit.isoformat(), "tick": "0.10", "lot": 3}
    evidence["specifications"] = [undated, old, new]

    result = run(binding, candle_series, evidence=evidence)
    payload = decode_stable_backtest_result_bytes(stable_backtest_result_bytes(result))
    fills = [
        event for bar in payload["bar_records"]
        for event in bar["decision_snapshot"]["orders"] if event["status"] == "Filled"
    ]
    assert [Decimal(event["fill_terms"]["tick"]) for event in fills] == [
        Decimal("0.05"), Decimal("0.10")
    ]
    assert [event["price"] for event in fills] == [102.05, 96.1]
    assert [event["fill_terms"]["lot"] for event in fills] == [3, 3]
    assert [event["filled"] for event in fills] == [9, 9]
    assert [event["fill_terms"]["effective_from"] for event in fills] == [
        entry.isoformat(), exit.isoformat()
    ]
    historical_journal(
        Account(1, "BACKTEST", "dated"), payload, str(binding.selection.identity), "1", "ABC"
    )

    incomplete = evidence | {"specifications": [undated, old, new | {"lot": None}]}
    partial = run(binding, candle_series, evidence=incomplete)
    (sale,) = [e for e in partial.bar_records[-1].decision_snapshot["orders"] if e["status"] == "Filled"]
    assert sale["fill_terms"]["assumed"] == ["lot size"] and sale["fill_terms"]["lot"] == 1
    conflicting = evidence | {"specifications": [old, old | {"lot": 1}]}
    with pytest.raises(MissingFillTerms, match="Conflicting listing records"):
        run(binding, candle_series, evidence=conflicting)


def test_standalone_limit_needs_no_terms_until_price_can_fill(backup):
    binding = bind(backup)
    binding.definition.rules["long"]["entryOrder"] = {"kind": "L", "limit": 95}
    evidence = market() | {"defer_fill_terms": True}
    evidence["specifications"][0].update(lot=None, tick=None)
    result = run(binding, bars(*prior, (102, 105, 95, 102)), evidence=evidence)
    assert result.bar_records[1].signal == "BUY"
    assert not any(record.executions for record in result.bar_records)
    filled = run(binding, bars(*prior, (102, 104, 94, 102)), evidence=evidence)
    assert filled.bar_records[-1].executions[0].quantity == 3


@pytest.mark.parametrize(
    "last,reason,price",
    [
        ((102, 115, 101, 110), "TAKE_PROFIT", 112),
        ((102, 115, 94, 110), "STOP_LOSS", 97),
    ],
)
def test_next_observation_and_ambiguity(backup, last, reason, price):
    binding = bind(backup)
    result = run(binding, bars(*prior, last))
    a, b, c = result.bar_records
    assert not a.signal and b.signal == "BUY" and not b.executions
    assert [(e.quantity, e.price) for e in c.executions] == [(3, 102), (3, price)]
    assert result.trades[0].exit_reason == reason
    assert c.equity == 100000 + 3 * (price - 102)
    assert c.decision_snapshot["revision"] == 1
    assert run(binding, bars(*prior, (104, 105, 103, 104))).bar_records[:2] == [a, b]


def test_no_gap_substitution_or_shrinking(backup):
    invalid = bind(backup, stop="Price")
    result = run(invalid, bars(*prior, (96, 98, 95, 97)))
    assert not result.bar_records[-1].executions and not result.trades
    fixed = bind(backup, size=25000)
    assert not run(fixed, bars(*prior, (102, 104, 99, 101))).bar_records[-1].executions


def test_bound_rules_survive_edits_and_archive(backup):
    binding = bind(backup)
    identity = binding.selection.identity
    with backup.owner.transaction() as (db, _):
        publish(db, identity, example_draft(8))
        assert binding.selection.bind(db) == binding
        manage(
            db,
            identity,
            2,
            uuid4(),
            4,
            Action(kind="Archive", confirm=True),
            lambda _: (True, True),
        )
        with pytest.raises(Conflict):
            binding.selection.bind(db)
    assert run(binding, bars(*prior, (102, 115, 101, 110))).trades
    with pytest.raises(Blocked):
        SavedStrategy(binding, dict(market(), interval="15m"))


def test_trailing_and_break_even_only_after_close(backup):
    binding = bind(backup)
    p = binding.definition.rules["long"]["protections"][0]
    del p["target"]
    p["adjustments"] = [
        {"basis": kind, "activation": move, "amount": {"op": "number", "value": n}}
        for kind, move, n in [("Lock", 5, 0), ("Points", 5, 4), ("Lock", 7, 6)]
    ]
    result = run(binding, bars(*prior, (102, 110, 98, 109), (109, 109, 107, 108)))
    first, last = result.bar_records[-2:]
    assert first.decision_snapshot["active_stop"] == 108
    assert len(first.executions) == 1 and last.executions[0].price == 108
    assert result.trades[0].exit_reason == "STOP_LOSS"


@pytest.mark.parametrize("limit,count", [("maxCandles", 1), ("maxMinutes", 5)])
def test_holding_limit_never_backdates_fill(backup, limit, count):
    b = bind(backup)
    b.definition.rules[limit] = count
    result = run(b, bars(*prior, (102, 108, 101, 107), (106, 109, 101, 108)))
    assert result.bar_records[-2].signal == "SELL"
    assert result.bar_records[-1].executions[0].price == 106


def test_registered_variant_and_paper_follow_backtest(backup):
    from types import SimpleNamespace

    from core.runtime.paper_candle_processor import PaperCandleProcessor
    from core.strategies.saved_strategy import PROCEDURE, registered_parameters
    from core.strategies.strategy_factory import create_registered_research_strategy

    b = bind(backup)
    params = registered_parameters(b, market())
    strategy = create_registered_research_strategy(
        PROCEDURE, SimpleNamespace(strategy_name=PROCEDURE, strategy_params=params)
    )
    assert strategy.research_parameters() == params
    assert strategy.binding == b
    paper = PaperCandleProcessor(
        strategy=strategy,
        runtime_context=RuntimeContext(
            execution_config=ExecutionConfig(
                slippage_enabled=False, brokerage_enabled=False
            )
        ),
        dataset_context=DatasetContext("ABC", "5m", "Asia/Kolkata"),
        initial_capital=100000,
        session_id="isolated",
    )
    candles = bars(*prior, (102, 105, 99, 103), (103, 113, 102, 110))
    reference = run(b, candles)
    for bar, record in zip(candles, reference.bar_records, strict=True):
        paper.on_candle(bar)
        assert tuple(paper.execution_engine.executions) == tuple(record.executions)
        assert (
            paper.execution_engine.portfolio_manager.snapshot().equity == record.equity
        )
    assert strategy.trades == 1 and strategy.position is None
    with pytest.raises(Blocked):
        SavedStrategy(params=dict(params, invalid=True))


def test_saved_rules_registered_qualification_and_wfa(backup, tmp_path):
    from core.strategies.saved_strategy import PROCEDURE, registered_parameters
    from tests.research.test_m96_candidate_bound_wfa import (
        _candles,
        _real_registered_fixture,
    )

    b = bind(backup)
    b.definition.rules.update(
        interval="15m",
        signal="instrument-1",
        execution="instrument-1",
        style="Positional",
        cutoff=None,
        leave=None,
    )
    candles = _candles(479)
    start = candles[0].timestamp
    end = candles[-1].timestamp + timedelta(minutes=15)
    m = market()
    m.update(signal="instrument-1", execution="instrument-1", interval="15m")
    m["specifications"][0].update(
        id="instrument-1", symbol="AAA", start=start, known=start, end=end
    )
    m["calendar"][0].update(opening=start, close=end, known=start)
    f = _real_registered_fixture(
        tmp_path,
        procedure=PROCEDURE,
        variant=registered_parameters(b, m),
        zone="Asia/Kolkata",
        provider="angelone",
    )
    (decision,) = f.service.evaluate_study_revision(
        f.registration.revision.study_revision_id
    )
    assert decision.wfa_verdict in {"FAIL", "PASS"} and decision.result_artifact_id
    f.wfa_store.verify_for_reuse(decision)
    from api.strategy_research import performance

    summary = performance(
        f.service,
        f.service.plan_resolver.resolve(f.trial.trial_id),
        [{"state": "SUCCEEDED"}],
        [
            {
                "result_artifact_id": decision.result_artifact_id,
                "historical_qualification_decision_id": f.historical_decision.decision_id,
            }
        ],
        [],
    )
    assert summary["Registered Backtest"]["completed_trade_count"] > 0
    assert summary["WFA"]["result"] == decision.result_artifact_id
    assert decision.wfa_verdict == "PASS"
    from api.research_workers import (
        Instrument,
        ProviderInstrumentBinding,
        StaticInstrumentRegistry,
    )
    from core.research.qualified_paper_campaign_service import (
        QualifiedPaperCampaignService,
    )
    from core.research.sqlite_paper_campaign_store import SQLitePaperCampaignStore

    registry = StaticInstrumentRegistry(
        instruments=(Instrument(instrument_id="instrument-1", symbol="AAA"),),
        provider_bindings=(
            ProviderInstrumentBinding(
                binding_id="test-listing",
                instrument_id="instrument-1",
                provider="angelone",
                provider_instrument_id="abc",
                provider_symbol="AAA",
                provider_exchange="NSE",
            ),
        ),
    )
    paper = QualifiedPaperCampaignService(
        catalog_store=f.catalog,
        artifact_store=f.artifact_store,
        qualification_store=f.qualification_store,
        wfa_store=f.wfa_store,
        campaign_store=SQLitePaperCampaignStore(f.database_path),
        plan_resolver=f.service.plan_resolver,
        execution_input_resolver=f.service.execution_input_resolver,
        software_identity_provider=f.service.software_identity_provider,
        executable_compatibility_checker=f.service.executable_compatibility_checker,
        instrument_registry=registry,
    )
    campaign = paper.create_campaign(decision.candidate_revision_id)
    assert (
        paper.prepare_session(
            campaign.campaign_id
        ).campaign_authority.execution_inputs.strategy.binding
        == b
    )


def test_incoming_paper_observations_recover_shared_funds_and_risk(backup, tmp_path):
    from core.market_data.live_market_update import LiveMarketUpdate
    from core.portfolio.financial_records import Account
    from core.portfolio.paper_records import PaperChange, PaperFinancialStore
    from core.runtime.paper_candle_processor import PaperCandleProcessor

    b = bind(backup)
    strategy = SavedStrategy(b, market())
    store = PaperFinancialStore(tmp_path / "separate", owner_id=1)
    with pytest.raises((ValueError, OSError)):
        strategy.connect_account(store, START)
    assert not store.path.exists()
    account = Account(1, "PAPER", "test")
    store.initialize(PaperChange(account, "opening", START, "OPEN", amount=15000.0))
    capital = strategy.connect_account(store, START)
    paper = PaperCandleProcessor(
        strategy=strategy,
        runtime_context=RuntimeContext(
            execution_config=ExecutionConfig(
                slippage_enabled=False, brokerage_enabled=False
            )
        ),
        dataset_context=DatasetContext("ABC", "5m", "Asia/Kolkata"),
        initial_capital=capital,
        session_id="isolated",
    )
    for bar in bars(*prior):
        paper.on_live_completed_candle(bar)
    at = START + timedelta(minutes=10, seconds=1)
    paper.on_live_market_update(LiveMarketUpdate(at, 102.0, 2500.0, 1), True)
    assert store.current().holdings[0].quantity == 3
    reopened = SavedStrategy(b, market())
    with pytest.raises(Blocked):
        reopened.connect_account(store, at)
    at += timedelta(seconds=1)
    paper.on_live_market_update(LiveMarketUpdate(at, 113.0, 2600.0, 2), False)
    assert not store.current().holdings
    assert reopened.connect_account(store, at) == 15033
    assert (
        reopened.trades == 1
        and reopened.daily_peak == 33
        and reopened.session_start == 15000
    )
    assert len([e for e in store.current().entries if e.fill]) == 2
