"""Append-only private records in the existing backed-up research database."""

import json
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

from pydantic import Field, model_validator

from core.market_data.reference import IST, Catalogue, Record, Text
from core.market_data.selection import Selection, inspect_selection
from core.research.activities import Conflict, encode, fingerprint, now

SCHEMA = """
CREATE TABLE IF NOT EXISTS market_versions(
  key TEXT NOT NULL, revision INTEGER NOT NULL, at TEXT NOT NULL,
  body TEXT NOT NULL, digest TEXT NOT NULL, PRIMARY KEY(key,revision)
);
"""


class Save(Record):
    key: UUID
    version: int = Field(ge=0)
    name: Text
    members: tuple[Text, ...] = ()
    selection: Selection | None = None
    deleted: bool = False

    @model_validator(mode="after")
    def identity(self):
        if bool(self.members) == bool(self.selection) or len(self.members) != len(
            set(self.members)
        ):
            raise ValueError("Choose a selection or distinct group members.")
        return self


def read(db, key, revision=None):
    row = db.execute(
        "SELECT revision,body,digest FROM market_versions WHERE key=? AND (? IS NULL OR revision=?) ORDER BY revision DESC LIMIT 1",
        (key, revision, revision),
    ).fetchone()
    if not row:
        return None
    version, raw, digest = row
    if fingerprint(encode([key, version, raw])) != digest:
        raise Conflict("Market record verification failed.")
    return dict(json.loads(raw), revision=version)


def append(db, key, version, body):
    raw = encode(body)
    db.execute(
        "INSERT INTO market_versions VALUES(?,?,?,?,?)",
        (key, version, now(), raw, fingerprint(encode([key, version, raw]))),
    )


def verify_market(db):
    if not db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='market_versions'"
    ).fetchone():
        return
    versions = {}
    for key, v in db.execute(
        "SELECT key,revision FROM market_versions ORDER BY key,revision"
    ):
        if v != versions.get(key, 0) + 1:
            raise ValueError("Missing market revision.")
        versions[key] = v
        record = read(db, key, v)
        if key == "catalogue":
            Catalogue.model_validate(record["catalogue"])
        elif key.startswith("paper:"):
            if v != 1 or not read(db, "catalogue", record["market"]["version"]):
                raise ValueError("Missing Paper Trading reference.")
        elif key != "checks":
            saved = Save.model_validate(record["request"])
            if (
                str(saved.key) != key
                or saved.version != v - 1
                or not read(db, "catalogue", record["catalogue"])
            ):
                raise ValueError("Invalid saved selection.")
            if saved.selection and saved.selection.group:
                if not read(db, saved.selection.group, saved.selection.revision):
                    raise ValueError("Missing group revision.")


def group_members(db, choice):
    if not choice.group:
        return ()
    group = read(db, choice.group, choice.revision)
    if (
        not group
        or not group.get("request", {}).get("members")
        or group["request"]["deleted"]
    ):
        raise Conflict("Group revision unavailable.")
    return group["request"]["members"]


