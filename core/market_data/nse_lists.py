"""NSE's published NIFTY 50 members and listing dates, read when the owner asks for them."""

import csv
import io
from datetime import datetime
from urllib.request import Request, urlopen

from core.research.activities import Conflict

NIFTY_50 = "https://nsearchives.nseindia.com/content/indices/ind_nifty50list.csv"
EQUITIES = "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv"
# NSE's file server refuses requests that do not look like a browser.
AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Kanasu"
LIMIT = 5_000_000


def table(url, columns):
    try:
        with urlopen(Request(url, headers={"User-Agent": AGENT}), timeout=20) as reply:
            body = reply.read(LIMIT + 1)
        if len(body) > LIMIT:
            raise ValueError("The file is too large.")
        rows = [
            {name.strip(): (value or "").strip() for name, value in row.items() if name}
            for row in csv.DictReader(io.StringIO(body.decode("utf-8-sig"), newline=""))
        ]
        if not rows or not columns <= rows[0].keys():
            raise ValueError("The file has a different layout.")
    except (OSError, ValueError, csv.Error) as exc:
        raise Conflict("NSE's list could not be read. Try again later.") from exc
    return rows


def nifty_50():
    """(symbol, ISIN) for each of NSE's current NIFTY 50 members, in NSE's order."""
    rows = table(NIFTY_50, {"Symbol", "ISIN Code"})
    if not 45 <= len(rows) <= 55:
        raise Conflict("NSE's NIFTY 50 list looks incomplete. Try again later.")
    return [(row["Symbol"], row["ISIN Code"]) for row in rows]


def listing_dates():
    """NSE listing date by symbol."""
    dates = {}
    for row in table(EQUITIES, {"SYMBOL", "DATE OF LISTING"}):
        try:
            dates[row["SYMBOL"]] = datetime.strptime(row["DATE OF LISTING"], "%d-%b-%Y").date()
        except ValueError:
            continue
    return dates
