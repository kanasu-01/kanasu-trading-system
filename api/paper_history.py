"""Listings, trading hours and completed candles for Paper Trading setups."""

import os
from datetime import datetime, timedelta
from time import sleep

from api.history_service import fetch
from api.named_history import as_candle, broker_binding, recover, session_on
from api.live_service import channel_for
from core.config.historical_source_policy import HistoricalSourcePolicy
from core.entities.candle import Candle
from core.market_data.admission import standalone_archive_rows
from core.market_data.angelone_local import candles as local_candles
from core.market_data.archive import Dataset, permit, provider_exchange
from core.market_data.history_plan import periods
from core.market_data.reference import IST, Period
from core.market_data.selection import MINUTES
from core.paper_trading.candles import day_slots
from core.research.activities import Conflict


# Loaded even when the indicators need fewer, so a chart opens with candles to
# look back on.
EARLIER_CANDLES = 250


class PaperHistory:
    # Seconds to wait before asking again for today's candles when a setup starts.
    # Just after Kanasu starts, the broker may not be ready for the first request.
    waits = (5, 10, 20)

    def __init__(self, service):
        self.service = service

    def book(self):
        book, version = self.service.market.current()
        if not book:
            raise Conflict("Load verified historical market records in Market Data.")
        return book, version

    def listing(self, instrument, at):
        book, _ = self.book()
        matches = [
            i for i in book.listings
            if i.id == instrument and i.exchange == "NSE" and i.active(at)
        ]
        if len(matches) != 1 or matches[0].kind != "Equity":
            raise Conflict("Check this stock's listing in Market Data.")
        return matches[0]

    def token(self, instrument, at):
        """The live price subscription, with the existing permission checks."""
        book, _ = self.book()
        _, channel, _ = channel_for(book, instrument, at)
        return channel.token

    def day_sessions(self, book, listing, day):
        return session_on(book, listing, day)

    def sessions(self, instrument, first, last):
        book, _ = self.book()
        listing = self.listing(instrument, datetime.now(IST))
        return [
            session
            for offset in range((last - first).days + 1)
            for session in self.day_sessions(book, listing, first + timedelta(days=offset))
        ]

    def calendar(self, instrument, rules, anchor, today):
        """Sessions from enough candles before anchor, for the indicators and the chart, to today."""
        book, _ = self.book()
        listing = self.listing(instrument, datetime.now(IST))
        primary = timedelta(minutes=MINUTES[rules.interval])
        needed, day, sessions = max(rules.review()["history"], EARLIER_CANDLES), anchor, []
        while needed > 0 and anchor - day < timedelta(days=3660):
            day -= timedelta(days=1)
            spans = self.day_sessions(book, listing, day)
            sessions[0:0] = spans
            needed -= sum(-(-(s.end - s.start) // primary) for s in spans)
        for offset in range((today - anchor).days + 1):
            sessions.extend(self.day_sessions(book, listing, anchor + timedelta(days=offset)))
        return sessions

    def earlier(self, instrument, rules, resolution, before, count, now):
        """Candles that ended before a moment, for the chart to scroll back to.

        Whole days are read until they hold count candles of the setup. Returns
        those days' sessions, the candle times asked for and the candles found.
        """
        book, _ = self.book()
        listing = self.listing(instrument, datetime.now(IST))
        width = timedelta(minutes=MINUTES[rules.interval])
        first = day = before.astimezone(IST).date()
        sessions, held = [], 0
        while held < count and first - day < timedelta(days=3660):
            spans = [s for s in self.day_sessions(book, listing, day) if s.start < before]
            sessions[0:0] = spans
            held += sum(-(-(min(s.end, before) - s.start) // width) for s in spans)
            day -= timedelta(days=1)
        slots = [
            slot
            for d in sorted({s.start.astimezone(IST).date() for s in sessions})
            for slot in day_slots(sessions, resolution, d)
            if slot[1] <= before
        ]
        return sessions, slots, self.candles(instrument, resolution, slots, now) if slots else {}

    def starting(self, instrument, resolution, slots, now, clock, settle):
        """candles() for a setup that is starting. If none of today's arrive, ask again."""
        found = self.candles(instrument, resolution, slots, now)
        today = now.astimezone(IST).date()
        current = [
            s for s in slots
            if s[0].astimezone(IST).date() == today and s[1] <= now - settle
        ]
        if self.service.config.historical_source_policy == HistoricalSourcePolicy.LOCAL_ONLY:
            return found
        for wait in self.waits:
            if not current or any(s[0] in found for s in current):
                break
            sleep(wait)
            found.update(self.candles(instrument, resolution, current, clock()))
        return found

    def candles(self, instrument, resolution, slots, now):
        """Completed candles for the given (start, end) slots, keyed by start.

        Earlier days come from the research archive, recovered as Backtest does. Today's
        are asked from Angel One and not stored, as a just-closed candle may still change.
        """
        if not slots:
            return {}
        book, version = self.book()
        listing = self.listing(instrument, now)
        dataset = Dataset(instrument=instrument, interval=resolution, source="angelone")
        today = now.astimezone(IST).date()
        earlier = [s for s in slots if s[0].astimezone(IST).date() < today]
        result = {}
        if earlier:
            result = self._archived(book, listing, dataset, earlier)
            missing = [s for s in earlier if s[0] not in result]
            if missing:
                self._recover(book, version, listing, dataset, missing)
                result = self._archived(book, listing, dataset, earlier)
        current = [s for s in slots if s[0].astimezone(IST).date() == today]
        if current:
            result.update(self._today(book, listing, dataset, current))
        return result

    def _archived(self, book, listing, dataset, slots):
        start, end = slots[0][0], slots[-1][1]
        market = dict(
            data=[dict(start=start.isoformat(), end=end.isoformat())],
            calendar=[dict(start=a.isoformat(), end=b.isoformat()) for a, b in slots],
            specifications=[listing.model_dump(mode="json")],
        )
        archive = self.service.history.archive
        with archive.connection() as db:
            rows = standalone_archive_rows(archive, db, book, dataset, market)
        wanted = {a for a, _ in slots}
        return {row["bar"].start: as_candle(row) for row in rows if row["bar"].start in wanted}

    def _recover(self, book, version, listing, dataset, missing):
        """Download missing earlier candles by the same route and rules as Backtest."""
        try:
            if os.getenv("KANASU_ANGELONE_LOCAL_HISTORY"):
                mapping = broker_binding(book, listing)
                registered = local_candles(dataset, listing, mapping, dict(missing))
                if registered:
                    archive = self.service.history.archive
                    with archive.connection(True) as db:
                        archive.write(db, [
                            (dataset, bar, {"source": "angelone", "mapping": mapping.id,
                                            "acquisition": "Registered local Angel One history"})
                            for bar in registered.values()
                        ], version, "Registered local Angel One history", confirm=True)
            gaps = periods(missing)
            recover(self.service, book, version, listing, dataset, gaps, lambda _: None)
        except (Conflict, ValueError, ConnectionError, TimeoutError):
            pass  # What is still missing is shown as unavailable candles.

    def _today(self, book, listing, dataset, slots):
        if self.service.config.historical_source_policy == HistoricalSourcePolicy.LOCAL_ONLY:
            return {}
        try:
            grant = permit(dataset, "obtain", "use")
            binding = broker_binding(book, listing)
            start, end = slots[0][0], slots[-1][1]
            daily = dataset.interval == "1d"
            if daily:  # Angel One stamps a daily candle at the start of its day.
                start = start.astimezone(IST).replace(hour=0, minute=0, second=0, microsecond=0)
            found = fetch(
                listing,
                binding.model_copy(update={"start": min(binding.start, start),
                                           "known": min(binding.known, start)}),
                dataset.interval, Period(start=start, end=end),
                provider_exchange(listing),
                delay=max(1, self.service.config.historical_request_delay_sec,
                          grant.get("spacing_seconds", 1)),
            )
        except (Conflict, KeyError, ValueError, RuntimeError, ConnectionError, TimeoutError):
            return {}
        if daily:
            days = {a.astimezone(IST).date(): a for a, _ in slots}
            return {
                days[day]: Candle(days[day], c.open, c.high, c.low, c.close, c.volume)
                for c in found if (day := c.timestamp.astimezone(IST).date()) in days
            }
        wanted = {a for a, _ in slots}
        return {c.timestamp.astimezone(IST): c for c in found if c.timestamp in wanted}
