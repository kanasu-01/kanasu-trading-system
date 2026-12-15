"""Cross-process admission for offline replacement and application writers."""

import os
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from core.backup.config import BackupError, private, require


@contextmanager
def lease(*, replacement=False, backup=False):
    directory = Path(os.getenv("KANASU_SECURITY_DIR", "data/security")).absolute()
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    private(directory, directory=True)
    lock = directory / "maintenance.sqlite3"
    try:
        os.close(os.open(lock, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600))
    except FileExistsError:
        private(lock)
    # In SQLite's rollback mode SHARED permits one RESERVED backup writer.
    # Only offline replacement can acquire EXCLUSIVE. OS releases on exit.
    with closing(sqlite3.connect(lock, timeout=0)) as db:
        try:
            require(db.execute("PRAGMA journal_mode").fetchone()[0] == "delete", "unsafe_lock")
            db.execute(
                "BEGIN EXCLUSIVE" if replacement else "BEGIN IMMEDIATE" if backup else "BEGIN"
            )
            db.execute("SELECT count(*) FROM sqlite_master").fetchone()
        except sqlite3.OperationalError:
            raise BackupError("activity_conflict") from None
        marker = directory / "replacement.pending"
        require(not marker.exists() and not marker.is_symlink(), "recovery_required")
        yield marker
