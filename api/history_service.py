"""Serial historical work under the application's existing exclusive worker lease."""

import json
import sqlite3
import time
from datetime import datetime
from threading import Lock, Thread

from core.app.session_manager import provider
from core.backup.config import BackupError
from core.backup.service import Backups
from core.broker.angelone import AngelOneBroker
from core.broker.broker_factory import create_angelone_broker
from core.logging.events import emit
from core.market_data.archive import (
    Archive,
    Dataset,
    PriceBar,
    permit,
    provider_exchange,
    schedule,
    slots,
    space,
)
from core.market_data.binding_aware_historical_feed_provider import (
    BindingAwareHistoricalFeedProvider,
)
from core.market_data.historical_coverage import TimeRange
from core.market_data.historical_feed import HistoricalFeed
from core.market_data.history_plan import RequestPlan, inspect, mapping, periods, plan
from core.market_data.provider_instrument_binding import ProviderInstrumentBinding
from core.market_data.reference import IST, Period
from core.research.activities import Conflict, encode, fingerprint, now
from core.runtime.dataset_context import DatasetContext


_historical_fetch = Lock()


def connected():
    return provider.status()["authentication"] == "Authenticated"


def block_days(interval):
    """The most days of candles the connected broker allows in one request."""
    return AngelOneBroker.HISTORICAL_LIMITS[interval]


def usable_reply(candles, period, rejected):
    """One reply's candles in order, leaving out only those that cannot be trusted."""
    found, disputed = {}, set()
    for candle in candles:
        stamp = candle.timestamp
        if stamp.utcoffset() is None:
            rejected.append((None, "The candle time had no time zone."))
        elif not period.start <= stamp < period.end:
            continue
        elif found.setdefault(stamp, candle) != candle:
            disputed.add(stamp)
    rejected.extend((stamp, "Two different candles arrived for one time.") for stamp in disputed)
    return tuple(found[stamp] for stamp in sorted(found) if stamp not in disputed)


def fetch(item, binding, interval, period, exchange, *, delay=0, rejected=None):
    """Request one period. With `rejected`, the period is one broker block and a bad
    candle is left out and listed there instead of failing the whole request."""
    broker = create_angelone_broker(paper_mode=True, enable_historical_api=True)
    adapter = BindingAwareHistoricalFeedProvider(
        HistoricalFeed(broker, request_delay_sec=delay)
    )
    bound = ProviderInstrumentBinding(
        binding.id,
        item.id,
        "angelone",
        binding.token,
        provider_exchange=exchange,
        provider_segment=item.segment,
        effective_from=max(binding.start, binding.known),
        effective_to=binding.end,
    )
    with _historical_fetch:
        if rejected is None:
            return adapter.fetch(
                DatasetContext(item.symbol, interval, "Asia/Kolkata"),
                TimeRange(period.start, period.end),
                provider_binding=bound,
            ).candles
        try:
            candles = broker.get_historical_candles(
                symbol=item.symbol, timeframe=interval, start=period.start, end=period.end,
                provider_binding=bound, rejected=rejected,
            )
        finally:
            time.sleep(delay)
    return usable_reply(candles, period, rejected)


def backup():
    try:
        Backups().create("collected")
        return "Check Backup for protected scope and restoration status."
    except (BackupError, OSError, sqlite3.Error, ValueError):
        emit(
            "history_error",
            "ERROR",
            service="Historical Data",
            transition="Action Required",
        )
        return "Backup unverified. Check independent storage and retry backup."


def save(db, job):
    raw = encode(job)
    db.execute(
        "INSERT OR REPLACE INTO acquisitions VALUES(?,?,?)",
        (job["id"], raw, fingerprint(raw)),
    )


def jobs(db):
    for raw, digest in db.execute(
        "SELECT payload,digest FROM acquisitions ORDER BY rowid DESC"
    ):
        if fingerprint(raw) != digest:
            raise Conflict("Verify acquisition records before continuing.")
        yield json.loads(raw)


def get(db, key):
    for job in jobs(db):
        if job["id"] == key:
            return job
    raise Conflict("Unknown acquisition.")


def update(db, job, state, note=""):
    job.update(state=state, updated=now(), note=note)
    job["history"].append({"state": state, "at": job["updated"], "note": note})
    save(db, job)


