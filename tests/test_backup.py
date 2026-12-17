"""M9.8.20A. All storage and credentials here are disposable."""

import json
import os
import secrets
import sqlite3
from contextlib import closing
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from cryptography.fernet import Fernet

from core.backup.archive import NAME, Archive, archive
from core.backup.config import BackupError, locations
from core.backup.maintenance import lease
from core.backup.service import Backups
from core.entities.candle import Candle
from core.logging.storage import DAY
from core.market_data.historical_coverage import TimeRange
from core.market_data.sqlite_candle_store import SQLiteCandleStore
from core.research.research_artifact_store import ContentAddressedResearchArtifactStore
from core.research.sqlite_paper_campaign_store import SQLitePaperCampaignStore
from core.research.sqlite_research_catalog_store import SQLiteResearchCatalogStore
from core.research.study_aggregation import StudyAggregationService
from core.runtime.dataset_context import DatasetContext
from core.security.store import SecurityStore
from tests.research.test_m96_candidate_bound_wfa import _completed_real_wfa_fixture
from tests.research.test_m97_qualified_paper_campaign import (
    _durable_session,
    _paper_campaign,
)

START = datetime(2026, 1, 2, 9, 15, tzinfo=timezone.utc)
CONTEXT = DatasetContext("PRIVATE-SYMBOL", "1m", "UTC")


def add(store, day):
    at = START + timedelta(days=day)
    store.save_retrieval(
        CONTEXT, [Candle(at, 10, 12, 9, 11, 100)], [TimeRange(at, at + timedelta(minutes=1))]
    )


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    dest = tmp_path / "archive"
    dest.mkdir(mode=0o700)
    key = tmp_path / "secret.key"
    key.write_bytes(Fernet.generate_key())
    key.chmod(0o600)
    for name, value in dict(
        KANASU_BACKUP_KEY_FILE=key,
        KANASU_BACKUP_DIR=dest,
        KANASU_BACKUP_AUTHORIZED=1,
        KANASU_BACKUP_INDEPENDENT=1,
        RESEARCH_DATABASE_PATH="research.sqlite3",
        HISTORICAL_DATABASE_PATH="history.sqlite3",
        RESEARCH_ARTIFACT_ROOT="artifacts",
        JOURNAL_DIR="journals",
    ).items():
        monkeypatch.setenv(name, str(value))
    password = secrets.token_urlsafe()
    owner = SecurityStore()
    owner.administer("create", "owner", password, password)
    with owner.transaction() as (db, _):
        db.execute(
            "INSERT INTO inputs VALUES('paper',1,?)",
            (json.dumps(dict(selectedSymbol="PRIVATE-SYMBOL")),),
        )
    SQLiteResearchCatalogStore("research.sqlite3")
    candles = SQLiteCandleStore("history.sqlite3")
    add(candles, 0)
    clock = [1800000000]
    service = Backups(clock=lambda: clock[0])
    return SimpleNamespace(**locals())


def sql(path, query, args=()):
    with closing(sqlite3.connect(path)) as db, db:
        return db.execute(query, args).fetchall()


