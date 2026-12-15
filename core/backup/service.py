"""Backup scheduling, operation history and safe projections for diagnostics."""

import errno
import os
import shutil
import sqlite3
import tempfile
import time
from contextlib import closing, contextmanager
from pathlib import Path
from uuid import uuid4

from cryptography.fernet import InvalidToken

from core.backup.archive import NAME, archive
from core.backup.config import BackupConfig, BackupError, locations, private, require
from core.backup.maintenance import lease
from core.backup.recovery import authorize, recovery_plan, replace
from core.backup.snapshot import capture, materialize
from core.logging.events import check, emit
from core.logging.storage import DAY, RESERVE
from core.security.store import SecurityStore

KINDS = ("manual", "daily", "collected", "pre-upgrade", "pre-migration")
EXCLUDED = (
    "sessions",
    "broker credentials",
    "environment secrets",
    "temporary files",
    "derived exports and caches",
    "browser-local preferences",
)
FUTURE = ("standalone instrument catalogue", "shared portfolio ledger", "centralized settings")


def failure(exc):
    if isinstance(exc, BackupError):
        return str(exc)
    if isinstance(exc, InvalidToken):
        return "authentication_failed"
    if isinstance(exc, PermissionError):
        return "access_denied"
    if (
        getattr(exc, "errno", None) == errno.ENOSPC
        or getattr(exc, "sqlite_errorcode", None) == sqlite3.SQLITE_FULL
    ):
        return "insufficient_storage"
    if isinstance(exc, OSError):
        return "storage_unavailable"
    return "integrity_failed"


@contextmanager
def history(write=False):
    directory = SecurityStore().directory
    path = directory / "backup-history.sqlite3"
    if not write and not path.exists():
        yield None
        return
    private(directory, directory=True)
    if write:
        try:
            os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600))
        except FileExistsError:
            pass
    private(path)
    with closing(
        sqlite3.connect(path.as_uri() + ("?mode=rw" if write else "?mode=ro"), uri=True, timeout=2)
    ) as db:
        db.row_factory = sqlite3.Row
        if write:
            db.execute("""CREATE TABLE IF NOT EXISTS jobs(
                id TEXT PRIMARY KEY, operation TEXT, started REAL, finished REAL,
                result TEXT, point TEXT, stamp TEXT)""")
        yield db


def signal(op, reason, job):
    emit(
        "backup_failed",
        "ERROR",
        subject=op,
        transition="Action Required",
        module=__name__,
        service="Backup",
        category=reason,
        activity=job,
    )


def archive_stamp(config):
    info = (config.destination / NAME).stat()
    return f"{info.st_dev}:{info.st_ino}:{info.st_size}:{info.st_mtime_ns}:{info.st_ctime_ns}"


def record_job(db, op, clock, config, action):
    identity = uuid4().hex
    subject = "backup_" + (op if op not in KINDS else "capture")
    with db:
        db.execute(
            "INSERT INTO jobs VALUES(?,?,?,NULL,'running',NULL,NULL)", (identity, op, clock())
        )
    check(subject, "Backup", activity=identity)
    try:
        result = action()
        version = archive_stamp(config)
    except Exception as exc:
        reason = failure(exc)
        signal(subject, reason, identity)
        with db:
            db.execute(
                "UPDATE jobs SET finished=?,result=? WHERE id=?", (clock(), reason, identity)
            )
        raise BackupError(reason) from None
    if op == "verify" and result["kind"] in ("preserved", "historical"):
        op = "verify_partial"
    with db:
        db.execute("UPDATE jobs SET operation=? WHERE id=?", (op, identity))
        db.execute(
            "UPDATE jobs SET finished=?,result='success',point=?,stamp=? WHERE id=?",
            (clock(), result["id"], version, identity),
        )
    check(subject, "Backup", True, activity=identity)
    return result


def latest(db, operation):
    if db is not None:
        return db.execute(
            f"SELECT * FROM jobs WHERE result='success' AND ({operation}) "
            "ORDER BY rowid DESC LIMIT 1"
        ).fetchone()


CAPTURE = "operation IN ('manual','daily','collected','pre-upgrade','pre-migration')"


