"""Private storage for the shared Paper portfolio. No execution or activation.

Each write holds the SQLite writer lock from verification through commit. The
ordered source events and head make missing events (including a lost tail)
detectable independently of the recorded effects. Recovery never creates a DB.
"""

import hashlib
import json
import os
import sqlite3
from contextlib import closing
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import TypeAdapter

from core.backup.maintenance import lease
from core.execution.execution_feedback import ConfirmedExecution
from core.execution.order import OrderHistory
from core.logging.events import emit
from core.portfolio.financial_records import (
    Account,
    Allocation,
    Entry,
    Journal,
    check_owner,
    identifier,
    require,
)
from core.security.store import SecurityStore


@dataclass(frozen=True)
class PaperChange:
    account: Account
    request_id: str
    at: datetime
    kind: Literal[
        "STALE",
        "DEPOSIT",
        "WITHDRAW",
        "LIMITS",
        "SESSION",
        "RESUME",
        "CONTRACT",
        "CONTRACT_EVENT",
        "EXIT_OBSERVATION",
        "DISTRIBUTION",
        "OPEN",
        "RESERVE",
        "RELEASE",
        "FILL",
        "VALUE",
        "REVERSE",
        "ARCHIVE",
        "ORDER",
    ]
    allocation: Allocation | None = None
    order_id: str | None = None
    amount: float | None = None
    fill: ConfirmedExecution | None = None
    target: str | None = None
    reason: str | None = None


_change = TypeAdapter(PaperChange)
_effects = TypeAdapter(list[Entry])
_FIELDS = {
    "STALE": {"allocation", "reason"},
    "DEPOSIT": {"amount"},
    "WITHDRAW": {"amount"},
    "SESSION": set(),
    "RESUME": set(),
    "LIMITS": {"reason"},
    "CONTRACT": {"allocation", "reason", "order_id"},
    "CONTRACT_EVENT": {"allocation", "reason"},
    "EXIT_OBSERVATION": {"allocation", "reason"},
    "DISTRIBUTION": {"allocation", "reason"},
    "OPEN": {"amount"},
    "ORDER": {"order_id", "reason"},
    "RESERVE": {"allocation", "order_id", "amount"},
    "RELEASE": {"target"},
    "FILL": {"allocation", "order_id", "fill"},
    "VALUE": {"allocation", "amount"},
    "REVERSE": {"target", "reason"},
    "ARCHIVE": set(),
}
_INITIAL = "kanasu.paper.v1"


class UnreconciledAccount(ValueError):
    def __init__(self, account):
        self.account = account
        emit("protection_only", "ERROR", service="Paper Trading", activity=account.account_id)
        super().__init__(f"Cannot verify {account.account_id}. New entries blocked.")


def paper_path(research_path):
    path = Path(research_path)
    return path.with_name(path.name + ".paper.sqlite3")


class _Period:
    def __init__(self):
        self.archived = False
        self.discrepancy = None
        self.references = {}
        self.journal = None
        self.orders = []
        self.attempts = {}
        self.expected_fills = {}

    def apply(self, change):
        at, kind, account = change.at, change.kind, change.account
        require(account.environment == "PAPER" and identifier(change.request_id)
                and at.utcoffset() is not None, "Invalid Paper event")
        require({k for k in ("order_id", "allocation", "amount", "fill", "target", "reason")
                 if getattr(change, k) is not None} == _FIELDS[kind], "Invalid event fields")
        if kind == "OPEN":
            require(self.journal is None, "Existing account cannot be reset")
            self.journal = Journal(account, at, change.amount)
            start = 0
        else:
            book = self.journal
            require(book and book.account == account and not self.archived, "Inactive account period")
            require(at >= book.entries[-1].timestamp, "Out of order Paper event")
            start = len(book.entries)
            if kind == "ORDER":
                event = json.loads(change.reason)
                require(
                    isinstance(event, dict)
                    and event.get("at") == at.isoformat()
                    and event.get("order") == change.order_id
                    and event.get("strategy")
                    and event.get("sequence", 0) > 0,
                    "Invalid order history",
                )
                require(
                    event["account"] == account.account_id
                    and event["order"].startswith(event["activity"] + "/"),
                    "Wrong Paper order account",
                )
                self.attempts.setdefault(event["activity"], OrderHistory()).receive(
                    event
                )
                self.orders.append(event)
                if event["status"] == "Filled":
                    self.expected_fills[change.order_id] = event
            elif kind == "RESERVE":
                book.reserve(at, change.order_id, change.allocation, change.amount)
            elif kind in ("RELEASE", "REVERSE"):
                target = self.references.get(change.target)
                require(target is not None, "Unknown financial reference")
                if kind == "RELEASE":
                    book.release(at, target)
                else:
                    book.reverse(at, target, change.reason)
            elif kind == "FILL":
                require(change.fill.timestamp == at, "Incorrect fill time")
                if event := self.expected_fills.pop(change.order_id, None):
                    require(
                        event["position"] == change.allocation.trade_id
                        and event["strategy"] == change.allocation.strategy
                        and str(event["revision"]) == change.allocation.revision
                        and event["filled"] == change.fill.quantity
                        and event["price"] == change.fill.price
                        and event["at"] == at.isoformat()
                        and event["event"] == change.fill.event
                        and event["charges"] == change.fill.charges.total_cost,
                        "Paper order and fill disagree",
                    )
                book.settle(change.fill, change.allocation, change.order_id)
            elif kind == "VALUE":
                book.value(at, change.allocation, change.amount)
            elif kind == "ARCHIVE":
                require(
                    not book.positions
                    and not book.reservations
                    and not book.contracts
                    and not book.obligations
                    and not book.dividends,
                    "Unresolved positions or orders",
                )
                self.archived = True
            else:
                from core.portfolio.settlement import apply_financial_event

                apply_financial_event(book, change)
            if book.risk.loss or book.risk.drawdown:
                for pending in list(book.reservations.values()):
                    book.release(at, pending)
        entries = self.journal.entries[start:]
        self.references.update((e.entry_id, e) for e in entries)
        return _effects.dump_json(entries)

    def history(self):
        require(not self.expected_fills, "Missing Paper order confirmation")
        return replace(
            self.journal.history(archived=self.archived, discrepancy=self.discrepancy),
            orders=tuple(self.orders),
        )


