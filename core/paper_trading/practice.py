"""Saved candles played back as prices, for Practice mode (M11 section 11)."""

import json
import sqlite3
from contextlib import closing
from datetime import date, datetime, timedelta
from pathlib import Path

from core.entities.candle import Candle
from core.market_data.selection import MINUTES

STEP = timedelta(seconds=10)  # market time between two played prices


class SavedCandles:
    """The owner's saved candle file. It is only ever opened for reading."""

    def __init__(self, path):
        self.path = Path(path).resolve()
        self.keys = {}
        for (key,) in self._query("SELECT DISTINCT dataset_key FROM candles", ()):
            values = json.loads(key)
            if "symbol" in values and values.get("timeframe") in MINUTES:
                self.keys[values["symbol"], values["timeframe"]] = key

    def _query(self, sql, values):
        if not self.path.exists():
            return []
        with closing(sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)) as db:
            return db.execute(sql, values).fetchall()

    def intervals(self, symbol, largest):
        """Saved candle sizes that fit inside largest, the biggest first."""
        return sorted(
            (
                interval for name, interval in self.keys
                if name == symbol and MINUTES[largest] % MINUTES[interval] == 0
                and (interval == "1d") == (largest == "1d")
            ),
            key=MINUTES.get, reverse=True,
        )

    def candles(self, symbol, interval, first: date, last: date):
        key = self.keys.get((symbol, interval))
        if key is None:
            return []
        rows = self._query(
            "SELECT timestamp_iso,open_price,high_price,low_price,close_price,volume "
            "FROM candles WHERE dataset_key=? AND timestamp_iso>=? AND timestamp_iso<? "
            "ORDER BY timestamp_iso",
            (key, first.isoformat(), (last + timedelta(days=1)).isoformat()),
        )
        return [Candle(datetime.fromisoformat(row[0]), *row[1:]) for row in rows]

    def days(self, symbols):
        """Days with candles saved in normal hours, so an evening session does not count."""
        found = set()
        for (symbol, interval), key in self.keys.items():
            if symbol in symbols:
                hours = "" if interval == "1d" else (
                    " AND substr(timestamp_iso,12,5)>='09:15' AND substr(timestamp_iso,12,5)<'15:30'"
                )
                found.update(
                    date.fromisoformat(day) for (day,) in self._query(
                        "SELECT DISTINCT substr(timestamp_iso,1,10) FROM candles "
                        "WHERE dataset_key=?" + hours, (key,),
                    )
                )
        return sorted(found)

    def slots(self, symbol, interval, wanted):
        """Candles for (start, end) slots, built from smaller candles where needed."""
        found = {}
        if not wanted:
            return found
        first, last = wanted[0][0].date(), wanted[-1][0].date()
        for size in self.intervals(symbol, interval):
            missing = [slot for slot in wanted if slot[0] not in found]
            if not missing:
                break
            saved = {c.timestamp: c for c in self.candles(symbol, size, first, last)}
            width = timedelta(minutes=MINUTES[size])
            for start, end in missing:
                count = max(1, -(-(end - start) // width))
                parts = [saved.get(start + i * width) for i in range(count)]
                if all(parts):
                    found[start] = Candle(
                        start, parts[0].open, max(p.high for p in parts),
                        min(p.low for p in parts), parts[-1].close,
                        sum(p.volume for p in parts),
                    )
        return found


def price_path(candles, width):
    """(time, price, volume so far) inside each candle: open, low, high, then close.

    The low comes first, so when a stop and a target are both inside one candle
    the stop is taken first.
    """
    path, traded = [], 0.0
    count = max(4, width // STEP)
    low, high = count // 3, 2 * count // 3
    marks = (0, low, high, count - 1)
    for candle in candles:
        prices = (candle.open, candle.low, candle.high, candle.close)
        for index in range(count):
            leg = 0 if index <= low else 1 if index <= high else 2
            begin, end = marks[leg], marks[leg + 1]
            price = prices[leg] + (prices[leg + 1] - prices[leg]) * (index - begin) / (end - begin)
            at = candle.timestamp + (index * STEP if index else timedelta(seconds=1))
            if index == count - 1:
                at = candle.timestamp + width - timedelta(seconds=1)
            path.append((at, round(price, 2), traded + candle.volume * (index + 1) / count))
        traded += candle.volume
    return path
