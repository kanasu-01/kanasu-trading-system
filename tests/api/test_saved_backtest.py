from datetime import datetime, timedelta
from pathlib import Path

import pytest

import api.backtest_application as application
from api.models.backtest_models import BacktestRunRequest
from api.routes.backtest_routes import saved_backtest, saved_backtests
from core.config.app_config import AppConfig
from core.entities.candle import Candle
from core.research.software_identity import SoftwareIdentity


START = datetime.fromisoformat("2026-01-05T09:15:00+05:30")


class LocalFixture:
    def retrieve(self, context, request):
        data = [(99, 98, 99), (100, 99, 100), (100, 97, 99),
                (100, 99, 100), (100, 99, 105)]
        return [
            Candle(START + timedelta(minutes=15 * i), o, max(o, c) + 1, low, c, 1000)
            for i, (o, low, c) in enumerate(data)
        ]


@pytest.fixture
def execute(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    config = AppConfig(research_database_path="research.sqlite", research_artifact_root="artifacts")
    monkeypatch.setattr(application, "load_app_config", lambda: config)

    def run(exact=True):
        class Identity:
            def resolve(self):
                return SoftwareIdentity("a" * 40, exact)

        return application.execute_backtest_request(
            BacktestRunRequest(
                symbol="RELIANCE", timeframe="15m", strategy_id="sma_crossover",
                start=START, end=START + timedelta(minutes=75), timezone="Asia/Kolkata",
                initial_capital=10000, strategy_params={"fast_period": 1, "slow_period": 2},
            ),
            historical_source=LocalFixture(), software_identity_provider=Identity(),
        )
    return run


@pytest.mark.parametrize("exact", [True, False])
def test_reopen_exact_saved_evidence_without_execution(execute, monkeypatch, exact):
    assert saved_backtests() == []
    first = execute(exact)
    second = execute(exact)
    assert first.evidence_id != second.evidence_id
    assert first.evidence_status == ("ACCEPTED" if exact else "INCOMPLETE")
    assert {row["evidence_id"] for row in saved_backtests()} == {first.evidence_id, second.evidence_id}
    monkeypatch.setattr(application, "create_strategy", lambda *_: pytest.fail("rerun"))
    monkeypatch.setattr(application, "execute_backtest_candles", lambda **_: pytest.fail("rerun"))
    before = {p: p.read_bytes() for p in Path(".").rglob("*") if p.is_file()}
    for result in (second, first):
        saved = saved_backtest(result.evidence_id)
        assert saved.model_dump(mode="json") == result.model_dump(mode="json")
        assert saved.summary.completed_trade_count == 1
        assert saved.summary.completed_trade_transaction_cost_total == pytest.approx(3.01)
        assert saved.summary.account_pnl == pytest.approx(49.639)
        assert saved.summary.net_realized_pnl == pytest.approx(-42.891)
        assert [f.event for f in saved.bar_records[2].executions] == ["BUY", "STOP_EXIT"]
        assert saved.bar_records[-1].financials.total_incurred_charges == 4.53
        assert saved.equity_curve[-1].equity == pytest.approx(10049.639)
    assert before == {p: p.read_bytes() for p in Path(".").rglob("*") if p.is_file()}


def test_missing_and_corrupt_evidence_block_display(execute):
    assert saved_backtest("absent").status_code == 404
    result = execute()
    for path in Path("artifacts").rglob("*.json"):
        if b"bar_records" in path.read_bytes():
            path.write_bytes(b"{}")
    assert saved_backtest(result.evidence_id).status_code == 409


def test_legacy_result_remains_intact_and_unavailable(execute, monkeypatch):
    original = application.execute_backtest_candles

    def legacy(**kwargs):
        from dataclasses import replace
        result = original(**kwargs)
        return replace(result, initial_capital=None, bar_records=[
            replace(bar, executions=None, financials=None) for bar in result.bar_records
        ])

    monkeypatch.setattr(application, "execute_backtest_candles", legacy)
    result = execute()
    before = {p: p.read_bytes() for p in Path(".").rglob("*") if p.is_file()}
    response = saved_backtest(result.evidence_id)
    assert response.status_code == 409
    assert b"legacy_result" in response.body
    assert b"unavailable" in response.body
    assert before == {p: p.read_bytes() for p in Path(".").rglob("*") if p.is_file()}


def test_execution_cannot_substitute_a_different_valuation_candle(execute, monkeypatch):
    from dataclasses import replace
    original = application.execute_backtest_candles

    def substitute(**kwargs):
        # All resulting cash and trade calculations are internally consistent,
        # but the new mark does not belong to the prepared dataset.
        candles = kwargs["candles"]
        candles[-1] = replace(candles[-1], close=104)
        return original(**kwargs)

    monkeypatch.setattr(application, "execute_backtest_candles", substitute)
    with pytest.raises(ValueError, match="observations do not match"):
        execute()
    assert saved_backtests() == []
