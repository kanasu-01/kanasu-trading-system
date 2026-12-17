"""Deterministic selection and readiness shared by browsing and activity admission."""

from datetime import datetime, time, timedelta
from typing import Literal

from pydantic import AwareDatetime, Field, model_validator

from core.market_data.historical_coverage import TimeRange
from core.market_data.reference import IST, Index, Interval, Period, Record, Rule, Text

MINUTES = {
    "1m": 1,
    "3m": 3,
    "5m": 5,
    "10m": 10,
    "15m": 15,
    "30m": 30,
    "1h": 60,
    "1d": 1440,
}


class Selection(Record):
    signal: Text
    execution: Text | None = None
    rule: Rule | None = None
    at: AwareDatetime
    through: AwareDatetime | None = None
    warmup: AwareDatetime | None = None
    relative: Literal["After open", "Before close"] | None = None
    minutes: int = Field(0, ge=0, lt=1440)
    weekday: (
        Literal[
            "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"
        ]
        | None
    ) = None
    expiry_day: bool = False
    strategy: Interval = "5m"
    resolution: Interval = "5m"
    chart: Interval = "5m"
    group: Text | None = None
    revision: int | None = Field(None, gt=0)
    index: Index | None = None
    activity: Literal["Backtesting", "WFA", "Paper Trading"] = "Backtesting"

    @model_validator(mode="after")
    def validate_choice(self):
        if bool(self.execution) == bool(self.rule):
            raise ValueError("Choose a contract or a rule.")
        if self.through and self.through <= self.at:
            raise ValueError("Invalid period.")
        if self.warmup and self.warmup >= self.at:
            raise ValueError("Invalid indicator preparation period.")
        if bool(self.group) != bool(self.revision) or self.group and self.index:
            raise ValueError("Check group revision.")
        if MINUTES[self.strategy] % MINUTES[self.resolution]:
            raise ValueError("Select a compatible execution interval.")
        return self


def related(signal, execution):
    if signal.id == execution.id:
        return signal.kind != "Index"
    if signal.kind in ("Equity", "Index"):
        return execution.underlying == signal.id
    return (
        signal.kind == "Future"
        and execution.kind == "Option"
        and signal.underlying == execution.underlying
    )


def sessions(book, key, period):
    """Split at actual trading boundaries, including intraday halts and cutoffs."""
    start, end = period.start, period.end
    day = start.astimezone(IST).date()
    last = (end - timedelta(microseconds=1)).astimezone(IST).date()
    listings = [
        r for r in book.listings if r.id == key and r.start < end and start < r.end
    ]
    if not listings:
        raise ValueError("Listing unavailable for the requested period.")
    entry = listings[0]
    rows = [
        r
        for r in book.sessions
        if r.exchange == entry.exchange
        and r.segment == entry.segment
        and r.instrument in (None, key)
        and r.start < end
        and start < r.end
    ]
    known_days = {
        r.start.astimezone(IST).date()
        for r in book.sessions
        if r.exchange == entry.exchange
        and r.segment == entry.segment
        and not r.instrument
        and (r.continuous or r.phase == "Holiday")
        and r.known <= r.start
    }
    while day <= last:
        if day not in known_days:
            raise ValueError(f"Calendar unknown for {day}. Verify trading dates.")
        day += timedelta(days=1)
    cuts = {start, end}
    for r in [*rows, *listings]:
        cuts.update(t for t in (r.start, r.end, r.known) if start < t < end)
    points = sorted(cuts)
    for a, b in zip(points, points[1:]):
        active = [s for s in rows if s.contains(a) and s.known <= a]
        if not any(s.continuous and not s.instrument for s in active):
            continue
        if any(not s.continuous for s in active):
            continue
        item = book.listing(key, a)
        if not item.active(a) or item.cutoff and b > item.cutoff:
            raise ValueError("Instrument outside trading life.")
        yield TimeRange(a, b)