def test_initial_incremental_encryption_and_gaps(env):
    s = env.service
    token, _ = env.owner.login("owner", env.password)
    one = s.create()
    assert not one["independent"] and s.status()["verified"] is None
    assert s.status()["state"] == "Degraded"
    two = s.create()
    assert not two["new_objects"]
    add(env.candles, 1)
    three = s.create()
    assert three["new_objects"] == 2
    assert len(s.status(deep=True)["points"]) == 3
    raw = (env.dest / NAME).read_bytes()
    for secret in (
        "PRIVATE-SYMBOL",
        env.password,
        token,
        env.key.read_text(),
        "$argon2id",
        "selectedSymbol",
    ):
        assert secret.encode() not in raw and secret not in str(s.status())
    before = {
        p: p.read_bytes()
        for p in (env.owner.path, Path("history.sqlite3"), Path("research.sqlite3"))
    }

    def inspect(paths):
        assert not sql(paths["owner"], "SELECT * FROM sessions")
        assert sql(paths["owner"], "SELECT version FROM inputs") == [(1,)]
        assert sql(paths["owner"], "SELECT count(*) FROM events")[0][0] >= 2
        assert sql(paths["history"], "SELECT count(*) FROM candles") == [(1,)]
        assert sql(paths["research"], "PRAGMA integrity_check") == [("ok",)]

    checked = s.verify(one["id"], inspect=inspect)
    assert checked["recovery"]["missing"][0]["start"] == (START + timedelta(days=1)).isoformat()
    assert s.status()["verified_point"] == one["id"]
    assert all(p.read_bytes() == data for p, data in before.items())
    assert env.owner.check(token)


def test_real_research_financial_wfa_paper_and_pinned_versions(env):
    f, decision = _completed_real_wfa_fixture(env.tmp_path)
    campaign = replace(
        _paper_campaign(),
        candidate_revision_id=decision.candidate_revision_id,
        wfa_decision_id=decision.decision_id,
        trial_id=f.trial.trial_id,
        study_revision_id=decision.study_revision_id,
        experiment_spec_id=f.experiment_spec.experiment_spec_id,
        parameter_configuration_fingerprint=f.trial.parameter_configuration_fingerprint,
    )
    env.candles.save(f.context, f.candles)
    paper = SQLitePaperCampaignStore(f.database_path)
    paper.create_campaign(campaign)
    session = _durable_session(campaign)
    paper.register_session(session)
    paper.recover_incomplete_sessions(terminal_at=session.created_at)
    s = env.service
    first = s.create()

    def inspect(paths):
        payload = (
            StudyAggregationService(
                catalog_store=SQLiteResearchCatalogStore(paths["research"], read_only=True),
                artifact_store=ContentAddressedResearchArtifactStore(paths["artifacts"]),
            )
            .load_verified_trial_backtest(f.trial.trial_id)
            .payload
        )
        assert len(payload["bar_records"]) == len(f.candles)
        assert sql(paths["research"], "SELECT state FROM paper_campaign_sessions") == [
            ("INTERRUPTED",)
        ]
        assert sql(paths["research"], "SELECT result_artifact_id FROM candidate_wfa_decisions") == [
            (decision.result_artifact_id,)
        ]
        assert (
            SQLiteCandleStore(paths["history"]).load(
                f.context, f.candles[0].timestamp, f.candles[-1].timestamp
            )
            == f.candles
        )

    s.verify(first["id"], inspect=inspect)
    sql(
        "history.sqlite3",
        "UPDATE candles SET volume=400 WHERE timestamp_iso=?",
        (f.candles[0].timestamp.isoformat(timespec="microseconds"),),
    )
    with pytest.raises(BackupError, match="correction_required"):
        s.create()
    second = s.create(corrections=True)
    env.clock[0] += 100 * DAY
    s.create()

    def inspect_old(paths):
        assert sql(
            paths["history"], "SELECT volume FROM candles ORDER BY timestamp_iso LIMIT 1"
        ) == [(1000,)]

    assert s.verify(first["id"], inspect=inspect_old)["kind"] == "historical"
    with pytest.raises(BackupError, match="unknown_point"):
        s.verify(second["id"])
    artifact = f.artifact_store._absolute_path(f.dataset_artifact.artifact_id)
    artifact.write_bytes(b"broken")
    with pytest.raises(BackupError):
        s.create()
    artifact.unlink()
    with pytest.raises(BackupError):
        s.create()
    assert s.verify(s.status()["latest"]["id"])["counts"]["candidate_wfa_decisions"] == 1


