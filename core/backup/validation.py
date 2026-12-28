"""Read-only checks shared by capture and isolated recovery."""

import csv
import hashlib
import json
import math
import sqlite3
from contextlib import closing
from itertools import zip_longest

from core.backup.config import require
from core.market_data.csv_candle_loader import load_candles_from_csv
from core.market_data.sqlite_candle_store import SQLiteCandleStore
from core.portfolio.paper_records import validate_paper_records
from core.research.activities import verify_activities
from core.research.financial_history import recover_wfa_accounts
from core.research.models.dataset_reference import decode_dataset_reference_bytes
from core.research.models.wfa_qualification import decode_candidate_wfa_result_bytes
from core.research.reproducibility import decode_stable_backtest_result_bytes
from core.research.research_artifact_store import ContentAddressedResearchArtifactStore
from core.research.research_schema import validate_research_snapshot
from core.research.saved_backtest import LegacyBacktest, load_saved_backtest
from core.research.sqlite_research_catalog_store import SQLiteResearchCatalogStore
from core.research.sqlite_research_evidence_store import SQLiteResearchEvidenceStore
from core.research.study_aggregation import StudyAggregationService


def reader(path):
    db = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=2)
    db.execute("PRAGMA trusted_schema=OFF")
    return db


def integrity(db):
    require(db.execute("PRAGMA integrity_check").fetchall() == [("ok",)])
    require(db.execute("PRAGMA foreign_key_check").fetchone() is None)
    require(not db.execute("SELECT 1 FROM sqlite_master WHERE type='trigger'").fetchone())


def check_owner(db):
    rows = db.execute("SELECT id,username,encoded,failures,until FROM owner").fetchall()
    require(
        len(rows) == 1
        and rows[0][0] == 1
        and rows[0][1]
        and rows[0][2].startswith("$argon2id$")
        and rows[0][3] >= 0
        and math.isfinite(rows[0][4])
    )
    require(not db.execute("SELECT 1 FROM sessions").fetchone())
    db.execute("SELECT at,event,account,outcome,reason,total,bucket FROM events LIMIT 1")
    db.execute("SELECT fingerprint,mac_key FROM provider_config LIMIT 1")
    for name, version, payload in db.execute("SELECT * FROM inputs"):
        if name.startswith("strategy/"):
            from core.security.workspace import Snapshot
            from core.strategies.library import Draft, Strategy, key
            parts = name.split("/")
            require(version > 0 and name in (key(parts[1]), key(parts[1]) + "/draft"))
            stored = Snapshot.model_validate_json(payload)
            if stored.values is not None:
                if len(parts) == 3:
                    Draft.model_validate(stored.values)
                else:
                    item = Strategy.model_validate(stored.values)
                    for revision in item.revisions:
                        revision.definition.resolve()
                    for versions in item.setups.values():
                        require(bool(versions))
                        for setup in versions:
                            setup.bind(item.at(setup.revision))
                    if item.default:
                        require(item.default in item.sets and not item.sets[item.default].deleted)
            continue
        if name.startswith("workspace/"):
            from core.security.workspace import BacktestValues
            from core.security.workspace import Snapshot, ResearchChoices, Startup, Location, ResultListView
            from api.models.backtesting_workflow import BacktestConfigurations, SetupDates
            from core.execution.charge_schedule import ProfileLibrary

            validators = {
                "workspace/charges": ProfileLibrary,
                "workspace/backtest": BacktestValues,
                "workspace/backtest-plans": BacktestConfigurations,
                "workspace/backtest-setup": SetupDates,
                "workspace/wfa": ResearchChoices,
                "workspace/startup": Startup,
                "workspace/location": Location,
                "workspace/backtest-results": ResultListView,
                "workspace/walk-forward-setup": SetupDates,
                "workspace/walk-forward-results": ResultListView,
            }
            require(version > 0 and name in validators)
            draft = Snapshot.model_validate_json(payload)
            if draft.values is not None:
                validators[name].model_validate(draft.values)
            else:
                require(name in ("workspace/backtest", "workspace/backtest-setup", "workspace/wfa",
                                 "workspace/walk-forward-setup"))
            continue
        require(
            name in ("backtest", "paper", "charts") and version > 0 and isinstance(json.loads(payload), dict)
        )
        if name == "charts":
            from core.market_data.indicators import Preferences

            Preferences(version=version, **json.loads(payload))


