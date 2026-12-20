"""A single cut across SQLite stores, content-addressed evidence and journals."""

import hashlib
import json
import sqlite3
import stat
from contextlib import ExitStack, closing
from datetime import datetime
from itertools import groupby
from pathlib import Path
from uuid import uuid4

from core.backup.archive import CHUNK, encode, references
from core.backup.config import outside_repository, require, safe_settings
from core.backup.validation import integrity, reader, validate
from core.entities.candle import Candle
from core.market_data.archive import SCHEMA, Dataset, audit_event, permit, verify_events
from core.market_data.historical_coverage import TimeRange
from core.market_data.sqlite_candle_store import SQLiteCandleStore
from core.security.store import SecurityStore

DATABASES = ("owner", "research", "history", "diagnostics", "paper_ledger")
PATTERNS = {
    "artifacts": "sha256/*/*.json",
    "csv": "**/*.csv",
    "journals": "*/trades.*",
    "default_journals": "*/trades.*",
}


def stamp(path):
    info = path.lstat()
    require(
        stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and path.resolve() == path, "unsafe_path"
    )
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def inventory(sources):
    result = {}
    for name, root in sources.items():
        require(root.resolve() == root, "unsafe_path")
        if not root.exists():
            continue
        if name in PATTERNS:
            require(root.is_dir(), "unsafe_path")
            for path in root.glob(PATTERNS[name]):
                if "journals" in name and path.name not in ("trades.csv", "trades.jsonl"):
                    continue
                result[name + "/" + path.relative_to(root).as_posix()] = path, stamp(path)
        else:
            result[name] = root, stamp(root)
    return result


