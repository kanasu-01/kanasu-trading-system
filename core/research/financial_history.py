"""Bind immutable financial journals to the existing research evidence.

The deterministic result fingerprint intentionally excludes the physical run.
The per-attempt journal belongs to its immutable evidence row, which commits
together with the result reference. Fills and marks live in the result itself.
"""

import json
from dataclasses import asdict
from datetime import datetime

from core.execution.brokerage_model import BrokerageResult
from core.execution.execution_feedback import ConfirmedExecution
from core.execution.order import OrderHistory
from core.logging.events import emit
from core.portfolio.financial_records import (
    Account,
    Allocation,
    Journal,
    matches,
    require,
)
from core.research.reproducibility import canonical_fingerprint


class FinancialDetailsUnavailable(ValueError):
    """Older results may still support their original reports and Replay."""


def historical_journal(account, result, strategy, revision, symbol):
    bars = result["bar_records"]
    if not bars or "initial_capital" not in result:
        raise FinancialDetailsUnavailable("Historical financial records unavailable")
    journal = Journal(account, bars[0]["timestamp"], result["initial_capital"])
    transitions = OrderHistory()
    for index, bar in enumerate(bars):
        at = bar["timestamp"]
        snapshot = bar.get("decision_snapshot", {})
        events = snapshot.get("orders")
        if events is not None:
            fills = []
            for event in events:
                transitions.receive(event)
                if event["status"] == "Filled":
                    fills.append(event)
            require(len(fills) == len(bar["executions"]), "Missing confirmed execution")
        for offset, raw in enumerate(bar["executions"]):
            fill = ConfirmedExecution(**{**raw, "charges": BrokerageResult(**raw["charges"])})
            require(fill.symbol == symbol and fill.timestamp == at, "Incorrect execution binding")
            # Recorded bar and fill indices identify the actual opening fill,
            # even with more than one fill at the same timestamp.
            if events is not None:
                event = fills[offset]
                require(
                    datetime.fromisoformat(event["at"]) == fill.timestamp
                    and event["price"] == fill.price
                    and event["reference"] == fill.reference_price
                    and event["event"] == fill.event
                    and event["filled"] == fill.quantity
                    and event["charges"] == fill.charges.total_cost,
                    "Order and fill disagree",
                )
                if fill.event == "BUY":
                    hold = journal.reservations.get(event["order"])
                    if event.get("fill_terms"):
                        require(hold is None and event["released"] == 0, "Unexpected reservation")
                    else:
                        require(
                            hold and hold.amount == event["released"], "Missing reservation"
                        )
                        journal.release(at, hold)
                else:
                    require(
                        journal.positions[symbol].trade_id == event["position"],
                        "Wrong exit allocation",
                    )
            if fill.event == "BUY":
                allocation = Allocation(
                    account,
                    strategy,
                    revision,
                    symbol,
                    event["position"] if events is not None else f"{index}/{offset}",
                )
            else:
                allocation = journal.positions.get(symbol)
                require(allocation is not None, "Missing opening execution")
            journal.settle(fill, allocation)
            if events is not None and event.get("proceeds_release"):
                due = event["proceeds_release"]
                journal.portfolio.restricted[(allocation, due)] = max(
                    0, fill.price * fill.quantity - fill.charges.total_cost
                )
        if snapshot and "financial_time" in snapshot:
            stamp = datetime.fromisoformat(snapshot["financial_time"])
            for key in list(journal.portfolio.restricted):
                due = key[1]
                if due != "Unresolved" and datetime.fromisoformat(due) <= stamp:
                    del journal.portfolio.restricted[key]
            require(
                matches(
                    snapshot["outstanding_proceeds"],
                    sum(journal.portfolio.restricted.values()),
                ),
                "Unreconciled proceeds",
            )
        if journal.positions:
            journal.value(at, journal.positions[symbol], bar["close"])
        if events is not None:
            for event in events:
                oid = event["order"]
                stamp = datetime.fromisoformat(event["at"])
                if event["status"] == "Accepted" and event["reserved"]:
                    journal.reserve(
                        stamp,
                        oid,
                        Allocation(
                            account, strategy, revision, symbol, event["position"]
                        ),
                        event["reserved"],
                    )
                elif event["status"] != "Filled" and event.get("released"):
                    journal.release(stamp, journal.reservations[oid])
            require(
                matches(snapshot["reserved"], journal.reserved)
                and (
                    "financial_time" not in snapshot
                    or matches(snapshot["available_funds"], journal.available)
                ),
                "Incorrect available cash",
            )
        state = journal.portfolio
        require(matches(state.cash, bar["cash"]) and matches(state.equity, bar["equity"])
                and state.position_size == bar["position_size"]
                and matches(state.position_value, bar["financials"]["position_value"])
                and matches(state.realized_pnl, bar["financials"]["net_realized_pnl"]),
                "Historical account does not reconcile")
    require(
        all(
            row["status"]
            in ("Filled", "Expired", "Rejected", "Cancelled", "Outstanding")
            for row in transitions.last.values()
        ),
        "Unresolved historical order",
    )
    require(not journal.reservations, "Unreleased historical reservation")
    return journal.history()