def test_schedule_and_retention(env):
    s = env.service
    point = s.create("daily")
    assert point["verification"]["id"] == point["id"]
    assert s.create("daily")["skipped"]
    add(env.candles, 1)
    assert "verification" not in s.create("collected")
    env.clock[0] += 31 * DAY
    assert s.status()["overdue"] and s.status()["verification_due"]
    assert s.create("daily")["verification"]
    assert any(j["result"] == "overdue" for j in s.status()["history"])
    assert s.verify(point["id"])["kind"] == "historical"
    env.clock[0] += 60 * DAY
    s.create()
    assert point["id"] not in [p["id"] for p in s.status(deep=True)["points"]]
    assert sql("history.sqlite3", "SELECT count(*) FROM candles") == [(2,)]


@pytest.mark.parametrize("kind", ["pre-upgrade", "pre-migration"])
def test_local_storage_cannot_clear_migration_gate(env, kind, monkeypatch):
    with pytest.raises(BackupError, match="independent_required"):
        env.service.create(kind)
    assert env.service.status()["verified"]
    monkeypatch.setattr("core.backup.config.device", lambda path: 1 if path == env.dest else 2)
    one = env.service.create(kind)
    assert one["verification"]["id"] == one["id"] and one["independent"]


@pytest.mark.parametrize("problem", ["missing", "altered", "incomplete"])
def test_bad_point_fails_closed(env, problem):
    s = env.service
    first = s.create()
    add(env.candles, 1)
    second = s.create()
    with archive(s.config, locations()) as store:
        fresh = store.read(second["id"])
        previous = store.read(first["id"])
        target = next(ref[0] for k, ref in fresh["batches"].items() if k not in previous["batches"])
    if problem == "incomplete":
        sql(env.dest / NAME, "DELETE FROM points WHERE id=?", (second["id"],))
    elif problem == "missing":
        sql(env.dest / NAME, "DELETE FROM objects WHERE id=?", (target,))
    else:
        sql(env.dest / NAME, "UPDATE objects SET data=zeroblob(length(data)) WHERE id=?", (target,))
    assert not s.status()["available"]
    with pytest.raises(BackupError):
        s.verify(second["id"])
    assert s.verify(first["id"])["id"] == first["id"]
    assert not s.status()["available"]


def test_interruption_concurrency_and_primary_damage(env, monkeypatch):
    s = env.service
    first = s.create()
    add(env.candles, 1)
    with lease(backup=True), pytest.raises(BackupError, match="activity_conflict"):
        s.create()
    original = Archive.publish

    def interrupt(store, point):
        original(store, point)
        raise KeyboardInterrupt()

    with monkeypatch.context() as m:
        m.setattr(Archive, "publish", interrupt)
        with pytest.raises(KeyboardInterrupt):
            s.create()
    assert s.verify(first["id"])
    assert any(item["result"] == "interrupted" for item in s.status()["history"])
    assert len(s.status(deep=True)["points"]) == 1
    sql("history.sqlite3", "DELETE FROM candles")
    with pytest.raises(BackupError, match="primary_loss"):
        s.create()
    Path("history.sqlite3").write_bytes(b"corrupt")
    with pytest.raises(BackupError):
        s.create()
    assert s.verify(first["id"])


def test_destination_keys_storage_and_licensing(env, monkeypatch):
    s = env.service
    first = s.create()
    with monkeypatch.context() as m:
        m.setattr("core.backup.archive.disk_usage", lambda p: SimpleNamespace(free=0))
        with pytest.raises(BackupError, match="insufficient_storage"):
            s.create()
    key = env.key.read_bytes()
    env.key.write_bytes(Fernet.generate_key())
    with pytest.raises(BackupError, match="authentication_failed"):
        s.verify(first["id"])
    env.key.unlink()
    with pytest.raises(BackupError, match="key_unavailable"):
        s.create()
    env.key.write_bytes(key)
    env.key.chmod(0o600)
    for cfg, code in [
        (dict(authorized=False), "authorization_required"),
        (dict(destination=None), "unconfigured"),
        (dict(destination=env.tmp_path / "lost"), "destination_unavailable"),
    ]:
        with pytest.raises(BackupError, match=code):
            Backups(replace(s.config, **cfg)).create()
    env.dest.chmod(0o755)
    with pytest.raises(BackupError, match="access_denied"):
        s.create()
    env.dest.chmod(0o700)
    assert s.verify(first["id"])


