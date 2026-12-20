"""Read the accepted Backtest batch and join its existing registered jobs."""

import json

from core.research.activities import Conflict, fingerprint


def batch_configuration(row):
    raw = row["configuration"]
    if row["owner"] != 1 or fingerprint(raw) != row["fingerprint"]:
        raise Conflict("Verify the accepted Backtest batch record.")
    return json.loads(raw)


def read_batch(db, key):
    row = db.execute("SELECT * FROM backtest_batches WHERE id=?", (key,)).fetchone()
    if row is None:
        raise Conflict("Backtest batch unavailable.")
    return row, batch_configuration(row)


def describe_batch(db, row, payload):
    results = []
    for member in payload["members"]:
        job = db.execute(
            """SELECT j.job_id AS id, j.state, j.completion_kind, j.cancel_requested_at,
               j.failure_classification, COALESCE(j.reused_evidence_id, a.evidence_id) AS evidence,
               p.progress
               FROM research_jobs j LEFT JOIN run_attempts a ON a.attempt_id=j.attempt_id
               LEFT JOIN activity_job_progress p ON p.job_id=j.job_id
               WHERE j.trial_id=? ORDER BY j.rowid DESC LIMIT 1""",
            (member["trial"],),
        ).fetchone()
        if job is None:
            raise Conflict("Registered Backtest job unavailable. Check research storage.")
        result = {**member, **dict(job)}
        result["progress"] = json.loads(job["progress"] or "{}")
        results.append(result)
    total = len(payload["preview"]["tests"])
    return {
        "id": row["id"], "study": row["study"], "created": row["created"],
        "stop_requested": row["stop_requested"],
        "total": total, "excluded": total - len(results),
        "completed": sum(job["state"] == "SUCCEEDED" for job in results),
        "jobs": results, "configuration": payload["plan"],
        "excluded_tests": [entry for entry in payload["preview"]["tests"]
                           if entry["id"] not in payload["selected"]],
    }


def verify_batches(db):
    for raw, expected, study in db.execute(
        "SELECT configuration,fingerprint,study FROM backtest_batches"
    ):
        if fingerprint(raw) != expected:
            raise ValueError("Damaged Backtest batch")
        payload = json.loads(raw)
        members = payload["members"]
        if not members or sorted(m["choice"] for m in members) != sorted(payload["selected"]):
            raise ValueError("Incomplete Backtest batch")
        for member in members:
            recorded = db.execute(
                """SELECT r.study_id,t.study_revision_id FROM trials t
                   JOIN study_revisions r ON t.study_revision_id=r.study_revision_id
                   WHERE trial_id=? AND r.initial_batch_started_at IS NOT NULL""",
                (member["trial"],),
            ).fetchone()
            if recorded is None or tuple(recorded) != (study, member["revision"]):
                raise ValueError("Missing Backtest trial lineage")
