"""Read a specific historical execution without preparing or running research."""

from dataclasses import asdict
from pathlib import Path

from core.portfolio.financial_records import check_owner
from core.research.financial_history import FinancialDetailsUnavailable, verify_backtest_records
from core.research.models.research_catalog import ComputationKind, ResearchArtifactKind, RunAttemptState
from core.research.models.research_evidence import ResearchEvidenceStatus
from core.research.reproducibility import (
    BACKTEST_CONFIG_V2_SCHEMA, BACKTEST_RESULT_SCHEMA, BACKTEST_RUN_MANIFEST_SCHEMA,
    canonical_fingerprint, decode_canonical_bytes, decode_stable_backtest_result_bytes,
    experiment_spec_fingerprint, validate_backtest_result_manifest_capital_binding,
)
from core.research.research_artifact_store import (
    ContentAddressedResearchArtifactStore, research_artifact_reference,
)
from core.research.sqlite_research_catalog_store import SQLiteResearchCatalogStore
from core.research.sqlite_research_evidence_store import SQLiteResearchEvidenceStore


class SavedBacktestMissing(Exception):
    pass


class LegacyBacktest(Exception):
    pass


def load_saved_backtest(database_path, artifact_root, evidence_id: str):
    return _load(database_path, artifact_root, evidence_id)[:5]


def load_backtest_history(database_path, artifact_root, evidence_id: str, *, owner_id: int):
    check_owner(owner_id)
    history = _load(database_path, artifact_root, evidence_id)[-1]
    if history is None:
        raise FinancialDetailsUnavailable("Older result has no account attribution")
    return history


def _load(database_path, artifact_root, evidence_id):
    if not Path(database_path).is_file():
        raise SavedBacktestMissing
    evidence = SQLiteResearchEvidenceStore(database_path, read_only=True).load(evidence_id)
    if evidence is None:
        raise SavedBacktestMissing
    if evidence.result_fingerprint is None or len(evidence.artifact_references) < 2:
        raise LegacyBacktest
    catalog = SQLiteResearchCatalogStore(database_path, read_only=True)
    if not Path(artifact_root).is_dir():
        raise ValueError("Missing Backtest artifacts")
    store = ContentAddressedResearchArtifactStore(artifact_root)

    def verified_bytes(artifact_id, kind, schema):
        metadata = catalog.load_artifact(artifact_id)
        if not metadata or metadata.artifact_kind != kind or metadata.schema_id != schema:
            raise ValueError("Invalid Backtest artifact metadata")
        raw = store.load_bytes(artifact_id)
        if len(raw) != metadata.byte_count:
            raise ValueError("Invalid Backtest artifact size")
        return raw

    # The orchestrator appends manifest and result after any retrieval references.
    manifest_ref, result_ref = evidence.artifact_references[-2:]
    manifest_id = manifest_ref.removeprefix("artifact:")
    if (manifest_ref != research_artifact_reference(manifest_id)
            or result_ref != research_artifact_reference(evidence.result_fingerprint)):
        raise ValueError("Invalid Backtest artifact references")
    raw = verified_bytes(manifest_id, ResearchArtifactKind.BACKTEST_RUN_MANIFEST,
                         BACKTEST_RUN_MANIFEST_SCHEMA)
    manifest = decode_canonical_bytes(raw, schema=BACKTEST_RUN_MANIFEST_SCHEMA)
    config = dict(manifest)
    if (config.pop("dataset_fingerprint") != evidence.dataset_fingerprint
            or canonical_fingerprint(config, schema=BACKTEST_CONFIG_V2_SCHEMA)
            != evidence.configuration_fingerprint
            or manifest["dataset_context"] != asdict(evidence.dataset_context)
            or manifest["request"] != asdict(evidence.requested_range)):
        raise ValueError("Backtest manifest does not match evidence")

    attempt = catalog.attempt_for_evidence(evidence_id)
    if evidence.status == ResearchEvidenceStatus.ACCEPTED:
        spec_id = experiment_spec_fingerprint(
            computation_kind=ComputationKind.BACKTEST,
            manifest_artifact_id=manifest_id,
            dataset_fingerprint=evidence.dataset_fingerprint,
            configuration_fingerprint=evidence.configuration_fingerprint,
            repository_revision=evidence.repository_revision,
        )
        spec = catalog.load_experiment_spec(spec_id)
        if (not attempt or not spec or attempt.experiment_spec_id != spec_id
                or attempt.state != RunAttemptState.SUCCEEDED
                or attempt.evidence_id != evidence_id
                or attempt.result_artifact_id != evidence.result_fingerprint
                or spec.manifest_artifact_id != manifest_id
                or spec.configuration_fingerprint != evidence.configuration_fingerprint
                or spec.dataset_fingerprint != evidence.dataset_fingerprint
                or spec.repository_revision != evidence.repository_revision):
            raise ValueError("Unverified Backtest attempt")
        session_id = attempt.runtime_session_id
    elif evidence.status == ResearchEvidenceStatus.INCOMPLETE and attempt is None:
        session_id = dict(evidence.provenance).get("runtime_session_id")
    else:
        raise ValueError("No completed financial Backtest")

    payload = decode_stable_backtest_result_bytes(verified_bytes(
        evidence.result_fingerprint, ResearchArtifactKind.BACKTEST_RESULT, BACKTEST_RESULT_SCHEMA,
    ))
    if not session_id or "initial_capital" not in payload:
        raise LegacyBacktest
    validate_backtest_result_manifest_capital_binding(payload, manifest)
    history = verify_backtest_records(evidence, manifest, payload)
    return evidence, attempt, session_id, manifest, payload, history
