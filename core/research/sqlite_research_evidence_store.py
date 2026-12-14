"""Dedicated SQLite persistence for immutable research evidence records."""

from contextlib import closing
from datetime import datetime
import json
from pathlib import Path
import sqlite3

from core.market_data.historical_coverage import TimeRange
from core.research.models.research_evidence import (
    ResearchEvidence,
    ResearchEvidenceStatus,
)
from core.research.research_schema import initialize_research_schema
from core.runtime.dataset_context import DatasetContext


class SQLiteResearchEvidenceStore:
    def __init__(self, database_path: str | Path, *, read_only: bool = False):
        self.database_path = Path(database_path)
        self.read_only = read_only
        if not read_only:
            self.database_path.parent.mkdir(parents=True, exist_ok=True)
            self._initialize_schema()

    def _connect(self) -> sqlite3.Connection:
        if self.read_only:
            return sqlite3.connect(self.database_path.resolve().as_uri() + "?mode=ro", uri=True)
        return sqlite3.connect(self.database_path)

    def list_backtest_results(self) -> list[dict]:
        """Selection metadata only. Never expose final outcomes in Replay selection."""
        if not self.database_path.is_file():
            return []
        with closing(self._connect()) as connection:
            connection.row_factory = sqlite3.Row
            return [dict(row) for row in connection.execute(
                """
                SELECT e.evidence_id, e.created_at, e.symbol, e.timeframe, e.status
                FROM research_evidence e
                JOIN research_artifacts a ON a.artifact_id = e.result_fingerprint
                WHERE a.artifact_kind = 'BACKTEST_RESULT'
                ORDER BY e.created_at DESC, e.evidence_id
                """
            )]

    def _initialize_schema(self) -> None:
        with closing(self._connect()) as connection:
            initialize_research_schema(connection)

    def save(self, record: ResearchEvidence) -> None:
        """Persist one record atomically; existing evidence is immutable."""

        if not isinstance(record, ResearchEvidence):
            raise TypeError("record must be ResearchEvidence")

        try:
            with closing(self._connect()) as connection:
                with connection:
                    _insert_research_evidence(connection, record)
        except sqlite3.IntegrityError as error:
            raise ValueError(
                f"research evidence already exists: {record.evidence_id}"
            ) from error

    def load(self, evidence_id: str) -> ResearchEvidence | None:
        """Load an immutable evidence record by ID, or None when absent."""

        with closing(self._connect()) as connection:
            row = connection.execute(
                """
                SELECT
                    evidence_id,
                    created_at,
                    status,
                    symbol,
                    timeframe,
                    timezone,
                    request_start,
                    request_end,
                    dataset_fingerprint,
                    configuration_fingerprint,
                    result_fingerprint,
                    provenance,
                    repository_revision,
                    summary,
                    artifact_references
                FROM research_evidence
                WHERE evidence_id = ?
                """,
                (evidence_id,),
            ).fetchone()

        if row is None:
            return None

        return ResearchEvidence(
            evidence_id=row[0],
            created_at=datetime.fromisoformat(row[1]),
            status=ResearchEvidenceStatus(row[2]),
            dataset_context=DatasetContext(
                symbol=row[3],
                timeframe=row[4],
                timezone=row[5],
            ),
            requested_range=TimeRange(
                start=datetime.fromisoformat(row[6]),
                end=datetime.fromisoformat(row[7]),
            ),
            dataset_fingerprint=row[8],
            configuration_fingerprint=row[9],
            result_fingerprint=row[10],
            provenance=tuple(
                (item[0], item[1])
                for item in self._decode_sequence(row[11])
            ),
            repository_revision=row[12],
            summary=row[13],
            artifact_references=tuple(self._decode_sequence(row[14])),
        )

    @staticmethod
    def _encode_sequence(values) -> str:
        return json.dumps(
            values,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        )

    @staticmethod
    def _decode_sequence(value: str):
        return json.loads(value)



def _research_evidence_values(record: ResearchEvidence) -> tuple:
    """Serialize one evidence record for the canonical SQLite row."""

    if not isinstance(record, ResearchEvidence):
        raise TypeError("record must be ResearchEvidence")

    return (
        record.evidence_id,
        record.created_at.isoformat(timespec="microseconds"),
        record.status.value,
        record.dataset_context.symbol,
        record.dataset_context.timeframe,
        record.dataset_context.timezone,
        record.requested_range.start.isoformat(timespec="microseconds"),
        record.requested_range.end.isoformat(timespec="microseconds"),
        record.dataset_fingerprint,
        record.configuration_fingerprint,
        record.result_fingerprint,
        SQLiteResearchEvidenceStore._encode_sequence(record.provenance),
        record.repository_revision,
        record.summary,
        SQLiteResearchEvidenceStore._encode_sequence(
            record.artifact_references
        ),
    )


def _insert_research_evidence(
    connection: sqlite3.Connection,
    record: ResearchEvidence,
) -> None:
    """Insert immutable evidence using an existing caller transaction."""

    connection.execute(
        """
        INSERT INTO research_evidence (
            evidence_id,
            created_at,
            status,
            symbol,
            timeframe,
            timezone,
            request_start,
            request_end,
            dataset_fingerprint,
            configuration_fingerprint,
            result_fingerprint,
            provenance,
            repository_revision,
            summary,
            artifact_references
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        _research_evidence_values(record),
    )