def test_offline_replacement_requires_current_owner_and_keeps_restrictions(env):
    s = env.service
    original, _ = env.owner.login("owner", env.password)
    first = s.create()["id"]
    changed = secrets.token_urlsafe()
    env.owner.administer("recover", password=changed, confirmation=changed)
    recent, _ = env.owner.login("owner", changed)
    add(env.candles, 1)

    def restore(password, answer="REPLACE " + first):
        return s.restore(first, username="owner", password=password, confirmation=answer)

    with lease(), pytest.raises(BackupError, match="activity_conflict"):
        restore(changed)
    with pytest.raises(BackupError, match="authorization_required"):
        restore(changed, "yes")
    with pytest.raises(BackupError, match="authorization_denied"):
        restore(env.password)
    assert env.owner.check(recent)
    assert sql("history.sqlite3", "SELECT count(*) FROM candles") == [(2,)]
    result = restore(changed)
    assert result["id"] == first
    owner = SecurityStore()
    assert not owner.check(original) and not owner.check(recent)
    assert owner.login("owner", changed)
    assert sql(owner.path, "SELECT count(*) FROM events WHERE event='admin_recovery'") == [(1,)]
    assert sql("history.sqlite3", "SELECT count(*) FROM candles") == [(1,)]
    recovered = []
    s.verify(
        result["rollback"],
        inspect=lambda paths: recovered.extend(
            sql(paths["history"], "SELECT count(*) FROM candles")
        ),
    )
    assert recovered == [(2,)]
    assert not list(Path(".").rglob(".kanasu-rollback-*"))
    assert s.create()


def test_replacement_rolls_back_every_prior_move(env, monkeypatch):
    s = env.service
    first = s.create()["id"]
    add(env.candles, 1)
    prior = Path("history.sqlite3").read_bytes()
    rename = os.replace
    swapped = []

    def fail_once(old, new):
        if str(old).endswith(".new") and not swapped:
            swapped.append(old)
            raise OSError()
        return rename(old, new)

    monkeypatch.setattr("core.backup.recovery.os.replace", fail_once)
    with pytest.raises(BackupError, match="storage_unavailable"):
        s.restore(first, username="owner", password=env.password, confirmation=f"REPLACE {first}")
    assert swapped and prior == Path("history.sqlite3").read_bytes()
    assert SecurityStore().login("owner", env.password)
    assert not (env.owner.directory / "replacement.pending").exists()
    assert s.verify(first)


def test_lockout_and_crash_marker_are_fail_closed(env):
    s = env.service
    point = s.create()["id"]
    sql(env.owner.path, "UPDATE owner SET failures=20")
    with pytest.raises(BackupError, match="authorization_denied"):
        s.restore(point, username="owner", password=env.password, confirmation=f"REPLACE {point}")
    assert sql(env.owner.path, "SELECT failures FROM owner") == [(20,)]
    (env.owner.directory / "replacement.pending").touch()
    for mode in ({}, {"backup": True}, {"replacement": True}):
        with pytest.raises(BackupError, match="recovery_required"), lease(**mode):
            pytest.fail("admitted during incomplete replacement")