def role_status(book, key, interval, period, now):
    spans = list(sessions(book, key, period))
    if not spans:
        listing = book.listing(key, period.start)
        for row in book.sessions:
            if (
                row.exchange == listing.exchange
                and row.segment == listing.segment
                and row.instrument in (None, key)
                and row.contains(period.start)
                and row.known <= period.start
                and not row.continuous
            ):
                return row.phase if row.phase != "Holiday" else "Closed"
        return "Closed"
    states = {book.availability(key, interval, s, now) for s in spans}
    if interval not in ("1m", "1d") and all(
        book.availability(key, "1m", s, now) == "Available" for s in spans
    ):
        return "Available"
    return states.pop() if len(states) == 1 else "Partially available"


def inspect_selection(book, choice, now):
    at = now if choice.activity == "Paper Trading" else choice.at
    if choice.relative:
        item = book.listing(choice.signal, at)
        day = at.astimezone(IST).date()
        relevant = [
            s
            for s in book.sessions
            if s.exchange == item.exchange
            and s.segment == item.segment
            and s.instrument in (None, item.id)
            and s.continuous
            and s.start.astimezone(IST).date() == day
            and s.known <= at
        ]
        if not relevant:
            raise ValueError("Verify the trading schedule for the selected date.")
        before = choice.relative == "Before close"
        session = (
            max(relevant, key=lambda s: s.end)
            if before
            else min(relevant, key=lambda s: s.start)
        )
        if choice.execution:
            contract = book.listing(choice.execution, at)
            if contract.cutoff and contract.cutoff < session.end:
                session = session.model_copy(update={"end": contract.cutoff})
        due = session.schedule(choice.minutes, before_close=before)
        if choice.activity == "Paper Trading" and due.replace(
            second=0, microsecond=0
        ) != at.replace(second=0, microsecond=0):
            raise ValueError(
                f"Waiting for the eligible session time at {due.astimezone(IST):%H:%M} IST."
            )
        if choice.activity != "Paper Trading":
            at = due
        if session.known > at:
            raise ValueError("Session time was not yet known.")
    signal = book.listing(choice.signal, at)
    if choice.weekday and at.astimezone(IST).strftime("%A") != choice.weekday:
        raise ValueError("Outside the selected trading day.")
    if not signal.active(at):
        raise ValueError("Signal instrument unavailable.")
    price = None
    if choice.rule:
        execution, price = book.resolve(choice.rule, at)
    else:
        execution = book.listing(choice.execution, at)
    if choice.expiry_day and execution.expiry != at.astimezone(IST).date():
        raise ValueError("Not the selected contract's expiry day.")
    if (
        choice.relative
        or choice.expiry_day
        or choice.weekday
        or choice.activity == "Paper Trading"
    ):
        book.session(signal, at)
        book.session(execution, at)
    if not related(signal, execution):
        raise ValueError("Incompatible signal and execution instruments.")
    if not execution.executable(at):
        raise ValueError("Execution instrument ineligible or specifications missing.")
    end = (
        choice.through
        if choice.activity != "Paper Trading" and choice.through
        else at + timedelta(microseconds=1)
    )
    period = TimeRange(at, end)
    check = {}
    if choice.warmup and choice.warmup >= at:
        raise ValueError("Warm-up must precede selection.")
    for role, key, interval in (
        ("Signal", signal.id, choice.strategy),
        ("Execution", execution.id, choice.resolution),
    ):
        try:
            check[role] = role_status(book, key, interval, period, now)
        except ValueError as exc:
            check[role] = str(exc)
    if choice.warmup:
        try:
            check["Warm-up"] = role_status(
                book, signal.id, choice.strategy, TimeRange(choice.warmup, at), now
            )
        except ValueError as exc:
            check["Warm-up"] = str(exc)
    if price:
        check["Reference"] = "Available"
    members = []
    if choice.index:
        try:
            states = book.universe(choice.index, period)
        except ValueError as exc:
            raise ValueError(
                f"Verify {choice.index} membership between {at.date()} and {end.date()}."
            ) from exc
        for state in states:
            members.append(
                dict(
                    snapshot=state.snapshot.snapshot_id,
                    members=state.snapshot.members,
                    quality=state.snapshot.quality.value,
                    start=state.applied_range.start.isoformat(),
                    end=state.applied_range.end.isoformat(),
                    source=state.snapshot.provenance_refs,
                )
            )
        if not any(signal.id in m["members"] for m in members):
            raise ValueError("Signal outside historical membership.")
    return dict(
        selection=choice.model_dump(mode="json"),
        at=at.isoformat(),
        data=check,
        signal=signal.model_dump(mode="json"),
        execution=execution.model_dump(mode="json"),
        reference=price.model_dump(mode="json") if price else None,
        membership=members,
        checked=now.isoformat(),
        verified=book.verified.isoformat(),
        source=book.source,
        missing=[
            f"{role} · {state}. Check the interval, calendar and source coverage."
            for role, state in check.items()
            if state != "Available"
        ],
        intervals={
            k: {i: book.availability(k, i, period, now) for i in MINUTES}
            for k in {signal.id, execution.id}
        },
        simulation="Check at start"
        if signal.id == execution.id
        and execution.kind == "Equity"
        and execution.exchange == "NSE"
        and execution.symbol == "RELIANCE"
        and choice.strategy in ("5m", "15m")
        and choice.strategy == choice.resolution
        and not members
        else "Unsupported",
    )


