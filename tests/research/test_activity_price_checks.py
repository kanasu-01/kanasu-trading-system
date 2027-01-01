"""Checking a test's pinned prices must not hold the research write lock."""

import sqlite3
from contextlib import closing, contextmanager
from types import SimpleNamespace

import pytest

from core.market_data import retention
from core.research.activities import Activities, Conflict


@contextmanager
def no_history():
    yield None


def test_prices_are_checked_before_the_write_lock_and_confirmed_under_it(tmp_path, monkeypatch):
    path = tmp_path / "research.sqlite3"
    sqlite3.connect(path).close()
    store = Activities.__new__(Activities)
    store.path = path
    steps = []

    def check(history, payload, *, research, restoring=False):
        with closing(sqlite3.connect(path, timeout=0, isolation_level=None)) as other:
            other.execute("BEGIN IMMEDIATE")  # Fails if the write lock is held.
            other.execute("ROLLBACK")
        steps.append("checked")

    archive = SimpleNamespace(connection=no_history)
    rows = iter([{1: "a"}, {1: "a"}, {1: "changed"}])
    monkeypatch.setattr(retention, "check_pins", check)
    monkeypatch.setattr(retention, "pin_rows", lambda history, payload: next(rows))
    checked = store._check_pins_first({}, archive)
    store._confirm_pins(archive, {}, checked)
    with pytest.raises(Conflict, match="Prices changed"):
        store._confirm_pins(archive, {}, checked)
    assert steps == ["checked"]