def test_native_snapshot_includes_committed_wal_and_rejects_file_races(env, monkeypatch):
    s = env.service
    path = Path("state/runtime_state.json")
    path.parent.mkdir()
    path.write_text(json.dumps({"open_position": None}))
    with closing(sqlite3.connect("research.sqlite3")) as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("INSERT INTO studies VALUES ('sample','2026-01-01','kept',0)")
        db.commit()
        db.execute("INSERT INTO studies VALUES ('other','2026-01-01','not committed',0)")
        point = s.create()
        assert point["counts"]["studies"] == 1
        db.rollback()
    original = Archive.file

    def change(store, source):
        if source == path.absolute():
            path.write_text('{"open_position": {}}')
        return original(store, source)

    monkeypatch.setattr(Archive, "file", change)
    with pytest.raises(BackupError, match="source_changed"):
        s.create()
    assert s.verify(point["id"])["counts"]["studies"] == 1


def test_corrupted_restored_bytes_do_not_pass(env, monkeypatch):
    s = env.service
    first = s.create()
    from core.backup import snapshot

    original = snapshot.validate

    def damaged(paths):
        paths["research"].write_bytes(b"not SQLite")
        return original(paths)

    monkeypatch.setattr(snapshot, "validate", damaged)
    with pytest.raises(BackupError):
        s.verify(first["id"])
    assert not s.status()["verified"]
    assert sql("research.sqlite3", "PRAGMA integrity_check") == [("ok",)]


def test_protected_diagnostics_failures_and_recovery(env, monkeypatch):
    from fastapi.testclient import TestClient

    from api.main import app
    from core.logging.events import diagnostics

    endpoint = "/api/system/backup"
    origin = "https://testserver"
    s = env.service
    with TestClient(app, base_url=origin, headers={"origin": origin, "x-kanasu": "1"}) as browser:
        assert browser.get(endpoint).status_code == 401
        assert browser.post(
            "/api/auth/login", json={"username": "owner", "password": env.password}
        ).is_success
        assert browser.post(endpoint + "/restore").status_code in (404, 405)
        with monkeypatch.context() as m:
            m.setattr("core.backup.archive.disk_usage", lambda p: SimpleNamespace(free=0))
            with pytest.raises(BackupError):
                s.create()
        log = diagnostics()
        log.pending.join()
        failed = log.store.search(q="backup_failed")["records"]
        assert failed[0]["status"] == "Action Required"
        point = s.create()
        log.pending.join()
        incident = log.store.search(incident=failed[0]["incident"])["records"]
        assert incident[0]["status"] == "Resolved"
        response = browser.get(endpoint)
        assert response.headers["cache-control"] == "private, no-store"
        assert response.json()["latest"]["id"] == point["id"]
        for secret in (
            env.password,
            str(env.key),
            str(env.dest),
            env.key.read_text(),
            "PRIVATE-SYMBOL",
        ):
            assert secret not in response.text + str(incident)
        assert s.verify(point["id"])
        assert browser.get(endpoint).json()["verified_point"] == point["id"]


def test_retention_failure_keeps_old_and_new(env, monkeypatch):
    s = env.service
    first = s.create()
    add(env.candles, 1)

    def fail(store, *_):
        store.db.execute("DELETE FROM points")
        raise OSError()

    monkeypatch.setattr(Archive, "retain", fail)
    with pytest.raises(BackupError):
        s.create()
    report = s.status(deep=True)
    assert report["history"][0]["operation"] == "retention"
    assert report["history"][0]["result"] == "storage_unavailable"
    assert len(report["points"]) == 2
    assert s.verify(first["id"])


def test_paths_and_unsafe_links(env):
    s = env.service
    git = env.tmp_path / ".git"
    git.mkdir()
    (git / "HEAD").touch()
    with pytest.raises(BackupError, match="repository_forbidden"):
        s.create()
    git.rename(env.tmp_path / "no-git")
    secret = Path("state/runtime_state.json")
    secret.parent.mkdir()
    secret.symlink_to(env.key)
    with pytest.raises(BackupError, match="unsafe_path"):
        s.create()
    assert not (env.dest / NAME).exists()