def historical(db):
    """Stream a pinned SQLite read transaction, partitioned by dataset and day.

    This preserves both acquisition streams and legacy keys, including explicit
    empty retrieval coverage. It never constructs a second daily database.
    """
    integrity(db)
    tables = {x[0] for x in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    require(
        tables - {"historical_events"} == {"candles", "retrieval_coverage"}, "unsupported_schema"
    )
    if "historical_events" in tables:
        for row in verify_events(db):
            yield encode(["historical_events", str(row[0]), row[2]]).decode(), [row]
    awareness = {}
    for table, order in (("candles", "timestamp_iso"), ("retrieval_coverage", "start_iso,end_iso")):
        rows = db.execute(f"SELECT * FROM {table} ORDER BY dataset_key,{order}")
        previous = {}
        for (key, date), group in groupby(rows, key=lambda row: (row[0], row[1][:10])):
            context = json.loads(key)
            if "stream_id" in context:
                require(SQLiteCandleStore._acquisition_stream_key(context["stream_id"]) == key)
            else:
                require(set(context) == {"symbol", "timeframe", "timezone"} and context["symbol"])
            batch = list(group)
            for row in batch:
                at = datetime.fromisoformat(row[1])
                aware = at.utcoffset() is not None
                require(awareness.setdefault(key, aware) == aware)
                if table == "candles":
                    Candle(at, *row[2:])
                    require(key not in previous or at > previous[key])
                    previous[key] = at
                else:
                    TimeRange(at, datetime.fromisoformat(row[2]))
            yield encode([table, key, date]).decode(), batch


def verify_dependencies(research, history):
    """Reconcile historical pins in a common cut or a disposable restored copy."""
    if not research:
        return
    from core.market_data.market_store import read
    from core.research.activities import fingerprint

    with closing(reader(research)) as db:
        tables = {x[0] for x in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "live_records" in tables:
            for raw, digest in db.execute("SELECT body,digest FROM live_records"):
                require(fingerprint(raw) == digest)
        if "collection_settings" in tables:
            from core.market_data.collection import verify
            verify(db)
        if "acquisitions" in tables:
            for key, raw, checksum in db.execute("SELECT * FROM acquisitions"):
                require(fingerprint(raw) == checksum)
                job = json.loads(raw)
                require(
                    job["id"] == key and read(db, "catalogue", job["reference"]),
                    "dependency_missing",
                )
        if "activity_attempts" not in tables:
            return
        from core.market_data.retention import check_pins

        for (raw,) in db.execute("SELECT configuration FROM activity_attempts"):
            check_pins(history, json.loads(raw), research=db, restoring=True)
        if "backtest_batches" in tables:
            for (raw,) in db.execute("SELECT configuration FROM backtest_batches"):
                check_pins(history, {"selected": json.loads(raw)["selected_markets"]},
                           research=db, restoring=True)
        if "market_versions" in tables:
            for (key,) in db.execute(
                "SELECT DISTINCT key FROM market_versions WHERE key LIKE 'paper:%'"
            ):
                record = read(db, key)
                for snapshot in record["market"].get("preparation", []):
                    check_pins(history, {"market": snapshot}, research=db, restoring=True)


def save_history(store, db, prior, corrections):
    batches = {}
    for label, rows in historical(db):
        if json.loads(label)[0] == "historical_events":
            if not audit_event(rows[0]).get("removed"):
                permit(Dataset.model_validate_json(rows[0][1]), "backup", "retain")
        ref = store.put(encode(rows))
        if label in prior and ref != prior[label]:
            old = json.loads(store.get(prior[label]))
            # Appends and backfills are normal. Rewrites require a reviewed
            # manual correction. Losing observations is never a correction.
            if json.loads(label)[0] == "historical_events":
                require(
                    audit_event(rows[0]).get("removed") == old[0][4]
                    and rows[0][:3] == tuple(old[0][:3]),
                    "primary_loss",
                )
            elif json.loads(label)[0] == "candles":
                latest = {row[1]: row[2:] for row in rows}
                for row in old:
                    require(row[1] in latest, "primary_loss")
                    require(corrections or list(latest[row[1]]) == row[2:], "correction_required")
            else:
                require(set(map(tuple, old)) <= set(rows), "primary_loss")
        batches[label] = ref
    require(prior.keys() <= batches.keys(), "primary_loss")
    return batches


def snapshot(db, path, name):
    with closing(sqlite3.connect(path)) as target:
        target.execute("PRAGMA trusted_schema=OFF")
        db.backup(target)
        target.execute("PRAGMA journal_mode=DELETE")
        if name == "owner":
            integrity(target)
            target.execute("PRAGMA secure_delete=ON")
            target.execute("DELETE FROM sessions")
            target.commit()
            target.execute("VACUUM")
    path.chmod(0o600)


def capture(store, sources, scratch, kind, now, corrections=False, baseline=None):
    outside_repository(scratch)
    before = inventory(sources)
    require("owner" in before, "security_unavailable")
    SecurityStore()._check_files()
    previous = store.read(baseline) if baseline else store.latest
    if previous:
        store.known.update({digest: identity for identity, digest in references(previous)})
    files, batches = {}, {}
    scope = {name: "absent" for name in sources}
    paths = {"artifacts": sources["artifacts"]}
    with ExitStack() as stack:
        connections = {
            name: stack.enter_context(closing(reader(sources[name])))
            for name in DATABASES
            if name in before
        }
        # Observe every data_version first, then pin every snapshot. Overlap
        # proves a common instant even in WAL mode with concurrent writers.
        versions = {
            name: db.execute("PRAGMA data_version").fetchone() for name, db in connections.items()
        }
        for name, db in connections.items():
            db.execute("BEGIN")
            db.execute("SELECT count(*) FROM sqlite_master").fetchone()
            require(
                db.execute("PRAGMA data_version").fetchone() == versions[name], "source_changed"
            )
        for name, db in connections.items():
            scope[name] = "included"
            if name != "history":
                paths[name] = scratch / name
                snapshot(db, paths[name], name)
                db.rollback()
        verify_dependencies(paths.get("research"), connections.get("history"))
        if "history" in connections:
            batches = save_history(
                store, connections["history"], previous["batches"] if previous else {}, corrections
            )
    for name, (path, _) in before.items():
        if name not in DATABASES:
            scope[name.split("/")[0]] = "included"
            paths[name] = path
    settings = scratch / "settings"
    settings.write_text(json.dumps(safe_settings(), default=str, allow_nan=False))
    paths["settings"] = settings
    scope["settings"] = "review_only"
    research, legacy, counts = validate(paths)
    for name, path in paths.items():
        if name != "artifacts":
            files[name] = store.file(path)
    after = inventory(sources)
    require(
        before.keys() == after.keys()
        and all(
            before[k][1][:2] == after[k][1][:2] if k in DATABASES else before[k] == after[k]
            for k in before
        ),
        "source_changed",
    )
    if previous:
        require(
            all(counts.get(k, 0) >= value for k, value in previous["counts"].items()),
            "primary_loss",
        )
        # A preserved offline original carries the whole history file,
        # normal points carry logical day groups instead.
        require(
            previous["files"].keys() - {"history"} <= files.keys()
            and (previous["scope"]["history"] == "absent" or "history" in connections)
            and all(research.get(key) == binding for key, binding in previous["research"].items()),
            "primary_loss",
        )
        for name, refs in previous["files"].items():
            if name.startswith("artifacts/"):
                require(files[name] == refs, "dependency_changed")
            if (
                name.startswith(("journals/", "default_journals/"))
                or (name.startswith("csv/") and not corrections)
            ) and refs != files[name]:
                # Journals are append-only. CSV corrections require manual review.
                with paths[name].open("rb") as stream:
                    for ref in refs:
                        data = store.get(ref)
                        require(stream.read(len(data)) == data, "correction_required")
    point = dict(
        format=1,
        id=uuid4().hex,
        created=now,
        kind=kind,
        scope=scope,
        files=files,
        batches=batches,
        research=research,
        legacy=legacy,
        counts=counts,
        new_objects=store.added,
    )
    store.verify(point)
    store.publish(point)
    return point


def materialize(store, point, root):
    """Exclusive private scratch only. Never resolve a path from a client."""
    outside_repository(root)
    store.verify(point)
    paths = {"artifacts": root / "artifacts"}
    for name, refs in point["files"].items():
        path = root / name
        require(
            path.resolve().is_relative_to(root)
            and ".." not in Path(name).parts
            and name.split("/")[0]
            in (*PATTERNS, *DATABASES, "state", "settings"),
            "unsafe_path",
        )
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with path.open("xb") as output:
            for ref in refs:
                output.write(store.get(ref))
        path.chmod(0o600)
        with path.open("rb") as result:
            for _, digest in refs:
                require(hashlib.sha256(result.read(CHUNK)).hexdigest() == digest)
            require(not result.read(1))
        paths[name] = path
    if point["scope"]["history"] == "included" and point["kind"] != "preserved":
        path = paths["history"] = root / "history"
        SQLiteCandleStore(path)
        path.chmod(0o600)
        with closing(sqlite3.connect(path)) as db, db:
            for label, ref in point["batches"].items():
                table = json.loads(label)[0]
                if table == "historical_events":
                    db.execute(SCHEMA)
                    db.executemany(
                        "INSERT INTO historical_events VALUES (?,?,?,?,?)",
                        json.loads(store.get(ref)),
                    )
                    continue
                require(table in ("candles", "retrieval_coverage"))
                placeholders = "?,?,?,?,?,?,?" if table == "candles" else "?,?,?"
                db.executemany(
                    f"INSERT INTO {table} VALUES ({placeholders})", json.loads(store.get(ref))
                )
            db.commit()
            actual = {
                label: hashlib.sha256(encode(rows)).hexdigest() for label, rows in historical(db)
            }
            require(actual == {k: v[1] for k, v in point["batches"].items()})
    if point["kind"] not in ("historical", "preserved"):
        with ExitStack() as stack:
            history = (
                stack.enter_context(closing(reader(paths["history"])))
                if "history" in paths
                else None
            )
            verify_dependencies(paths.get("research"), history)
    if point["kind"] == "preserved":
        # These are exact pre-replacement records, potentially damaged.
        # Never promote them based on byte integrity alone.
        require("owner" in paths and "settings" in paths)
        validate(paths)
        if "history" in paths:
            with closing(reader(paths["history"])) as db:
                for _ in historical(db):
                    pass
    elif point["kind"] != "historical":
        require("owner" in paths and "settings" in paths)
        require(validate(paths) == (point["research"], point["legacy"], point["counts"]))
    else:
        validate(paths)
    return paths
