"""Offline restoration only. Never invoke an execution or broker component."""

import json
import os
import shutil
import sqlite3
import tempfile
import time
from contextlib import closing
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from cryptography.fernet import InvalidToken

from core.backup.archive import archive
from core.backup.config import BackupError, require, safe_settings
from core.backup.snapshot import DATABASES, inventory, snapshot
from core.backup.validation import check_owner, integrity, reader
from core.market_data.archive import Dataset, audit_event, permit, verify_events
from core.market_data.historical_coverage import TimeRange, find_missing_ranges
from core.security.store import Denied, SecurityStore, _invalidate, record


def observations(result, row):
    event = audit_event(row)
    for change in event["changes"]:
        bar = change["bar"]
        result.setdefault(row[1] + " revision " + str(row[0]), []).append(
            TimeRange(datetime.fromisoformat(bar["start"]), datetime.fromisoformat(bar["end"]))
        )


def intervals(path):
    result = {}
    if path and path.is_file():
        with closing(reader(path)) as db:
            if db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='historical_events'"
            ).fetchone():
                for row in verify_events(db):
                    observations(result, row)
            for key, start, end in db.execute("SELECT * FROM retrieval_coverage"):
                result.setdefault(key, []).append(
                    TimeRange(datetime.fromisoformat(start), datetime.fromisoformat(end))
                )
    return result


def recovery_plan(paths, sources, point, store):
    restored = intervals(paths.get("history"))
    missing = []
    created = point["created"]
    try:
        requested = intervals(sources["history"])
        # A lost primary may no longer describe the intervals after this point.
        # Compare the last archived coverage as well when it is readable.
        latest = store.latest
        if latest and latest["id"] != point["id"]:
            for label, ref in latest["batches"].items():
                if json.loads(label)[0] == "historical_events":
                    for row in json.loads(store.get(ref)):
                        observations(requested, row)
                if json.loads(label)[0] == "retrieval_coverage":
                    for key, start, end in json.loads(store.get(ref)):
                        requested.setdefault(key, []).append(
                            TimeRange(datetime.fromisoformat(start), datetime.fromisoformat(end))
                        )
        for key, ranges in requested.items():
            for request in dict.fromkeys(ranges):
                for gap in find_missing_ranges(request, restored.get(key, [])):
                    missing.append(
                        dict(dataset=key, start=gap.start.isoformat(), end=gap.end.isoformat())
                    )
    except (sqlite3.Error, ValueError, OSError, BackupError, InvalidToken):
        return dict(coverage="unknown", reconcile_from=created)
    return dict(
        coverage="recorded intervals only",
        missing=missing,
        reconcile_from=created,
        action="Review later transactions and data gaps. Revalidate readiness before any restart.",
    )


def authorize(store, identity, confirmation, username, password):
    require(
        confirmation == f"REPLACE {identity}" and username and password, "authorization_required"
    )
    try:
        token, _ = store.login(username, password)
        store.logout(token)
    except Denied:
        raise BackupError("authorization_denied") from None


def security_snapshot(current, restored):
    # Never roll back current password, throttle, restrictions, provider
    # configuration or audit trail. Recover missing unexpired audit events
    # without replaying them or counting a grouped event twice.
    with closing(reader(restored)) as old:
        owner = old.execute("SELECT username FROM owner").fetchone()
        inputs = old.execute("SELECT * FROM inputs").fetchall()
        events = old.execute(
            "SELECT * FROM events WHERE at>?", (time.time() - SecurityStore().retention,)
        ).fetchall()
    with closing(reader(current)) as source, closing(sqlite3.connect(restored)) as db:
        source.backup(db)
        db.execute("PRAGMA journal_mode=DELETE")
        integrity(db)
        require(db.execute("SELECT username FROM owner").fetchone() == owner, "owner_mismatch")
        now = time.time()
        with db:
            _invalidate(db, now, "restore")
            db.execute("DELETE FROM inputs")
            db.executemany("INSERT INTO inputs VALUES (?,?,?)", inputs)
            db.executemany(
                """
                INSERT INTO events SELECT ?,?,?,?,?,?,?
                WHERE NOT EXISTS (SELECT 1 FROM events WHERE at=? AND event=? AND
                    account IS ? AND outcome=? AND reason=? AND bucket IS ?)
                ON CONFLICT(event,outcome,reason,bucket) DO UPDATE SET
                    at=max(at,excluded.at),total=max(total,excluded.total)
            """,
                ((*row, *row[:5], row[6]) for row in events),
            )
            record(db, now, "restoration")
        check_owner(db)


