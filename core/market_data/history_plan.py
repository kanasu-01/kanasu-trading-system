"""One point-in-time request and one coverage check for imports, jobs and readers."""

import json
from datetime import datetime, timedelta

from pydantic import Field, model_validator

from core.market_data.archive import Dataset, combine, permit, schedule, slots
from core.market_data.historical_coverage import TimeRange
from core.market_data.market_store import group_members
from core.market_data.reference import IST, Index, Interval, Period, Text
from core.research.activities import Conflict, encode, fingerprint


class RequestPlan(Period):
    instruments: tuple[Text, ...] = Field((), max_length=100)
    intervals: tuple[Interval, ...] = Field(min_length=1, max_length=8)
    source: Text
    basis: str = "raw"
    group: Text | None = None
    revision: int | None = None
    index: Index | None = None
    refresh: bool = False

    @model_validator(mode="after")
    def valid(self):
        if sum(map(bool, (self.instruments, self.group, self.index))) != 1 or bool(
            self.group
        ) != bool(self.revision):
            raise ValueError(
                "Choose instruments, an exact group revision or historical membership."
            )
        if len(set(self.intervals)) != len(self.intervals) or len(
            set(self.instruments)
        ) != len(self.instruments):
            raise ValueError("Duplicate selection.")
        Dataset(
            instrument="check",
            interval=self.intervals[0],
            source=self.source,
            basis=self.basis,
        )
        if self.end - self.start > timedelta(days=3660):
            raise ValueError("Split requests longer than ten years.")
        return self

    def resolve(self, market, book):
        if self.index:
            for state in book.universe(self.index, TimeRange(self.start, self.end)):
                for key in state.snapshot.members:
                    yield key, state.applied_range
        else:
            with market.activities.connection() as db:
                keys = group_members(db, self) or self.instruments
            for key in keys:
                yield key, self


def periods(points):
    result = []
    for a, b in points:
        if result and result[-1]["end"] == a:
            result[-1]["end"] = b
        else:
            result.append({"start": a, "end": b})
    return result


def inspect(
    archive, db, book, dataset, period, *, revision=None, preview=None, provenance=False,
    require_trading_terms=True,
):
    permit(dataset, "use")
    expected = []
    skipped = []
    days = []
    for spans, excluded in schedule(book, dataset.instrument, period):
        skipped.extend(excluded)
        day = list(slots(spans, dataset.interval))
        expected.extend((a, b) for a, b in day if period.start <= a < period.end)
        if len(expected) > 200000:
            raise Conflict("Split this inspection into shorter periods.")
        if spans:
            days.append(spans)
    start = period.start
    end = max(period.end, expected[-1][1]) if expected else period.end

    def read(d):
        records = archive.read(
            db, d, start, end, revision, book=book, require_trading_terms=require_trading_terms
        )
        if preview:
            records.update(preview.get(d, {}))
        return records

    def check(bar):
        if require_trading_terms:
            bar.check(book.listing(dataset.instrument, bar.start), dataset)
        else:
            bar.check_candle()

    native = read(dataset)
    finer = dataset.interval not in ("1m", "1d")
    minutes = (
        read(dataset.model_copy(update={"interval": "1m"}))
        if finer or dataset.interval == "1d"
        else {}
    )
    bars = []
    gaps = []
    requests = []
    pending = []
    problems = []
    disputed = []
    now = datetime.now(IST)
    versions = set()
    for a, b in expected:
        if b > now:
            pending.append((a, b))
            continue
        row = native.get(a)
        missing = []
        calculated = None
        if finer or (dataset.interval == "1d" and row and minutes):
            pieces = []
            sub = [(a, b)] if finer else next(day for day in days if day[0][0] == a)
            for t, u in slots(sub, "1m"):
                part = minutes.get(t)
                if part and not part["disputed"] and part["bar"].end == u:
                    check(part["bar"])
                    pieces.append(part)
                else:
                    missing.append((t, u))
            if pieces and not missing:
                calculated = combine(tuple(p["bar"] for p in pieces))
        if (row and row["disputed"]) or (
            finer and any(minutes.get(t, {}).get("disputed") for t, _ in missing)
        ):
            disputed.append((a, b))
            continue
        if finer and calculated:
            bar = calculated
            kind = "Calculated from 1m"
            versions.update(r["revision"] for r in pieces)
            rev = max(r["revision"] for r in pieces)
        elif row and row["bar"].end == b:
            bar = row["bar"]
            kind = "Independent" if not finer else "Supplied"
            rev = row["revision"]
            if rev == 0 and row.get("origin", {}).get("legacy"):
                kind = "Verified legacy"
            versions.add(rev)
            if calculated and any(
                getattr(calculated, k) != getattr(bar, k)
                for k in ("open", "high", "low", "close", "volume")
            ):
                problems.append(
                    f"{a.date()} daily and intraday summary differ. Check official close and settlement."
                )
        else:
            gaps.append((a, b))
            requests.extend(missing if finer else [(a, b)])
            continue
        check(bar)
        if bars and abs(bar.open - bars[-1]["bar"].close) > bars[-1]["bar"].close / 4:
            problems.append(f"{a} price move over 25%. Verify adjustments.")
        bars.append({"bar": bar, "kind": kind, "revision": rev})
        if provenance:
            origins = [p["origin"] for p in pieces] if finer and calculated else [row["origin"]]
            bars[-1]["acquisition"] = sorted({
                "CSV" if "file" in o else "Historical API" if "job" in o
                else "Verified legacy" if "legacy" in o else "Unknown" for o in origins
            })
    state = (
        "Not assessed"
        if not expected
        else "Complete"
        if len(bars) == len(expected)
        else "Partial"
        if bars
        else "Missing"
    )
    return dict(
        **dataset.model_dump(),
        status=state,
        expected=len(expected),
        verified=len(bars),
        gaps=periods(gaps),
        requests=periods(requests),
        excluded=skipped,
        pending=periods(pending),
        disputed=periods(disputed),
        warnings=problems,
        actions=[
            r.model_dump(mode="json")
            for r in book.actions
            if r.instrument == dataset.instrument
            and r.start < period.end
            and r.end > period.start
            and r.known <= now
        ],
        sessions=[{"start": a, "end": b} for spans in days for a, b in spans],
        versions=sorted(versions),
        bars=bars,
        validation="Disputed"
        if disputed
        else "Check"
        if problems
        else "Verified"
        if bars
        else "Not assessed",
    )


