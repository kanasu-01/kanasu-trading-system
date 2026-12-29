"""Reviewed observations in the historical SQLite database. One immutable event
per changed dataset/day. Derived prices never become primary observations.
"""

import itertools
import json
import os
import shutil
import sqlite3
from collections import defaultdict
from contextlib import closing, contextmanager
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field

from core.market_data.reference import IST, Interval, Period, Price, Record, Text
from core.market_data.selection import MINUTES
from core.market_data.sqlite_candle_store import SQLiteCandleStore
from core.research.activities import Conflict, encode, fingerprint, now

SCHEMA = """CREATE TABLE IF NOT EXISTS historical_events(
 revision INTEGER PRIMARY KEY, dataset TEXT NOT NULL, day TEXT NOT NULL,
 payload TEXT NOT NULL, digest TEXT NOT NULL)"""
MIN_FREE = 16 * 1024**2
RULE = "IST session / contiguous minute inputs v1"


class Dataset(Record):
    instrument: Text
    source: Text = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9 ._-]{0,63}$")
    interval: Interval
    basis: Literal["raw", "adjusted"] = "raw"

    @property
    def key(self):
        return encode(self.model_dump())


class PriceBar(Period):
    open: Price
    high: Price
    low: Price
    close: Price
    volume: int | None = Field(None, ge=0, le=2**63 - 1)
    interest: int | None = Field(None, ge=0, le=2**63 - 1)
    settlement: Price | None = None

    def already_recorded(self, prior):
        # A refresh can omit optional fields. Missing information does not
        # contradict, or erase, a value from the same source.
        return all(
            getattr(prior, k) == getattr(self, k)
            for k in type(self).model_fields
            if getattr(self, k) is not None
        )

    def reconcile(self, prior):
        """Accept added optional fields only where every shared value agrees."""
        if any(
            getattr(self, k) != getattr(prior, k)
            for k in type(self).model_fields
            if getattr(self, k) is not None and getattr(prior, k) is not None
        ):
            return None
        return self.model_copy(
            update={
                k: getattr(prior, k)
                for k in type(self).model_fields
                if getattr(self, k) is None
            }
        )

    def check_candle(self):
        if self.low > min(self.open, self.close) or self.high < max(
            self.open, self.close
        ):
            raise Conflict("High and low must include open and close.")
        if self.end > datetime.now(IST):
            raise Conflict("Still forming or awaiting publication.")
        return self

    def check(self, item, dataset):
        if not item.active(self.start) or item.id != dataset.instrument:
            raise Conflict("Check identity and trading dates.")
        if item.kind != "Index" and not item.executable(self.start):
            raise Conflict("Verify lot, tick and historical contract terms.")
        if (
            dataset.basis == "raw"
            and item.tick
            and any(v % item.tick for v in (self.open, self.high, self.low, self.close))
        ):
            raise Conflict("Price is off the historical tick.")
        return self.check_candle()


def rights(source):
    # Fail closed. Owners cannot elevate permissions through an upload.
    try:
        policy = json.loads(Path(os.environ["KANASU_HISTORY_RIGHTS"]).read_text())
        grant = policy[source]
        if isinstance(grant, dict) and datetime.fromisoformat(
            grant["until"]
        ) > datetime.now(IST):
            return grant
    except (KeyError, ValueError, OSError, TypeError):
        pass
    return {}


# The owner's own broker account needs no permission file or approval (M9.8.7 3.8).
OWN_SOURCE = "angelone"
OWN_ACTIONS = frozenset(("obtain", "use", "retain", "backup"))
OWN_ACCESS = {
    "convention": "IST open INR",
    "intervals": tuple(MINUTES),
    "from": "1990-01-01T00:00:00+05:30",
    "through": "2100-01-01T00:00:00+05:30",
    "spacing_seconds": 2,  # between Angel One history requests
    **{action: True for action in OWN_ACTIONS},
}


def provider_exchange(listing):
    """Angel One's name for the exchange segment a listing trades in."""
    names = {"NSE": ("NSE", "NFO"), "BSE": ("BSE", "BFO")}
    return names[listing.exchange][bool(listing.underlying)]


def permit(dataset, *actions):
    if dataset.source == OWN_SOURCE and OWN_ACTIONS.issuperset(actions):
        return dict(OWN_ACCESS)
    # Other sources, and CSV import and export, still need the server's file.
    grant = rights(dataset.source)
    if (
        grant.get("retain") is False
        or not isinstance(grant.get("instruments"), list)
        or dataset.instrument not in grant["instruments"]
        or any(grant.get(action) is not True for action in actions)
    ):
        raise Conflict(
            "Verify source rights for this listing and operation on the server."
        )
    return grant