def schedule(
    session,
    *,
    fixed: time | None = None,
    after: int | None = None,
    before: int | None = None,
    weekdays=None,
    expiry=None,
):
    day = session.start.astimezone(IST).date()
    if (
        sum(v is not None for v in (fixed, after, before)) != 1
        or weekdays is not None
        and day.weekday() not in weekdays
    ):
        raise ValueError("Check schedule and trading days.")
    if fixed is not None:
        instant = datetime.combine(day, fixed, IST)
        if (
            not session.continuous
            or not session.contains(instant)
            or expiry
            and day != expiry
        ):
            raise ValueError("Outside eligible trading time.")
        return instant
    return session.schedule(
        before if before is not None else after,
        before_close=before is not None,
        expiry=expiry,
    )


class Observation(Period):
    instrument: Text
    basis: Text
    available: AwareDatetime
    open: float
    high: float
    low: float
    close: float
    volume: float | None = Field(None, ge=0)
    interest: float | None = Field(None, ge=0)

    @model_validator(mode="after")
    def prices(self):
        if (
            self.available < self.end
            or self.high < max(self.open, self.close)
            or self.low > min(self.open, self.close)
        ):
            raise ValueError("Inconsistent candle.")
        return self


def aggregate(session, bars, interval, as_of):
    """Only completed, observed input is exposed. Never fill a gap with a price."""
    if not session.continuous or session.known > as_of:
        raise ValueError("Session unavailable.")
    ordered = sorted((r for r in bars if r.available <= as_of), key=lambda r: r.start)
    if len({(r.instrument, r.basis) for r in ordered}) > 1:
        raise ValueError("Mixed instrument or adjustment basis.")
    start = session.start
    i = 0
    while start < session.end:
        end = min(start + timedelta(minutes=MINUTES[interval]), session.end)
        if start > as_of:
            break
        cursor = start
        part = []
        gap = False
        while i < len(ordered) and ordered[i].start < end:
            row = ordered[i]
            if row.start < cursor or row.end > end:
                raise ValueError("Overlapping or incompatible source resolution.")
            gap |= row.start != cursor
            part.append(row)
            cursor = row.end
            i += 1
        result = None
        state = "Forming" if as_of < end else "Incomplete"
        if not gap and cursor == end and part:
            state = "Complete"
            result = Observation(
                instrument=part[0].instrument,
                basis=part[0].basis,
                start=start,
                end=end,
                available=max(r.available for r in part),
                open=part[0].open,
                close=part[-1].close,
                high=max(r.high for r in part),
                low=min(r.low for r in part),
                volume=sum(r.volume for r in part)
                if all(r.volume is not None for r in part)
                else None,
                interest=next(
                    (r.interest for r in reversed(part) if r.interest is not None), None
                ),
            )
        yield start, end, state, result
        start = end
    if i < len(ordered):
        raise ValueError("Observation outside session.")
