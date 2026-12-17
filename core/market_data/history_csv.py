"""No filenames reach the filesystem. Confirm the same interpretation and snapshot."""

import csv
import io
import re
from datetime import datetime, timedelta
from typing import Literal

from pydantic import Field, ValidationError

from core.market_data.archive import (
    Dataset,
    PriceBar,
    audit_event,
    permit,
    schedule,
    slots,
)
from core.market_data.history_plan import inspect
from core.market_data.reference import IST, Period, Record, Text
from core.research.activities import Conflict, encode, fingerprint

FIELDS = [
    "instrument",
    "source",
    "interval",
    "basis",
    "timestamp",
    "boundary",
    "unit",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "interest",
    "settlement",
    "revision",
    "origin",
    "coverage",
]
TEMPLATE = ",".join(FIELDS) + "\r\n"


class Upload(Record):
    name: Text
    content: str = Field(max_length=2_000_000)


class Import(Period):
    dataset: Dataset
    files: tuple[Upload, ...] = Field(min_length=1, max_length=8)
    columns: dict[str, Text] = Field(default_factory=dict)
    zone: Literal["IST", "UTC", "offset"]
    boundary: Literal["open", "close"]
    unit: Literal["INR"]
    correction: Text | None = None
    confirmation: Text | None = None


def parse_time(value, zone):
    if not re.fullmatch(
        r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d(:\d\d)?(Z|[+-]\d\d:\d\d)?", value
    ):
        raise Conflict("Use an ISO date and time.")
    dt = datetime.fromisoformat(value)
    if zone != "offset":
        offset = "+05:30" if zone == "IST" else "+00:00"
        expected = datetime.fromisoformat(value[:16] + offset).tzinfo
        if dt.tzinfo and dt.utcoffset() != expected.utcoffset(dt):
            raise Conflict("Time zone mismatch.")
        dt = dt.replace(tzinfo=expected)
    if not dt.tzinfo:
        raise Conflict("Include the UTC offset.")
    return dt.astimezone(IST)


