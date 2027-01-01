"""Request and attempt metadata in the research catalog. Results stay in evidence."""

import hashlib
import json
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid5

from core.portfolio.financial_records import check_owner
from core.runtime.activity import Cancelled

ACTIVE = ("queued", "preparing", "running", "finalizing", "stopping")
SCHEMA = """
CREATE TABLE IF NOT EXISTS activity_attempts (
    id TEXT PRIMARY KEY NOT NULL,
    activity TEXT NOT NULL REFERENCES activity_attempts(id),
    previous TEXT UNIQUE REFERENCES activity_attempts(id),
    owner INTEGER NOT NULL CHECK(owner=1),
    kind TEXT NOT NULL CHECK(kind IN ('Backtest','WFA')),
    revision TEXT,
    configuration TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('queued','preparing','running','finalizing',
        'stopping','completed','failed','interrupted','cancelled','restricted')),
    created TEXT NOT NULL,
    updated TEXT NOT NULL,
    cancel_requested TEXT,
    progress TEXT NOT NULL DEFAULT '{}',
    reason TEXT,
    evidence TEXT REFERENCES research_evidence(evidence_id),
    CHECK ((kind='WFA')=(revision IS NOT NULL)),
    CHECK ((previous IS NULL)=(activity=id))
);
CREATE UNIQUE INDEX IF NOT EXISTS activity_running ON activity_attempts(activity)
    WHERE state IN ('queued','preparing','running','finalizing','stopping');
CREATE UNIQUE INDEX IF NOT EXISTS wfa_running ON activity_attempts(revision)
    WHERE state IN ('queued','preparing','running','finalizing','stopping','restricted');
CREATE INDEX IF NOT EXISTS activity_state ON activity_attempts(state,created);
CREATE TABLE IF NOT EXISTS activity_batch_requests (
    id TEXT PRIMARY KEY NOT NULL, revision TEXT NOT NULL REFERENCES study_revisions(study_revision_id),
    owner INTEGER NOT NULL CHECK(owner=1)
);
CREATE TABLE IF NOT EXISTS backtest_batches (
    id TEXT PRIMARY KEY NOT NULL,
    owner INTEGER NOT NULL CHECK(owner=1),
    study TEXT NOT NULL REFERENCES studies(study_id),
    created TEXT NOT NULL,
    stop_requested TEXT,
    configuration TEXT NOT NULL,
    fingerprint TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS activity_job_progress (
    job_id TEXT PRIMARY KEY REFERENCES research_jobs(job_id), updated TEXT NOT NULL, progress TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS activity_schedules (
    name TEXT PRIMARY KEY NOT NULL, enabled INTEGER NOT NULL CHECK(enabled IN (0,1)),
    due INTEGER NOT NULL, period INTEGER NOT NULL CHECK(period>0)
);
CREATE TABLE IF NOT EXISTS scheduled_runs (
    name TEXT REFERENCES activity_schedules(name), due INTEGER NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('running','completed','failed','interrupted','missed')),
    updated INTEGER NOT NULL, detail TEXT, PRIMARY KEY(name,due)
);
CREATE UNIQUE INDEX IF NOT EXISTS schedule_busy ON scheduled_runs(name) WHERE state='running';
"""


def now():
    return datetime.now(timezone.utc).isoformat()


def encode(value):
    return json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":"))


def fingerprint(value):
    return hashlib.sha256(value.encode()).hexdigest()


def decision_id(attempt, historical_id):
    return str(uuid5(UUID(attempt), historical_id))


class Conflict(ValueError):
    """Only server-authored, safe explanations are exposed."""