def mapping(book, key, a, b):
    matches = [
        r
        for r in book.bindings
        if r.instrument == key
        and r.provider == "angelone"
        and max(r.known, r.start) <= a
        and b <= r.end
    ]
    if len(matches) != 1:
        raise Conflict("Verify the dated Angel One mapping.")
    return matches[0]


def chunks(book, dataset, requests, grant):
    interval = dataset.interval
    for window in requests:
        for spans, _ in schedule(book, dataset.instrument, Period(**window)):
            previous = None
            for a, b in slots(spans, interval):
                if not window["start"] <= a < window["end"]:
                    continue
                binding = mapping(book, dataset.instrument, a, b)
                if not (
                    datetime.fromisoformat(grant["from"])
                    <= a
                    < b
                    <= datetime.fromisoformat(grant["through"])
                ):
                    raise Conflict("Outside verified provider reach.")
                if (
                    previous
                    and previous["mapping"] == binding.id
                    and previous["end"] == a
                ):
                    previous["end"] = b
                else:
                    if previous:
                        yield previous
                    previous = dict(
                        **dataset.model_dump(), start=a, end=b, mapping=binding.id
                    )
            if previous:
                yield previous


def plan(market, archive, request, policy, authenticated, version=None, *, daily=False):
    book, number = market.current(version)
    if not book:
        raise Conflict("Load verified market records first.")
    results = []
    tasks = []
    with archive.connection() as db:
        for key, period in request.resolve(market, book):
            for interval in request.intervals:
                if len(results) >= 500:
                    raise Conflict("Split this request into smaller groups.")
                d = Dataset(
                    instrument=key,
                    interval=interval,
                    source=request.source,
                    basis=request.basis,
                )
                result = dict(
                    **d.model_dump(),
                    status="Not assessed",
                    verified=0,
                    expected=0,
                    bars=[],
                )
                results.append(result)
                try:
                    result.update(inspect(archive, db, book, d, period))
                    result["bars"] = result["bars"][:400]
                    refresh = request.refresh or (
                        policy == "PROVIDER_BACKED" and not daily
                    )
                    download = (
                        d
                        if daily or refresh or interval in ("1d", "1m")
                        else d.model_copy(update={"interval": "1m"})
                    )
                    ranges = result["gaps" if daily else "requests"]
                    if refresh:
                        ranges = [
                            {"start": a, "end": b}
                            for spans, _ in schedule(book, key, period)
                            for a, b in slots(spans, interval)
                            if period.start <= a < period.end and b <= datetime.now(IST)
                        ]
                        ranges = periods((r["start"], r["end"]) for r in ranges)
                    if not ranges:
                        result["access"] = (
                            "No download needed"
                            if result["status"] == "Complete"
                            else "Check exclusions, pending data or disputes."
                        )
                        continue
                    if policy == "LOCAL_ONLY":
                        raise Conflict("Stored only. External retrieval disabled.")
                    if request.source != "angelone" or request.basis != "raw":
                        raise Conflict("CSV only. Supply an authorized file.")
                    grant = permit(download, "obtain", "retain", "backup", "use")
                    if (
                        grant.get("convention") != "IST open INR"
                        or download.interval not in grant.get("intervals", [])
                        or not isinstance(grant.get("exchange"), dict)
                        or not grant["exchange"].get(key)
                        or not isinstance(grant.get("spacing_seconds"), (float, int))
                        or not 0 < grant["spacing_seconds"] <= 86400
                    ):
                        raise Conflict(
                            "Verify provider fields, resolution and exchange."
                        )
                    if not authenticated:
                        raise Conflict("Connect Angel One and recheck.")
                    work = list(chunks(book, download, ranges, grant))
                    tasks.extend(work)
                    result["access"] = (
                        "Refresh stored periods"
                        if refresh
                        else "Download missing periods"
                    )
                except (ValueError, KeyError, TypeError) as exc:
                    result["access"] = (
                        str(exc)
                        if isinstance(exc, Conflict)
                        else "Check identity, dates and provider conventions."
                    )
    payload = {
        "reference": number,
        "selection": request.model_dump(mode="json"),
        "tasks": tasks,
        "policy": policy,
    }
    payload = json.loads(json.dumps(payload, default=lambda t: t.isoformat()))
    payload["tasks"] = list({encode(t): t for t in payload["tasks"]}.values())
    return dict(**payload, results=results, token=fingerprint(encode(payload)))
