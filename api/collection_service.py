"""Calendar checks feed the existing serial acquisition worker, never a second downloader."""

import json
import time
from datetime import datetime, timedelta
from threading import Event
from uuid import uuid4

from api import history_service as history
from core.market_data.archive import capacity
from core.market_data.collection import (
    Collection,
    calendar,
    completed,
    load,
    resolve,
    unpack,
    write,
)
from core.market_data.history_plan import RequestPlan
from core.market_data.reference import IST
from core.research.activities import Conflict, encode, fingerprint, now


def checks(db):
    for raw, digest in db.execute(
        "SELECT body,digest FROM collection_checks ORDER BY rowid DESC"
    ):
        yield unpack(raw, digest)


class Collector:
    def __init__(self, worker):
        self.worker = worker
        self.store = worker.store
        self.opened = Event()
        self.last_open = None
        self.next_check = 0
        self.online = None
        self.completed = {}
        self.prechecked = None
        self.notice = ""
        self.next_run = None
        with self.store.connection(True) as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS collection_settings(version INTEGER PRIMARY KEY,body TEXT,digest TEXT)"
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS collection_checks(id TEXT PRIMARY KEY,body TEXT,digest TEXT)"
            )

    def opening(self):
        today = datetime.now(IST).date()
        if self.last_open != today:
            self.last_open = today
            self.opened.set()

    def status(self):
        with self.store.connection() as db:
            state = load(db)
            runs = [j for j in history.jobs(db) if j.get("collection")]
            recent = list(checks(db))
        return dict(
            **state,
            next_run=self.next_run if state["state"] == "enabled" else None,
            notice=self.notice,
            checks=recent[:60],
            runs=runs[:60],
            success=next(
                (j["updated"] for j in runs if j["state"] == "completed"), None
            ),
        )

    def build(self, config, at, *, preview=False, manual=False):
        book, version = self.worker.market.current()
        if not book:
            raise Conflict("Load verified market records first.")
        days = sorted(
            {
                s.start.astimezone(IST).date()
                for s in book.sessions
                if s.continuous
                and s.known <= at
                and s.start.astimezone(IST).date() >= config.first
            }
        )
        if not days:
            raise Conflict("No applicable trading calendar. Verify market records.")
        proposals = []
        warnings = set()
        details = {}
        upcoming = []
        opened = []
        selected = set()
        if days[-1] < at.date() and not any(
            s.phase == "Holiday" and s.contains(at) for s in book.sessions
        ):
            warnings.add("Calendar needs updating. Next session unknown.")
        # Skip already verified days between checks. A correction, removal,
        # new plan, or new market release invalidates the corresponding entry.
        revisions = {}
        if not preview and not manual:
            with self.worker.archive.connection() as db:
                if db is not None:
                    revisions = dict(
                        db.execute(
                            "SELECT day, max(revision) FROM historical_events GROUP BY day"
                        )
                    )
        for date in days:
            if date > at.date() and upcoming:
                break
            stamp = (config, version, revisions.get(date.isoformat()))
            if not preview and not manual and self.completed.get(date) == stamp:
                continue
            day = calendar(date)
            position = len(proposals)
            with self.store.connection() as db:
                windows, contracts, issues = resolve(db, book, config, day, at)
            warnings.update(f"{date} · {msg}" for msg in issues)
            details.update(contracts)
            selected.update(windows)
            batches = {}
            for key, (a, b, due, expiry, spans) in windows.items():
                if due > at:
                    upcoming.append(due)
                if a > at:
                    opened.append(a)
                if not preview and (
                    a >= at or (at < due and not manual and not expiry)
                ):
                    continue
                for interval in config.intervals:
                    end = b if preview else completed(spans, interval, at)
                    if not end:
                        continue
                    batches.setdefault((a, end, interval), []).append(key)
            for (a, b, interval), keys in batches.items():
                for i in range(0, len(keys), 100):
                    request = RequestPlan(
                        start=a,
                        end=b,
                        source="angelone",
                        instruments=keys[i : i + 100],
                        intervals=[interval],
                    )
                    proposal = self.worker.preview(request, version, daily=True)
                    for r in proposal["results"]:
                        r.pop("bars", None)
                        r["session"] = date.isoformat()
                    proposals.append(proposal)
            if (
                not preview
                and not manual
                and windows
                and not issues
                and all(row[2] <= at for row in windows.values())
                and len(proposals) > position
                and all(
                    r["status"] == "Complete"
                    for p in proposals[position:]
                    for r in p["results"]
                )
            ):
                self.completed[date] = stamp
            if preview and date >= at.date() and windows:
                break
        free = capacity(self.worker.archive.path)
        if free["warning"]:
            warnings.add("Low storage. Free space before collection.")
        results = [
            {
                k: v
                for k, v in row.items()
                if k not in ("bars", "actions", "sessions", "excluded", "requests")
            }
            for p in proposals
            for row in p["results"]
        ]
        info = {
            "selected": sorted(selected),
            "first_session": next((r["session"] for r in results), None),
            "contracts": details,
            "warnings": sorted(warnings),
            "next_run": min(upcoming, default=None),
            "next_open": min(opened, default=None),
            "results": results,
            "requests": sum(len(p["tasks"]) for p in proposals),
            "available": free["available"],
            "low_storage": free["warning"],
            "estimate": sum(max(0, r["expected"] - r["verified"]) for r in results)
            * 512,
            "token": fingerprint(
                encode([version, config.model_dump(mode="json"), sorted(selected)])
            ),
        }
        return info, proposals

    def change(self, change, at=None):
        at = at or datetime.now(IST)
        action = change.action
        with self.store.connection() as db:
            state = load(db)
        if change.version != state["version"]:
            raise Conflict("Collection settings changed. Refresh and review.")
        if action in ("preview", "save", "enable", "collect"):
            if not change.plan:
                raise Conflict("Choose a collection plan.")
            info, _ = self.build(change.plan, at, preview=True)
            if action == "preview":
                return info
            if change.token != info["token"]:
                raise Conflict("Selection changed. Preview again.")
            if action == "collect":
                return self.run(at, "Collect now", manual=change.plan)
            state.update(
                plan=change.plan.model_dump(mode="json"),
                state="enabled" if action == "enable" else "disabled",
            )
        else:
            if (
                not state["plan"]
                or (action == "resume" and state["state"] != "suspended")
                or (action == "suspend" and state["state"] != "enabled")
            ):
                raise Conflict("Check current collection settings.")
            state["state"] = {
                "suspend": "suspended",
                "resume": "enabled",
                "disable": "disabled",
            }[action]
        with self.store.connection(True) as db:
            if load(db)["version"] != change.version:
                raise Conflict("Settings changed. Review again.")
            for job in list(history.jobs(db)):
                if job.get("automatic") and job["state"] in (
                    "queued",
                    "running",
                    "paused",
                ):
                    history.update(
                        db,
                        job,
                        "cancelled",
                        "Collection setting changed. Verified work retained.",
                    )
            state.update(version=change.version + 1, changed=now())
            write(db, "collection_settings", state["version"], state)
        self.next_check = 0
        self.online = None
        self.next_run = None
        self.notice = ""
        return state

    def tick(self, at=None):
        if time.monotonic() < self.next_check and not self.opened.is_set():
            return
        self.next_check = time.monotonic() + 30
        at = at or datetime.now(IST)
        opening = self.opened.is_set()
        self.opened.clear()
        with self.store.connection() as db:
            state = load(db)
        if state["state"] != "enabled":
            return
        online = history.connected()
        reason = (
            "First opening"
            if opening
            else "Restart or enable"
            if self.online is None
            else "Reconnection"
            if online and not self.online
            else "Scheduled check"
        )
        self.online = online
        try:
            self.run(at, reason)
        except Conflict as error:
            self.notice = str(error)

    def run(self, at, reason, manual=None):
        with self.store.connection() as db:
            state = load(db)
        if not manual and state["state"] != "enabled":
            return
        config = manual or Collection.model_validate(state["plan"])
        info, work = self.build(config, at, manual=bool(manual))
        if not manual:
            self.next_run = info["next_run"]
            self.notice = " · ".join(info["warnings"])
            if (
                info["next_open"]
                and info["next_open"] != self.prechecked
                and info["next_open"] - at <= timedelta(minutes=30)
            ):
                reason = "Pre-market recovery"
                self.prechecked = info["next_open"]
        with self.store.connection(True) as db:
            if state["version"] != load(db)["version"]:
                raise Conflict("Collection plan changed.")
            existing = list(history.jobs(db))
            queued = []
            for p in work:
                if not p["tasks"] or info["low_storage"]:
                    continue
                prior = next(
                    (j for j in existing if j["selection"] == p["selection"]), None
                )
                if prior:
                    if prior["state"] in ("queued", "running", "paused"):
                        continue
                    if not manual and prior.get("automatic") == state["version"]:
                        if prior["state"] == "cancelled":
                            continue
                        if (
                            reason == "Scheduled check"
                            and prior["state"] != "interrupted"
                            and at.timestamp()
                            - datetime.fromisoformat(prior["updated"]).timestamp()
                            < 900
                        ):
                            continue
                if not manual and any(
                    j.get("automatic") == state["version"]
                    and j["state"] in ("paused", "cancelled")
                    and j["selection"]["start"] == p["selection"]["start"]
                    and j["selection"]["intervals"] == p["selection"]["intervals"]
                    and set(j["selection"]["instruments"])
                    & set(p["selection"]["instruments"])
                    for j in existing
                ):
                    continue
                p.pop("results")
                job = dict(
                    **p,
                    id=str(uuid4()),
                    created=now(),
                    history=[],
                    checked=[],
                    index=0,
                    attempts=0,
                    automatic=None if manual else state["version"],
                    collection={
                        "reason": reason,
                        "plan": config.model_dump(mode="json"),
                        "contracts": info["contracts"],
                    },
                )
                history.update(db, job, "queued")
                queued.append(job["id"])
            if work or info["warnings"] or manual:
                report = json.loads(
                    json.dumps(
                        {
                            "version": state["version"],
                            "plan": config.model_dump(mode="json"),
                            "results": info["results"],
                            "contracts": info["contracts"],
                            "warnings": info["warnings"],
                            "requests": info["requests"],
                        },
                        default=str,
                    )
                )
                key = fingerprint(encode(report))
                if queued or manual:
                    key = str(uuid4())
                if (
                    queued
                    or manual
                    or not db.execute(
                        "SELECT 1 FROM collection_checks WHERE id=?", (key,)
                    ).fetchone()
                ):
                    write(
                        db,
                        "collection_checks",
                        key,
                        dict(
                            **report,
                            key=key,
                            reason=reason,
                            at=at.isoformat(),
                            queued=queued,
                        ),
                    )
        return dict(**info, queued=queued)
