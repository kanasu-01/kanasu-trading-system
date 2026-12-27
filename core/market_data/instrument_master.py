"""Retain Angel One snapshots separately from verified catalogue releases."""

from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from gzip import GzipFile, compress
from hashlib import sha256
from io import BytesIO
import json
from threading import RLock
from time import monotonic

import requests

from core.logging.events import emit
from core.market_data import nse_instrument_reference as nse
from core.market_data.archive import rights
from core.market_data.instrument_publication import merge
from core.market_data.market_store import append, read
from core.market_data.reference import IST, Catalogue
from core.research.activities import Conflict, encode, fingerprint


SOURCE = "https://margincalculator.angelone.in/OpenAPI_File/files/OpenAPIScripMaster.json"
MAX_BYTES = 96 * 1024 * 1024
NSE_SEGMENTS = {"NSE", "NSE_CM"}
FIELDS = {"token", "symbol", "name", "exch_seg", "instrumenttype"}
REFERENCE_RIGHT = "nse-instrument-master"
LEAD = timedelta(minutes=30)


def _utc():
    return datetime.now(timezone.utc)


def _validate(body):
    rows = json.loads(body)
    if not isinstance(rows, list) or not rows:
        raise ValueError("Angel One returned an empty or invalid instrument file.")
    nse = 0
    for row in rows:
        if not isinstance(row, dict) or not FIELDS <= row.keys() or any(
            not isinstance(row[field], str) for field in FIELDS
        ):
            raise ValueError("Angel One returned an unexpected instrument record.")
        nse += row["exch_seg"].upper() in NSE_SEGMENTS
    if not nse:
        raise ValueError("No NSE records were present in the download.")
    return len(rows), nse


def _fetch():
    deadline = monotonic() + 35
    with requests.get(
        SOURCE, stream=True, allow_redirects=False, timeout=(5, 10)
    ) as response:
        if response.status_code != 200:
            raise ValueError("Angel One did not return an instrument file. Try again.")
        chunks = bytearray()
        for chunk in response.iter_content(chunk_size=128 * 1024):
            if monotonic() >= deadline:
                raise ValueError("Instrument master download timed out. Try again.")
            if len(chunks) + len(chunk) > MAX_BYTES:
                raise ValueError("The downloaded instrument file is larger than expected.")
            chunks.extend(chunk)
        modified = response.headers.get("Last-Modified")
    if modified:
        try:
            stamp = parsedate_to_datetime(modified)
            if stamp.tzinfo is None:
                raise ValueError("Timestamp has no timezone.")
            stamp = stamp.astimezone(timezone.utc)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("Angel One returned an invalid snapshot date.") from exc
        if stamp > _utc() + timedelta(minutes=5):
            raise ValueError("The provider snapshot date is in the future. Check system time.")
        modified = stamp.isoformat()
    return bytes(chunks), modified


def _observe_download(db):
    latest = db.execute(
        """SELECT id, source, started, finished, modified, snapshot, issue
        FROM instrument_master_downloads ORDER BY id DESC LIMIT 1"""
    ).fetchone()
    success = db.execute(
        """SELECT d.id,d.source,d.finished,d.modified,s.digest,s.total,s.nse
        FROM instrument_master_downloads d JOIN instrument_master_snapshots s
        ON s.digest=d.snapshot ORDER BY d.id DESC LIMIT 1"""
    ).fetchone()
    return {
        "source": SOURCE,
        "latest": dict(latest) if latest else None,
        "successful": dict(success) if success else None,
    }


def _book(row):
    return Catalogue.model_validate(row["catalogue"]) if row else None


def _last_update(db, successful=False):
    row = db.execute(
        """SELECT * FROM instrument_master_updates
           WHERE finished IS NOT NULL AND (?=0 OR outcome IS NOT NULL)
           ORDER BY id DESC LIMIT 1""",
        (successful,),
    ).fetchone()
    if not row:
        return None
    result = dict(row)
    raw = result.pop("outcome")
    digest = result.pop("digest")
    if raw and fingerprint(raw) != digest:
        raise Conflict("Instrument update record verification failed.")
    return result | (json.loads(raw) if raw else {})


def _body(compressed, digest):
    with GzipFile(fileobj=BytesIO(compressed)) as snapshot:
        body = snapshot.read(MAX_BYTES + 1)
    if len(body) > MAX_BYTES or sha256(body).hexdigest() != digest:
        raise ValueError("Instrument master snapshot verification failed.")
    return body


def _source_allowed():
    return rights(REFERENCE_RIGHT).get("verify_current_listings") is True


def _report(calendar, at):
    return nse.report_selection(nse.ROOT, calendar, at)


def _next_session(calendar, at):
    return next((s for s in calendar if s.continuous and s.start > at), None)