class _Log:
    def __init__(self):
        self.periods = {}
        self.requests = {}
        self.current = None
        self.digest = _INITIAL

    def apply(self, change, raw):
        account = change.account
        if change.kind == "OPEN":
            require(account not in self.periods and (not self.current or self.current.archived),
                    "A shared account already exists")
            self.current = self.periods[account] = _Period()
        require(self.current is not None, "Missing Paper account")
        require(change.request_id not in self.requests, "Duplicate Paper event")
        effects = self.current.apply(change)
        self.requests[change.request_id] = raw
        self.digest = hashlib.sha256(self.digest.encode() + raw).hexdigest()
        return effects

    @classmethod
    def read(cls, db):
        log = cls()
        for n, key, raw, effects in db.execute(
            "SELECT seq, request_id, source, effects FROM paper_events ORDER BY seq"
        ):
            change = _change.validate_json(raw, strict=True)
            require(n == len(log.requests) + 1 and key == change.request_id
                    and _change.dump_json(change) == raw, "Invalid source event")
            if log.apply(change, raw) != effects:
                log.current.discrepancy = (
                    f"Recorded balances for {change.account.account_id} disagree with verified "
                    "transactions. New entries blocked."
                )
        require(log.current and db.execute("SELECT n,digest FROM paper_head").fetchall()
                == [(len(log.requests), log.digest)], "Incomplete Paper history")
        return log


def validate_paper_records(db):
    log = _Log.read(db)
    for account, period in log.periods.items():
        if period.discrepancy:
            raise UnreconciledAccount(account)
    return {"paper_events": len(log.requests), "paper_periods": len(log.periods)}


