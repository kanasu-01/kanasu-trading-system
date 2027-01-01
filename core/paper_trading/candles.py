"""Candles from live prices on the trading-session grid."""

from datetime import timedelta

from core.entities.candle import Candle
from core.market_data.archive import slots
from core.market_data.reference import IST

# A candle with no later price is closed this long after its end.
GRACE = timedelta(seconds=3)


def day_slots(sessions, resolution, day):
    """The (start, end) of every candle of one trading day."""
    spans = sorted(
        (s.start, s.end) for s in sessions
        if s.continuous and s.start.astimezone(IST).date() == day
    )
    return list(slots(spans, resolution))


class DayIndex:
    """A list of trading sessions grouped by day. A setup keeps months of sessions, and
    reading them all for every price is too slow once many stocks are watched."""

    def __init__(self, sessions):
        self.source = sessions
        self.of = {}
        for session in sessions:
            self.of.setdefault(session.start.astimezone(IST).date(), []).append(session)
        self.days = sorted(self.of)


class CandleBuilder:
    """One stock and candle size.

    A candle is usable only when prices were followed from its start. Any other is
    fetched from history instead.
    """

    def __init__(self, resolution):
        self.resolution = resolution
        self.since = None
        self.reset(None)

    def reset(self, since):
        """since is when prices started arriving without a break, or None."""
        self.since = since
        self.slot = self.bar = self.before = self.volume = None

    def add(self, update, sessions):
        """Take one price. Returns the candles this price completed."""
        at = update.timestamp.astimezone(IST)
        grid = day_slots(sessions, self.resolution, at.date())
        slot = next((s for s in grid if s[0] <= at < s[1]), None)
        if slot is None or (self.slot and slot[0] < self.slot[0]):
            return []
        done = self.finish() if self.slot and slot != self.slot else []
        if self.slot is None:
            first = slot == grid[0]
            self.slot = slot
            self.before = 0.0 if first else self.volume
            self.bar = [update.price] * 4
        else:
            bar = self.bar
            bar[1], bar[2], bar[3] = (
                max(bar[1], update.price), min(bar[2], update.price), update.price
            )
        self.volume = update.cumulative_volume
        return done

    def due(self, now):
        return self.finish() if self.slot and now >= self.slot[1] + GRACE else []

    def finish(self):
        (start, _), bar, before = self.slot, self.bar, self.before
        self.slot = self.bar = None
        if self.since is None or self.since > start or before is None or self.volume < before:
            return []
        return [Candle(start, *bar, self.volume - before)]
