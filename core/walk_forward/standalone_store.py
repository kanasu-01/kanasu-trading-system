"""Saved Walk-Forward results, written once in the research database."""

import hashlib
import json
import zlib

from core.research.activities import Conflict

SCHEMA = """
CREATE TABLE IF NOT EXISTS walk_forward_results (
    id TEXT PRIMARY KEY NOT NULL REFERENCES activity_attempts(id),
    owner INTEGER NOT NULL CHECK(owner=1),
    created TEXT NOT NULL,
    summary TEXT NOT NULL,
    fingerprint TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS walk_forward_parts (
    result TEXT NOT NULL REFERENCES walk_forward_results(id),
    window INTEGER NOT NULL,
    part TEXT NOT NULL CHECK(part IN ('in','out')),
    payload BLOB NOT NULL,
    fingerprint TEXT NOT NULL,
    PRIMARY KEY(result, window, part)
);
"""

UNTRUSTED = "Saved Walk-Forward records can no longer be trusted. Check research storage."


def _digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


# What price preparation adds to an accepted run that had none yet.
PRICE_INPUTS = ("market", "preparation", "test_digest", "scored_request", "coverage")


def verify_walk_forward(db):
    """Restored runs keep their accepted inputs and whole, unchanged results."""
    for raw, before in db.execute(
        "SELECT a.configuration,p.configuration FROM activity_attempts a "
        "JOIN activity_attempts p ON p.id=a.previous "
        "WHERE json_extract(a.configuration,'$.walk_forward')"
    ):
        current, earlier = json.loads(raw), json.loads(before)
        if "market" not in earlier:
            # Retry of a run that stopped before its prices were saved.
            current = {k: v for k, v in current.items() if k not in PRICE_INPUTS}
        if current != earlier:
            raise ValueError("A Walk-Forward retry changed its accepted inputs")
    completed = [
        r[0] for r in db.execute(
            "SELECT id FROM activity_attempts WHERE state='completed' "
            "AND json_extract(configuration,'$.walk_forward')"
        )
    ]
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='walk_forward_results'").fetchone():
        if completed:
            raise ValueError("Missing Walk-Forward results")
        return
    saved = {}
    for key, raw, digest in db.execute("SELECT id,summary,fingerprint FROM walk_forward_results"):
        if _digest(raw.encode()) != digest:
            raise ValueError("Damaged Walk-Forward result")
        saved[key] = {
            (window["index"], part)
            for window in json.loads(raw)["windows"] if window["status"] == "Checked"
            for part in ("in", "out")
        }
    if set(completed) - set(saved):
        raise ValueError("Missing Walk-Forward results")
    found = {}
    for key, window, part, payload, digest in db.execute(
        "SELECT result,window,part,payload,fingerprint FROM walk_forward_parts"
    ):
        try:
            raw = zlib.decompress(payload)
        except zlib.error as exc:
            raise ValueError("Damaged Walk-Forward records") from exc
        if _digest(raw) != digest:
            raise ValueError("Damaged Walk-Forward records")
        found.setdefault(key, set()).add((window, part))
    if found != saved:
        raise ValueError("Incomplete Walk-Forward records")


class WalkForwardStore:
    def __init__(self, activities):
        self.activities = activities
        with activities.connection() as db:
            db.executescript("BEGIN IMMEDIATE;\n" + SCHEMA)

    def save(self, key, created, summary, parts):
        """Write the whole result at once. parts maps (window, part) to result bytes."""
        raw = json.dumps(summary, sort_keys=True, allow_nan=False, separators=(",", ":"))
        with self.activities.connection(True) as db:
            db.execute(
                "INSERT INTO walk_forward_results VALUES(?,1,?,?,?)",
                (key, created, raw, _digest(raw.encode())),
            )
            db.executemany(
                "INSERT INTO walk_forward_parts VALUES(?,?,?,?,?)",
                [
                    (key, window, part, zlib.compress(payload), _digest(payload))
                    for (window, part), payload in parts.items()
                ],
            )

    def exists(self, key) -> bool:
        with self.activities.connection() as db:
            return bool(
                db.execute("SELECT 1 FROM walk_forward_results WHERE id=?", (key,)).fetchone()
            )

    @staticmethod
    def _summary(row):
        if _digest(row["summary"].encode()) != row["fingerprint"]:
            raise Conflict(UNTRUSTED)
        return dict(json.loads(row["summary"]), id=row["id"], created=row["created"])

    def load(self, key):
        with self.activities.connection() as db:
            row = db.execute(
                "SELECT * FROM walk_forward_results WHERE id=? AND owner=1", (key,)
            ).fetchone()
        if not row:
            raise Conflict("Walk-Forward result not found. Refresh Past Results.")
        return self._summary(row)

    def all(self):
        """Newest first. A damaged row is left out of the list and fails on opening."""
        with self.activities.connection() as db:
            rows = db.execute(
                "SELECT * FROM walk_forward_results WHERE owner=1 ORDER BY created DESC, rowid DESC"
            ).fetchall()
        result = []
        for row in rows:
            try:
                result.append(self._summary(row))
            except Conflict:
                continue
        return result

    def part(self, key, window, part) -> bytes:
        with self.activities.connection() as db:
            row = db.execute(
                "SELECT payload,fingerprint FROM walk_forward_parts "
                "WHERE result=? AND window=? AND part=?",
                (key, window, part),
            ).fetchone()
        if not row:
            raise Conflict("This window part has no saved trades.")
        try:
            payload = zlib.decompress(row["payload"])
        except zlib.error as exc:
            raise Conflict(UNTRUSTED) from exc
        if _digest(payload) != row["fingerprint"]:
            raise Conflict(UNTRUSTED)
        return payload
