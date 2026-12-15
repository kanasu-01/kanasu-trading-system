from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import sqlite3

import pytest

from core.execution.brokerage_model import BrokerageResult
from core.execution.execution_feedback import ConfirmedExecution
from core.portfolio.financial_records import Account, Allocation
from core.portfolio.paper_records import (
    PaperChange, PaperFinancialStore, UnreconciledAccount, validate_paper_records,
)

TIME = datetime(2026, 6, 1, tzinfo=timezone.utc)
ACCOUNT = Account(1, "PAPER", "first")
OTHER = Account(1, "PAPER", "second")
A = Allocation(ACCOUNT, "alpha", "rev-1", "AAA", "first-trade")
B = Allocation(ACCOUNT, "beta", "rev-2", "BBB", "second-trade")
OPEN = PaperChange(ACCOUNT, "initial", TIME, "OPEN", amount=1000)


def fill(order="buy", allocation=A, event="BUY", price=100, net=None, quantity=5):
    execution = ConfirmedExecution(
        event, allocation.symbol, TIME, price, price, quantity, BrokerageResult(1, 1, 2), net,
    )
    return PaperChange(ACCOUNT, order, TIME, "FILL", allocation, order, fill=execution)


def reserve(order, amount, allocation=A):
    return PaperChange(ACCOUNT, order + "-reserve", TIME, "RESERVE", allocation, order, amount)


@pytest.fixture
def store(tmp_path):
    ledger = PaperFinancialStore(tmp_path / "research", owner_id=1)
    ledger.initialize(OPEN)
    return ledger


def sql(store, statement):
    with closing(sqlite3.connect(store.path)) as db, db:
        db.execute(statement)


def test_shared_account_replay_and_archive(store, tmp_path):
    opening, = store.initialize(OPEN).entries
    assert opening.allocation is opening.order_id is None
    assert opening.amount == opening.equity == 1000
    reserved = store.append(reserve("buy", 600))
    assert reserved.available == 400 and reserved.entries[-1].equity == 1000
    with pytest.raises(ValueError):
        store.append(fill("other", B))
    first = store.append(fill())
    assert [r.kind for r in first.entries] == ["OPENING", "RESERVE", "RELEASE", "BUY", "CHARGE"]
    assert first.available == 498
    assert first.entries[-1].equity == 998
    assert first.entries[-1].linked_entry == first.entries[-2].entry_id
    with pytest.raises(ValueError):
        store.append(fill("over", B))
    second = store.append(fill("other", B, price=80))
    assert second.available == 96 and second.entries[-1].equity == 996
    mark = store.append(PaperChange(ACCOUNT, "quote", TIME, "VALUE", A, amount=110))
    assert mark.available == 96 and mark.entries[-1].equity == 1046
    assert mark.entries[-1].amount == 50
    assert mark.entries[-1].allocation == A
    assert mark.entries[-2].allocation == B
    assert len(set(e.entry_id for e in mark.entries)) == len(mark.entries)
    assert all(e.timestamp == TIME for e in mark.entries)
    reopened = PaperFinancialStore(tmp_path / "research", owner_id=1)
    assert reopened.recover(ACCOUNT) == mark
    assert [(h.allocation, h.quantity, h.mark, h.marked_at) for h in mark.holdings] == [
        (A, 5, 110, TIME), (B, 5, 80, TIME),
    ]
    assert mark.unrealized_pnl == 46 and mark.realized_pnl == 0
    assert reopened.append(fill()) == mark
    assert reopened.initialize(OPEN) == mark
    archive = PaperChange(ACCOUNT, "archive", TIME, "ARCHIVE")
    with pytest.raises(ValueError):
        reopened.append(archive)
    reopened.append(fill("exit", A, "SELL", 110, 46))
    closed = reopened.append(fill("stop", B, "STOP_EXIT", 60, -104))
    assert closed.available == closed.entries[-1].equity == 942
    assert not closed.holdings and closed.realized_pnl == -58
    archived = reopened.append(archive)
    assert archived.archived and not archived.allows_new_entries
    assert archived.entries == closed.entries
    new = reopened.append(replace(OPEN, account=OTHER, request_id="new-period", amount=500))
    assert new.available == 500 and new.allows_new_entries
    assert store.recover(ACCOUNT) == archived
    with pytest.raises(ValueError):
        store.append(reserve("new", 100))
    with pytest.raises(ValueError):
        store.append(PaperChange(OTHER, "cross", TIME, "REVERSE",
                                 target=closed.entries[-1].entry_id, reason="wrong account"))


@pytest.mark.parametrize("owner", [0, 2, True, "1", None])
def test_wrong_owner_cannot_open_store_or_account(tmp_path, owner):
    with pytest.raises(PermissionError):
        PaperFinancialStore(tmp_path / "research", owner_id=owner)
    with pytest.raises(PermissionError):
        Account(owner, "PAPER", "first")


def test_wrong_environment_and_missing_storage_never_initialize(tmp_path):
    store = PaperFinancialStore(tmp_path / "empty", owner_id=1)
    with pytest.raises(UnreconciledAccount):
        store.recover(ACCOUNT)
    with pytest.raises(UnreconciledAccount):
        store.append(fill())
    with pytest.raises(PermissionError):
        store.initialize(replace(OPEN, account=Account(1, "BACKTEST", "run")))
    assert not store.path.exists()