def exchange(market, archive, request):
    book, version = market.current()
    if not book:
        raise Conflict("Verify reference records first.")
    d = request.dataset
    permit(d, "import", "use", "backup", "retain")
    if sum(len(f.content.encode()) for f in request.files) > 2_000_000:
        raise Conflict("Use at most 2 MB per batch.")
    if request.end - request.start > timedelta(days=366):
        raise Conflict("Import up to one year at a time.")
    schedule_map = {
        (a if request.boundary == "open" else b): (a, b)
        for spans, _ in schedule(book, d.instrument, request)
        for a, b in slots(spans, d.interval)
        if request.start <= a < request.end
    }
    valid = []
    rejected = []
    for file in request.files:
        if not file.name.lower().endswith(".csv") or "\x00" in file.content:
            raise Conflict("Use UTF-8 CSV files.")
        file_id = fingerprint(file.content)
        rows = csv.reader(io.StringIO(file.content.lstrip("\ufeff")), strict=True)
        try:
            header = next(rows, [])
            columns = [request.columns.get(k, k) for k in FIELDS]
            if (
                not header
                or len(header) != len(set(header))
                or len(set(columns)) != len(columns)
                or not set(request.columns) <= set(FIELDS)
            ):
                raise Conflict("Check unique columns.")
            if any(
                request.columns.get(k, k) not in header
                for k in ("timestamp", "open", "high", "low", "close")
            ):
                raise Conflict("Map timestamp and all four price columns.")
            for values in rows:
                try:
                    if len(values) != len(header):
                        raise Conflict("Unexpected number of columns.")
                    data = dict(zip(header, values))
                    row = {k: data.get(v, "").strip() for k, v in zip(FIELDS, columns)}
                    for key, value in dict(
                        **d.model_dump(), unit=request.unit, boundary=request.boundary
                    ).items():
                        if row[key] and row[key] != value:
                            raise Conflict(f"Check {key} against import settings.")
                    at = parse_time(row["timestamp"], request.zone)
                    if at not in schedule_map:
                        raise Conflict(
                            "Outside eligible session or off interval boundary."
                        )
                    a, b = schedule_map[at]
                    bar = PriceBar(
                        start=a, end=b, **{k: row[k] or None for k in FIELDS[7:14]}
                    )
                    bar.check(book.listing(d.instrument, a), d)
                    if any(len(row[k]) > 180 for k in ("origin", "revision")):
                        raise Conflict("Check provenance length.")
                    if row["origin"] and row["origin"] != d.source:
                        raise Conflict(
                            "Original source differs from the authorized source."
                        )
                    origin = {
                        "file": file_id,
                        "line": rows.line_num,
                        "source": row["origin"] or d.source,
                        "revision": row["revision"],
                    }
                    valid.append((d, bar, origin))
                except (ValueError, OverflowError) as exc:
                    message = (
                        str(exc)
                        if isinstance(exc, Conflict)
                        else "Invalid price, volume, interest or time."
                    )
                    if isinstance(exc, ValidationError):
                        message = f"Check {exc.errors()[0]['loc'][0]}."
                    rejected.append(
                        {"file": file.name, "row": rows.line_num, "reason": message}
                    )
        except csv.Error:
            raise Conflict("Malformed CSV. Check quoting and field sizes.") from None
    if request.correction and (len(valid) != 1 or rejected):
        raise Conflict("Verify one disputed observation at a time.")
    signature = fingerprint(
        encode(request.model_dump(mode="json", exclude={"confirmation"}))
    )
    with archive.connection(bool(request.confirmation)) as db:
        if request.confirmation:
            for row in db.execute(
                "SELECT * FROM historical_events WHERE dataset=? AND day=? ORDER BY revision DESC",
                (d.key, request.start.astimezone(IST).date().isoformat()),
            ):
                receipt = audit_event(row).get("receipt")
                if receipt and receipt["confirmation"] == request.confirmation:
                    if receipt["signature"] != signature:
                        raise Conflict("The confirmation belongs to another import.")
                    return dict(**receipt, confirmed=True, replayed=True)
        if request.correction:
            _, bar, _ = valid[0]
            prior = archive.read(db, d, bar.start, bar.end).get(bar.start)
            if not prior or not prior["disputed"]:
                raise Conflict("First record and verify the disagreement.")
            candidates = (
                PriceBar.model_validate(change["bar"])
                for row in db.execute(
                    "SELECT * FROM historical_events WHERE dataset=? AND day=?",
                    (d.key, bar.start.date().isoformat()),
                )
                for change in audit_event(row)["changes"]
            )
            legacy = archive.read(db, d, bar.start, bar.end, 0, book=book).get(
                bar.start
            )
            if bar not in candidates and not (legacy and bar == legacy["bar"]):
                raise Conflict(
                    "Choose a recorded observation after verifying the dispute."
                )
        report = archive.write(
            db,
            valid,
            version,
            request.correction or "CSV",
            confirm=bool(request.confirmation),
            correction=bool(request.correction),
            book=book,
        )
        token = fingerprint(
            encode(
                [
                    request.model_dump(mode="json", exclude={"confirmation"}),
                    report["token"],
                ]
            )
        )
        if request.confirmation and token != request.confirmation:
            raise Conflict("Inputs or stored history changed. Preview again.")
        previous = archive.read(db, d, request.start, request.end, book=book)
        if not request.confirmation:
            for _, bar, origin in valid:
                old = previous.get(bar.start)
                if old and bar.already_recorded(old["bar"]) and not request.correction:
                    continue
                disputed = bool(
                    old
                    and (old["disputed"] or bar.reconcile(old["bar"]) is None)
                    and not request.correction
                )
                if old and not disputed and not request.correction:
                    bar = bar.reconcile(old["bar"])
                previous[bar.start] = {"bar": bar, "revision": 0, "disputed": disputed}
        result = inspect(archive, db, book, d, request, preview={d: previous})
        result.pop("bars")
        if request.confirmation:
            counts = {
                k: report[k]
                for k in ("accepted", "duplicates", "conflicts", "revision")
            }
            archive.receipt(
                db,
                d,
                request.start,
                version,
                token,
                signature,
                dict(**counts, rejected=len(rejected)),
            )
        return dict(
            **report,
            confirmation=token,
            confirmed=bool(request.confirmation),
            rejected=len(rejected),
            errors=rejected[:100],
            sample=[b for _, b, _ in valid[:5]],
            coverage=result,
        )


def export_csv(archive, book, dataset, period):
    permit(dataset, "use", "export")
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(FIELDS)
    with archive.connection() as db:
        result = inspect(archive, db, book, dataset, period)
        records = archive.read(db, dataset, period.start, period.end, book=book)
        for value in result["bars"]:
            bar = value["bar"]
            record = records.get(bar.start)
            if value["kind"].startswith("Calculated") or not record:
                continue
            origin = record["origin"].get("source", dataset.source)
            row = [
                dataset.instrument,
                dataset.source,
                dataset.interval,
                dataset.basis,
                bar.start.isoformat(),
                "open",
                "INR",
                *[getattr(bar, k) for k in FIELDS[7:14]],
                record["revision"],
                origin,
                result["status"],
            ]
            if any(
                isinstance(v, str)
                and (
                    v.lstrip().startswith(("=", "+", "-", "@"))
                    or any(ord(c) < 32 for c in v)
                )
                for v in row
            ):
                raise Conflict("Unsafe text cannot be exported to CSV.")
            writer.writerow(row)
    return output.getvalue()