def capacity(path):
    path = Path(path).resolve()
    parent = next(p for p in path.parents if p.exists())
    free = shutil.disk_usage(parent).free
    return {
        "available": free,
        "used": sum(
            p.stat().st_size for p in (path, Path(str(path) + "-wal")) if p.exists()
        ),
        "warning": free < MIN_FREE,
    }


def space(path, required=0):
    if capacity(path)["available"] < MIN_FREE + required:
        raise Conflict("Low storage. Free space and retry the outstanding intervals.")


def audit_event(row):
    rev, key, day, body, digest = row
    data = json.loads(body)
    if digest != fingerprint(encode([rev, key, day, data])):
        raise Conflict("History checksum mismatch. Verify an isolated restoration.")
    dataset = Dataset.model_validate_json(key)
    if dataset.key != key or (
        not data["changes"] and not data.get("receipt") and not data.get("removed")
    ):
        raise Conflict("Inconsistent history catalogue.")
    for value in data["changes"]:
        bar = PriceBar.model_validate(value["bar"])
        if bar.start.astimezone(IST).date().isoformat() != day:
            raise Conflict("Unexpected history date.")
    return data


def verify_events(db):
    for n, row in enumerate(
        db.execute("SELECT * FROM historical_events ORDER BY revision"), 1
    ):
        if n != row[0]:
            raise Conflict("Missing historical revision.")
        audit_event(row)
        yield tuple(row)


