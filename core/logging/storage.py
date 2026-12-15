"""Bounded technical log storage. No access to application or audit databases."""

import gzip
import json
import shutil
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

DAY = 86400
MIB = 1024**2
DEFAULTS = {"DEBUG": 7, "INFO": 30, "WARNING": 90, "ERROR": 180, "CRITICAL": 365}
CAPACITY = 128
RESERVE = 16 * MIB

_SCHEMA = """
PRAGMA auto_vacuum=FULL;
CREATE TABLE IF NOT EXISTS settings (id INTEGER PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS incidents (
    id TEXT PRIMARY KEY, subject TEXT, status TEXT, acknowledged INTEGER,
    critical INTEGER, updated REAL
);
CREATE INDEX IF NOT EXISTS subjects ON incidents(subject,status);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT, timestamp REAL, severity TEXT, module TEXT,
    environment TEXT, strategy TEXT, activity TEXT, request TEXT, code TEXT,
    message TEXT, incident TEXT, details BLOB
);
CREATE INDEX IF NOT EXISTS active ON events(timestamp) WHERE details IS NOT NULL;
CREATE INDEX IF NOT EXISTS requests ON events(request);
CREATE INDEX IF NOT EXISTS expiry ON events(severity,timestamp);
CREATE INDEX IF NOT EXISTS related ON events(incident);
CREATE TABLE IF NOT EXISTS archive (id INTEGER PRIMARY KEY, payload BLOB);
"""


