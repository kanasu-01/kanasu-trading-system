"""Point-in-time market facts. Inputs are authorized records, never guessed defaults."""

from datetime import date, timedelta
from decimal import Decimal
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from core.execution.charge_schedule import ChargeSchedule
from core.entities.instrument import Instrument
from core.market_data.historical_coverage import TimeRange, find_missing_ranges
from core.market_data.instrument_registry import StaticInstrumentRegistry
from core.market_data.provider_instrument_binding import ProviderInstrumentBinding
from core.research.models.universe import (
    UniverseDefinition,
    UniverseQuality,
    UniverseSnapshot,
    resolve_universe_snapshots,
)

IST = ZoneInfo("Asia/Kolkata")
Text = Annotated[str, Field(min_length=1, max_length=180)]
Price = Annotated[Decimal, Field(gt=0, max_digits=24, decimal_places=10)]
Interval = Literal["1m", "3m", "5m", "10m", "15m", "30m", "1h", "1d"]
Index = Literal["NIFTY 50", "NIFTY BANK", "SENSEX"]
Kind = Literal["Equity", "Index", "Future", "Option"]


class Record(BaseModel):
    model_config = ConfigDict(
        extra="forbid", frozen=True, allow_inf_nan=False, str_strip_whitespace=True
    )


class Period(Record):
    start: AwareDatetime
    end: AwareDatetime

    @model_validator(mode="after")
    def ordered(self):
        if self.end <= self.start:
            raise ValueError("End must follow start.")
        return self

    def contains(self, at):
        return self.start <= at < self.end


class Fact(Period):
    obtained: AwareDatetime | None = None
    known: AwareDatetime
    source: Text


class Listing(Fact):
    tariffs: tuple[ChargeSchedule, ...] = Field((), exclude_if=lambda v: not v)
    delivery_due: tuple[tuple[date, AwareDatetime], ...] = Field(
        (), exclude_if=lambda v: not v
    )
    delivery_confirmed: tuple[tuple[date, AwareDatetime], ...] = Field(
        (), exclude_if=lambda v: not v
    )
    proceeds_due: tuple[tuple[date, AwareDatetime], ...] = Field(
        (), exclude_if=lambda v: not v
    )
    proceeds_release: tuple[tuple[date, AwareDatetime], ...] = Field(
        (), exclude_if=lambda v: not v
    )
    id: Text
    name: Text
    symbol: Text
    aliases: tuple[Text, ...] = Field((), exclude_if=lambda v: not v)
    exchange: Literal["NSE", "BSE"]
    segment: Text
    kind: Kind
    status: Literal["Active", "Suspended", "Expired", "Delisted", "Pending", "Unknown"]
    country: Literal["India"] = "India"
    price_unit: Literal["INR"] = "INR"
    currency: Literal["INR"] = "INR"
    isin: Text | None = None
    exchange_id: Text | None = None
    listed: date | None = None
    lot: int | None = Field(None, gt=0, strict=True)
    tick: Price | None = None
    multiplier: Price | None = None
    underlying: Text | None = None
    expiry: date | None = None
    cutoff: AwareDatetime | None = None
    cycles: tuple[Literal["Weekly", "Monthly"], ...] = ()
    strike: Price | None = None
    side: Literal["Call", "Put"] | None = None
    settlement: Literal["Cash", "Physical"] | None = None

    @model_validator(mode="after")
    def terms(self):
        for schedule in (
            self.delivery_due,
            self.delivery_confirmed,
            self.proceeds_due,
            self.proceeds_release,
        ):
            if len(dict(schedule)) != len(schedule) or any(
                stamp.astimezone(IST).date() < day for day, stamp in schedule
            ):
                raise ValueError("Conflicting or premature settlement dates")
        derivative = self.kind in ("Future", "Option")
        if derivative and (not self.underlying or not self.expiry):
            raise ValueError("Contract identity requires an underlying and expiry.")
        if not derivative and any(
            (self.underlying, self.expiry, self.cutoff, self.cycles, self.settlement)
        ):
            raise ValueError("Unexpected derivative terms.")
        if self.kind == "Option":
            if not self.side or not self.strike:
                raise ValueError("Incomplete option identity.")
        elif self.side or self.strike:
            raise ValueError("Unexpected strike.")
        if self.cutoff and self.cutoff.astimezone(IST).date() > self.expiry:
            raise ValueError("Invalid last trading time.")
        return self

    def active(self, at):
        day = at.astimezone(IST).date()
        return (
            self.contains(at)
            and self.known <= at
            and self.status == "Active"
            and (not self.listed or self.listed <= day)
            and (not self.expiry or day <= self.expiry)
            and (not self.cutoff or at < self.cutoff)
        )

    def executable(self, at):
        return bool(
            self.active(at)
            and self.kind != "Index"
            and self.lot
            and self.tick
            and (
                not self.underlying
                or (self.cutoff and self.multiplier and self.settlement)
            )
        )