def check_paper(db):
    for identity, state, raw in db.execute(
        "SELECT session_id,state,terminal_snapshot_json FROM paper_campaign_sessions "
        "WHERE terminal_snapshot_json IS NOT NULL"
    ):
        record = json.loads(raw)
        require(record["session_id"] == identity and record["status"] == state)
        for key in ("cash", "equity", "total_pnl", "position_value", "initial_capital"):
            require(record[key] is None or math.isfinite(record[key]))
        if (
            record["equity"] is not None
            and record["cash"] is not None
            and record["position_value"] is not None
        ):
            require(
                math.isclose(
                    record["cash"] + record["position_value"], record["equity"], abs_tol=1e-6
                )
            )
        if record["equity"] is not None and record["total_pnl"] is not None:
            require(
                math.isclose(
                    record["initial_capital"] + record["total_pnl"], record["equity"], abs_tol=1e-6
                )
            )


def check_research(db, path, root):
    version = validate_research_snapshot(db)
    from core.market_data.instrument_master import verify_instrument_master
    from core.market_data.market_store import verify_market
    verify_activities(db)
    verify_market(db)
    verify_instrument_master(db)
    if version >= 8:
        check_paper(db)
    catalog = SQLiteResearchCatalogStore(path, read_only=True)
    evidence = SQLiteResearchEvidenceStore(path, read_only=True)
    artifacts = {}
    for (identity,) in db.execute("SELECT artifact_id FROM research_artifacts"):
        metadata = catalog.load_artifact(identity)
        require(root.is_dir(), "dependency_missing")
        store = ContentAddressedResearchArtifactStore(root)
        require(root / metadata.relative_path == store._absolute_path(identity))
        payload = store.load_bytes(identity)
        require(len(payload) == metadata.byte_count)
        kind = metadata.artifact_kind.value
        artifacts[identity] = kind
        if kind == "DATASET_REFERENCE":
            ref = decode_dataset_reference_bytes(payload)
            if version >= 4:
                require(
                    catalog.load_dataset_reference_identity(identity) == ref.identity.dataset_id
                )
        elif kind == "WFA_RESULT":
            wfa = decode_candidate_wfa_result_bytes(payload)
            if "financial_accounts" in wfa:
                recover_wfa_accounts(wfa, store, owner_id=1)
            for row in db.execute(
                "SELECT candidate_revision_id, dataset_id, dataset_reference_artifact_id, "
                "dataset_fingerprint, study_revision_id, trial_id, historical_qualification_decision_id "
                "FROM candidate_wfa_decisions WHERE result_artifact_id=?",
                (identity,),
            ):
                require(
                    row
                    == tuple(
                        wfa[field]
                        for field in (
                            "candidate_revision_id",
                            "source_dataset_id",
                            "source_dataset_reference_artifact_id",
                            "dataset_fingerprint",
                            "study_revision_id",
                            "trial_id",
                            "historical_qualification_decision_id",
                        )
                    )
                )
        elif kind == "BACKTEST_RESULT":
            decode_stable_backtest_result_bytes(payload)
    # Registered trials bind manifest, dataset and result by identity.
    # Their reference order differs from standalone Replay evidence.
    registered = set()
    trials = (
        db.execute("""
        SELECT t.trial_id,a.evidence_id FROM trials t JOIN research_jobs j ON j.trial_id=t.trial_id
        JOIN run_attempts a ON a.attempt_id=coalesce(j.attempt_id,j.reused_attempt_id)
        WHERE t.disposition IN ('EXECUTED','REUSED') AND j.state='SUCCEEDED'
    """)
        if version >= 2
        else ()
    )
    for trial, key in trials:
        require(root.is_dir(), "dependency_missing")
        StudyAggregationService(
            catalog_store=catalog, artifact_store=ContentAddressedResearchArtifactStore(root)
        ).load_verified_trial_backtest(trial)
        registered.add(key)
    identities = {}
    legacy = 0
    for (key,) in db.execute("SELECT evidence_id FROM research_evidence ORDER BY evidence_id"):
        item = evidence.load(key)
        identities[key] = [
            SQLiteCandleStore._dataset_key(item.dataset_context),
            item.requested_range.start.date().isoformat(),
            item.requested_range.end.date().isoformat(),
            item.dataset_fingerprint,
            item.configuration_fingerprint,
            item.result_fingerprint,
        ]
        # Include the physical account binding when comparing successive
        # points. A lost new journal must not silently become legacy evidence.
        records = dict(item.provenance).get("financial_records")
        if records is not None:
            identities[key].append(hashlib.sha256(records.encode()).hexdigest())
        for ref in item.artifact_references:
            if ref.startswith("artifact:"):
                require(ref[9:] in artifacts, "dependency_missing")
        if key not in registered and item.result_fingerprint and item.status.value != "FAILED":
            if item.artifact_references:
                require(artifacts.get(item.result_fingerprint) == "BACKTEST_RESULT")
                try:
                    load_saved_backtest(path, root, key)
                except LegacyBacktest:
                    legacy += 1
            else:
                legacy += 1
    return identities, legacy