def test_configuration_retention_and_corrected_history(env):
    env.service.config = replace(env.service.config, correction_days=45, verification_days=5)
    s = env.service
    point = s.create("daily")
    env.clock[0] += 6 * DAY
    assert s.status()["verification_due"]
    sql("history.sqlite3", "UPDATE candles SET volume=200")
    s.create(corrections=True)
    env.clock[0] += 31 * DAY
    s.create()
    assert s.verify(point["id"])["kind"] == "historical"
    assert s.status()["verification_due"]
    env.clock[0] += 15 * DAY
    s.cleanup()
    with pytest.raises(BackupError, match="unknown_point"):
        s.verify(point["id"])


def test_legacy_schema_is_verified_without_migration(env, monkeypatch):
    from tests.research.test_m94a_research_schema_v2 import create_v1_database

    path = env.tmp_path / "v1.sqlite3"
    create_v1_database(path)
    monkeypatch.setenv("RESEARCH_DATABASE_PATH", str(path))
    before = path.read_bytes()
    point = env.service.create()

    def check_v1(paths):
        assert sql(paths["research"], "PRAGMA user_version") == [(1,)]
        assert sql(paths["research"], "SELECT summary FROM research_evidence") == [
            ("preserve-v1-row",)
        ]

    env.service.verify(point["id"], inspect=check_v1)
    assert path.read_bytes() == before


def test_collected_stream_csv_and_lost_primary_coverage(env):
    first = env.service.create()
    env.candles.save_acquisition_stream_retrieval(
        "sha256:" + "1" * 64,
        [Candle(START, 2, 3, 1, 2, 10)],
        [TimeRange(START, START + timedelta(minutes=1))],
    )
    csv = Path("data/nse/candles.csv")
    csv.parent.mkdir(parents=True)
    csv.write_text("timestamp,open,high,low,close,volume\n2026-01-02T09:15:00,2,3,1,2,10\n")
    current = env.service.create("collected")
    Path("history.sqlite3").unlink()
    assert len(env.service.verify(first["id"])["recovery"]["missing"]) == 1

    def checked(paths):
        assert paths["csv/candles.csv"].read_bytes() == csv.read_bytes()
        assert sql(paths["history"], "SELECT count(*) FROM candles") == [(2,)]

    env.service.verify(current["id"], inspect=checked)
    assert not Path("history.sqlite3").exists()


def test_failed_monthly_verification_does_not_age_previous_point(env, monkeypatch):
    s = env.service
    one = s.create()
    env.clock[0] += 35 * DAY

    def fail(*args):
        raise ValueError()

    with monkeypatch.context() as m:
        m.setattr("core.backup.service.materialize", fail)
        with pytest.raises(BackupError):
            s.create("daily")
    assert s.verify(one["id"])
    assert s.status()["verified_point"] == one["id"]


def test_standalone_saved_replay_reconciles_without_execution(env, monkeypatch):
    from core.research.saved_backtest import load_saved_backtest
    from tests.api.test_saved_backtest import execute

    monkeypatch.setenv("RESEARCH_DATABASE_PATH", "research.sqlite")
    result = execute.__wrapped__(env.tmp_path, monkeypatch)()
    point = env.service.create()

    def check_result(paths):
        *_, payload = load_saved_backtest(paths["research"], paths["artifacts"], result.evidence_id)
        assert payload["initial_capital"] == 10000
        assert payload["bar_records"][-1]["equity"] == pytest.approx(10049.639)

    monkeypatch.setattr(
        "api.backtest_application.create_strategy", lambda *_: pytest.fail("execution")
    )
    env.service.verify(point["id"], inspect=check_result)
    sql("research.sqlite", "UPDATE research_evidence SET provenance='[]'")
    with pytest.raises(BackupError, match="primary_loss"):
        env.service.create()
    env.service.verify(point["id"], inspect=check_result)


