"""Trusted service console and scheduler entry point. No browser restore endpoint."""

import argparse
import getpass
import json
import sys
import warnings

from dotenv import load_dotenv

from core.backup.service import KINDS, Backups, failure
from core.logging.events import configure_logging


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=(*KINDS, "status", "verify", "restore", "retention"))
    parser.add_argument("point", nargs="?")
    parser.add_argument("--accept-corrections", action="store_true")
    options = parser.parse_args()
    op = options.operation
    if (op in ("restore", "verify")) != bool(options.point):
        parser.error("Supply a recovery point for verify or restore only.")
    load_dotenv()
    log = configure_logging()
    log.pending.join()  # Finish log storage initialization before taking the inventory.
    try:
        service = Backups()
        if op == "status":
            result = service.status(deep=True)
        elif op == "verify":
            result = service.verify(options.point)
        elif op == "retention":
            result = service.cleanup()
        elif op == "restore":
            if not sys.stdin.isatty():
                parser.error("Use a trusted interactive console.")
            warnings.simplefilter("error", getpass.GetPassWarning)
            result = service.restore(
                options.point,
                username=input("Current owner username: "),
                password=getpass.getpass("Current owner password: "),
                confirmation=input(
                    f"Offline replacement invalidates all sessions. Type REPLACE {options.point}: "
                ),
            )
        else:
            result = service.create(op, corrections=options.accept_corrections)
        print(json.dumps(result, indent=2))
    except Exception as exc:
        raise SystemExit(failure(exc)) from None
    finally:
        log.stop()


if __name__ == "__main__":
    main()
