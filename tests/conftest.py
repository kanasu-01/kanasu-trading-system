"""Never open an operator's security database or use real provider credentials."""

import os
import secrets

import pytest


@pytest.fixture(autouse=True)
def isolated_security(tmp_path, monkeypatch):
    monkeypatch.setenv("KANASU_LOG_DIR", str(tmp_path / "diagnostics"))
    monkeypatch.setenv("KANASU_SECURITY_DIR", str(tmp_path / "private"))
    monkeypatch.setenv("KANASU_ORIGIN", "https://testserver")
    for name in tuple(os.environ):
        if name.startswith("KANASU_BACKUP_"):
            monkeypatch.delenv(name, raising=False)
    for name in (
        "ANGELONE_API_KEY",
        "ANGELONE_CLIENT_ID",
        "ANGELONE_CLIENT_PIN",
        "ANGELONE_TOTP_SECRET",
        "KANASU_BREACH_FILE",
        "KANASU_AUDIT_DAYS",
    ):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def provisioned_owner(isolated_security):
    from core.security.store import security_store

    password = secrets.token_urlsafe()
    security_store().administer("create", "tester", password, password)
