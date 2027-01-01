"""Authenticated activity status and explicit research controls."""

import json
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, Request
from pydantic import Field

from api.activity_service import timestamp
from api.models.backtest_models import BacktestRunRequest
from api.models.common_models import StrictApiModel
from core.research.activities import Conflict, configuration

router = APIRouter(prefix="/api/activities")
Identity = Annotated[UUID, Header(alias="X-Request-ID")]


class Selection(StrictApiModel):
    revision: str = Field(min_length=1)
    trials: list[str] = Field(min_length=1, max_length=5000)


def workers(request):
    service = getattr(request.app.state, "activities", None)
    if not service or service.unavailable.is_set():
        raise Conflict("Research workers unavailable. Check storage and restart the service.")
    return service


def describe(row, service, *, detail=False):
    result = {
        k: row[k]
        for k in (
            "id",
            "activity",
            "previous",
            "kind",
            "state",
            "created",
            "updated",
            "revision",
            "reason",
            "evidence",
            "cancel_requested",
        )
    }
    result["progress"] = json.loads(row["progress"])
    payload = configuration(row)
    if row["kind"] == "Backtest":
        result.update(
            strategy=payload["request"]["strategy_id"], instrument=payload["request"]["symbol"],
            walk_forward=bool(payload.get("walk_forward")),
            run=(payload.get("group") or {}).get("id"),
        )
    if detail:
        result["configuration"] = payload
        if row["kind"] == "WFA" and service.wfa:
            result["results"] = service.wfa.results(row)
    return result


@router.post("/backtest", status_code=202)
def submit(request: Request, body: BacktestRunRequest, request_id: Identity):
    service = workers(request)
    return describe(service.submit(str(request_id), body), service)


@router.post("/wfa", status_code=202)
def start_wfa(request: Request, body: Selection, request_id: Identity):
    service = workers(request)
    try:
        return describe(service.submit_wfa(str(request_id), body.revision, body.trials), service)
    except Conflict:
        raise
    except (ValueError, RuntimeError) as exc:
        raise Conflict(
            "Check current qualification, research bindings and eligible selections."
        ) from exc


@router.get("")
def list_activities(request: Request):
    service = workers(request)
    rows = service.store.recent()
    with service.store.connection() as db:
        jobs = db.execute("""SELECT j.job_id AS id,j.trial_id AS trial,t.instrument_id AS instrument,
            t.study_revision_id AS revision,j.state,j.cancel_requested_at AS cancel_requested,
            j.failure_classification AS reason,j.attempt_id,j.reused_evidence_id,
            t.disposition, p.progress, p.updated
            FROM research_jobs j JOIN trials t ON t.trial_id=j.trial_id
            LEFT JOIN activity_job_progress p ON p.job_id=j.job_id
            WHERE NOT EXISTS(SELECT 1 FROM research_jobs later
                WHERE later.trial_id=j.trial_id AND later.rowid>j.rowid)
            ORDER BY j.rowid DESC""").fetchall()
    eligible = []
    if service.wfa and service.wfa.service.qualification_store.load_active_policy():
        for revision in {job["revision"] for job in jobs}:
            eligible.extend(service.wfa.eligible(revision))
    return dict(
        eligible=eligible,
        activities=[describe(row, service) for row in rows],
        jobs=[dict(j, progress=json.loads(j["progress"] or "{}")) for j in jobs],
        registered_ready=bool(service.executor),
        capacity=service.queue.research_max_workers,
    )


@router.get("/{key}")
def detail(request: Request, key: UUID):
    service = workers(request)
    row = service.store.get(str(key))
    return dict(
        **describe(row, service, detail=True),
        attempts=[describe(a, service) for a in service.store.history(row["activity"])],
    )


@router.post("/{key}/cancel")
def cancel(request: Request, key: UUID):
    service = workers(request)
    return describe(service.store.cancel(str(key)), service)


@router.post("/{key}/retry", status_code=202)
def retry(request: Request, key: UUID, request_id: Identity):
    service = workers(request)
    try:
        return describe(service.retry(str(key), str(request_id)), service)
    except Conflict:
        raise
    except (ValueError, RuntimeError) as exc:
        raise Conflict("Check current eligibility and saved evidence before resuming.") from exc


@router.post("/jobs/{job_id}/cancel")
def cancel_job(request: Request, job_id: str):
    catalog = workers(request).catalog
    job = catalog.load_research_job(job_id)
    if not job:
        raise Conflict("Job not found. Refresh activity status.")
    if job.state.value == "QUEUED":
        try:
            _, job, _ = catalog.cancel_queued_research_job(job_id=job_id, terminal_at=timestamp())
        except ValueError:
            job = catalog.load_research_job(job_id)
    if job.state.value == "RUNNING" and not job.cancel_requested_at:
        try:
            job = catalog.request_running_research_job_cancellation(
                job_id=job_id, requested_at=timestamp()
            )
        except ValueError:
            job = catalog.load_research_job(job_id)
    return dict(id=job_id, state=job.state.value, cancel_requested=job.cancel_requested_at)


@router.post("/jobs/{job_id}/retry")
def retry_job(request: Request, job_id: str):
    service = workers(request)
    job = service.catalog.load_research_job(job_id)
    if not job or job.state.value not in ("CANCELLED", "INTERRUPTED", "FAILED"):
        raise Conflict("Select an interrupted, failed or cancelled job.")
    try:
        from api.strategy_research import check_trial
        check_trial(service,job.trial_id)
        _, new, _ = service.catalog.retry_trial(
            job.trial_id, retry_requested_at=timestamp(), previous_job_id=job_id
        )
    except ValueError as exc:
        raise Conflict("Check the latest trial attempt before retrying.") from exc
    service.wake.set()
    return dict(id=new.job_id, state=new.state.value)
