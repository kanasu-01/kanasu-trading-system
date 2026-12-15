"""Server-only backup policy. No keys, credentials or user-chosen paths in HTTP."""

import os
from dataclasses import dataclass
from pathlib import Path

from cryptography.fernet import Fernet

from core.config.loaders import load_app_config
from core.security.store import SecurityStore


class BackupError(Exception):
    """Only fixed, non-sensitive error codes may cross the service boundary."""


def require(condition, code="integrity_failed"):
    if not condition:
        raise BackupError(code)


def private(path, directory=False):
    SecurityStore._private(path, directory=directory)


def inside(path, root):
    return path == root or root in path.parents


def outside_repository(path):
    require(
        not any(
            (parent / ".git").is_file() or (parent / ".git/HEAD").exists()
            for parent in (path, *path.parents)
        ),
        "repository_forbidden",
    )


def device(path):
    while not path.exists():
        path = path.parent
    return path.stat().st_dev


@dataclass(frozen=True)
class BackupConfig:
    destination: Path | None
    key_file: Path | None
    authorized: bool = False
    independent_confirmed: bool = False
    correction_days: int = 90
    verification_days: int = 30

    @classmethod
    def load(cls):
        def optional(name):
            value = os.getenv("KANASU_BACKUP_" + name)
            return Path(value).absolute() if value else None

        return cls(
            optional("DIR"),
            optional("KEY_FILE"),
            os.getenv("KANASU_BACKUP_AUTHORIZED") == "1",
            os.getenv("KANASU_BACKUP_INDEPENDENT") == "1",
            int(os.getenv("KANASU_BACKUP_CORRECTION_DAYS", "90")),
            int(os.getenv("KANASU_BACKUP_VERIFY_DAYS", "30")),
        )

    def access(self, sources):
        dest, key = self.destination, self.key_file
        require(dest, "unconfigured")
        require(self.authorized, "authorization_required")
        require(self.correction_days > 0 and self.verification_days > 0, "invalid_policy")
        require(dest.is_dir() and dest.resolve() == dest, "destination_unavailable")
        outside_repository(dest)
        private(dest, directory=True)
        require(
            key and key.is_file() and key.resolve() == key and not inside(key, dest),
            "key_unavailable",
        )
        outside_repository(key)
        private(key)
        for path in sources.values():
            require(
                path.resolve() == path
                and not inside(path, dest)
                and not inside(dest, path)
                and not inside(key, path),
                "unsafe_path",
            )
        try:
            cipher = Fernet(key.read_bytes().strip())
        except ValueError:
            raise BackupError("key_unavailable") from None
        independent = self.independent_confirmed and all(
            device(dest) != device(path) for path in sources.values()
        )
        return cipher, independent


def locations():
    app = load_app_config()
    security = SecurityStore()
    from core.portfolio.paper_records import paper_path

    paths = {
        "owner": security.path,
        "paper_ledger": paper_path(app.research_database_path),
        "research": Path(app.research_database_path),
        "history": Path(app.historical_database_path),
        "diagnostics": Path(os.getenv("KANASU_LOG_DIR", "data/diagnostics")) / "technical.sqlite3",
        "artifacts": Path(app.research_artifact_root),
        "journals": Path(app.journal_dir),
        "csv": Path("data/nse"),
        "state": Path("state/runtime_state.json"),
    }
    # The existing execution engine also uses TradeJournal's default location.
    if paths["journals"].resolve() != Path("journals").resolve():
        paths["default_journals"] = Path("journals")
    paths = {name: path.absolute() for name, path in paths.items()}
    for name, path in paths.items():
        require(
            all(not inside(path, other) for label, other in paths.items() if label != name)
            and (name == "owner" or not inside(path, security.directory)),
            "unsafe_path",
        )
    return paths


def safe_settings():
    config = load_app_config()
    # Explicit allowlist. Recovery supplies these for review, never loads .env
    # or changes runtime mode, broker credentials or starting balances.
    return {
        name: getattr(getattr(config, name), "value", getattr(config, name))
        for name in (
            "initial_capital",
            "risk_per_trade_pct",
            "paper_data_source",
            "paper_session_start",
            "paper_session_end",
            "paper_clock_interval_sec",
            "slippage_pct",
            "brokerage_pct",
            "historical_source_policy",
            "historical_request_delay_sec",
            "broker_retry_attempts",
            "broker_retry_delay_sec",
            "research_max_trials_per_revision",
            "research_max_workers",
        )
    }