class Binding(Fact):
    id: Text
    instrument: Text
    provider: Text
    token: Text


class Session(Fact):
    exchange: Literal["NSE", "BSE"]
    segment: Text
    instrument: Text | None = None
    phase: Literal[
        "Regular",
        "Special",
        "Muhurat",
        "Holiday",
        "Pre-open",
        "Auction",
        "Post-market",
        "Halt",
        "Break",
        "No trades",
    ]
    settlement_holiday: bool = False

    @property
    def continuous(self):
        return self.phase in ("Regular", "Special", "Muhurat")

    def schedule(self, minutes: int, *, before_close=False, expiry: date | None = None):
        when = (
            self.end - timedelta(minutes=minutes)
            if before_close
            else self.start + timedelta(minutes=minutes)
        )
        if (
            not self.continuous
            or minutes < 0
            or not self.contains(when)
            or (expiry and when.astimezone(IST).date() != expiry)
        ):
            raise ValueError("Schedule falls outside the eligible session.")
        return when


class Members(Fact):
    index: Index
    members: tuple[Text, ...] = Field(min_length=1)
    reconstructed: bool = False

    def snapshot(self):
        return UniverseSnapshot(
            UniverseDefinition(self.index, "historical constituents"),
            self.members,
            UniverseQuality.PIT_RECONSTRUCTED
            if self.reconstructed
            else UniverseQuality.PIT_VERIFIED,
            self.known,
            (self.source,),
            max(self.start, self.known),
            self.end,
            self.source if self.reconstructed else None,
        )


class Coverage(Fact):
    instrument: Text
    interval: Interval
    state: Literal[
        "Available", "Download required", "Unavailable", "Feed interrupted", "No trades"
    ]
    revision: Text
    basis: Text = "raw"


class Spot(Record):
    instrument: Text
    at: AwareDatetime
    known: AwareDatetime
    price: Price
    source: Text


class Rule(Record):
    underlying: Text
    kind: Literal["Future", "Option"]
    expiry: Literal[
        "Fixed",
        "Near month",
        "Next month",
        "Far month",
        "Nearest",
        "Current weekly",
        "Next weekly",
        "Current monthly",
        "Next monthly",
    ]
    date_of_expiry: date | None = None
    side: Literal["Call", "Put"] | None = None
    strike: Price | None = None
    money: Literal["Fixed", "ATM", "ITM", "OTM"] = "ATM"
    steps: int = Field(0, ge=0)
    timing: Literal["Entry", "Session time"] = "Entry"

    @model_validator(mode="after")
    def valid(self):
        if (self.expiry == "Fixed") != (self.date_of_expiry is not None):
            raise ValueError("Check fixed expiry.")
        futures = self.kind == "Future"
        if self.expiry != "Fixed" and futures != (
            self.expiry in ("Near month", "Next month", "Far month")
        ):
            raise ValueError("Check expiry rule.")
        if futures and (self.side or self.strike or self.money != "ATM" or self.steps):
            raise ValueError("Unexpected option terms.")
        if not futures and (
            not self.side
            or (self.money == "Fixed") != (self.strike is not None)
            or (self.money in ("ITM", "OTM")) != (self.steps > 0)
        ):
            raise ValueError("Check strike rule.")
        return self


def unique(rows, message):
    if len(rows) != 1:
        raise ValueError(message)
    return rows[0]


def disjoint(rows, key):
    ends = {}
    for r in sorted(rows, key=lambda r: r.start):
        k = key(r)
        if k in ends and r.start < ends[k]:
            raise ValueError("Ambiguous overlapping market records.")
        ends[k] = r.end


class CorporateAction(Fact):
    instrument: Text
    kind: Literal["Split", "Bonus", "Dividend", "Contract terms"]
    announcement: Text
    terms: Text


