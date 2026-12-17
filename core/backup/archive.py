"""One SQLite archive with immutable authenticated objects and complete manifests."""

import hashlib
import json
import os
import sqlite3
from contextlib import closing, contextmanager
from shutil import disk_usage
from uuid import uuid4

from core.backup.config import private, require
from core.logging.storage import DAY, RESERVE

CHUNK = 1024 * 1024
NAME = "kanasu-backup.sqlite3"
SCHEMA = """
PRAGMA auto_vacuum=FULL;
BEGIN IMMEDIATE;
PRAGMA application_id=0x4B424B31;
CREATE TABLE objects(id TEXT PRIMARY KEY, data BLOB NOT NULL);
CREATE TABLE points(id TEXT PRIMARY KEY, data BLOB NOT NULL);
CREATE TABLE inventory(id INTEGER PRIMARY KEY CHECK(id=1), data BLOB NOT NULL);
"""


def encode(data):
    return json.dumps(data, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()


def references(point):
    for chunks in point["files"].values():
        yield from chunks
    yield from point["batches"].values()


@contextmanager
def archive(config, sources, *, create=False, write=False):
    cipher, independent = config.access(sources)
    path = config.destination / NAME
    if write:
        require(disk_usage(path.parent).free > RESERVE, "insufficient_storage")
    for suffix in ("-journal", "-wal", "-shm"):
        side = path.with_name(path.name + suffix)
        if side.exists() or side.is_symlink():
            private(side)
    if create and not path.exists():
        try:
            os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600))
        except FileExistsError:
            pass
    require(path.is_file(), "archive_missing")
    private(path)
    uri = path.as_uri() + ("?mode=rw" if write else "?mode=ro")
    with closing(sqlite3.connect(uri, uri=True, timeout=1)) as db, db:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA synchronous=FULL")
        if create and not db.execute("SELECT 1 FROM sqlite_master").fetchone():
            db.executescript(SCHEMA)
            db.execute("INSERT INTO inventory VALUES (1,?)", (cipher.encrypt(encode([])),))
            db.commit()
        require(db.execute("PRAGMA application_id").fetchone() == (0x4B424B31,))
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        store = Archive(db, cipher, independent)
        yield store


def referenced(point, successor, retained, csv_changed):
    """Keep corrections crossing a retained study's original input interval.

    Never infer a safe deletion from incomplete lineage. Legacy CSV inputs and
    acquisition streams without a V1 key are pinned conservatively.
    """
    matches = [point["research"][k] for k in retained.intersection(point["research"])]
    if not matches or csv_changed:
        return bool(matches)
    for label, ref in point["batches"].items():
        if successor["batches"].get(label) == ref:
            continue
        table, dataset, day = json.loads(label)
        if table == "historical_events" or "stream_id" in json.loads(dataset):
            return True
        for key, start, end, *_ in matches:
            if key == dataset and (table == "retrieval_coverage" or start <= day <= end):
                return True
    return False


class Archive:
    def __init__(self, db, cipher, independent):
        self.db, self.cipher, self.independent = db, cipher, independent
        self.index = json.loads(
            cipher.decrypt(db.execute("SELECT data FROM inventory WHERE id=1").fetchone()[0])
        )
        self.known = {}
        self.added = 0

    @property
    def latest(self):
        for identity in reversed(self.index):
            point = self.read(identity)
            if point["kind"] not in ("preserved", "historical"):
                return point
        return None

    def read(self, identity):
        require(identity in self.index, "unknown_point")
        row = self.db.execute("SELECT data FROM points WHERE id=?", (identity,)).fetchone()
        require(row, "incomplete_point")
        point = json.loads(self.cipher.decrypt(row[0]))
        require(point["id"] == identity and point["format"] == 1)
        return point

    def all(self):
        require(set(self.index) == {x[0] for x in self.db.execute("SELECT id FROM points")})
        return [self.read(i) for i in self.index]

    def publish(self, point):
        identity = point["id"]
        self.db.execute(
            "INSERT OR REPLACE INTO points VALUES (?,?)",
            (identity, self.cipher.encrypt(encode(point))),
        )
        if identity not in self.index:
            self.index.append(identity)
        self._inventory()
        require(self.read(identity) == point)

    def _inventory(self):
        self.db.execute(
            "UPDATE inventory SET data=? WHERE id=1", (self.cipher.encrypt(encode(self.index)),)
        )

    def get(self, ref):
        identity, digest = ref
        row = self.db.execute("SELECT data FROM objects WHERE id=?", (identity,)).fetchone()
        require(row, "incomplete_point")
        payload = self.cipher.decrypt(row[0])
        require(hashlib.sha256(payload).hexdigest() == digest)
        return payload

    def put(self, payload):
        digest = hashlib.sha256(payload).hexdigest()
        if digest not in self.known:
            identity = uuid4().hex
            self.db.execute(
                "INSERT INTO objects VALUES (?,?)", (identity, self.cipher.encrypt(payload))
            )
            self.known[digest] = identity
            self.added += 1
        return [self.known[digest], digest]

    def file(self, path):
        refs = []
        with path.open("rb") as stream:
            while data := stream.read(CHUNK):
                refs.append(self.put(data))
        return refs

    def verify(self, point):
        for ref in references(point):
            self.get(ref)

    def retain(self, now, correction_days):
        """Only collect after validating every live manifest, in one transaction.

        A correction ages from supersession, not from original collection.
        Historical-only points remain selectable for isolated extraction.
        V1 evidence may lack a separate dataset artifact. Keep its original
        historical snapshot while any of those references remain in use.
        """
        all_points = self.all()
        points = [p for p in all_points if p["kind"] != "preserved"]
        if not points:
            return
        keep = [p for p in points if p is points[-1] or now - p["created"] < 30 * DAY]
        pinned = {key for p in keep for key in p["research"]}
        live = set()
        for point in all_points:
            if point["kind"] == "preserved":
                if now - point["created"] < 30 * DAY:
                    live.update(identity for identity, _ in references(point))
                else:
                    self.db.execute("DELETE FROM points WHERE id=?", (point["id"],))
                    self.index.remove(point["id"])
        for n, point in enumerate(points):
            if point not in keep:
                successor = points[n + 1]
                if "superseded" not in point:
                    point["superseded"] = successor["created"]
                files = {k: v for k, v in point["files"].items() if k.startswith("csv/")}
                csv_changed = files != {
                    k: v for k, v in successor["files"].items() if k.startswith("csv/")
                }
                changed = point["batches"] != successor["batches"] or csv_changed
                if not changed or (
                    now - point["superseded"] >= correction_days * DAY
                    and not referenced(point, successor, pinned, csv_changed)
                ):
                    self.db.execute("DELETE FROM points WHERE id=?", (point["id"],))
                    self.index.remove(point["id"])
                    continue
                if point["kind"] == "historical":
                    live.update(identity for identity, _ in references(point))
                    continue
                point.update(
                    files=files,
                    kind="historical",
                    counts={},
                    legacy=0,
                    scope={k: v for k, v in point["scope"].items() if k in ("history", "csv")},
                )
                self.publish(point)
            live.update(identity for identity, _ in references(point))
        if len(self.index) != len(all_points):
            self._inventory()
        existing = {row[0] for row in self.db.execute("SELECT id FROM objects")}
        require(live <= existing, "incomplete_point")
        self.db.executemany("DELETE FROM objects WHERE id=?", ((x,) for x in existing - live))