def _records(history, strategy, revision, symbol):
    # Shared bindings occur once. Sequence and execution references are
    # account-local. A mark references the recorded close at its timestamp.
    return json.dumps(dict(
        account=asdict(history.account), strategy=strategy, revision=revision, symbol=symbol,
        rows=[(row.sequence, row.timestamp.isoformat(), row.kind, row.amount, row.cash,
               row.equity, row.allocation.trade_id if row.allocation else None,
               row.order_id, row.linked_entry) for row in history.entries],
    ), separators=(",", ":"), allow_nan=False)


def backtest_records(evidence_id, manifest, result, repository_revision):
    strategy = manifest["strategy_name"]
    symbol = manifest["dataset_context"]["symbol"]
    revision = canonical_fingerprint(
        (strategy, manifest["strategy_params"], repository_revision),
        schema="kanasu.executed-strategy.v1",
    )
    history = historical_journal(Account(1, "BACKTEST", evidence_id), result, strategy,
                                 revision, symbol)
    return history, _records(history, strategy, revision, symbol)


def verify_backtest_records(evidence, manifest, result):
    provenance = dict(evidence.provenance)
    if "financial_version" not in provenance and "financial_records" not in provenance:
        return None
    try:
        history, expected = backtest_records(
            evidence.evidence_id, manifest, result, evidence.repository_revision,
        )
        require(provenance.get("financial_version") == "1"
                and provenance.get("financial_records") == expected,
                f"Unreconciled Backtest account {history.account.account_id}")
        return history
    except (TypeError, ValueError, KeyError, OverflowError):
        emit("result_unverified", "ERROR", service="Backtesting", activity=evidence.evidence_id)
        raise


def wfa_accounts(run_id, result, strategy, revision, symbol):
    """The approved fixed-candidate WFA has one IS and one OOS per window."""
    from core.research.reproducibility import stable_backtest_result_payload

    accounts = []
    for window in result.windows:
        evaluation, = window.optimization_result.evaluations
        for phase, source in (("IS", evaluation.backtest_result), ("OOS", window.backtest_result)):
            require(source is not None, "Missing scored WFA result")
            account = Account(1, phase, f"{run_id}/{window.window_index}")
            payload = stable_backtest_result_payload(source)
            # Strategy debug state is unnecessary for financial recovery.
            for bar in payload["bar_records"]:
                snapshot = bar["decision_snapshot"]
                bar["decision_snapshot"] = {
                    k: snapshot[k]
                    for k in (
                        "orders",
                        "reserved",
                        "financial_time",
                        "delivery_status",
                        "charge_mode",
                        "available_funds",
                        "outstanding_proceeds",
                        "execution_interval",
                        "primary_interval",
                        "confirmation",
                        "sufficient_liquidity",
                    )
                    if k in snapshot
                }
            history = historical_journal(account, payload, strategy, revision, symbol)
            accounts.append(dict(result=payload, records=_records(history, strategy, revision, symbol)))
    return dict(run_id=run_id, symbol=symbol, accounts=accounts)


