"""Every saved candle, for Practice (M11 section 11).

Two places hold saved candles in the same file: the older saved history, and the
records that Paper Trading and Backtest save. Practice plays both. It only reads.
Where both hold the same candle, the record counts, as it does in Backtest.
"""

from datetime import datetime, time, timedelta

from api.named_history import as_candle
from core.market_data.archive import Archive, Dataset
from core.market_data.reference import IST
from core.market_data.selection import MINUTES
from core.paper_trading.practice import SavedCandles


class AllSavedCandles(SavedCandles):
    def __init__(self, path, market):
        super().__init__(path)
        self.archive = Archive(self.path)
        self.market = market
        self.seen = None  # the newest record read so far
        self.records = {}  # (symbol, interval) -> (dataset, days in normal hours)

    def _read(self):
        """The records by stock and candle size, read again when they change."""
        with self.archive.connection() as db:
            if db is None:
                return self.records
            latest = db.execute("SELECT max(revision) FROM historical_events").fetchone()[0]
            if latest == self.seen:
                return self.records
            book, _ = self.market.current()
            if not book:
                return self.records
            symbols = {i.id: i.symbol for i in book.listings if i.exchange == "NSE"}
            found = {}
            for key, start in db.execute(
                "SELECT e.dataset, json_extract(c.value, '$.bar.start') "
                "FROM historical_events e, json_each(e.payload, '$.changes') c"
            ):
                dataset = Dataset.model_validate_json(key)
                symbol = symbols.get(dataset.instrument)
                if not symbol or dataset.source != "angelone" or dataset.basis != "raw":
                    continue
                days = found.setdefault((symbol, dataset.interval), (dataset, set()))[1]
                at = datetime.fromisoformat(start).astimezone(IST)
                # An evening session does not make a day a trading day.
                if dataset.interval == "1d" or time(9, 15) <= at.time() < time(15, 30):
                    days.add(at.date())
            self.records, self.seen = found, latest
        return self.records

    def intervals(self, symbol, largest):
        sizes = set(super().intervals(symbol, largest))
        sizes.update(
            interval for name, interval in self._read()
            if name == symbol and MINUTES[largest] % MINUTES[interval] == 0
            and (interval == "1d") == (largest == "1d")
        )
        return sorted(sizes, key=MINUTES.get, reverse=True)

    def candles(self, symbol, interval, first, last):
        found = {c.timestamp: c for c in super().candles(symbol, interval, first, last)}
        held = self._read().get((symbol, interval))
        if held:
            start = datetime.combine(first, time(), IST)
            end = datetime.combine(last + timedelta(days=1), time(), IST)
            with self.archive.connection() as db:
                rows = self.archive.read(db, held[0], start, end)
            for at, row in rows.items():
                # A disputed or incomplete record is not played.
                if row["disputed"] or row["bar"].volume is None:
                    found.pop(at, None)
                else:
                    found[at] = as_candle(row)
        return [found[at] for at in sorted(found)]

    def days(self, symbols):
        found = set(super().days(symbols))
        for (symbol, _), (_, days) in self._read().items():
            if symbol in symbols:
                found.update(days)
        return sorted(found)