def test_console_commands_only_on_disposable_stores(env, capsys, monkeypatch):
    import sys

    from core.backup.__main__ import main

    monkeypatch.setenv("PYTHON_DOTENV_DISABLED", "1")

    def run(*args):
        monkeypatch.setattr(sys, "argv", ["backup", *args])
        main()
        result = capsys.readouterr()
        assert env.password not in result.out + result.err
        assert env.key.read_text() not in result.out + result.err
        return json.loads(result.out)

    point = run("manual")
    assert run("status")["latest"]["id"] == point["id"]
    assert run("verify", point["id"])["id"] == point["id"]
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)
    with pytest.raises(SystemExit):
        run("restore", point["id"])


@pytest.mark.skipif(os.name != "posix", reason="Requires a POSIX writer check")
@pytest.mark.parametrize("name", ["research", "history"])
def test_offline_recovery_preserves_unreadable_original(env, name):
    s = env.service
    point = s.create()["id"]
    path = locations()[name]
    damaged = b"unreadable primary"
    path.write_bytes(damaged)
    result = s.restore(
        point, username="owner", password=env.password, confirmation=f"REPLACE {point}"
    )
    assert sql(path, "PRAGMA integrity_check") == [("ok",)]
    with archive(s.config, locations()) as store:
        rollback = store.read(result["rollback"])
        assert rollback["kind"] == "preserved"
        assert store.get(rollback["files"][name][0]) == damaged
    with pytest.raises(BackupError):
        s.verify(result["rollback"])


def test_live_writer_and_unknown_side_file_prevent_replacement(env):
    s = env.service
    point = s.create()["id"]

    def replace_fixture():
        s.restore(point, username="owner", password=env.password, confirmation=f"REPLACE {point}")

    with closing(sqlite3.connect("history.sqlite3")) as writer:
        writer.execute("BEGIN IMMEDIATE")
        with pytest.raises(BackupError):
            replace_fixture()
    Path("history.sqlite3-wal").touch()
    with pytest.raises(BackupError, match="activity_conflict"):
        replace_fixture()
    assert Path("history.sqlite3-wal").exists()


def test_shared_financial_records_isolated_recovery_and_damage(env):
    from core.portfolio.paper_records import PaperFinancialStore
    from tests.portfolio.test_financial_records import ACCOUNT, OPEN, fill

    store = PaperFinancialStore("research.sqlite3", owner_id=1)
    store.initialize(OPEN)
    expected = store.append(fill())
    point = env.service.create()
    before = store.path.read_bytes()

    def inspect(paths):
        assert paths["paper_ledger"] != store.path
        assert sql(paths["paper_ledger"], "SELECT count(*) FROM paper_events") == [(2,)]
        assert sql(paths["paper_ledger"], "SELECT effects FROM paper_events ORDER BY seq") == sql(
            store.path, "SELECT effects FROM paper_events ORDER BY seq"
        )

    env.service.verify(point["id"], inspect=inspect)
    assert store.path.read_bytes() == before and store.recover(ACCOUNT) == expected
    sql(store.path, "DELETE FROM paper_events WHERE seq=2")
    with pytest.raises(BackupError, match="integrity_failed"):
        env.service.create()
    env.service.verify(point["id"])
    assert sql(store.path, "SELECT count(*) FROM paper_events") == [(1,)]


