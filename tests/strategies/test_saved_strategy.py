from datetime import timedelta
from uuid import uuid4

import pytest

from core.backtest.backtest_engine import BacktestEngine
from core.config.execution_config import ExecutionConfig
from core.entities.candle import Candle
from core.research.activities import Conflict
from core.runtime.dataset_context import DatasetContext
from core.runtime.runtime_context import RuntimeContext
from core.strategies.library import Action, Selection, manage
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


def run(binding, candles, capital=100000):
    engine = BacktestEngine(
        SavedStrategy(binding, market()),
        capital,
        RuntimeContext(
            execution_config=ExecutionConfig(
                slippage_enabled=False, brokerage_enabled=False
            )
        ),
        DatasetContext("ABC", "5m", "Asia/Kolkata"),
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
