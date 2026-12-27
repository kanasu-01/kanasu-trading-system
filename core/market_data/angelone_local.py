"""Read administrator-registered Angel One SQLite downloads."""

import os
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path

from core.market_data.archive import PriceBar
from core.market_data.reference import IST
from core.market_data.selection import MINUTES
from core.research.activities import Conflict


def candles(dataset, listing, binding, windows):
    if not windows:
        return {}
    result = {}
    first, last = min(windows).date().isoformat(), max(windows).date().isoformat()
    for location in filter(None, os.getenv("KANASU_ANGELONE_LOCAL_HISTORY", "").split(os.pathsep)):
        try:
            path = Path(location).resolve()
            with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
                db.execute("PRAGMA trusted_schema=OFF")
                db.execute("BEGIN")
                metadata = dict(db.execute("SELECT field, value FROM source"))
                if metadata.get("instrument") != dataset.instrument or metadata.get("interval") != dataset.interval:
                    continue
                if any(metadata.get(k) != value for k, value in {
                    "symbol": f"{listing.symbol}-EQ",
                    "exchange": listing.exchange,
                    "isin": listing.isin,
                    "provider": "Angel One SmartAPI",
                    "instrument_master_binding": binding.id,
                    "timezone": "Asia/Kolkata",
                    "price_basis": dataset.basis,
                }.items()):
                    raise Conflict("Verify the registered local Angel One source, binding and price basis.")
                for raw in db.execute(
                    "SELECT ts, open, high, low, close, volume FROM candles "
                    "WHERE substr(ts, 1, 10) BETWEEN ? AND ? ORDER BY ts", (first, last),
                ):
                    timestamp = datetime.fromisoformat(raw[0])
                    if timestamp.tzinfo is None:
                        raise Conflict("The registered Angel One source has a timestamp without an offset.")
                    timestamp = timestamp.astimezone(IST)
                    if timestamp not in windows:
                        continue
                    if dataset.interval != "1d" and windows[timestamp] - timestamp != timedelta(
                        minutes=MINUTES[dataset.interval]
                    ):
                        # The file only records opens, so it cannot attest a shorter bar.
                        continue
                    bar = PriceBar(start=timestamp, end=windows[timestamp], open=raw[1],
                                   high=raw[2], low=raw[3], close=raw[4], volume=raw[5]).check_candle()
                    if bar.volume is None or (timestamp in result and result[timestamp] != bar):
                        raise Conflict(f"Conflicting or unverified local Angel One candle at {timestamp.isoformat()}.")
                    result[timestamp] = bar
        except Conflict:
            raise
        except (ValueError, OSError, sqlite3.Error) as exc:
            raise Conflict("Kanasu could not read the registered local Angel One history source.") from exc
    return result
