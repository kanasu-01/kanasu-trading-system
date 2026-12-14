"""Single-owner security boundary. Never opens the research or market databases."""

import hashlib
import hmac
import json
import math
import os
import secrets
import sqlite3
import stat
import time
from contextlib import closing, contextmanager
from functools import lru_cache
from pathlib import Path

from core.logging.logger import get_logger
from core.security.passwords import matches, new_hash, validate_corpus

log = get_logger(__name__)
DAY = 86400
ABSOLUTE = 30 * DAY
IDLE = 7 * DAY
WAITS = (0, 0, 0, 0, 30, 60, 120, 300, 900) + (1800,) * 10


class Denied(Exception):
    def __init__(self, code, message, status=400, wait=None):
        self.code, self.message, self.status, self.wait = code, message, status, wait


def digest(token):
    return hashlib.sha256(token.encode()).digest()


SCHEMA = """
CREATE TABLE IF NOT EXISTS owner (
    id INTEGER PRIMARY KEY CHECK(id=1), username TEXT NOT NULL,
    encoded TEXT NOT NULL, changed REAL NOT NULL, last_login REAL,
    failures INTEGER NOT NULL DEFAULT 0, until REAL NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS sessions (
    digest BLOB PRIMARY KEY, created REAL NOT NULL, touched REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
    at REAL NOT NULL, event TEXT NOT NULL, account INTEGER, outcome TEXT NOT NULL,
    reason TEXT NOT NULL, total INTEGER NOT NULL DEFAULT 1, bucket INTEGER,
    UNIQUE(event, outcome, reason, bucket)
);
CREATE INDEX IF NOT EXISTS retention ON events(at);
CREATE TABLE IF NOT EXISTS inputs (workspace TEXT PRIMARY KEY, version INTEGER, payload TEXT);
CREATE TABLE IF NOT EXISTS provider_config (
    id INTEGER PRIMARY KEY CHECK(id=1), mac_key BLOB, fingerprint BLOB
);
"""