def idle(sources):
    for name in ("owner", "research", "history", "paper_ledger"):
        path = sources[name]
        require(
            not any(
                path.with_name(path.name + suffix).exists()
                for suffix in ("-journal", "-wal", "-shm")
            ),
            "activity_conflict",
        )
        if not path.exists():
            continue
        try:
            with closing(sqlite3.connect(path.as_uri() + "?mode=rw", uri=True, timeout=0)) as db:
                db.execute("BEGIN EXCLUSIVE")
                if name == "research":
                    for table, states in (
                        ("run_attempts", "('RUNNING','QUEUED')"),
                        ("research_jobs", "('RUNNING','QUEUED')"),
                        ("activity_attempts", "('queued','preparing','running','finalizing','stopping')"),
                        ("scheduled_runs", "('running')"),
                        ("paper_campaign_sessions", "('RUNNING','CREATED')"),
                    ):
                        if not db.execute(
                            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
                        ).fetchone():
                            continue
                        require(
                            not db.execute(
                                f"SELECT 1 FROM {table} WHERE state IN {states} LIMIT 1"
                            ).fetchone(),
                            "activity_conflict",
                        )
        except sqlite3.DatabaseError as exc:
            # The service-wide replacement lease excludes application workers.
            # A damaged non-security header may prevent SQLite from reading
            # even the schema. Require a separate OS writer check in this case.
            if (
                name == "owner"
                or os.name != "posix"
                or getattr(exc, "sqlite_errorcode", 0)
                not in (
                    sqlite3.SQLITE_NOTADB,
                    sqlite3.SQLITE_CORRUPT,
                )
            ):
                raise
            import fcntl

            with path.open("r+b") as handle:
                try:
                    fcntl.lockf(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except OSError:
                    raise BackupError("activity_conflict") from None


def sync_dir(path):
    if os.name == "posix":
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def preserve(config, sources, before, scratch, now):
    """Encrypt the offline originals even when primary data is corrupt.

    No active SQLite writer or side file is admitted. This exceptional copy
    is never the baseline for scheduled backups or proof of a valid restore.
    """
    with archive(config, sources, write=True) as store:
        # A damaged newer manifest must not prevent selection of a good
        # older point. Preserve originals independently of its object index.
        files = {}
        scope = {name: "absent" for name in sources}
        for name, (path, _) in before.items():
            if name == "diagnostics":
                continue
            if name == "owner":
                with closing(reader(path)) as db:
                    path = scratch / "current-owner"
                    snapshot(db, path, name)
            files[name] = store.file(path)
            scope[name.split("/")[0]] = "included"
        files["settings"] = [store.put(json.dumps(safe_settings(), default=str).encode())]
        point = dict(
            format=1,
            id=uuid4().hex,
            created=now,
            kind="preserved",
            files=files,
            batches={},
            scope=scope,
            counts={},
            research={},
            legacy=0,
            new_objects=store.added,
        )
        store.verify(point)
        store.publish(point)
    return point["id"]


def replace(paths, sources, marker, identity, config, now):
    """Prepare beside each destination. Keep originals behind owner-only access.

    On process/power loss the durable marker blocks Kanasu from opening a
    mixture of generations. The operator can inspect the private move map.
    """
    if "history" in paths:
        with closing(reader(paths["history"])) as db:
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='historical_events'").fetchone():
                for row in verify_events(db):
                    if not audit_event(row).get("removed"):
                        permit(Dataset.model_validate_json(row[1]), "retain")
    before = inventory(sources)
    idle(sources)
    rollback = preserve(config, sources, before, paths["owner"].parent, now)
    security_snapshot(sources["owner"], paths["owner"])
    # Technical incidents and environment settings are recovery evidence,
    # never automatically rewind a running incident log or deploy settings.
    targets = {}
    for name in paths:
        if name in ("artifacts", "diagnostics", "settings"):
            continue
        base, _, relative = name.partition("/")
        target = sources[base] / relative if relative else sources[base]
        require(target.resolve() == target, "unsafe_path")
        targets[name] = target
    require(
        all(name in targets or name == "diagnostics" for name in before if name in DATABASES),
        "incomplete_scope",
    )
    # Take newer managed files out of the active generation, preserving
    # them alongside the originals. Leave unrelated directory contents alone.
    for name, (path, _) in before.items():
        if name not in DATABASES:
            targets[name] = path
    moves = []
    folders = {}
    try:
        require(len(set(targets.values())) == len(targets), "unsafe_path")
        for name, target in targets.items():
            target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            if target.parent not in folders:
                folders[target.parent] = Path(
                    tempfile.mkdtemp(dir=target.parent, prefix=".kanasu-rollback-")
                )
            folder = folders[target.parent]
            saved = folder / (target.name + ".original")
            staged = folder / (target.name + ".new")
            if name in paths:
                with paths[name].open("rb") as src, staged.open("xb") as dst:
                    shutil.copyfileobj(src, dst)
                    dst.flush()
                    os.fsync(dst.fileno())
                staged.chmod(0o600)
            moves.append((target, saved, staged))
        idle(sources)
        current = inventory(sources)
        require(
            {k: v for k, v in current.items() if k != "diagnostics"}
            == {k: v for k, v in before.items() if k != "diagnostics"},
            "source_changed",
        )
        with marker.open("x") as out:
            json.dump(dict(point=identity, rollback=rollback, moves=moves), out, default=str)
            out.flush()
            os.fsync(out.fileno())
        sync_dir(marker.parent)
    except Exception:
        for folder in folders.values():
            shutil.rmtree(folder, ignore_errors=True)
        raise
    applied = []
    try:
        for target, saved, staged in moves:
            if target.exists():
                os.replace(target, saved)
            applied.append((target, saved, staged))
            sync_dir(saved.parent)
            if staged.exists():
                os.replace(staged, target)
            sync_dir(target.parent)
        for name, target in targets.items():
            if name not in paths:
                require(not target.exists())
                continue
            with paths[name].open("rb") as src, target.open("rb") as dst:
                while block := src.read(1024**2):
                    require(block == dst.read(len(block)))
                require(not dst.read(1))
        SecurityStore()._check_files()
    except Exception:
        for target, saved, staged in reversed(applied):
            if saved.exists():
                os.replace(saved, target)
            elif target.exists():
                os.replace(target, staged)
            sync_dir(target.parent)
        for folder in folders.values():
            shutil.rmtree(folder)
        marker.unlink()
        sync_dir(marker.parent)
        raise
    # The archive now holds the authenticated rollback copy. Remove private
    # swap files only after the whole installed generation compared equal.
    for folder in folders.values():
        shutil.rmtree(folder)
    marker.unlink()
    sync_dir(marker.parent)
    return rollback