def test_conflicts_do_not_change_history(store):
    before = store.append(fill())
    for change in (
        replace(OPEN, amount=999), replace(OPEN, request_id="more"),
        replace(OPEN, request_id="more", account=OTHER),
        fill(price=101), replace(fill(), request_id="retry"), fill("different-order"),
        fill("wrong", replace(A, account=OTHER)), fill("x", B, "STOP_EXIT", 100, -4),
        fill("x", replace(A, revision="other"), "SELL", 100, -4),
        fill("x", replace(A, strategy="other"), "SELL", 100, -4),
        fill("x", A, "SELL", 100, -4, quantity=1), fill("x", A, "SELL", 100, 0),
        replace(reserve("other", 1, B), at=TIME - timedelta(seconds=1)),
        PaperChange(ACCOUNT, "invalid", TIME, "VALUE", A, amount=float("nan")),
        replace(fill("x", B), fill=replace(fill("x", B).fill, charges=BrokerageResult(1, 1, 0))),
    ):
        with pytest.raises(ValueError):
            store.append(change)
    assert store.recover(ACCOUNT) == before


def test_corrections_are_linked_once_and_never_erase_the_original(store):
    first = store.append(reserve("cancel", 100))
    correction = PaperChange(ACCOUNT, "undo", TIME, "REVERSE",
                             target=first.entries[-1].entry_id, reason="incorrect reservation")
    after = store.append(correction)
    assert after.available == 1000 and after.entries[-1].amount == -100
    assert after.entries[:-1] == first.entries
    assert after.entries[-1].linked_entry == first.entries[-1].entry_id
    assert store.append(correction) == after
    with pytest.raises(ValueError):
        store.append(replace(correction, request_id="again"))
    bought = store.append(fill())
    refund = replace(correction, request_id="refund", target=bought.entries[-1].entry_id,
                     reason="erroneous entry charge")
    corrected = store.append(refund)
    assert corrected.available == 500 and corrected.entries[-1].equity == 1000
    assert corrected.entries[-1].allocation == A
    assert corrected.entries[:-1] == bought.entries
    closed = store.append(fill("sell", A, "SELL", 101, 3))
    assert closed.available == 1003
    final = store.append(replace(refund, request_id="refund2", target=closed.entries[-1].entry_id))
    assert final.available == 1005 and store.recover(ACCOUNT) == final
    for row in (bought.entries[-1], bought.entries[-2], bought.entries[0]):
        with pytest.raises(ValueError):
            store.append(replace(refund, request_id="again", target=row.entry_id))


def test_write_failure_rolls_back_and_lost_response_is_idempotent(store):
    before = store.recover(ACCOUNT)
    sql(store, """CREATE TRIGGER interrupt BEFORE UPDATE ON paper_head
                  BEGIN SELECT RAISE(ABORT, 'interrupted'); END""")
    with pytest.raises(UnreconciledAccount):
        store.append(fill())
    assert store.recover(ACCOUNT) == before
    sql(store, "DROP TRIGGER interrupt")
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(store.append, [fill()] * 3))
    assert results == [store.recover(ACCOUNT)] * 3
    assert results[0].available == 498


@pytest.mark.parametrize("damage", [
    "DELETE FROM paper_events WHERE seq=1",
    "DELETE FROM paper_events WHERE seq=2",
    "DELETE FROM paper_events WHERE seq=3",
    "UPDATE paper_events SET source=x'00' WHERE seq=2",
    "UPDATE paper_head SET digest='changed'",
    "UPDATE paper_events SET request_id='different' WHERE seq=1",
])
def test_incomplete_source_blocks_unverifiable_activity(store, damage):
    store.append(fill())
    store.append(PaperChange(ACCOUNT, "mark", TIME, "VALUE", A, amount=99))
    sql(store, damage)
    with pytest.raises(UnreconciledAccount, match=ACCOUNT.account_id):
        store.recover(ACCOUNT)
    with pytest.raises(UnreconciledAccount):
        store.initialize(OPEN)
    with pytest.raises(UnreconciledAccount):
        store.append(fill("stop", A, "STOP_EXIT", 99, -9))


def test_discrepancy_allows_only_proven_position_exit(store):
    store.append(fill())
    sql(store, "UPDATE paper_events SET effects=x'00' WHERE seq=2")
    loaded = store.recover(ACCOUNT)
    assert not loaded.allows_new_entries and ACCOUNT.account_id in loaded.discrepancy
    with pytest.raises(UnreconciledAccount):
        store.append(fill("other", B, price=10))
    with pytest.raises(UnreconciledAccount):
        store.append(reserve("reserve", 10, B))
    with pytest.raises(ValueError):
        store.append(fill("bad", B, "STOP_EXIT", 95, -29))
    after = store.append(fill("good", A, "STOP_EXIT", 95, -29))
    assert after.available == 971 and after.discrepancy
    assert store.recover(ACCOUNT) == after
    with closing(sqlite3.connect(store.path)) as db, pytest.raises(UnreconciledAccount):
        validate_paper_records(db)