class Archive:
    def __init__(self, path):
        self.path = Path(path)

    @contextmanager
    def connection(self, write=False):
        if write:
            space(self.path)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            SQLiteCandleStore(self.path)
        if not self.path.is_file():
            yield None
            return
        with (
            closing(
                sqlite3.connect(
                    self.path.resolve().as_uri()
                    + ("?mode=rw" if write else "?mode=ro"),
                    uri=True,
                    timeout=15,
                )
            ) as db,
            db,
        ):
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            if write:
                db.execute(SCHEMA)
                db.execute(
                    "CREATE INDEX IF NOT EXISTS history_days ON historical_events(dataset,day,revision)"
                )
            exists = db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='historical_events'"
            ).fetchone()
            if not exists:
                # Legacy history can be read without changing the primary database.
                db.execute(
                    "CREATE TEMP TABLE historical_events(revision,dataset,day,payload,digest)"
                )
            yield db

    def datasets(self, *, details=False):
        with self.connection() as db:
            if db is None:
                return []
            result = [
                dict(
                    **Dataset.model_validate_json(k).model_dump(),
                    first=a,
                    last=b,
                    revision=n,
                    bytes=size,
                )
                for k, a, b, n, size in db.execute(
                    "SELECT dataset,min(day),max(day),max(revision),sum(length(cast(payload as blob))) FROM historical_events WHERE json_array_length(payload,'$.changes')>0 GROUP BY dataset"
                )
            ]

            if details:
                for info in result:
                    dataset = Dataset(**{k: info[k] for k in Dataset.model_fields})
                    # Inspect each day separately so a large series need not fit in memory.
                    info.update(count=0, disputes=0, last_verified=None)
                    try:
                        permit(dataset, "use")
                        for (day,) in db.execute(
                            "SELECT DISTINCT day FROM historical_events WHERE dataset=?",
                            (dataset.key,),
                        ):
                            start = datetime.fromisoformat(day).replace(tzinfo=IST)
                            rows = self.read(
                                db, dataset, start, start + timedelta(days=1)
                            )
                            for row in rows.values():
                                info["count"] += 1
                                info["disputes"] += int(row["disputed"])
                                if not row["disputed"]:
                                    info["last_verified"] = max(
                                        info["last_verified"] or "", row["at"]
                                    )
                        info["validation"] = (
                            "Disputed" if info["disputes"] else "Checksum verified"
                        )
                    except ValueError:
                        info.update(
                            count=None, validation="Verify permissions and integrity"
                        )
            return result

    @staticmethod
    def read(db, dataset, start, end, revision=None, *, book=None, require_trading_terms=True):
        result = (
            legacy_rows(db, book, dataset, start, end, require_trading_terms=require_trading_terms)
            if db is not None and book
            else {}
        )
        if db is None or revision == 0:
            return result
        for row in db.execute(
            """SELECT * FROM historical_events WHERE dataset=? AND day BETWEEN ? AND ?
             AND (? IS NULL OR revision<=?) ORDER BY revision""",
            (
                dataset.key,
                start.astimezone(IST).date().isoformat(),
                end.astimezone(IST).date().isoformat(),
                revision,
                revision,
            ),
        ):
            event = audit_event(row)
            for value in event["changes"]:
                bar = PriceBar.model_validate(value["bar"])
                if start <= bar.start < end:
                    result[bar.start] = {
                        "bar": bar,
                        "revision": row[0],
                        "disputed": value["disputed"],
                        "origin": value["origin"],
                        "at": event["at"],
                        "reason": event["reason"],
                        "version": event["reference"],
                    }
        return result

    @staticmethod
    def receipt(db, dataset, start, version, token, signature, counts):
        # A receipt and its observations share one transaction, including when
        # every submitted row was a duplicate. No uploaded contents are saved.
        day = start.astimezone(IST).date().isoformat()
        revision = db.execute(
            "SELECT coalesce(max(revision),0)+1 FROM historical_events"
        ).fetchone()[0]
        event = {
            "reference": version,
            "at": now(),
            "reason": "CSV receipt",
            "changes": [],
            "receipt": dict(confirmation=token, signature=signature, **counts),
        }
        db.execute(
            "INSERT INTO historical_events VALUES(?,?,?,?,?)",
            (
                revision,
                dataset.key,
                day,
                encode(event),
                fingerprint(encode([revision, dataset.key, day, event])),
            ),
        )

    def write(
        self, db, values, version, reason, *, confirm=False, correction=False, book=None
    ):
        """Classify under the same snapshot used for confirmation."""
        counts = {"accepted": 0, "duplicates": 0, "conflicts": 0}
        groups = defaultdict(list)
        for dataset, bar, origin in values:
            groups[dataset, bar.start.date()].append((bar, origin))
        decisions = []
        changes = []
        for (dataset, day), entries in groups.items():
            permit(dataset, "retain", "backup", "use")
            start = datetime.combine(day, datetime.min.time(), IST)
            previous = self.read(
                db, dataset, start, start + timedelta(days=1), book=book
            )
            batch = []
            for bar, origin in entries:
                old = previous.get(bar.start)
                duplicate = old and bar.already_recorded(old["bar"])
                if duplicate and not (correction and old["disputed"]):
                    counts["duplicates"] += 1
                    continue
                merged = (
                    bar.reconcile(old["bar"])
                    if old and not old["disputed"] and not correction
                    else None
                )
                disputed = bool(old and not correction and not merged)
                if merged:
                    bar = merged
                counts["conflicts" if disputed else "accepted"] += 1
                if disputed:
                    decisions.append(
                        {
                            "instrument": dataset.instrument,
                            "prior": old["bar"].model_dump(mode="json"),
                            "incoming": bar.model_dump(mode="json"),
                        }
                    )
                previous[bar.start] = {"bar": bar, "disputed": disputed}
                batch.append(
                    {
                        "bar": bar.model_dump(mode="json"),
                        "origin": origin,
                        "disputed": disputed,
                    }
                )
            if batch:
                changes.append((dataset.key, day.isoformat(), batch))
        latest = (
            db.execute(
                "SELECT coalesce(max(revision),0) FROM historical_events"
            ).fetchone()[0]
            if db is not None
            else 0
        )
        token = fingerprint(encode([latest, version, reason, changes, counts]))
        if confirm:
            for key, day, batch in changes:
                latest += 1
                event = {
                    "reference": version,
                    "at": now(),
                    "reason": reason,
                    "changes": batch,
                }
                payload = encode(event)
                space(self.path, len(payload) * 3)
                db.execute(
                    "INSERT INTO historical_events VALUES(?,?,?,?,?)",
                    (
                        latest,
                        key,
                        day,
                        payload,
                        fingerprint(encode([latest, key, day, event])),
                    ),
                )
        return dict(**counts, comparison=decisions[:30], token=token, revision=latest)


@lru_cache(maxsize=2048)
def combine(bars, rule=RULE):
    if not bars or any(a.end != b.start for a, b in itertools.pairwise(bars)):
        raise Conflict("Missing input for calculated candle.")
    return PriceBar(
        start=bars[0].start,
        end=bars[-1].end,
        open=bars[0].open,
        high=max(b.high for b in bars),
        low=min(b.low for b in bars),
        close=bars[-1].close,
        volume=sum(b.volume for b in bars)
        if all(b.volume is not None for b in bars)
        else None,
        interest=next(
            (b.interest for b in reversed(bars) if b.interest is not None), None
        ),
    )