def summary(point):
    return {
        key: point[key]
        for key in ("id", "kind", "created", "scope", "new_objects", "counts", "legacy")
    }


class Backups:
    def __init__(self, config=None, clock=time.time):
        self.config = config or BackupConfig.load()
        self.clock = clock

    @contextmanager
    def operation(self, *, replacement=False):
        try:
            with lease(backup=True, replacement=replacement) as marker, history(True) as db:
                with db:
                    for row in db.execute(
                        "SELECT id,operation FROM jobs WHERE result='running'"
                    ).fetchall():
                        signal(
                            "backup_" + (row[1] if row[1] not in KINDS else "capture"),
                            "interrupted",
                            row[0],
                        )
                        db.execute(
                            "UPDATE jobs SET result='interrupted',finished=? WHERE id=?",
                            (self.clock(), row[0]),
                        )
                yield db, marker
        except BackupError:
            raise
        except Exception as exc:
            signal("backup_control", failure(exc), uuid4().hex)
            raise BackupError(failure(exc)) from None

    def create(self, kind="manual", *, corrections=False):
        require(kind in KINDS and (not corrections or kind == "manual"), "invalid_request")
        with self.operation() as (db, _):
            last = latest(db, CAPTURE)
            now = self.clock()
            if kind in ("daily", "collected") and last and now - last["finished"] > DAY:
                with db:
                    db.execute(
                        "INSERT INTO jobs VALUES(?,?,?,?, 'overdue',NULL,NULL)",
                        (uuid4().hex, kind, now, now),
                    )
                signal("backup_capture", "overdue", uuid4().hex)
            if kind in ("daily", "collected"):
                prior = latest(db, "operation='collected'" if kind == "collected" else CAPTURE)
                if prior and prior["finished"] // DAY == now // DAY:

                    def recheck():
                        with archive(self.config, locations()) as store:
                            point = store.read(prior["point"])
                            store.verify(point)
                            return dict(**summary(point), skipped=True)

                    result = record_job(db, "integrity", self.clock, self.config, recheck)
                    self._verify_due(db, result)
                    return result

            def save():
                sources = locations()
                previous = latest(db, CAPTURE + " OR operation='replace'")
                baseline = (
                    previous["point"] if previous and previous["operation"] == "replace" else None
                )
                with archive(self.config, sources, create=not last, write=True) as store:
                    if last:
                        require(last["point"] in store.index, "archive_changed")
                    with tempfile.TemporaryDirectory() as folder:
                        point = capture(
                            store, sources, Path(folder), kind, now, corrections, baseline
                        )
                    return dict(**summary(point), independent=store.independent)

            result = record_job(db, kind, self.clock, self.config, save)
            if kind in ("daily", "collected"):
                self._verify_due(db, result)
            elif kind in ("pre-migration", "pre-upgrade"):
                result["verification"] = self._verify(db, result["id"])

                def gate():
                    require(result["independent"], "independent_required")
                    require(not result["legacy"], "legacy_unverified")
                    return result

                record_job(db, "change_gate", self.clock, self.config, gate)
            # Never age out the prior generation on a failed verification.
            self._cleanup(db)
            return result

    def _verify_due(self, db, result):
        verified = latest(db, "operation='verify'")
        if (
            not verified
            or self.clock() - verified["finished"] >= self.config.verification_days * DAY
        ):
            result["verification"] = self._verify(db, result["id"])

    def _cleanup(self, db):
        def clean():
            with archive(self.config, locations(), write=True) as store:
                store.retain(self.clock(), self.config.correction_days)
                point = store.latest
                require(point, "no_recovery_point")
                store.verify(point)
                return dict(id=point["id"])

        return record_job(db, "retention", self.clock, self.config, clean)

    def cleanup(self):
        with self.operation() as (db, _):
            return self._cleanup(db)

    def _verify(self, db, identity, *, output=None, marker=None, credentials=None):
        def run():
            if marker is not None:
                authorize(SecurityStore(), identity, *credentials)
            sources = locations()
            with tempfile.TemporaryDirectory() as folder:
                with archive(self.config, sources) as store:
                    point = store.read(identity)
                    paths = materialize(store, point, Path(folder))
                    plan = recovery_plan(paths, sources, point, store)
                rollback = None
                if marker is not None:
                    require(point["kind"] != "historical", "incomplete_scope")
                    rollback = replace(paths, sources, marker, identity, self.config, self.clock())
                if output:
                    output(paths)
                return dict(
                    id=identity,
                    kind=point["kind"],
                    recovery=plan,
                    rollback=rollback,
                    counts=point["counts"],
                    legacy=point["legacy"],
                )

        return record_job(db, "replace" if marker else "verify", self.clock, self.config, run)

    def verify(self, identity, *, inspect=None):
        with self.operation() as (db, _):
            return self._verify(db, identity, output=inspect)

    def restore(self, identity, *, username, password, confirmation):
        with self.operation(replacement=True) as (db, marker):
            return self._verify(
                db, identity, marker=marker, credentials=(confirmation, username, password)
            )

    def status(self, *, deep=False):
        now = self.clock()
        result = dict(
            state="Inactive",
            detail="Independent storage unconfigured",
            independent=False,
            available=False,
            last=None,
            verified=None,
            excluded=EXCLUDED,
            unimplemented=FUTURE,
            history=[],
            points=[],
            correction_days=self.config.correction_days,
            snapshot_days=30,
            verification_days=self.config.verification_days,
        )
        try:
            with history() as db:
                last = latest(db, CAPTURE)
                verified = latest(db, "operation='verify'")
                if db is not None:
                    result["history"] = [
                        dict(r)
                        for r in db.execute(
                            "SELECT operation,started,finished,result,point FROM jobs ORDER BY rowid DESC LIMIT 100"
                        )
                    ]
                result.update(
                    last=last["finished"] if last else None,
                    verified=verified["finished"] if verified else None,
                    verified_point=verified["point"] if verified else None,
                    overdue=not last or now - last["finished"] > DAY,
                    verification_due=not verified
                    or now - verified["finished"] >= self.config.verification_days * DAY,
                )

            if not self.config.destination:
                return result
            with archive(self.config, locations()) as store:
                require(store.index, "no_recovery_point")
                if deep:
                    for identity in store.index:
                        try:
                            point = store.read(identity)
                            store.verify(point)
                            result["points"].append(dict(**summary(point), integrity=True))
                        except Exception:
                            result["points"].append(dict(id=identity, integrity=False))
                recent = store.latest
                require(recent, "no_recovery_point")
                if deep:
                    require(
                        any(p["id"] == recent["id"] and p["integrity"] for p in result["points"])
                    )
                else:
                    # A check on another point must never certify this one.
                    with history() as db:
                        require(
                            db
                            and db.execute(
                                "SELECT 1 FROM jobs WHERE result='success' AND point=? AND stamp=? "
                                "AND operation!='replace' LIMIT 1",
                                (recent["id"], archive_stamp(self.config)),
                            ).fetchone(),
                            "integrity_recheck_required",
                        )
                free = shutil.disk_usage(self.config.destination).free
                result.update(
                    available=True,
                    independent=store.independent,
                    free=free,
                    latest=summary(recent),
                    integrity=True,
                    state="Degraded",
                )
                warnings = []
                if any(not point["integrity"] for point in result["points"]):
                    warnings.append("Damaged recovery points")
                if not store.independent:
                    warnings.append("Local recovery only · independent storage unverified")
                if result["overdue"]:
                    warnings.append("Backup overdue")
                if result["verification_due"]:
                    warnings.append("Isolated restore check due")
                if free < 4 * RESERVE:
                    warnings.append("Storage low")
                if result["history"] and result["history"][0]["result"] != "success":
                    warnings.append("Check recent backup activity")
                if recent["legacy"] or "absent" in recent["scope"].values():
                    warnings.append("Review scope and unavailable records")
                if not warnings:
                    result["state"] = "Operational"
                detail = " · ".join(warnings) or "Backup integrity checked"
                if verified:
                    stamp = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(verified["finished"]))
                    detail += f" · Last isolated restore check {stamp}"
                result["detail"] = detail
        except Exception as exc:
            result.update(state="Unavailable", detail=failure(exc).replace("_", " "))
        return result
