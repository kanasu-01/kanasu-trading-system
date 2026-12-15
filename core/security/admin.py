"""Run only from a trusted administrative console as the service identity."""

import argparse
import getpass
import sqlite3
import sys
import warnings
from datetime import datetime, timezone

from dotenv import load_dotenv

from core.backup.maintenance import BackupError, lease
from core.security.store import SecurityStore


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("create", "recover", "revoke", "audit"))
    action = parser.parse_args().action
    load_dotenv()
    try:
        with lease():
            _run(parser, action)
    except (BackupError, OSError, sqlite3.Error):
        parser.error(
            "Check private owner storage and configured breach corpus. Administration failed."
        )


def _run(parser, action):
    store = SecurityStore()
    if action == "audit":
        with store.transaction() as (db, _):
            for row in db.execute("SELECT * FROM events ORDER BY at,rowid"):
                print(
                    datetime.fromtimestamp(row["at"], timezone.utc).isoformat(),
                    row["event"],
                    row["account"],
                    row["outcome"],
                    row["reason"],
                    row["total"],
                )
        return
    if action == "revoke":
        store.administer(action)
    else:
        if not sys.stdin.isatty():
            parser.error("Use an interactive, trusted terminal.")
        username = input("Owner username: ") if action == "create" else ""
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            try:
                store.administer(
                    action,
                    username,
                    getpass.getpass("New password: "),
                    getpass.getpass("Confirm password: "),
                )
            except ValueError as error:
                parser.error(str(error))
            except getpass.GetPassWarning:
                parser.error("Cannot disable terminal echo.")
    print("Owner administration completed.")


if __name__ == "__main__":
    main()
