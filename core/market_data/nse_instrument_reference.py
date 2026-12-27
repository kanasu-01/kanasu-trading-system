"""Verify cash equity identity against the manually supplied NSE security file."""

import csv
from collections import Counter, defaultdict
from datetime import timedelta
from gzip import GzipFile
from hashlib import sha256
from io import BytesIO, StringIO
from pathlib import Path
import re
from zlib import error as DeflateError

from core.market_data.reference import IST
from core.research.activities import Conflict

ROOT = Path(r"E:\KANASU\DATA\NseData\InstrumentMaster")
LIMIT = 32 * 1024 * 1024
SERIES = frozenset({"EQ", "BE", "BZ", "SM", "ST", "SZ"})
COLUMNS = (
    "TckrSymb", "SctySrs", "FinInstrmId", "FinInstrmNm", "ISIN",
    "SctyTpFlg", "DelFlg", "ElgbltyNrmlMkt",
)
CASH = frozenset({"NSE", "NSE_CM"})


def sessions(book, at):
    return sorted(
        (
            s for s in (book.sessions if book else ())
            if s.exchange == "NSE" and s.segment == "EQ"
            and s.instrument is None and s.known <= at
            and (s.continuous or s.phase == "Holiday")
        ),
        key=lambda s: s.start,
    )


def report_path(root, day):
    return root / f"{day:%Y}" / f"{day:%m}" / f"NSE_CM_security_{day:%d%m%Y}.csv.gz"


def report_selection(root, calendar, at):
    today = at.astimezone(IST).date()
    regular = [s for s in calendar if s.phase == "Regular"]
    completed = [s.start.astimezone(IST).date() for s in regular if s.end <= at]
    if not completed:
        raise Conflict("Load a verified NSE cash-market calendar covering the last regular session.")
    required = max(completed)
    known = {s.start.astimezone(IST).date() for s in calendar}
    for offset in range(1, (today - required).days + 1):
        day = required + timedelta(days=offset)
        if day.weekday() < 5 and day not in known:
            raise Conflict("Update the verified NSE cash-market calendar through today.")
    if any(s.start.astimezone(IST).date() == today for s in regular):
        current = report_path(root, today)
        if current.is_file():
            return today, current, required
    return required, report_path(root, required), required


def read_report(path):
    try:
        with path.open("rb") as file:
            raw = file.read(LIMIT + 1)
        if len(raw) > LIMIT:
            raise ValueError("Size limit")
        with GzipFile(fileobj=BytesIO(raw)) as file:
            body = file.read(LIMIT + 1)
        if len(body) > LIMIT:
            raise ValueError("Size limit")
        reader = csv.reader(StringIO(body.decode("utf-8-sig"), newline=""), strict=True)
        header = next(reader, [])
        if len(header) != len(set(header)) or not set(COLUMNS) <= set(header):
            raise ValueError("Missing or duplicate columns")
        columns = [header.index(name) for name in COLUMNS]
        rows = defaultdict(list)
        for row in reader:
            if len(row) != len(header):
                raise ValueError("Unexpected row width")
            symbol, series, *details = (row[i].strip() for i in columns)
            if series in SERIES:
                rows[f"{symbol}-{series}"].append(details)
        if not rows:
            raise ValueError("Missing cash equity series")
    except FileNotFoundError as exc:
        raise Conflict(f"Save the NSE report at {path} and try again.") from exc
    except (OSError, EOFError, UnicodeError, ValueError, csv.Error, DeflateError) as exc:
        raise Conflict(f"The NSE report {path.name} is invalid or incomplete. Check the original download.") from exc
    return rows, sha256(raw).hexdigest()


def valid_isin(value):
    if not re.fullmatch(r"IN[A-Z0-9]{9}[0-9]", value):
        return False
    digits = "".join(str(int(char, 36)) for char in value)
    return sum(
        sum(map(int, str(int(digit) * (1 + index % 2))))
        for index, digit in enumerate(reversed(digits))
    ) % 10 == 0


def pairs(broker, exchange, previous=None):
    rows = defaultdict(list)
    tokens = Counter()
    for row in broker:
        if row["exch_seg"].upper() in CASH:
            tokens[row["token"]] += 1
            if row["symbol"].rpartition("-")[2] in SERIES:
                rows[row["symbol"]].append(row)
    active = {
        key: [row for row in records if row[4:] == ["N", "1"]]
        for key, records in exchange.items()
    }
    exchange_keys = {key for key, records in active.items() if records}
    common = rows.keys() & exchange_keys
    sizes = len(rows), len(exchange_keys)
    main_broker = {key for key in rows if key.endswith("-EQ")}
    main_exchange = {key for key in exchange_keys if key.endswith("-EQ")}
    # Both independent sources should cover substantially the same current listings.
    if (
        not common
        or len(main_broker & main_exchange) * 5 < max(len(main_broker), len(main_exchange)) * 4
        or previous and any(a * 5 < b * 4 for a, b in zip(sizes, previous))
    ):
        raise Conflict("Instrument coverage is unexpectedly incomplete. Check both source files.")
    isins = Counter(
        row[2] for records in active.values() for row in records if valid_isin(row[2])
    )
    accepted, unresolved = {}, {}
    excluded = 0
    for key in sorted(rows.keys() | exchange_keys):
        broker_rows = rows[key]
        exchange_rows = active.get(key, [])
        if not broker_rows or not exchange_rows:
            unresolved[key] = (
                "No Angel One counterpart." if not broker_rows
                else "NSE listing is ineligible or missing."
            )
            continue
        if len(broker_rows) != 1 or len(exchange_rows) != 1:
            unresolved[key] = "Duplicate symbol or series."
            continue
        row = broker_rows[0]
        exchange_id, name, isin, flag, _, _ = exchange_rows[0]
        if (
            isin.startswith("DUMMY") or flag in {"1", "2", "3"}
            or flag == "4" and isin.startswith("INF") and valid_isin(isin)
        ):
            excluded += 1
            continue
        symbol = key.rpartition("-")[0]
        token = row["token"]
        if not re.fullmatch(r"[1-9][0-9]*", token) or tokens[token] != 1:
            unresolved[key] = "Invalid or duplicate Angel One token."
        elif flag != "0" or not valid_isin(isin) or not isin.startswith("INE") or isin[7:9] != "01":
            unresolved[key] = "Ordinary share class or ISIN could not be verified."
        elif isins[isin] != 1:
            unresolved[key] = "ISIN is shared by multiple applicable NSE listings."
        elif row["instrumenttype"] not in {"", "EQ"} or row["name"] != symbol:
            unresolved[key] = "Angel One name or instrument type conflicts with the NSE listing."
        elif token != exchange_id:
            unresolved[key] = "Angel One token and NSE instrument ID differ."
        elif not name or len(name) > 180 or len(symbol) > 180 or len(token) > 180:
            unresolved[key] = "Invalid instrument identity fields."
        else:
            accepted[key] = (symbol, name, isin, exchange_id, token)
    if not accepted:
        raise Conflict("No ordinary NSE equity matches could be verified. Check both source files.")
    return accepted, unresolved, excluded, sizes