def test_background_recovery_point_keeps_attempts_and_schedule(env, monkeypatch):
    from api.activity_service import ActivityService
    from core.config.loaders import load_app_config
    from core.research.scheduling import Schedules
    from tests.api.test_activities import identity, run
    from tests.api.test_saved_backtest import LocalFixture

    monkeypatch.setattr("api.backtest_application.create_historical_source", lambda _: LocalFixture())
    service = ActivityService(load_app_config())
    from tests.market_reference import seed
    seed(service.market)
    first = service.submit(identity(), run())
    service.execute(service.store.claim())
    result = service.store.get(first["id"])
    assert result["state"] == "completed"
    waiting = service.submit(identity(), run(15000))
    schedules = Schedules(service.store, {"history": lambda: True}, clock=lambda: 100)
    schedules.configure("history", enabled=True, due=100, period=60)
    assert schedules.run_due()
    point = env.service.create()
    service.store.cancel(waiting["id"])

    def inspect(paths):
        research = paths["research"]
        assert sql(research, "SELECT id,state,evidence FROM activity_attempts ORDER BY rowid") == [
            (first["id"], "completed", result["evidence"]), (waiting["id"], "queued", None)]
        assert sql(research, "SELECT name,due FROM activity_schedules") == [("history", 160)]
        assert sql(research, "SELECT due,state FROM scheduled_runs") == [(100, "completed")]

    env.service.verify(point["id"], inspect=inspect)
    assert service.store.get(waiting["id"])["state"] == "cancelled"
    sql("research.sqlite3", "UPDATE activity_attempts SET configuration='{}'")
    with pytest.raises(BackupError):
        env.service.create()


def test_opt_in_server_slots_delegate_to_existing_backup_and_verification(env):
    from core.research.activities import Activities
    from core.research.scheduling import Schedules, backup_handlers

    records = Activities(SQLiteResearchCatalogStore("research.sqlite3"))
    scheduler = Schedules(records, backup_handlers(env.service), clock=lambda: env.clock[0])
    assert not scheduler.run_due()
    scheduler.configure("daily_backup", enabled=True, due=env.clock[0], period=86400)
    assert scheduler.run_due()
    assert not scheduler.run_due()
    point = env.service.status()["latest"]["id"]
    scheduler.configure("verify_restoration", enabled=True, due=env.clock[0], period=86400*30)
    assert scheduler.run_due()
    assert env.service.status()["verified_point"] == point
    assert sql("research.sqlite3", "SELECT state FROM scheduled_runs") == [("completed",)] * 2


def test_offline_replace_rejects_pending_research_and_schedule_claims(env):
    from core.backup.config import locations
    from core.backup.recovery import idle
    from core.config.loaders import load_app_config
    from core.research.scheduling import Schedules
    from api.activity_service import ActivityService
    from tests.api.test_activities import identity, run

    service = ActivityService(load_app_config())
    from tests.market_reference import seed
    seed(service.market)
    pending = service.submit(identity(), run())
    with pytest.raises(BackupError, match="activity_conflict"):
        idle(locations())
    service.store.cancel(pending["id"])
    idle(locations())
    scheduler = Schedules(service.store, {"collect": lambda: True}, clock=lambda: 10)
    scheduler.configure("collect", enabled=True, due=10, period=60)
    assert scheduler._claim()
    with pytest.raises(BackupError, match="activity_conflict"):
        idle(locations())
    scheduler.recover()
    idle(locations())


def test_market_reference_isolated_restore(env):
    from uuid import uuid4
    from core.research.activities import Activities
    from core.market_data.market_store import MarketStore, Save
    from core.market_data.selection import Selection
    from tests.market_reference import CASH, START, seed

    store = MarketStore(Activities(SQLiteResearchCatalogStore("research.sqlite3")))
    seed(store)
    group = Save(key=uuid4(), name="Cash", members=[CASH], version=0)
    store.save(group)
    store.save(Save(key=uuid4(), name="Test", version=0, selection=Selection(
        signal=CASH, execution=CASH, at=START, group=str(group.key), revision=1)))
    point = env.service.create()
    query = "SELECT * FROM market_versions ORDER BY key,revision"
    before = sql("research.sqlite3", query)
    store.save(group.model_copy(update=dict(deleted=True, version=1)))

    def inspect(paths):
        assert sql(paths["research"], query) == before

    env.service.verify(point["id"], inspect=inspect)
    assert len(sql("research.sqlite3", query)) == len(before) + 1
    sql("research.sqlite3", "UPDATE market_versions SET body='{}' WHERE key='catalogue'")
    with pytest.raises(BackupError):
        env.service.create()