class PaperFinancialStore:
    """Internal owner-only boundary. Use the configured research storage root."""

    def __init__(self, research_path, *, owner_id):
        check_owner(owner_id)
        self.owner_id = owner_id
        self.path = paper_path(research_path).absolute()

    def initialize(self, opening: PaperChange):
        """Explicit initial provisioning only. Never invoked by recovery."""
        require(opening.kind == "OPEN", "Opening event required")
        return self._access(opening.account, opening, create=True)

    def append(self, change: PaperChange):
        return self._access(change.account, change)

    def append_batch(self, changes, expected, states=None):
        """Commit each observation and all its financial effects together."""
        return self._access(changes[0].account, tuple(changes), expected=expected, states=states)

    def save_states(self, states):
        """Keep setup recovery states beside the money they describe."""
        with lease():
            SecurityStore._private(self.path)
            with closing(sqlite3.connect(self.path.as_uri() + "?mode=rw", uri=True)) as db, db:
                db.execute("PRAGMA trusted_schema=OFF")
                db.execute("BEGIN IMMEDIATE")
                self._write_states(db, states)

    def states(self):
        with lease():
            if not self.path.exists():
                return {}
            SecurityStore._private(self.path)
            with closing(sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)) as db:
                db.execute("PRAGMA trusted_schema=OFF")
                if not db.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='paper_states'"
                ).fetchone():
                    return {}
                return dict(db.execute("SELECT key, body FROM paper_states"))

    @staticmethod
    def _write_states(db, states):
        db.execute("CREATE TABLE IF NOT EXISTS paper_states(key TEXT PRIMARY KEY, body TEXT NOT NULL)")
        for key, body in states.items():
            if body is None:
                db.execute("DELETE FROM paper_states WHERE key=?", (key,))
            else:
                db.execute("INSERT INTO paper_states VALUES(?,?) ON CONFLICT(key) "
                           "DO UPDATE SET body=excluded.body", (key, body))

    def current(self):
        """Recover the existing shared period without creating or resetting funds."""
        try:
            with lease():
                SecurityStore._private(self.path)
                with closing(sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)) as db:
                    db.execute("PRAGMA trusted_schema=OFF")
                    db.execute("BEGIN")
                    history = _Log.read(db).current.history()
                    require(history.account.owner_id == self.owner_id, "Wrong owner")
                    return history
        except (sqlite3.Error, OSError, ValueError, TypeError, OverflowError, KeyError) as error:
            raise ValueError("Verify the existing shared Paper account before starting.") from error

    def recover(self, account):
        return self._access(account, None)

    def _access(self, account, change, create=False, expected=None, states=None):
        check_owner(account.owner_id)
        if account.owner_id != self.owner_id or account.environment != "PAPER":
            raise PermissionError("Wrong financial account")
        batch = []
        for item in (
            change if isinstance(change, tuple) else ([change] if change else [])
        ):
            require(item.account == account, "Wrong account in batch")
            change = item
            raw = _change.dump_json(change, warnings="error")
            change = _change.validate_json(raw, strict=True)
            raw = _change.dump_json(change)
            batch.append((change, raw))
        if create:
            # Reject a malformed opening before creating any storage.
            _Log().apply(change, raw)
        with lease():
            if create:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                try:
                    os.close(os.open(self.path, os.O_EXCL | os.O_CREAT | os.O_RDWR, 0o600))
                except FileExistsError:
                    create = False
            try:
                SecurityStore._private(self.path)
                with closing(sqlite3.connect(self.path.as_uri() + "?mode=rw", uri=True)) as db, db:
                    db.execute("PRAGMA trusted_schema=OFF")
                    db.execute("BEGIN IMMEDIATE" if change else "BEGIN")
                    if create:
                        db.execute("CREATE TABLE paper_events(seq INTEGER PRIMARY KEY, "
                                   "request_id TEXT NOT NULL UNIQUE, source BLOB NOT NULL, "
                                   "effects BLOB NOT NULL)")
                        db.execute("CREATE TABLE paper_head(id INTEGER PRIMARY KEY CHECK(id=1), "
                                   "n INTEGER NOT NULL, digest TEXT NOT NULL)")
                        log = _Log()
                    else:
                        try:
                            log = _Log.read(db)
                        except (TypeError, ValueError, OverflowError, KeyError, PermissionError):
                            raise UnreconciledAccount(account) from None

                    period = log.periods.get(account)
                    if period and period.discrepancy:
                        emit("protection_only", "ERROR", service="Paper Trading",
                             activity=account.account_id)
                    if change is None:
                        if period is None:
                            raise UnreconciledAccount(account)
                        return period.history()

                    prior = [c.request_id in log.requests for c, _ in batch]
                    require(not any(prior) or all(prior), "Incomplete retry")
                    if all(prior):
                        require(
                            all(log.requests[c.request_id] == b for c, b in batch),
                            "Conflicting retry",
                        )
                        return period.history()
                    for change, raw in batch:
                        if log.current and log.current.discrepancy:
                            # Reliable source fills and their complete chain still
                            # prove ownership and quantity for a full exit.
                            if not (
                                change.kind in ("RELEASE", "ORDER")
                                or (
                                    change.kind == "FILL"
                                    and change.fill
                                    and change.fill.event
                                    in ("SELL", "STOP_EXIT", "TARGET_EXIT")
                                )
                            ):
                                raise UnreconciledAccount(account)
                        effects = log.apply(change, raw)
                        n = len(log.requests)
                        db.execute(
                            "INSERT INTO paper_events VALUES(?,?,?,?)",
                            (n, change.request_id, raw, effects),
                        )
                    require(
                        not log.current.expected_fills,
                        "Missing Paper order confirmation",
                    )
                    if expected:
                        from core.portfolio.financial_records import matches

                        history = log.current.history()
                        require(
                            matches(history.entries[-1].equity, expected[0])
                            and matches(history.available, expected[1]),
                            "Shared account changed. Reconcile Paper orders.",
                        )
                    db.execute("INSERT INTO paper_head VALUES(1,?,?) ON CONFLICT(id) "
                               "DO UPDATE SET n=excluded.n,digest=excluded.digest", (n, log.digest))
                    if states:
                        self._write_states(db, states)
                    return log.current.history()
            except (sqlite3.Error, OSError):
                raise UnreconciledAccount(account) from None
