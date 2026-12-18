"""Read-only, session-aware projections. Nothing here delivers trading candles."""

from datetime import datetime, timedelta
from itertools import groupby, pairwise

from core.market_data.reference import IST
from core.market_data.selection import MINUTES
from core.research.activities import Conflict


def local(t):
    return t.astimezone(IST) if t.tzinfo else t.replace(tzinfo=IST)


def point(start, end, bar, opening=None, state="Complete", **details):
    return dict(
        start=local(start),
        end=local(end),
        session=local(opening).date().isoformat() if opening else None,
        opening=start == opening,
        state=state,
        **{k: float(bar[k]) for k in ("open", "high", "low", "close")},
        volume=bar.get("volume"),
        interest=bar.get("interest"),
        **details,
    )


def aggregate(rows, source, interval):
    if not rows or interval == source:
        return rows
    if interval == "1d" or MINUTES[interval] % MINUTES[source]:
        raise Conflict("Unavailable interval. Use compatible original observations.")
    width = timedelta(minutes=MINUTES[interval])

    def bucket(r):
        if not r.get("anchor"):
            raise Conflict("Original session opening unavailable for this interval.")
        return r["anchor"] + ((r["start"] - r["anchor"]) // width) * width

    result = []
    for start, group in groupby(rows, key=bucket):
        parts = list(group)
        one, last = parts[0], parts[-1]
        end = min(start + width, one["boundary"])
        missing = (
            one["start"] != start
            or any(a["end"] != b["start"] for a, b in pairwise(parts))
            or any(r["state"] == "Incomplete" for r in parts)
        )
        partial = last["end"] < end or last["state"] == "Forming"
        if result and result[-1]["state"] == "Forming":
            result[-1]["state"] = "Incomplete"
        result.append(
            dict(
                one,
                start=start,
                end=end,
                high=max(r["high"] for r in parts),
                low=min(r["low"] for r in parts),
                close=last["close"],
                state="Incomplete" if missing else "Forming" if partial else "Complete",
                volume=sum(r["volume"] for r in parts)
                if all(r["volume"] is not None for r in parts)
                else None,
                interest=next(
                    (
                        r["interest"]
                        for r in reversed(parts)
                        if r["interest"] is not None
                    ),
                    None,
                ),
                through=last["start"],
                kind="Combined " + source,
            )
        )
    return result


def recorded(result, market, cursor, interval):
    records = result.bar_records or []
    source = result.timeframe
    if source not in MINUTES or cursor >= len(records):
        raise Conflict("Check the original observations and interval.")
    sessions = sorted(
        [
            (datetime.fromisoformat(d["opening"]), datetime.fromisoformat(d["close"]))
            for d in (market or {}).get("calendar", ())
        ]
    )
    index = 0
    rows = []
    step = timedelta(minutes=MINUTES[source])
    for r in records[: cursor + 1]:
        start = local(r.timestamp)
        while index < len(sessions) and sessions[index][1] <= start:
            index += 1
        opening, close = (
            sessions[index]
            if index < len(sessions) and sessions[index][0] <= start
            else (None, None)
        )
        end = min(start + step, close) if close else start + step
        gap = bool(
            rows
            and rows[-1]["end"] != start
            and (start != opening or rows[-1]["end"] != rows[-1]["boundary"])
        )
        rows.append(
            point(
                start,
                end,
                vars(r),
                opening,
                anchor=opening,
                boundary=close,
                breakBefore=gap,
                kind="Recorded",
            )
        )
    return aggregate(rows, source, interval)


def historical(info):
    openings = {}
    for s in info["sessions"]:
        openings.setdefault(local(s["start"]).date(), s["start"])
    gaps = sorted(
        info["gaps"] + info["disputed"] + info["pending"], key=lambda r: r["start"]
    )
    rows = []
    i = 0
    for item in info["bars"]:
        bar = item["bar"]
        before = i
        while i < len(gaps) and gaps[i]["start"] < bar.start:
            i += 1
        rows.append(
            point(
                bar.start,
                bar.end,
                bar.model_dump(),
                openings.get(local(bar.start).date()),
                breakBefore=i > before,
                revision=item["revision"],
                kind=item["kind"],
                acquisition=item.get("acquisition"),
            )
        )
    return rows


def live_rows(stream, book, at):
    rows = []
    raw = {r["start"]: r for r in stream.recent}
    partial = stream.preview
    if partial and partial["start"] not in raw:
        raw[partial["start"]] = partial
    for start, r in sorted(raw.items()):
        session = book.session(book.listing(stream.key, start), start)
        gap = bool(rows and rows[-1]["end"] != start and start != session.start)
        state = "Complete"
        if r.get("partial") or (
            r is partial and at >= r["end"] and r.get("has_volume")
        ):
            state = "Incomplete"
        elif r is partial and at < r["end"]:
            state = "Forming"
        rows.append(
            point(
                start,
                r["end"],
                r,
                session.start,
                state,
                kind="Live feed",
                breakBefore=gap,
                anchor=session.start,
                boundary=session.end,
            )
        )
    return rows