def verify_wfa_accounts(payload, *, owner_id, expected_windows=None, symbol=None):
    """Recover both scored histories without running a strategy or funding stitched equity."""
    from types import SimpleNamespace
    from uuid import UUID

    from core.backtest.performance_metrics import PerformanceMetrics
    from core.portfolio.financial_records import check_owner
    from core.research.reproducibility import validate_stable_backtest_result_payload

    check_owner(owner_id)
    if "financial_accounts" not in payload:
        raise FinancialDetailsUnavailable("Older WFA has no scored account records")
    data = payload["financial_accounts"]
    require(isinstance(data, dict) and set(data) == {"run_id", "symbol", "accounts"}
            and isinstance(data["run_id"], str) and UUID(data["run_id"]).hex == data["run_id"]
            and isinstance(data["accounts"], list)
            and len(data["accounts"]) == 2 * len(payload["windows"])
            and (symbol is None or symbol == data["symbol"]), "Invalid WFA account set")
    strategy = payload["strategy_procedure_id"]
    revision = payload["candidate_revision_id"]
    histories = []
    if expected_windows is not None:
        require(len(expected_windows) == len(payload["windows"]), "Missing scored window")
    for i, window in enumerate(payload["windows"]):
        for phase in ("IS", "OOS"):
            account = Account(owner_id, phase, f"{data['run_id']}/{i}")
            item = data["accounts"][len(histories)]
            require(isinstance(item, dict) and set(item) == {"result", "records"},
                    "Invalid scored account")
            result = validate_stable_backtest_result_payload(item["result"])
            bars = result["bar_records"]
            train = phase == "IS"
            bounds = window["train_scored" if train else "test_scored"]
            require(result.get("initial_capital") == payload["initial_capital"]
                    and len(bars) == bounds["count"]
                    and bars[0]["timestamp"] == bounds["first_timestamp"]
                    and bars[-1]["timestamp"] == bounds["last_timestamp"]
                    and (train or result["equity_curve"] == window["oos_equity_curve"]),
                    f"Wrong evaluation for account {account.account_id}")
            if expected_windows is not None:
                expected = expected_windows[i]
                candles = expected.train_bars if train else expected.test_bars
                require(len(bars) == len(candles) and all(
                    all(bar[key] == value for key, value in asdict(candle).items())
                    for bar, candle in zip(bars, candles)
                ), "WFA valuations do not match scored candles")
            history = historical_journal(account, result, strategy, revision, data["symbol"])
            metrics = PerformanceMetrics.summarize_backtest(SimpleNamespace(
                initial_capital=result["initial_capital"],
                bar_records=[SimpleNamespace(equity=b["equity"]) for b in bars],
                trades=[SimpleNamespace(**trade) for trade in result["trades"]],
            ))
            expected_metrics = (window["optimization_evaluations"][0]["metrics"]
                                if train else window["test_metrics"])
            require(item["records"] == _records(history, strategy, revision, data["symbol"])
                    and all(expected_metrics[k] == v for k, v in metrics.items()),
                    f"Unreconciled WFA account {account.account_id}")
            histories.append(history)
    return tuple(histories)


def recover_wfa_accounts(payload, artifact_store, *, owner_id):
    """Verify the original observation boundaries even after a candidate expires."""
    from core.portfolio.financial_records import check_owner
    from core.research.models.dataset_reference import decode_dataset_reference_bytes
    from core.walk_forward.window_generator import WalkForwardWindowGenerator

    check_owner(owner_id)
    if "financial_accounts" not in payload:
        raise FinancialDetailsUnavailable("Older WFA has no scored account records")
    source = decode_dataset_reference_bytes(
        artifact_store.load_bytes(payload["source_dataset_reference_artifact_id"])
    ).identity
    require(source.dataset_id == payload["source_dataset_id"]
            and source.instrument_id == payload["instrument_id"], "Wrong WFA dataset")
    windows = tuple(WalkForwardWindowGenerator(**payload["wfa_configuration"]).generate(
        list(source.candles), prehistory_bars=payload["resolved_prehistory_bars"],
    ))
    return verify_wfa_accounts(payload, owner_id=owner_id, expected_windows=windows)