class InstrumentMaster:
    def __init__(self, activities):
        self.activities = activities
        self.update_lock = RLock()
        self.next_check = 0
        with activities.connection(True) as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS instrument_master_snapshots(
                    digest TEXT PRIMARY KEY, body BLOB NOT NULL, total INTEGER NOT NULL,
                    nse INTEGER NOT NULL
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS instrument_master_downloads(
                    id INTEGER PRIMARY KEY, source TEXT NOT NULL,
                    started TEXT NOT NULL, finished TEXT,
                    modified TEXT, snapshot TEXT REFERENCES instrument_master_snapshots(digest),
                    issue TEXT
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS instrument_master_updates(
                    id INTEGER PRIMARY KEY, slot TEXT, started TEXT NOT NULL,
                    finished TEXT, issue TEXT, outcome TEXT, digest TEXT,
                    catch_up INTEGER NOT NULL DEFAULT 0,
                    interrupted INTEGER NOT NULL DEFAULT 0
                )"""
            )
            db.execute(
                """CREATE UNIQUE INDEX IF NOT EXISTS instrument_master_active_slot
                   ON instrument_master_updates(slot) WHERE interrupted=0"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS instrument_master_schedule(
                    id INTEGER PRIMARY KEY CHECK(id=1), enabled INTEGER NOT NULL,
                    since TEXT NOT NULL
                )"""
            )

    def status(self):
        at = _utc()
        with self.activities.connection() as db:
            state = _observe_download(db)
            current = read(db, "catalogue")
            schedule = self._schedule(db)
            update = _last_update(db)
            successful = _last_update(db, successful=True)
            running = db.execute(
                "SELECT 1 FROM instrument_master_updates WHERE finished IS NULL"
            ).fetchone() is not None
            claimed = {
                row[0] for row in db.execute(
                    "SELECT slot FROM instrument_master_updates WHERE slot IS NOT NULL AND interrupted=0"
                )
            }
        calendar = nse.sessions(_book(current), at)
        next_session = _next_session(
            [s for s in calendar if s.start.astimezone(IST).date().isoformat() not in claimed], at
        )
        report = dict(date=None, path=None, issue=None)
        try:
            date, path, _ = _report(calendar, at)
            report.update(date=date.isoformat(), path=str(path))
            if not path.is_file():
                report["issue"] = "Save the expected NSE report in the report folder."
        except Conflict as exc:
            report["issue"] = str(exc)
        authorized = _source_allowed()
        if not authorized:
            report["authorization"] = "Configure verified NSE reference-use rights on the server."
        return state | dict(
            revision=current["revision"] if current else 0,
            update=update, applied=successful, report=report, running=running,
            enabled=bool(schedule and schedule["enabled"]),
            next_check=max(at, next_session.start - LEAD) if next_session else None,
            schedule_issue=None if next_session else "No upcoming verified NSE session.",
        )

    @staticmethod
    def _schedule(db):
        return db.execute(
            "SELECT enabled,since FROM instrument_master_schedule WHERE id=1"
        ).fetchone()

    def change_schedule(self, enabled):
        with self.activities.connection(True) as db:
            old = self._schedule(db)
            if not old or bool(old["enabled"]) != enabled:
                db.execute(
                    "INSERT OR REPLACE INTO instrument_master_schedule VALUES (1,?,?)",
                    (enabled, _utc().isoformat()),
                )
        self.next_check = 0
        return self.status()

    def recover(self):
        with self.activities.connection(True) as db:
            rows = db.execute(
                """UPDATE instrument_master_downloads SET finished=?, issue=?
                   WHERE finished IS NULL""",
                (_utc().isoformat(), "Download interrupted. Download the snapshot again."),
            ).rowcount
            rows += db.execute(
                """UPDATE instrument_master_updates SET finished=?, issue=?, interrupted=1
                   WHERE finished IS NULL""",
                (_utc().isoformat(), "Catalogue update interrupted. Run the update again."),
            ).rowcount
        if rows:
            emit("interrupted", "WARNING", service="Instrument Master")

    def download(self):
        with self.activities.connection(True) as db:
            status = _observe_download(db)
            previous = status["successful"]
            if status["latest"] and status["latest"]["finished"] is None:
                raise Conflict("An instrument master download is already in progress.")
            attempt = db.execute(
                "INSERT INTO instrument_master_downloads (source, started) VALUES (?,?)",
                (SOURCE, _utc().isoformat()),
            ).lastrowid
        issue = snapshot = modified = None
        try:
            body, modified = _fetch()
            try:
                total, nse = _validate(body)
            except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
                raise ValueError("Angel One did not return readable instrument JSON.") from exc
            digest = sha256(body).hexdigest()
            same_source = previous and previous["source"] == SOURCE
            if same_source and previous["modified"] and modified and (
                modified < previous["modified"]
                or (modified == previous["modified"] and digest != previous["digest"])
            ):
                raise ValueError("Angel One returned an older or conflicting snapshot.")
            snapshot = (digest, compress(body, compresslevel=3), total, nse)
        except requests.RequestException:
            issue = "Could not download the instrument master from Angel One. Try again."
        except ValueError as exc:
            issue = str(exc)
        with self.activities.connection(True) as db:
            if snapshot:
                db.execute(
                    "INSERT OR IGNORE INTO instrument_master_snapshots VALUES (?,?,?,?)",
                    snapshot,
                )
            db.execute(
                """UPDATE instrument_master_downloads SET finished=?, modified=?,
                   snapshot=?, issue=? WHERE id=?""",
                (_utc().isoformat(), modified, snapshot[0] if snapshot else None, issue, attempt),
            )
            status = _observe_download(db)
        if issue:
            emit("activity_failed", "WARNING", service="Instrument Master")
        else:
            emit("activity_completed", service="Instrument Master")
        return self.status()

    def apply(self, snapshot=None):
        return self._apply(snapshot=snapshot)

    def apply_initial(self, *, report_date: date, report_digest: str):
        """Run an expressly authorized first load from a local administrative process."""
        return self._apply(initial=(report_date, report_digest))

    def _apply(self, *, snapshot=None, initial=None):
        if not self.update_lock.acquire(blocking=False):
            raise Conflict("An instrument master update is already in progress.")
        try:
            return self._run(snapshot=snapshot, initial=initial)
        finally:
            self.update_lock.release()

    def _run(self, snapshot=None, slot=None, catch_up=False, initial=None):
        started = _utc()
        with self.activities.connection(True) as db:
            attempt = db.execute(
                """INSERT INTO instrument_master_updates(slot,started,catch_up)
                   VALUES (?,?,?) ON CONFLICT DO NOTHING RETURNING id""",
                (slot, started.isoformat(), catch_up),
            ).fetchone()
            if not attempt:
                return
            attempt = attempt["id"]
        try:
            if slot:
                if not _source_allowed():
                    raise Conflict("Configure verified NSE reference-use rights on the server.")
                downloaded = self.download()
                if downloaded["latest"]["issue"]:
                    raise Conflict(downloaded["latest"]["issue"])
            self._apply_verified(attempt, snapshot, scheduled=bool(slot), initial=initial)
        except (Conflict, ValueError, OSError, EOFError) as exc:
            with self.activities.connection(True) as db:
                db.execute(
                    "UPDATE instrument_master_updates SET finished=?,issue=? WHERE id=?",
                    (_utc().isoformat(), str(exc), attempt),
                )
            emit("activity_failed", "WARNING", service="Instrument Master")
        else:
            emit("activity_completed", service="Instrument Master")
        return self.status()

    def _apply_verified(self, attempt, snapshot, *, scheduled, initial):
        if initial is None and not _source_allowed():
            raise Conflict("Configure verified NSE reference-use rights on the server.")
        with self.activities.connection() as db:
            base = read(db, "catalogue")
            download = _observe_download(db)
            success = download["successful"]
            if not success:
                raise Conflict("Download the Angel One instrument master first.")
            if snapshot and snapshot != success["digest"]:
                raise Conflict("The selected Angel One snapshot changed. Refresh status.")
            if download["latest"]["id"] != success["id"] and not snapshot:
                raise Conflict("A later download did not succeed. Download again or explicitly select the earlier snapshot.")
            if download["latest"]["finished"] is None:
                raise Conflict("An Angel One download is still in progress.")
            compressed = db.execute(
                "SELECT body FROM instrument_master_snapshots WHERE digest=?", (success["digest"],)
            ).fetchone()[0]
            previous = _last_update(db, successful=True)
            if initial is not None and (scheduled or previous):
                raise Conflict("The owner authorization applies only to the first manual load.")
        book = _book(base)
        at = _utc()
        day, path, required = _report(nse.sessions(book, at), at)
        if initial is not None and day != initial[0]:
            raise Conflict("The applicable NSE report date differs from the owner-authorized date.")
        observed = datetime.fromisoformat(success["modified"] or success["finished"])
        if observed.astimezone(IST).date() < required or observed > at:
            raise Conflict("The Angel One snapshot is stale or future-dated. Download it again.")
        if previous and day.isoformat() < previous["nse_date"]:
            raise Conflict("The NSE report precedes the last verified update.")
        records, nse_digest = nse.read_report(path)
        if initial is not None and nse_digest != initial[1]:
            raise Conflict("The NSE file differs from the owner-authorized report.")
        broker = json.loads(_body(compressed, success["digest"]))
        matches, unresolved, excluded, sizes = nse.pairs(
            broker, records, previous["coverage"] if previous else None
        )
        if book and book.verified > at:
            raise Conflict("The catalogue verification time is later than the server clock.")
        updated, counts = merge(book, matches, unresolved, at)
        if initial is not None and not updated:
            raise Conflict("The first manual load has no verified changes to publish.")
        verified_symbols = {value[0] for key, value in matches.items() if key not in unresolved}
        if previous:
            pending_symbols = {key.rpartition("-")[0] for key in unresolved}
            for symbol in set(previous["symbols"]) - verified_symbols - pending_symbols:
                unresolved[symbol] = "Previously verified symbol is absent from the current matches."
            verified_symbols.update(previous["symbols"])
        with self.activities.connection(True) as db:
            current = read(db, "catalogue")
            latest = _observe_download(db)
            if current != base or latest["latest"] != download["latest"]:
                raise Conflict("The catalogue or download changed during verification. Retry with the latest revision.")
            if scheduled and not self._schedule(db)["enabled"]:
                raise Conflict("The automatic update was suspended before publication.")
            approval = {}
            if initial is not None:
                if _last_update(db, successful=True):
                    raise Conflict("The first instrument master update already succeeded.")
                approval["owner_authorization"] = {
                    "purpose": "Initial private catalogue load",
                    "recorded_at": at.isoformat(),
                    "file": path.name,
                    "report_date": day.isoformat(),
                    "report_digest": nse_digest,
                }
            elif not _source_allowed():
                raise Conflict("Verify NSE reference-use rights before applying the update.")
            revision = current["revision"] if current else 0
            if updated:
                revision += 1
                release = dict(catalogue=updated.model_dump(mode="json"))
                if current and current.get("reference_digest"):
                    release["reference_digest"] = current["reference_digest"]
                elif current:
                    release["reference_digest"] = fingerprint(encode(current["catalogue"]))
                append(db, "catalogue", revision, release)
            outcome = encode(dict(
                **counts, excluded=excluded, unresolved=unresolved,
                coverage=sizes, symbols=sorted(verified_symbols),
                revision=revision, angel_download=success["id"],
                angel_digest=success["digest"], angel_observed=observed.isoformat(),
                nse_date=day.isoformat(), nse_digest=nse_digest, **approval,
            ))
            db.execute(
                """UPDATE instrument_master_updates SET finished=?,outcome=?,digest=? WHERE id=?""",
                (_utc().isoformat(), outcome, fingerprint(outcome), attempt),
            )

    def tick(self, at=None):
        if at is None:
            if monotonic() < self.next_check:
                return
            self.next_check = monotonic() + 30
        at = at or _utc()
        if not self.update_lock.acquire(blocking=False):
            return
        try:
            with self.activities.connection() as db:
                settings = self._schedule(db)
                if not settings or not settings["enabled"]:
                    return
                calendar = nse.sessions(_book(read(db, "catalogue")), at)
                since = datetime.fromisoformat(settings["since"])
                due = [
                    s for s in calendar
                    if s.continuous and s.end > since and s.start - LEAD <= at
                ]
                if not due:
                    return
                session = due[-1]
                slot = session.start.astimezone(IST).date().isoformat()
                if db.execute(
                    "SELECT 1 FROM instrument_master_updates WHERE slot=? AND interrupted=0",
                    (slot,),
                ).fetchone():
                    return
            self._run(slot=slot, catch_up=at >= session.start)
        finally:
            self.update_lock.release()


def verify_instrument_master(db):
    if not db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='instrument_master_downloads'"
    ).fetchone():
        return
    for digest, compressed, total, nse in db.execute(
        "SELECT digest,body,total,nse FROM instrument_master_snapshots"
    ):
        try:
            valid = _validate(_body(compressed, digest)) == (total, nse)
        except (OSError, EOFError, ValueError, RecursionError) as exc:
            raise ValueError("Instrument master snapshot verification failed.") from exc
        if not valid:
            raise ValueError("Instrument master snapshot verification failed.")
    if db.execute(
        """SELECT 1 FROM instrument_master_downloads d
           LEFT JOIN instrument_master_snapshots s ON s.digest=d.snapshot
           WHERE d.snapshot IS NOT NULL AND s.digest IS NULL LIMIT 1"""
    ).fetchone():
        raise ValueError("Missing instrument master snapshot.")
    if not db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='instrument_master_updates'"
    ).fetchone():
        return
    for raw, digest in db.execute(
        "SELECT outcome, digest FROM instrument_master_updates WHERE outcome IS NOT NULL"
    ):
        if fingerprint(raw) != digest:
            raise ValueError("Instrument update record verification failed.")
        result = json.loads(raw)
        download = db.execute(
            "SELECT snapshot FROM instrument_master_downloads WHERE id=?", (result["angel_download"],)
        ).fetchone()
        if not download or download[0] != result["angel_digest"] or (
            result["revision"] and not read(db, "catalogue", result["revision"])
        ):
            raise ValueError("Instrument update provenance is incomplete.")