@contextmanager
def execution_lease(path):
    """Hold the single local server lease *before* orphan recovery, until workers exit."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(str(path.resolve()) + ".workers", timeout=0)) as db:
        db.execute("BEGIN EXCLUSIVE")
        yield


def configuration(row):
    raw = row["configuration"]
    if fingerprint(raw) != row["fingerprint"]:
        raise Conflict("Configuration verification failed. Check research storage.")
    check_owner(row["owner"])
    return json.loads(raw)


class Activities:
    def __init__(self, catalog):
        self.path = Path(catalog.database_path)
        with self.connection() as db:
            db.executescript("BEGIN IMMEDIATE;\n" + SCHEMA)

    @contextmanager
    def connection(self, write=False):
        with (
            closing(
                sqlite3.connect(self.path.resolve().as_uri() + "?mode=rw", uri=True, timeout=15)
            ) as db,
            db,
        ):
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            if write:
                db.execute("BEGIN IMMEDIATE")
            yield db

    @staticmethod
    def _get(db, key):
        row = db.execute("SELECT * FROM activity_attempts WHERE id=?", (key,)).fetchone()
        if row is None:
            raise Conflict("Activity not found. Refresh activity history.")
        check_owner(row["owner"])
        return dict(row)

    def get(self, key):
        with self.connection() as db:
            return self._get(db, key)

    def existing(self, key):
        with self.connection() as db:
            row = db.execute("SELECT * FROM activity_attempts WHERE id=?", (key,)).fetchone()
            if row:
                check_owner(row["owner"])
                return dict(row)

    def submit(self, key, kind, payload, *, owner_id=1, previous=None, archive=None):
        check_owner(owner_id)
        key = str(UUID(key))
        raw = encode(payload)
        revision = payload.get("revision") if kind == "WFA" else None
        checked = None
        if archive is not None and self.existing(key) is None:
            checked = self._check_pins_first(payload, archive)
        with self.connection(True) as db:
            existing = db.execute("SELECT * FROM activity_attempts WHERE id=?", (key,)).fetchone()
            if existing:
                if (
                    existing["owner"] != owner_id
                    or existing["previous"] != previous
                    or existing["kind"] != kind
                    or configuration(existing) != payload
                ):
                    raise Conflict("Request identity already belongs to a different operation.")
                return dict(existing)
            if db.execute(
                "SELECT 1 FROM activity_batch_requests WHERE id=? UNION ALL "
                "SELECT 1 FROM backtest_batches WHERE id=? UNION ALL "
                "SELECT 1 FROM run_attempts WHERE attempt_id=? UNION ALL "
                "SELECT 1 FROM research_evidence WHERE evidence_id=?",
                (key, key, key, "evidence-" + UUID(key).hex),
            ).fetchone():
                raise Conflict("Existing research request. Check saved results.")
            if archive is not None:
                self._confirm_pins(archive, payload, checked)
            root = key
            if previous:
                prior = self._get(db, previous)
                if (
                    prior["state"] not in ("failed", "interrupted", "cancelled")
                    or prior["kind"] != kind
                    or configuration(prior) != payload
                ):
                    raise Conflict(
                        "Refresh the activity and check the last attempt before retrying."
                    )
                root = prior["activity"]
            stamp = now()
            try:
                db.execute(
                    """INSERT INTO activity_attempts
                    (id,activity,previous,owner,kind,revision,configuration,fingerprint,state,created,updated)
                    VALUES(?,?,?,?,?,?,?,?,'queued',?,?)""",
                    (
                        key,
                        root,
                        previous,
                        owner_id,
                        kind,
                        revision,
                        raw,
                        fingerprint(raw),
                        stamp,
                        stamp,
                    ),
                )
            except sqlite3.IntegrityError as exc:
                raise Conflict(
                    "Conflicting or superseded attempt. Check current activity."
                ) from exc
            return self._get(db, key)

    def recent(self):
        with self.connection() as db:
            return [
                dict(row)
                for row in db.execute("""
                SELECT a.* FROM activity_attempts a
                WHERE NOT EXISTS(SELECT 1 FROM activity_attempts n WHERE n.previous=a.id)
                AND (a.state IN ('queued','preparing','running','finalizing','stopping')
                    OR a.rowid IN (SELECT max(rowid) FROM activity_attempts GROUP BY activity
                                   ORDER BY max(rowid) DESC LIMIT 50))
                ORDER BY a.rowid DESC""")
            ]

    def group(self, identity):
        """The latest attempt for every stock started together, in the setup's order."""
        with self.connection() as db:
            return [
                dict(row)
                for row in db.execute("""
                SELECT a.* FROM activity_attempts a
                WHERE json_extract(a.configuration,'$.group.id')=?
                AND NOT EXISTS(SELECT 1 FROM activity_attempts n WHERE n.previous=a.id)
                ORDER BY json_extract(a.configuration,'$.group.order')""", (identity,))
            ]

    def groups(self, limit=30):
        """The newest runs over several stocks, newest first."""
        with self.connection() as db:
            return [
                row[0]
                for row in db.execute("""
                SELECT json_extract(configuration,'$.group.id') AS run FROM activity_attempts
                WHERE run IS NOT NULL GROUP BY run ORDER BY min(rowid) DESC LIMIT ?""", (limit,))
            ]

    def claim(self):
        # The stocks of one run are taken one at a time: together they would download and
        # save candles over each other. Other activities still run beside them.
        with self.connection(True) as db:
            row = db.execute(
                """SELECT id FROM activity_attempts WHERE state='queued' AND (
                       json_extract(configuration,'$.group.id') IS NULL
                       OR NOT EXISTS (
                           SELECT 1 FROM activity_attempts
                           WHERE state IN ('preparing','running','finalizing','stopping')
                             AND json_extract(configuration,'$.group.id') IS NOT NULL))
                   ORDER BY created,rowid LIMIT 1"""
            ).fetchone()
            if row:
                db.execute(
                    "UPDATE activity_attempts SET state='preparing',updated=? WHERE id=?",
                    (now(), row[0]),
                )
                return self._get(db, row[0])

    def cancel(self, key):
        with self.connection(True) as db:
            row = self._get(db, key)
            if row["state"] in ("queued", "preparing", "running", "finalizing"):
                state = "cancelled" if row["state"] == "queued" else "stopping"
                stamp = now()
                db.execute(
                    "UPDATE activity_attempts SET state=?,updated=?,cancel_requested=? WHERE id=?",
                    (state, stamp, stamp, key),
                )
            return self._get(db, key)

    def report(self, key, state, progress):
        with self.connection(True) as db:
            row = self._get(db, key)
            if row["state"] == "stopping":
                raise Cancelled
            if row["state"] not in ("preparing", "running", "finalizing"):
                raise Conflict("Activity lost execution ownership.")
            db.execute(
                "UPDATE activity_attempts SET progress=?,updated=?,state=? WHERE id=?",
                (encode(progress), now(), state, key),
            )

    def _check_pins_first(self, payload, archive):
        """Check pinned prices before taking the write lock, so other work can still save."""
        from core.market_data.retention import check_pins, pin_rows

        with self.connection() as db, archive.connection() as history:
            check_pins(history, payload, research=db)
            return pin_rows(history, payload)

    @staticmethod
    def _confirm_pins(archive, payload, checked):
        from core.market_data.retention import pin_rows

        with archive.connection() as history:
            if pin_rows(history, payload) != checked:
                raise Conflict("Prices changed while they were checked. Try again.")

    def bind_backtest_prices(self, key, inputs, archive):
        checked = self._check_pins_first(configuration(self.get(key)) | inputs, archive)
        with self.connection(True) as db:
            row = self._get(db, key)
            if row["state"] == "stopping":
                raise Cancelled
            payload = configuration(row)
            if row["state"] != "preparing" or not payload.get("named_setup") or "market" in payload:
                raise Conflict("The Backtest data preparation is no longer active.")
            payload.update(inputs)
            self._confirm_pins(archive, payload, checked)
            raw = encode(payload)
            db.execute("UPDATE activity_attempts SET configuration=?,fingerprint=?,updated=? WHERE id=?",
                       (raw, fingerprint(raw), now(), key))
            return payload

    def finish(self, key, state, reason=None, evidence=None):
        with self.connection(True) as db:
            row = self._get(db, key)
            if row["state"] not in ACTIVE or row["state"] == "queued":
                raise Conflict("Attempt is already closed.")
            if state == "cancelled":
                if not row["cancel_requested"]:
                    raise Conflict("Cancellation request is missing.")
                db.execute(
                    """UPDATE run_attempts SET state='CANCELLED',terminal_at=?
                    WHERE attempt_id=? AND state='RUNNING' AND NOT EXISTS
                    (SELECT 1 FROM research_jobs WHERE attempt_id=?)""",
                    (now(), key, key),
                )
            db.execute(
                "UPDATE activity_attempts SET state=?,updated=?,reason=?,evidence=? WHERE id=?",
                (state, now(), reason, evidence, key),
            )

    def history(self, root=None):
        with self.connection() as db:
            if root:
                return [
                    dict(r)
                    for r in db.execute(
                        "SELECT * FROM activity_attempts WHERE activity=? ORDER BY rowid", (root,)
                    )
                ]
            return [
                dict(r)
                for r in db.execute(
                    "SELECT * FROM activity_attempts WHERE owner=1 ORDER BY rowid DESC"
                )
            ]

    def report_job(self, job_id, stage, counts):
        with self.connection(True) as db:
            db.execute(
                """INSERT INTO activity_job_progress VALUES(?,?,?)
                ON CONFLICT(job_id) DO UPDATE SET progress=excluded.progress,updated=excluded.updated""",
                (job_id, now(), encode(dict(stage=stage, **counts))),
            )

    def interrupt_schedules(self, stamp):
        with self.connection(True) as db:
            return db.execute(
                """UPDATE scheduled_runs SET state='interrupted',updated=?,
                detail='Check prior output before scheduling again.' WHERE state='running'
                RETURNING name""",
                (stamp,),
            ).fetchall()