class MarketStore:
    def __init__(self, activities):
        self.activities = activities
        with activities.connection(True) as db:
            db.execute(SCHEMA)

    def update(self, path):
        # Only the server may supply a complete, pre-verified reference release.
        try:
            book = Catalogue.model_validate_json(Path(path).read_bytes())
            if book.verified > datetime.now(timezone.utc):
                raise ValueError("Future verification.")
            reference_digest = fingerprint(encode(book.model_dump(mode="json")))
            with self.activities.connection(True) as db:
                previous = read(db, "catalogue")
                version = previous["revision"] if previous else 0
                if previous and (
                    previous.get("reference_digest") == reference_digest
                    or Catalogue.model_validate(previous["catalogue"]) == book
                ):
                    state = "Verified unchanged"
                else:
                    if previous:
                        old = Catalogue.model_validate(previous["catalogue"])
                        if book.verified <= old.verified:
                            raise ValueError("Stale update.")
                        book = retain_instrument_master(book, old)
                        for attr in (
                            "listings",
                            "bindings",
                            "membership",
                            "sessions",
                            "coverage",
                            "prices",
                            "actions",
                            "legacy",
                        ):
                            values = set(getattr(book, attr))
                            for r in getattr(old, attr):
                                if attr == "sessions" and r not in values:
                                    # The previous release remains addressable. Accept a verified
                                    # correction only for the same dated schedule, never omission.
                                    if any(
                                        (
                                            s.exchange,
                                            s.segment,
                                            s.instrument,
                                            s.start.astimezone(IST).date(),
                                        )
                                        == (
                                            r.exchange,
                                            r.segment,
                                            r.instrument,
                                            r.start.astimezone(IST).date(),
                                        )
                                        and (
                                            s.phase == r.phase
                                            or s.continuous
                                            and r.continuous
                                            or {s.phase, r.phase}
                                            <= {
                                                "Holiday",
                                                "Regular",
                                                "Special",
                                                "Muhurat",
                                            }
                                        )
                                        and s.known >= r.known
                                        for s in values
                                    ):
                                        continue
                                if r not in values and not retained(r, values):
                                    raise ValueError("Incomplete update.")
                    append(db, "catalogue", version + 1, dict(
                        catalogue=book.model_dump(mode="json"),
                        reference_digest=reference_digest,
                    ))
                    state = "Updated"
                check(db, state)
        except (ValueError, OSError):
            with self.activities.connection(True) as db:
                check(db, "Update failed. Verify source, units and coverage.")
            return False
        return True

    def current(self, version=None):
        with self.activities.connection() as db:
            row = read(db, "catalogue", version)
            if not row:
                if version or read(db, "checks"):
                    raise Conflict("Verified market reference unavailable.")
                return None, 0
            return Catalogue.model_validate(row["catalogue"]), row["revision"]

    def records(self):
        with self.activities.connection() as db:
            rows = [
                read(db, k, v)
                for k, v in db.execute(
                    """SELECT key,revision FROM market_versions
                       WHERE key NOT IN ('catalogue','checks') AND key NOT LIKE 'paper:%'
                       ORDER BY at DESC, rowid DESC"""
                )
            ]
            return rows, read(db, "checks")

    def save(self, request):
        key = str(request.key)
        with self.activities.connection(True) as db:
            existing = read(db, key)
            fields = request.model_dump(mode="json")
            if existing and fields == existing["request"]:
                return existing
            if request.version != (existing["revision"] if existing else 0):
                raise Conflict(
                    "Changed elsewhere. Keep your edits or reload the latest revision."
                )
            if existing and (
                existing["request"]["deleted"]
                or bool(request.members) != bool(existing["request"]["members"])
            ):
                raise Conflict("This record is deleted or has another purpose.")
            if request.deleted and not existing:
                raise Conflict("No record to delete.")
            release = read(db, "catalogue")
            if not release:
                raise Conflict("Load verified market records before saving.")
            book = Catalogue.model_validate(release["catalogue"])
            ids = {r.id for r in book.listings}
            choice = request.selection
            needed = set(request.members)
            preview = None
            problem = None
            if choice:
                needed.update(
                    [choice.signal, choice.execution or choice.rule.underlying]
                )
                members = group_members(db, choice)
                if members and choice.signal not in members:
                    raise Conflict("Signal is outside the selected group.")
                try:
                    preview = inspect_selection(
                        book, choice, datetime.now(timezone.utc)
                    )
                    preview["group_members"] = list(members)
                except ValueError as exc:
                    # Save intent without claiming current eligibility.
                    problem = str(exc)
            if needed - ids:
                raise Conflict("Unknown instrument. Refresh the catalogue.")
            append(
                db,
                key,
                request.version + 1,
                dict(
                    request=fields,
                    catalogue=release["revision"],
                    preview=preview,
                    restriction=problem,
                    saved=now(),
                ),
            )
            return read(db, key)


def retain_instrument_master(book, old):
    from core.market_data.instrument_publication import SOURCE

    result = {}
    for field in ("listings", "bindings"):
        incoming = list(getattr(book, field))
        existing = getattr(old, field)
        discovered = [record for record in existing if record.source == SOURCE]
        if not discovered:
            continue
        key = (
            (lambda r: r.id) if field == "listings"
            else (lambda r: (r.instrument, r.provider))
        )
        for record in discovered:
            for index, row in enumerate(incoming):
                if key(row) != key(record) or row.end <= record.start or row.start >= record.end:
                    continue
                if row == record:
                    break
                prefix = row.model_copy(update={"end": record.start})
                if row.start < record.start and prefix in existing:
                    incoming[index] = prefix
                    continue
                raise ValueError("Dated reference conflicts with a verified instrument update.")
            else:
                if field == "listings" and any(
                    row.id != record.id and row.exchange == record.exchange
                    and row.start < record.end and record.start < row.end
                    and (row.symbol == record.symbol or (row.isin and row.isin == record.isin))
                    for row in incoming
                ):
                    raise ValueError("Dated reference assigns a different identity to a current listing.")
                incoming.append(record)
        result[field] = incoming
    return Catalogue.model_validate(book.model_dump() | result) if result else book


def retained(old, rows):
    # Allow closure of an open interval when a new effective revision arrives.
    if not hasattr(old, "end"):
        return False
    for r in rows:
        if r.end >= old.end or r != old.model_copy(update={"end": r.end}):
            continue
        if hasattr(r, "id") and hasattr(r, "symbol"):
            return any(n.id == r.id and n.start == r.end for n in rows)
        return True
    return False


def check(db, state):
    previous = read(db, "checks")
    append(
        db,
        "checks",
        previous["revision"] + 1 if previous else 1,
        dict(state=state, checked=now()),
    )