class LegacyHistory(Fact):
    """Server verification of the original SQLite key's attribution."""

    instrument: Text
    symbol: Text
    interval: Interval
    timezone: Text
    basis: Literal["raw", "adjusted"]
    binding: Text | None = None


class Catalogue(Record):
    source: Text
    verified: AwareDatetime
    listings: tuple[Listing, ...]
    bindings: tuple[Binding, ...] = ()
    sessions: tuple[Session, ...] = ()
    membership: tuple[Members, ...] = ()
    coverage: tuple[Coverage, ...] = ()
    prices: tuple[Spot, ...] = ()
    actions: tuple[CorporateAction, ...] = ()
    legacy: tuple[LegacyHistory, ...] = ()

    @model_validator(mode="after")
    def consistent(self):
        if not self.listings and (
            not self.sessions
            or not any(session.continuous for session in self.sessions)
            or any(session.instrument is not None for session in self.sessions)
            or any((self.bindings, self.membership, self.coverage, self.prices, self.actions, self.legacy))
        ):
            raise ValueError("A release without listings requires a market-wide session calendar.")
        disjoint(self.listings, lambda r: r.id)
        disjoint(self.legacy, lambda r: (r.symbol, r.interval, r.timezone, r.binding))
        disjoint(self.legacy, lambda r: (r.instrument, r.interval, r.source, r.basis))
        for record in self.legacy:
            if not any(
                i.id == record.instrument
                and i.symbol == record.symbol
                and i.start <= record.start
                and i.end >= record.end
                for i in self.listings
            ):
                raise ValueError("Verify the original historical listing.")
            if record.binding and not any(
                b.id == record.binding
                and b.instrument == record.instrument
                and b.provider == record.source
                and max(b.start, b.known) <= record.start
                and b.end >= record.end
                for b in self.bindings
            ):
                raise ValueError("Verify the original acquisition mapping.")
        disjoint(self.bindings, lambda r: (r.instrument, r.provider))
        disjoint(self.bindings, lambda r: (r.provider, r.token))
        disjoint(self.membership, lambda r: r.index)
        disjoint(
            self.sessions,
            lambda r: (
                r.exchange,
                r.segment,
                r.instrument,
                r.phase in ("Halt", "Break", "No trades"),
            ),
        )
        disjoint(self.coverage, lambda r: (r.instrument, r.interval))
        ids = {}
        for r in self.listings:
            identity = (
                r.exchange,
                r.segment,
                r.kind,
                r.underlying,
                r.expiry,
                r.side,
                r.strike,
            )
            if ids.setdefault(r.id, identity) != identity:
                raise ValueError("Listing identity changed.")
        for r in self.listings:
            if r.underlying and (
                r.underlying not in ids
                or ids[r.underlying][2] not in ("Index", "Equity")
                or ids[r.underlying][0] != r.exchange
            ):
                raise ValueError("Unknown underlying or wrong exchange.")
        for r in (
            *self.bindings,
            *self.coverage,
            *self.sessions,
            *self.prices,
            *self.actions,
        ):
            if r.instrument and r.instrument not in ids:
                raise ValueError("Unknown instrument.")
        for r in self.sessions:
            if r.instrument and ids[r.instrument][:2] != (r.exchange, r.segment):
                raise ValueError("Session applies to another listing.")
        for r in self.membership:
            if set(r.members) - ids.keys():
                raise ValueError("Unknown constituent.")
            r.snapshot()
        if any(
            r.known > self.verified
            for rows in (
                self.listings,
                self.bindings,
                self.sessions,
                self.coverage,
                self.prices,
                self.membership,
            )
            for r in rows
        ):
            raise ValueError(
                "A release cannot include facts learned after verification."
            )
        if any(p.known < p.at for p in self.prices):
            raise ValueError("Invalid observation time.")
        if len({b.id for b in self.bindings}) != len(self.bindings):
            raise ValueError("Duplicate mapping.")
        return self

    def registry(self, at):
        # Registry requires verified sizes. Observation-only entries stay out of execution.
        items = tuple(
            Instrument(
                r.id,
                r.symbol,
                r.exchange,
                r.segment,
                float(r.tick),
                r.lot,
                max(r.start, r.known),
                r.end,
            )
            for r in self.listings
            if r.tick and r.lot and r.known <= at and r.known < r.end
        )
        ids = {i.instrument_id for i in items}
        return StaticInstrumentRegistry(
            items,
            tuple(
                ProviderInstrumentBinding(
                    b.id,
                    b.instrument,
                    b.provider,
                    b.token,
                    effective_from=max(b.start, b.known),
                    effective_to=b.end,
                )
                for b in self.bindings
                if b.instrument in ids and b.known < b.end
            ),
        )

    def listing(self, key, at):
        return unique(
            [
                r
                for r in self.listings
                if r.id == key and r.contains(at) and r.known <= at
            ],
            "No unique listing verified for this date.",
        )

    def session(self, item, at):
        rows = [
            r
            for r in self.sessions
            if r.exchange == item.exchange
            and r.segment == item.segment
            and r.instrument in (None, item.id)
            and r.contains(at)
            and r.known <= at
        ]
        if any(r.phase == "Halt" for r in rows):
            raise ValueError("Trading interrupted.")
        base = unique([r for r in rows if not r.instrument], "Trading hours unknown.")
        special = [r for r in rows if r.instrument]
        if not base.continuous or any(not s.continuous for s in special):
            raise ValueError("Outside continuous trading.")
        start = max(r.start for r in rows)
        end = min([r.end for r in rows] + ([item.cutoff] if item.cutoff else []))
        for event in self.sessions:
            if (
                event.exchange == item.exchange
                and event.segment == item.segment
                and event.instrument in (None, item.id)
                and event.known <= at
                and not event.continuous
            ):
                if start < event.end <= at:
                    start = event.end
                if at < event.start < end:
                    end = event.start
        if end <= at:
            raise ValueError("Final trading cutoff reached.")
        return base.model_copy(update={"start": start, "end": end})

    def universe(self, index, period):
        return resolve_universe_snapshots(
            period,
            [m.snapshot() for m in self.membership if m.index == index],
            require_point_in_time=True,
        )

    def resolve(self, rule, at):
        spot = self.listing(rule.underlying, at)
        if not spot.active(at):
            raise ValueError("Underlying unavailable.")
        listed = [
            r
            for r in self.listings
            if r.underlying == spot.id
            and r.kind == rule.kind
            and r.contains(at)
            and r.known <= at
            and (not r.listed or r.listed <= at.astimezone(IST).date())
            and r.expiry >= at.astimezone(IST).date()
            and (not r.cutoff or at < r.cutoff)
        ]
        self.session(spot, at)
        cycle = rule.expiry.split()[-1].capitalize()
        dates = sorted(
            {
                r.expiry
                for r in listed
                if cycle not in ("Monthly", "Weekly") or cycle in r.cycles
            }
        )
        index = 2 if rule.expiry == "Far month" else int(rule.expiry.startswith("Next"))
        expiry = rule.date_of_expiry or (dates[index] if len(dates) > index else None)
        series = [r for r in listed if r.expiry == expiry and r.side == rule.side]
        if not series:
            raise ValueError("Requested expiry or contract is not listed.")
        price = None
        strike = rule.strike
        if rule.side and rule.money != "Fixed":
            prices = [
                p for p in self.prices if p.instrument == spot.id and p.known <= at
            ]
            if not prices:
                raise ValueError("Spot reference price missing.")
            latest = max(p.at for p in prices)
            price = unique(
                [p for p in prices if p.at == latest], "Conflicting spot prices."
            )
            if not self.session(spot, at).contains(price.at):
                raise ValueError("Spot price outside session.")
            strikes = sorted({r.strike for r in series})
            atm = min(strikes, key=lambda k: (abs(k - price.price), -k))
            direction = 1 if (rule.side == "Call") == (rule.money == "OTM") else -1
            position = strikes.index(atm) + direction * rule.steps
            if not 0 <= position < len(strikes):
                raise ValueError("Requested strike is not listed.")
            strike = strikes[position]
        contract = unique(
            [r for r in series if r.strike == strike], "Strike missing or ambiguous."
        )
        if not contract.executable(at):
            raise ValueError("Contract ineligible or specifications missing.")
        self.session(contract, at)
        return contract, price

    def availability(self, key, interval, period, as_of):
        rows = [
            r
            for r in self.coverage
            if r.instrument == key
            and r.interval == interval
            and r.known <= as_of
            and r.start < period.end
            and r.end > period.start
        ]
        if not rows:
            return "Unknown"
        if find_missing_ranges(period, [TimeRange(r.start, r.end) for r in rows]):
            return "Partially available"
        states = {r.state for r in rows}
        return states.pop() if len(states) == 1 else "Partially available"