def schedule(book, key, period):
    """Anchor to the actual opening even for a request partway through a day."""
    day = period.start.astimezone(IST).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    while day < period.end:
        stop = day + timedelta(days=1)
        listings = [
            r for r in book.listings if r.id == key and r.start < stop and r.end > day
        ]
        if not listings:
            raise Conflict(f"Check listing dates for {key} on {day.date()}.")
        first = listings[0]
        rows = [
            s
            for s in book.sessions
            if s.exchange == first.exchange
            and s.segment == first.segment
            and s.instrument in (None, key)
            and s.start < stop
            and s.end > day
        ]
        if not any(
            not s.instrument
            and (s.continuous or s.phase == "Holiday")
            and s.known <= s.start
            for s in rows
        ):
            raise Conflict(f"Calendar unknown for {day.date()}.")
        cuts = {day, stop}
        for r in [*rows, *listings]:
            cuts.update(
                t
                for t in (r.start, r.end, getattr(r, "cutoff", None))
                if t and day < t < stop
            )
        spans = []
        exclusions = []
        for a, b in zip(sorted(cuts), sorted(cuts)[1:]):
            active = [s for s in rows if s.contains(a)]
            if any(s.known > a for s in active):
                raise Conflict(f"Verify calendar as of {a}.")
            closed = next((s.phase for s in active if not s.continuous), None)
            if not closed and not any(
                s.continuous and not s.instrument for s in active
            ):
                continue
            if not closed:
                item = book.listing(key, a)
                if item.status in ("Unknown", "Pending"):
                    raise Conflict("Check historical listing status.")
                if not item.active(a):
                    closed = (
                        item.status
                        if item.status != "Active"
                        else "Outside trading life"
                    )
            if closed:
                exclusions.append({"start": a, "end": b, "reason": closed})
            else:
                spans.append((a, b))
        yield spans, exclusions
        day = stop


def slots(spans, interval):
    if interval == "1d":
        if spans:
            yield spans[0][0], spans[-1][1]
        return
    step = timedelta(minutes=MINUTES[interval])
    for a, b in spans:
        while a < b:
            stop = min(b, a + step)
            yield a, stop
            a = stop


def legacy_rows(
    db, book, dataset, start, end, *, windows=None, listing=None, require_trading_terms=True
):
    """Only a verified, effective-dated release may attribute a pre-archive key."""
    from core.research.models.dataset import (
        DatasetAcquisitionStreamIdentity,
        PriceAdjustmentBasis,
    )
    from core.runtime.dataset_context import DatasetContext

    matches = [
        m
        for m in book.legacy
        if m.instrument == dataset.instrument
        and m.source == dataset.source
        and m.interval == dataset.interval
        and m.basis == dataset.basis
        and m.start < end
        and m.end > start
        and m.known <= book.verified
    ]
    if not matches:
        return {}
    if windows is None:
        windows = {
            a: b
            for spans, _ in schedule(book, dataset.instrument, Period(start=start, end=end))
            for a, b in slots(spans, dataset.interval)
            if start <= a < end
        }
    rows = {}
    for m in matches:
        if m.binding:
            identity = DatasetAcquisitionStreamIdentity(
                instrument_id=m.instrument,
                provider=m.source,
                binding_id=m.binding,
                timeframe=m.interval,
                timezone=m.timezone,
                price_adjustment_basis=PriceAdjustmentBasis(m.basis.upper()),
            )
            key = SQLiteCandleStore._acquisition_stream_key(identity.stream_id)
        else:
            key = SQLiteCandleStore._dataset_key(
                DatasetContext(m.symbol, m.interval, m.timezone)
            )
        for raw in db.execute("SELECT * FROM candles WHERE dataset_key=?", (key,)):
            at = datetime.fromisoformat(raw[1])
            if at.tzinfo is None:
                raise Conflict("Verify the original historical timestamp offset.")
            at = at.astimezone(IST)
            if not m.contains(at) or not start <= at < end:
                continue
            if listing is not None and at not in windows:
                continue
            if at not in windows or windows[at] > m.end or at in rows:
                raise Conflict("Verify legacy timestamp and session alignment.")
            item = listing or book.listing(m.instrument, at)
            if item.symbol != m.symbol:
                raise Conflict("Legacy listing has changed.")
            bar = PriceBar(
                start=at,
                end=windows[at],
                open=raw[2],
                high=raw[3],
                low=raw[4],
                close=raw[5],
                volume=raw[6],
            )
            if require_trading_terms:
                bar.check(item, dataset)
            else:
                bar.check_candle()
            rows[at] = {
                "bar": bar,
                "revision": 0,
                "disputed": False,
                "origin": {
                    "source": m.source,
                    "binding": m.binding,
                    "legacy": fingerprint(key),
                },
            }
    return rows