def record(db, now, event, outcome="success", reason="", *, group=False):
    # Only fixed categories reach this boundary. Aggregate floods into a
    # bounded number of rows per minute, preserving the count and latest time.
    db.execute(
        """
        INSERT INTO events(at,event,account,outcome,reason,bucket)
        VALUES(?,?,(SELECT id FROM owner),?,?,?)
        ON CONFLICT(event,outcome,reason,bucket)
        DO UPDATE SET total=total+1, at=excluded.at
    """,
        (now, event, outcome, reason, int(now // 60) if group else None),
    )


def _invalidate(db, now, reason, key=None):
    query = "DELETE FROM sessions"
    deleted = db.execute(
        query if key is None else query + " WHERE digest=?",
        () if key is None else (key,),
    ).rowcount
    for _ in range(deleted):
        record(db, now, "session_invalidated", reason=reason)


def _session(db, token):
    return db.execute(
        "SELECT * FROM sessions WHERE digest=?", (digest(token),)
    ).fetchone()


def _overview(db, now, session):
    owner = db.execute("SELECT * FROM owner").fetchone()
    return dict(
        authenticated=True,
        username=owner["username"],
        account_type="Owner",
        status="Recovery required"
        if owner["failures"] >= 20
        else "Login restricted"
        if owner["until"] > now
        else "Active",
        last_login=owner["last_login"],
        changed=owner["changed"],
        now=now,
        absolute=session["created"] + ABSOLUTE,
        idle=session["touched"] + IDLE,
    )


def _restriction(now, owner):
    if owner["failures"] >= 20:
        return Denied("locked", "Authorized administrative recovery required.", 429)
    if owner["until"] > now:
        wait = math.ceil(owner["until"] - now)
        return Denied("restricted", f"Try again in {wait} seconds.", 429, wait)


class SecurityStore:
    def __init__(self, directory=None, clock=time.time):
        location = (
            directory
            if directory is not None
            else os.getenv("KANASU_SECURITY_DIR", "data/security")
        )
        if not str(location).strip():
            raise OSError("Empty security directory")
        self.directory = Path(location).absolute()
        self.clock = clock
        self.path = self.directory / "owner.sqlite3"
        self.retention = int(os.getenv("KANASU_AUDIT_DAYS", "180")) * DAY
        if self.retention < DAY:
            raise ValueError("Invalid audit retention.")
        self._identity = None
        if self.directory.exists() or self.directory.is_symlink():
            self._check_files(allow_missing=True)

    @staticmethod
    def _private(path, *, directory=False):
        info = path.lstat()
        if not (
            stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode)
        ):
            raise PermissionError("Unexpected security storage file type")
        if not directory and info.st_nlink != 1:
            raise PermissionError("Security files cannot be shared by hard links")
        if os.name == "posix" and (info.st_uid != os.geteuid() or info.st_mode & 0o077):
            raise PermissionError("Security storage must be owner-only")
        return info.st_dev, info.st_ino

    def _check_files(self, *, allow_missing=False):
        self._private(self.directory, directory=True)
        for suffix in ("-journal", "-wal", "-shm"):
            try:
                self._private(self.path.with_name(self.path.name + suffix))
            except FileNotFoundError:
                pass  # SQLite creates and removes these as needed.
        try:
            identity = self._private(self.path)
        except FileNotFoundError:
            if allow_missing and self._identity is None:
                return
            raise
        if self._identity is not None and self._identity != identity:
            raise PermissionError("Security database changed while in use")
        self._identity = identity

    def _initialize(self):
        # Only explicit console creation can provision the database. Never
        # silently initialize an empty volume on restart or repair a wrong DB.
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        self._check_files(allow_missing=True)
        if self._identity is not None:
            raise ValueError(
                "Owner storage already exists. Check the configured volume."
            )
        if any(self.directory.glob(self.path.name + "-*")):
            raise PermissionError("Unexpected security database side files")
        descriptor = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
        os.close(descriptor)

    @contextmanager
    def transaction(self, *, creating=False):
        try:
            self._check_files()
            uri = self.path.as_uri() + "?mode=rw"
            with closing(sqlite3.connect(uri, uri=True, timeout=15)) as db, db:
                db.row_factory = sqlite3.Row
                # Serialize verification and counters across threads/processes.
                if creating:
                    db.executescript("BEGIN IMMEDIATE;\n" + SCHEMA)
                else:
                    db.execute("BEGIN IMMEDIATE")
                    if not db.execute("SELECT 1 FROM owner WHERE id=1").fetchone():
                        raise sqlite3.DatabaseError(
                            "Owner missing from security storage"
                        )
                self._check_files()
                now = self.clock()
                db.execute("DELETE FROM events WHERE at<=?", (now - self.retention,))
                expired = db.execute(
                    "DELETE FROM sessions WHERE created<=? OR touched<=? RETURNING created",
                    (now - ABSOLUTE, now - IDLE),
                ).fetchall()
                for row in expired:
                    record(
                        db,
                        now,
                        "session_expired",
                        reason=(
                            "absolute"
                            if row["created"] + ABSOLUTE <= now
                            else "inactive"
                        ),
                    )
                yield db, now
        except (OSError, sqlite3.Error):
            log.critical("Security storage or audit recording failed")
            raise

    def administer(self, action, username="", password="", confirmation=""):
        if action == "create" and (
            not username.strip() or len(username) > 128 or not username.isprintable()
        ):
            raise ValueError("A valid username is required.")
        encoded = (
            new_hash(password, confirmation)
            if action in ("create", "recover")
            else None
        )
        if action == "create":
            self._initialize()
        with self.transaction(creating=action == "create") as (db, now):
            owner = db.execute("SELECT * FROM owner").fetchone()
            if action == "create":
                db.execute(
                    "INSERT INTO owner(id,username,encoded,changed) VALUES(1,?,?,?)",
                    (username, encoded, now),
                )
                record(db, now, "owner_created")
            elif not owner:
                raise ValueError("Create the owner first.")
            elif action == "recover":
                db.execute(
                    "UPDATE owner SET encoded=?,changed=?,failures=0,until=0",
                    (encoded, now),
                )
                _invalidate(db, now, "recovery")
                record(db, now, "admin_recovery")
                if owner["failures"]:
                    record(db, now, "admin_unlock")
            elif action == "revoke":
                _invalidate(db, now, "administrator")
                record(db, now, "admin_revoke")
            else:
                raise ValueError("Invalid action.")

    def login(self, username, password, previous=""):
        denied = Denied("invalid_credentials", "Incorrect username or password.", 401)
        with self.transaction() as (db, now):
            owner = db.execute("SELECT * FROM owner").fetchone()
            if not owner:
                record(db, now, "login", "failed", "unavailable", group=True)
            elif restriction := _restriction(now, owner):
                record(db, now, "login", "denied", restriction.code, group=True)
                denied = restriction
            elif matches(owner["encoded"], password) and hmac.compare_digest(
                username.encode(), owner["username"].encode()
            ):
                now = self.clock()
                token = secrets.token_urlsafe(32)
                _invalidate(db, now, "replaced", digest(previous))
                db.execute("UPDATE owner SET last_login=?, failures=0, until=0", (now,))
                db.execute(
                    "INSERT INTO sessions VALUES(?,?,?)", (digest(token), now, now)
                )
                record(db, now, "login")
                return token, _overview(db, now, _session(db, token))
            else:
                now = self.clock()
                count = owner["failures"] + 1
                wait = WAITS[count - 1] if count < 20 else 0
                db.execute("UPDATE owner SET failures=?, until=?", (count, now + wait))
                record(db, now, "login", "failed", "invalid_credentials")
                if count >= 5:
                    record(
                        db,
                        now,
                        "login_restriction",
                        "locked" if count == 20 else "waiting",
                        str(wait),
                    )
                    denied = _restriction(
                        now, db.execute("SELECT * FROM owner").fetchone()
                    )
        # Raise only after committing failed attempt and audit record.
        raise denied

    def check(self, token, *, touch=False, required=True):
        with self.transaction() as (db, now):
            session = _session(db, token)
            if session:
                if touch:
                    db.execute(
                        "UPDATE sessions SET touched=? WHERE digest=?",
                        (now, digest(token)),
                    )
                    session = _session(db, token)
                return _overview(db, now, session)
            if required:
                record(db, now, "unauthorized", "denied", "session", group=True)
            return None

    def logout(self, token):
        with self.transaction() as (db, now):
            _invalidate(db, now, "logout", digest(token))
            record(db, now, "logout")

    def change(self, token, current, password, confirmation):
        # Scan a new corpus before acquiring the SQLite writer lock.
        validate_corpus()
        with self.transaction() as (db, now):
            owner = db.execute("SELECT * FROM owner").fetchone()
            if not _session(db, token):
                denied = Denied("expired", "Log in again.", 401)
            elif owner["failures"] >= 20:
                denied = Denied(
                    "locked", "Authorized administrative recovery required.", 429
                )
            elif not matches(owner["encoded"], current):
                denied = Denied("password_rejected", "Current password is incorrect.")
            else:
                try:
                    encoded = new_hash(password, confirmation)
                except ValueError as error:
                    denied = Denied("policy", str(error))
                else:
                    db.execute("UPDATE owner SET encoded=?,changed=?", (encoded, now))
                    _invalidate(db, now, "password")
                    record(db, now, "password_changed")
                    return
            record(db, now, "password_change", "failed", denied.code, group=True)
        raise denied

    def event(self, kind, reason):
        with self.transaction() as (db, now):
            record(db, now, kind, "denied", reason, group=True)

    def observe_provider(self):
        values = [
            os.getenv("ANGELONE_" + name)
            for name in ("API_KEY", "CLIENT_ID", "CLIENT_PIN", "TOTP_SECRET")
        ]
        with self.transaction() as (db, now):
            last = db.execute("SELECT * FROM provider_config").fetchone()
            key = last["mac_key"] if last else secrets.token_bytes(32)
            fingerprint = hmac.digest(key, json.dumps(values).encode(), "sha256")
            if not last or last["fingerprint"] != fingerprint:
                db.execute(
                    "REPLACE INTO provider_config VALUES(1,?,?)", (key, fingerprint)
                )
                if last or any(values):
                    record(db, now, "broker_configuration", reason="environment")


def security_store():
    return _configured_store(os.getenv("KANASU_SECURITY_DIR", "data/security"))


@lru_cache(maxsize=1)
def _configured_store(directory):
    return SecurityStore(directory)