def journal(path):
    peer = path.with_suffix(".jsonl")
    with path.open(newline="") as handle:
        rows = csv.DictReader(handle)
        require(rows.fieldnames and "pnl" in rows.fieldnames)
        if not peer.exists():
            require(next(rows, None) is None, "dependency_missing")
            return
        with peer.open() as stream:
            for row, line in zip_longest(rows, stream):
                require(row and line)
                trade = json.loads(line)
                require(row == {key: str(v) if v is not None else "" for key, v in trade.items()})
                require(trade["session_id"] == path.parent.name and trade["quantity"] > 0)
                require(
                    all(
                        math.isfinite(trade[k])
                        for k in (
                            "entry_price",
                            "exit_price",
                            "gross_pnl",
                            "transaction_cost",
                            "pnl",
                        )
                    )
                )
                require(
                    math.isclose(
                        trade["gross_pnl"] - trade["transaction_cost"], trade["pnl"], abs_tol=1e-6
                    )
                )


def validate(paths):
    evidence, legacy = {}, 0
    counts = {}
    for name in ("owner", "research", "diagnostics", "paper_ledger"):
        if name not in paths:
            continue
        with closing(reader(paths[name])) as db:
            integrity(db)
            if name == "owner":
                check_owner(db)
            elif name == "paper_ledger":
                counts.update(validate_paper_records(db))
            elif name == "research":
                evidence, legacy = check_research(db, paths[name], paths["artifacts"])
                for table in (
                    "activity_job_progress",
                    "activity_batch_requests",
                    "backtest_batches",
                    "activity_attempts",
                    "activity_schedules",
                    "scheduled_runs",
                    "research_artifacts",
                    "studies",
                    "study_revisions",
                    "research_evidence",
                    "candidate_wfa_decisions",
                    "paper_campaign_sessions",
                ):
                    if db.execute(
                        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
                    ).fetchone():
                        counts[table] = db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
            else:
                require(db.execute("PRAGMA application_id").fetchone() == (0x4B4C4F47,))
                db.execute("SELECT value FROM settings LIMIT 1")
    for name, path in paths.items():
        if name.startswith(("journals/", "default_journals/")):
            if name.endswith(".csv"):
                journal(path)
            else:
                require(path.with_suffix(".csv").is_file(), "dependency_missing")
        elif name.startswith("csv/"):
            candles = load_candles_from_csv(path)
            require(
                candles and all(a.timestamp < b.timestamp for a, b in zip(candles, candles[1:]))
            )
        elif name == "state":
            require("open_position" in json.loads(path.read_bytes()))
        elif name == "settings":
            require(isinstance(json.loads(path.read_bytes()), dict))
    return evidence, legacy, counts
