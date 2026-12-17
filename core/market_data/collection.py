"""Resolve owner-authorized daily selections against dated exchange records."""

from datetime import date, datetime, timedelta
from typing import Literal

from pydantic import Field, model_validator

from core.market_data.archive import schedule, slots
from core.market_data.historical_coverage import TimeRange
from core.market_data.market_store import group_members
from core.market_data.reference import IST, Index, Interval, Period, Record, Rule, Text
from core.research.activities import Conflict, encode, fingerprint

DAY = timedelta(days=1)


class Contracts(Record):
    rule: Rule
    neighbours: int = Field(0, ge=0, le=20)
    both: bool = False
    limit: int = Field(20, ge=1, le=100)

    @model_validator(mode="after")
    def check(self):
        if (
            self.rule.money != "ATM"
            or self.rule.kind == "Future"
            and (self.neighbours or self.both)
        ):
            raise ValueError("Use a future or a range around ATM.")
        return self


class Collection(Record):
    first: date
    delay: int = Field(30, ge=0, le=720)
    intervals: tuple[Interval, ...] = Field(("1m", "1d"), min_length=1, max_length=8)
    instruments: tuple[Text, ...] = Field((), max_length=100)
    group: Text | None = None
    revision: int | None = Field(None, ge=1)
    index: Index | None = None
    contracts: Contracts | None = None

    @model_validator(mode="after")
    def check(self):
        if not any((self.instruments, self.group, self.index, self.contracts)) or bool(
            self.group
        ) != bool(self.revision):
            raise ValueError("Select instruments, dated group, index or contracts.")
        if len(set(self.intervals)) != len(self.intervals):
            raise ValueError("Duplicate timeframe.")
        return self


class Change(Record):
    version: int = Field(ge=0)
    action: Literal[
        "preview", "save", "enable", "suspend", "disable", "resume", "collect"
    ]
    plan: Collection | None = None
    token: Text | None = None


def calendar(day):
    start = datetime.combine(day, datetime.min.time(), IST)
    return Period(start=start, end=start + DAY)


def contracts(book, selection, day, at, warnings):
    rule = selection.rule
    keys = {}
    spans, _ = next(schedule(book, rule.underlying, day))
    for a, b in spans:
        times = [a]
        if rule.kind == "Option":
            times = sorted(
                {
                    p.known
                    for p in book.prices
                    if p.instrument == rule.underlying
                    and a <= p.at <= p.known < b
                    and p.known <= at
                }
            )
            # A few spot samples, in particular a closing sample, do not
            # establish continuous intraday strike coverage.
            if (
                not times
                or times[0] > a
                or any(
                    y - x > timedelta(minutes=1)
                    for x, y in zip(times, [*times[1:], min(at, b)])
                )
            ):
                warnings.add(
                    "Intraday ATM coverage uncertain. Verify dated underlying prices."
                )
        for t in times:
            for side in ("Call", "Put") if selection.both else (rule.side,):
                for offset in range(selection.neighbours + 1):
                    for money in ("ITM", "OTM") if offset else ("ATM",):
                        try:
                            item, spot = book.resolve(
                                rule.model_copy(
                                    update={
                                        "side": side,
                                        "money": money,
                                        "steps": offset,
                                    }
                                ),
                                t,
                            )
                        except ValueError:
                            warnings.add(
                                "Requested contract or listed strike unavailable."
                            )
                            continue
                        if len(keys) >= selection.limit and item.id not in keys:
                            warnings.add("Contract limit reached. Range incomplete.")
                            continue
                        keys.setdefault(
                            item.id,
                            {
                                "strike": str(item.strike) if item.strike else None,
                                "expiry": str(item.expiry),
                                "side": side,
                                "spot": str(spot.price) if spot else None,
                                "at": t.isoformat(),
                                "money": money,
                            },
                        )
    return keys


def resolve(db, book, config, day, at):
    keys = dict.fromkeys((*config.instruments, *group_members(db, config)))
    warnings = set()
    if config.index:
        try:
            for state in book.universe(config.index, TimeRange(day.start, day.end)):
                keys.update(dict.fromkeys(state.snapshot.members))
        except ValueError:
            warnings.add("Verify dated index membership.")
    details = {}
    if config.contracts:
        try:
            details = contracts(book, config.contracts, day, at, warnings)
            keys.update(details)
        except ValueError:
            warnings.add("Check derivative trading session and underlying.")
    windows = {}
    for key in keys:
        try:
            spans, _excluded = next(schedule(book, key, day))
            if not spans:
                continue
            start, end = spans[0][0], spans[-1][1]
            item = book.listing(key, start)
            due = end + timedelta(minutes=config.delay)
            windows[key] = (start, end, due, item.expiry == day.start.date(), spans)
        except ValueError:
            warnings.add(f"{key} · Verify dated listing and calendar.")
    return windows, details, sorted(warnings)


def completed(spans, interval, at):
    return max((b for a, b in slots(spans, interval) if b <= at), default=None)


def load(db):
    row = db.execute(
        "SELECT body,digest FROM collection_settings ORDER BY version DESC LIMIT 1"
    ).fetchone()
    if not row:
        return {"version": 0, "state": "disabled", "plan": None}
    return unpack(*row)


def unpack(body, digest):
    import json

    if fingerprint(body) != digest:
        raise Conflict("Collection record damaged. Verify restoration.")
    return json.loads(body)


def verify(db):
    for version, body, digest in db.execute("SELECT * FROM collection_settings"):
        state = unpack(body, digest)
        if version != state["version"]:
            raise Conflict("Invalid collection revision.")
        config = Collection.model_validate(state["plan"])
        group_members(db, config)
        if state["state"] not in ("enabled", "disabled", "suspended"):
            raise Conflict("Invalid collection state.")
    for key, body, digest in db.execute("SELECT * FROM collection_checks"):
        if unpack(body, digest)["key"] != key:
            raise Conflict("Invalid collection check.")


def write(db, table, key, value):
    raw = encode(value)
    sql = {
        "collection_settings": "INSERT INTO collection_settings VALUES(?,?,?)",
        "collection_checks": "INSERT INTO collection_checks VALUES(?,?,?)",
    }
    db.execute(sql[table], (key, raw, fingerprint(raw)))