class HistoryService:
    def __init__(self, service):
        self.service = service
        self.store = service.store
        self.market = service.market
        self.archive = Archive(service.config.historical_database_path)
        self.market.archive = self.archive
        self.worker = Thread(target=self.loop, name="kanasu-history")
        with self.store.connection(True) as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS acquisitions(id TEXT PRIMARY KEY,payload TEXT,digest TEXT)"
            )

        from api.collection_service import Collector

        self.collector = Collector(self)

    def recover(self):
        with self.store.connection(True) as db:
            for job in list(jobs(db)):
                if job["state"] == "running":
                    update(
                        db,
                        job,
                        "interrupted",
                        "Review verified progress and retry remaining periods.",
                    )

    def preview(self, request, version=None, *, daily=False):
        return plan(
            self.market,
            self.archive,
            request,
            self.service.config.historical_source_policy.value,
            connected(),
            version,
            daily=daily,
        )

    def start(self, request, identity, token):
        with self.store.connection() as db:
            for job in jobs(db):
                if job["id"] == identity:
                    if job["token"] != token or job["selection"] != request.model_dump(
                        mode="json"
                    ):
                        raise Conflict("Request identity already used.")
                    return job
        proposal = self.preview(request)
        if token != proposal["token"] or not proposal["tasks"]:
            raise Conflict("No authorized work or coverage changed. Check again.")
        space(self.archive.path)
        proposal.pop("results")
        with self.store.connection(True) as db:
            for job in jobs(db):
                if job["id"] == identity and job["token"] != token:
                    raise Conflict("Request identity already used.")
                if job["id"] == identity or (
                    job["token"] == token
                    and job["state"] in ("queued", "running", "paused")
                ):
                    return job
            job = dict(
                **proposal,
                id=identity,
                created=now(),
                history=[],
                checked=[],
                attempts=0,
                index=0,
            )
            update(db, job, "queued")
            return job

    def control(self, key, action):
        with self.store.connection(True) as db:
            job = get(db, key)
            state = job["state"]
            if job.get("automatic") and action in ("resume", "retry"):
                from core.market_data.collection import load

                settings = load(db)
                if (
                    settings["version"] != job["automatic"]
                    or settings["state"] != "enabled"
                ):
                    raise Conflict(
                        "Schedule changed. Use Collect now for a manual request."
                    )
            if action == "pause" and state in ("running", "queued"):
                update(db, job, "paused")
            elif action == "cancel" and state in ("running", "queued", "paused"):
                update(db, job, "cancelled")
            elif (action == "resume" and state == "paused") or (
                action == "retry"
                and state in ("cancelled", "failed", "partial", "interrupted")
            ):
                if action == "retry":
                    if job["selection"]["refresh"] or (
                        job["policy"] == "PROVIDER_BACKED" and not job.get("collection")
                    ):
                        remaining = job["tasks"][job["index"] :] + job.get(
                            "missing_refresh", []
                        )
                        if not remaining:
                            raise Conflict(
                                "Review disputes or source restrictions before a new refresh."
                            )
                        job.update(tasks=remaining, missing_refresh=[])
                    job.update(index=0)
                job.update(attempts=0, due=0)
                update(db, job, "queued")
            else:
                raise Conflict("Activity changed. Check current controls.")
            return job

    def loop(self):
        while not self.service.stop.wait(0.5):
            try:
                self.collector.tick()
            except Exception:  # noqa: BLE001 - isolate a failed schedule check from manual work
                self.collector.notice = (
                    "Check collection settings, reference records and storage."
                )
                emit(
                    "history_error",
                    "ERROR",
                    service="Historical Data",
                    transition="Action Required",
                )
            try:
                self.step()
            except (sqlite3.Error, OSError, ValueError):
                emit(
                    "history_error",
                    "ERROR",
                    service="Historical Data",
                    transition="Action Required",
                )
                self.service.stop.wait(5)

    def step(self):
        with self.store.connection() as db:
            job = next(
                (
                    j
                    for j in reversed(list(jobs(db)))
                    if j["state"] in ("queued", "running")
                    and j.get("due", 0) <= time.time()
                ),
                None,
            )
        if not job:
            return
        with self.store.connection(True) as db:
            job = get(db, job["id"])
            if job.get("automatic"):
                from core.market_data.collection import load

                settings = load(db)
                if (
                    settings["version"] != job["automatic"]
                    or settings["state"] != "enabled"
                ):
                    update(db, job, "cancelled", "Schedule disabled or superseded.")
                    return
            if job["state"] == "queued":
                update(db, job, "running")
            elif job["state"] != "running":
                return
        try:
            self.process(job)
        except Exception as exc:  # noqa: BLE001 - isolate SDK failures from the worker and private logs
            with self.store.connection(True) as db:
                current = get(db, job["id"])
                if current["state"] != "running":
                    return
                if (
                    isinstance(exc, (TimeoutError, ConnectionError))
                    and current["attempts"] < 2
                ):
                    current["attempts"] += 1
                    current["due"] = time.time() + 2 ** current["attempts"]
                    update(
                        db,
                        current,
                        "queued",
                        "Temporary failure. Rechecking stored data before retry.",
                    )
                else:
                    update(
                        db,
                        current,
                        "failed",
                        str(exc)
                        if isinstance(exc, Conflict)
                        else "Check access, storage and provider response. Retry the outstanding periods.",
                    )
            emit(
                "history_error",
                "ERROR",
                service="Historical Data",
                transition="Action Required",
            )

    def process(self, job):
        request = RequestPlan.model_validate(job["selection"])
        index = job["index"]
        if index >= len(job["tasks"]):
            outcome = self.preview(request, job["reference"])["results"]
            results = [{k: v for k, v in r.items() if k != "bars"} for r in outcome]
            status = (
                "completed"
                if results
                and all(r["status"] == "Complete" for r in results)
                and not job.get("missing_refresh")
                else "partial"
            )
            note = (
                backup()
                if any(c.get("accepted") or c.get("conflicts") for c in job["checked"])
                else ""
            )
            if job.get("collection") and status == "partial":
                note = (
                    "Incomplete coverage. Check pending publication, access and remaining gaps. "
                    + note
                )
            with self.store.connection(True) as db:
                current = get(db, job["id"])
                current["results"] = json.loads(
                    json.dumps(results, default=lambda t: t.isoformat())
                )
                if current["state"] == "running":
                    update(db, current, status, note)
            return
        task = job["tasks"][index]
        dataset = Dataset(**{k: task[k] for k in Dataset.model_fields})
        period = Period(start=task["start"], end=task["end"])
        book, version = self.market.current(job["reference"])
        policy = self.service.config.historical_source_policy.value
        if policy == "LOCAL_ONLY" or job["policy"] != policy:
            raise Conflict("Historical source policy changed. Check the selection.")
        refresh = request.refresh or (
            policy == "PROVIDER_BACKED" and not job.get("collection")
        )
        with self.archive.connection() as db:
            result = inspect(self.archive, db, book, dataset, period)
        work = (
            [period]
            if refresh
            else [
                Period(**p)
                for p in result["gaps" if job.get("collection") else "requests"]
            ]
        )
        # A concurrent import may split a queued range. Persist each remaining gap
        # before sending a request so rate limiting cannot replay a partial reply.
        if len(work) > 1:
            with self.store.connection(True) as db:
                current = get(db, job["id"])
                current["tasks"][index : index + 1] = [
                    task | p.model_dump(mode="json") for p in work
                ]
                save(db, current)
            return
        for part in work:
            space(self.archive.path)
            grant = permit(dataset, "obtain", "use", "retain", "backup")
            if not connected():
                raise Conflict("Reconnect Angel One and retry.")
            if (
                grant.get("convention") != "IST open INR"
                or dataset.interval not in grant["intervals"]
                or not datetime.fromisoformat(grant["from"])
                <= part.start
                < part.end
                <= datetime.fromisoformat(grant["through"])
            ):
                raise Conflict("Check authorized provider limits.")
            binding = mapping(book, dataset.instrument, part.start, part.end)
            if binding.id != task["mapping"]:
                raise Conflict("Provider mapping changed.")
            item = book.listing(dataset.instrument, part.start)
            with self.store.connection(True) as db:
                current = get(db, job["id"])
                if current["state"] != "running":
                    return
                stamp = time.time()
                last = max((j.get("next", 0) for j in jobs(db)), default=0)
                delay = max(
                    1,
                    float(grant["spacing_seconds"]),
                    self.service.config.historical_request_delay_sec,
                )
                if last > stamp:
                    current["due"] = last
                    save(db, current)
                    return
                current["next"] = stamp + delay
                save(db, current)
            candles = fetch(
                item,
                binding,
                dataset.interval,
                part,
                provider_exchange(item),
            )
            expected = {
                a: b
                for spans, _ in schedule(book, item.id, part)
                for a, b in slots(spans, dataset.interval)
                if part.start <= a < part.end
            }
            accepted = []
            for c in candles:
                if c.timestamp not in expected:
                    continue
                try:
                    bar = PriceBar(
                        start=c.timestamp.astimezone(IST),
                        end=expected[c.timestamp],
                        open=c.open,
                        high=c.high,
                        low=c.low,
                        close=c.close,
                        volume=c.volume,
                    )
                    bar.check(item, dataset)
                    accepted.append(
                        (
                            dataset,
                            bar,
                            {
                                "source": "angelone",
                                "mapping": binding.id,
                                "job": job["id"],
                            },
                        )
                    )
                except ValueError:
                    continue
            with self.archive.connection(True) as db:
                counts = self.archive.write(
                    db, accepted, version, "Angel One", confirm=True, book=book
                )
            with self.store.connection(True) as db:
                current = get(db, job["id"])
                received = {bar.start for _, bar, _ in accepted}
                if refresh:
                    missing = periods(
                        (a, b) for a, b in expected.items() if a not in received
                    )
                    current.setdefault("missing_refresh", []).extend(
                        task | Period(**p).model_dump(mode="json") for p in missing
                    )
                current["checked"].append(
                    dict(
                        instrument=item.id,
                        period=part.model_dump(mode="json"),
                        at=now(),
                        expected=len(expected),
                        received=len(received),
                        rejected=len(candles) - len(accepted),
                        **counts,
                    )
                )
                current.update(index=index + 1, attempts=0)
                save(db, current)
            return
        with self.store.connection(True) as db:
            current = get(db, job["id"])
            current.update(index=index + 1, attempts=0)
            save(db, current)