class LogStore:
    def __init__(self, directory, clock=time.time):
        self.path = Path(directory) / "technical.sqlite3"
        self.clock = clock
        self.days = DEFAULTS.copy()
        self.capacity = CAPACITY
        self.ready = False
        self.evicted = False

    def initialize(self):
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if self.path.is_symlink() or (
            self.path.exists() and self.path.stat().st_nlink != 1
        ):
            raise OSError("Invalid log destination")
        with self.connection() as db:
            if db.execute("PRAGMA application_id").fetchone()[0] != 0x4B4C4F47:
                if db.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
                    raise OSError("Refusing to manage a non-log database")
                db.execute("PRAGMA application_id=0x4B4C4F47")
            db.executescript(_SCHEMA)
            row = db.execute("SELECT value FROM settings WHERE id=1").fetchone()
            if row:
                settings = json.loads(row[0])
                self.days, self.capacity = settings["days"], settings["capacity"]
        self.ready = True

    @contextmanager
    def connection(self):
        if self.ready and (
            not self.path.is_file()
            or self.path.is_symlink()
            or self.path.stat().st_nlink != 1
        ):
            raise OSError("Log destination unavailable")
        db = sqlite3.connect(self.path, timeout=1)
        db.row_factory = sqlite3.Row
        try:
            with db:
                if (
                    self.ready
                    and db.execute("PRAGMA application_id").fetchone()[0] != 0x4B4C4F47
                ):
                    raise OSError("Refusing to manage a non-log database")
                size = db.execute("PRAGMA page_size").fetchone()[0]
                db.execute(f"PRAGMA max_page_count={self.capacity * MIB // size}")
                yield db
        finally:
            db.close()

    def configure(self, days, capacity):
        if set(days) != set(DEFAULTS) or not all(1 <= d <= 3650 for d in days.values()):
            raise ValueError("Invalid retention")
        if not 1 <= capacity <= 4096:
            raise ValueError("Invalid capacity")
        if not self.ready:
            self.initialize()
        with self.connection() as db:
            self.trim(db, int(capacity * MIB * 0.95))
            if self.usage(db) > capacity * MIB:
                raise ValueError("Insufficient space for protected incidents")
            db.execute(
                "REPLACE INTO settings VALUES(1,?)",
                (json.dumps(dict(days=days, capacity=capacity)),),
            )
        self.days, self.capacity = days.copy(), capacity

    @staticmethod
    def usage(db):
        return db.execute(
            "SELECT (page_count-freelist_count)*page_size FROM pragma_page_count, pragma_page_size, pragma_freelist_count"
        ).fetchone()[0]

    @staticmethod
    def delete(db, ids):
        db.executemany("DELETE FROM archive WHERE id=?", ids)
        db.executemany("DELETE FROM events WHERE id=?", ids)
        db.execute(
            "DELETE FROM incidents WHERE NOT EXISTS (SELECT 1 FROM events WHERE incident=incidents.id)"
        )

    def trim(self, db, target):
        # Prefer ordinary logs, then older resolved records. Never evict an open
        # critical incident to make room for routine traffic.
        while self.usage(db) > target:
            ids = db.execute("""SELECT e.id FROM events e LEFT JOIN incidents i ON e.incident=i.id
                WHERE i.id IS NULL OR i.critical=0 OR i.status='Resolved'
                ORDER BY CASE severity WHEN 'DEBUG' THEN 0 WHEN 'INFO' THEN 1
                WHEN 'WARNING' THEN 2 WHEN 'ERROR' THEN 3 ELSE 4 END, e.id LIMIT 128""").fetchall()
            if not ids:
                break
            self.delete(db, ids)
            self.evicted = True

    def maintain(self):
        if not self.ready:
            self.initialize()
        now = self.clock()
        with self.connection() as db:
            for level, days in self.days.items():
                ids = db.execute(
                    """SELECT e.id FROM events e LEFT JOIN incidents i ON e.incident=i.id
                    WHERE severity=? AND timestamp<=? AND
                    (i.id IS NULL OR i.critical=0 OR i.status='Resolved')""",
                    (level, now - days * DAY),
                ).fetchall()
                if ids:
                    self.delete(db, ids)
            self.trim(db, int(self.capacity * MIB * 0.95))
        # Rotate closed UTC days in short transactions. Keep searchable metadata
        # online so filtering never requires decompressing the entire history.
        while True:
            with self.connection() as db:
                rows = db.execute(
                    "SELECT id,details FROM events WHERE details IS NOT NULL AND timestamp<? LIMIT 256",
                    (now - now % DAY,),
                ).fetchall()
                if not rows:
                    return
                db.executemany(
                    "INSERT INTO archive VALUES (?,?)",
                    [(r[0], gzip.compress(r[1], compresslevel=3)) for r in rows],
                )
                db.executemany(
                    "UPDATE events SET details=NULL WHERE id=?", [(r[0],) for r in rows]
                )

    def write(self, batch):
        if not self.ready:
            self.initialize()
        if shutil.disk_usage(self.path.parent).free < RESERVE:
            raise OSError("Storage reserve reached")
        with self.connection() as db:
            self.trim(db, int(self.capacity * MIB * 0.95))
            for event in batch:
                self.append(db, **event)

    @staticmethod
    def append(
        db,
        *,
        timestamp,
        severity,
        module,
        environment,
        strategy,
        activity,
        request,
        code,
        message,
        subject,
        transition,
        **details,
    ):
        incident = None
        if subject:
            row = db.execute(
                "SELECT * FROM incidents WHERE subject=? AND status!='Resolved'",
                (subject,),
            ).fetchone()
            if row:
                incident = row["id"]
                if transition or severity == "CRITICAL":
                    transition = transition or row["status"]
                    db.execute(
                        """UPDATE incidents SET status=?, updated=?, critical=max(critical,?)
                                  WHERE id=?""",
                        (transition, timestamp, severity == "CRITICAL", incident),
                    )
            elif transition in ("Resolved", "Recovering"):
                return  # Healthy probes do not create incidents or routine noise.
            elif severity in ("ERROR", "CRITICAL"):
                incident = uuid4().hex
                db.execute(
                    "INSERT INTO incidents VALUES (?,?,?,0,?,?)",
                    (
                        incident,
                        subject,
                        transition or "Unresolved",
                        severity == "CRITICAL",
                        timestamp,
                    ),
                )
                # Include earlier events of this operation, including warnings.
                if request:
                    db.execute(
                        "UPDATE events SET incident=? WHERE request=? AND incident IS NULL",
                        (incident, request),
                    )
        db.execute(
            """INSERT INTO events VALUES(NULL,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                timestamp,
                severity,
                module,
                environment,
                strategy,
                activity,
                request,
                code,
                message,
                incident,
                json.dumps(details).encode(),
            ),
        )

    def acknowledge(self, identity):
        with self.connection() as db:
            return db.execute(
                "UPDATE incidents SET acknowledged=1 WHERE id=?", (identity,)
            ).rowcount

    def storage(self, *, coverage=True):
        with self.connection() as db:
            usage = self.usage(db)
            coverage = (
                [
                    dict(row)
                    for row in db.execute("""SELECT severity, count(*) AS records,
                        min(timestamp) AS oldest,max(timestamp) AS newest FROM events GROUP BY severity""")
                ]
                if coverage
                else []
            )
        free = shutil.disk_usage(self.path.parent).free
        return dict(
            days=self.days,
            capacity=self.capacity,
            bytes=usage,
            free=free,
            coverage=coverage,
            low=free < RESERVE * 4 or usage >= self.capacity * MIB * 0.85,
            evicted=self.evicted,
        )

    def search(self, *, q="", start=None, end=None, before=None, **filters):
        terms, args = [], []
        for name in (
            "severity",
            "module",
            "environment",
            "strategy",
            "activity",
            "request",
            "incident",
        ):
            if filters.get(name):
                terms.append(f"e.{name}=?")
                args.append(filters[name])
        for term, value in (
            ("timestamp>=?", start),
            ("timestamp<?", end),
            ("e.id<?", before),
        ):
            if value is not None:
                terms.append(term)
                args.append(value)
        if q:
            terms.append("(instr(lower(message),?) OR instr(lower(code),?))")
            args.extend([q.lower(), q.lower()])
        where = " AND ".join(terms) or "1"
        with self.connection() as db:
            rows = db.execute(
                f"""SELECT e.*,a.payload,i.status,i.acknowledged FROM events e
                LEFT JOIN archive a USING(id) LEFT JOIN incidents i ON i.id=e.incident
                WHERE {where} ORDER BY e.id DESC LIMIT 101""",
                args,
            ).fetchall()
            incidents = [
                dict(row)
                for row in db.execute("""
                SELECT i.id,i.status,i.acknowledged,i.updated,i.critical,e.message,e.activity,e.strategy
                FROM incidents i JOIN events e ON e.id=(SELECT min(id) FROM events WHERE incident=i.id
                AND severity IN ('ERROR','CRITICAL'))
                ORDER BY i.status='Resolved',i.critical DESC,i.updated DESC LIMIT 50""")
            ]
        records = []
        for row in rows[:100]:
            item = dict(row)
            payload = item.pop("payload")
            item.update(json.loads(item.pop("details") or gzip.decompress(payload)))
            records.append(item)
        return dict(records=records, more=len(rows) > 100, incidents=incidents)