# What price preparation adds to an accepted named-setup run that had none yet.
PRICE_INPUTS = ("market", "preparation", "test_digest", "scored_request", "coverage")


def verify_retry_inputs(db):
    """A named-setup retry keeps its accepted inputs; it may only add missing prices."""
    for raw, before in db.execute(
        "SELECT a.configuration,p.configuration FROM activity_attempts a "
        "JOIN activity_attempts p ON p.id=a.previous WHERE a.configuration!=p.configuration"
    ):
        current, earlier = json.loads(raw), json.loads(before)
        if "market" not in earlier:
            current = {k: v for k, v in current.items() if k not in PRICE_INPUTS}
        if current != earlier:
            raise ValueError("Activity lineage or evidence mismatch")


def verify_activities(db):
    """Validate restored request lineage without taking claims or running work."""
    tables = {
        "activity_attempts",
        "activity_schedules",
        "scheduled_runs",
        "activity_job_progress",
        "activity_batch_requests",
    }
    found = tables.intersection(r[0] for r in db.execute("SELECT name FROM sqlite_master"))
    if not found:
        return
    if found != tables:
        raise ValueError("Incomplete activity records")
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='backtest_batches'").fetchone():
        from core.research.backtest_batch import verify_batches
        verify_batches(db)
    for (raw,) in db.execute(
        "SELECT progress FROM activity_attempts UNION ALL "
        "SELECT progress FROM activity_job_progress"
    ):
        if not isinstance(json.loads(raw), dict):
            raise ValueError("Invalid saved progress")
    for raw, digest, kind, revision in db.execute(
        "SELECT configuration,fingerprint,kind,revision FROM activity_attempts"
    ):
        config = json.loads(raw)
        if fingerprint(raw) != digest or (kind == "WFA" and revision != config["revision"]):
            raise ValueError("Damaged activity configuration")
    # Only earlier, non-activity evidence may legitimately predate account journals.
    for (raw,) in db.execute("""
        SELECT e.provenance FROM activity_attempts a JOIN research_evidence e
        ON e.evidence_id='evidence-'||replace(a.id,'-','')
        WHERE a.kind='Backtest' AND e.result_fingerprint IS NOT NULL"""):
        provenance = dict(json.loads(raw))
        if provenance.get("financial_version") != "1" or not provenance.get("financial_records"):
            raise ValueError("Missing activity financial records")
    for root, raw in db.execute(
        "SELECT activity,configuration FROM activity_attempts "
        "WHERE kind='WFA' AND state='completed'"
    ):
        attempts = [
            r[0] for r in db.execute("SELECT id FROM activity_attempts WHERE activity=?", (root,))
        ]
        payload = json.loads(raw)
        for item in payload["selected"]:
            matches = sum(
                db.execute(
                    """SELECT count(*) FROM candidate_wfa_decisions
                WHERE decision_id=? AND historical_qualification_decision_id=? AND trial_id=?
                AND candidate_revision_id=? AND wfa_configuration_fingerprint=?
                AND study_revision_id=? AND evidence_validity!='INVALID'""",
                    (
                        decision_id(attempt, item["historical"]),
                        item["historical"],
                        item["trial"],
                        item["candidate"],
                        payload["settings"],
                        payload["revision"],
                    ),
                ).fetchone()[0]
                for attempt in attempts
            )
            if matches != 1:
                raise ValueError("Missing or conflicting selected WFA evidence")
    if db.execute("""SELECT 1 FROM activity_attempts a
            LEFT JOIN activity_attempts p ON p.id=a.previous
            LEFT JOIN research_evidence e ON e.evidence_id=a.evidence
            WHERE (a.previous IS NOT NULL AND (p.id IS NULL OR p.rowid>=a.rowid
                OR p.activity!=a.activity OR p.kind!=a.kind OR (p.configuration!=a.configuration
                    AND json_extract(a.configuration,'$.named_setup') IS NULL)))
            OR (a.kind='Backtest' AND a.state='completed' AND
                json_extract(a.configuration,'$.walk_forward') IS NULL AND
                (e.result_fingerprint IS NULL OR e.evidence_id!='evidence-'||replace(a.id,'-','')))
            LIMIT 1""").fetchone():
        raise ValueError("Activity lineage or evidence mismatch")
    verify_retry_inputs(db)
    from core.walk_forward.standalone_store import verify_walk_forward

    verify_walk_forward(db)
