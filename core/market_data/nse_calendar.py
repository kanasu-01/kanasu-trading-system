"""NSE cash-market holidays and special sessions, from the exchange's own circulars.

Each date carries the circular that notified it. The circulars are published at
https://nsearchives.nseindia.com/content/circulars/<number>.pdf, for example
CMTR71775.pdf for NSE/CMTR/71775. Add each new year when NSE notifies it, together
with any later change and special session. Never add a date without its circular.
"""

from datetime import date, datetime, time, timedelta

from core.market_data.reference import IST, Session


FIRST = date(2015, 1, 1)
LAST = date(2027, 12, 31)

# Circular number -> the date NSE issued it.
_ISSUED = {
    "CMTR/28337": date(2014, 12, 12), "CMTR/28939": date(2015, 2, 20),
    "CMTR/31047": date(2015, 10, 30), "CMTR/31297": date(2015, 12, 7),
    "CMTR/33424": date(2016, 10, 17), "CMTR/33746": date(2016, 12, 5),
    "CMTR/35993": date(2017, 10, 4), "CMTR/36475": date(2017, 12, 12),
    "CMTR/39216": date(2018, 10, 23),
    "CMTR/39612": date(2018, 12, 7),"CMTR/40536": date(2019, 3, 26),
    "MSD/42319": date(2019, 10, 7), "CMTR/42483": date(2019, 10, 23),
    "CMTR/42877": date(2019, 12, 11), "CMTR/43290": date(2020, 1, 22),
    "CMTR/46230": date(2020, 11, 2), "CMTR/46623": date(2020, 12, 11),
    "CMTR/50050": date(2021, 10, 21), "CMTR/50560": date(2021, 12, 10),
    "CMTR/54023": date(2022, 10, 11), "CMTR/54757": date(2022, 12, 8),
    "CMTR/57285": date(2023, 6, 27), "CMTR/59124": date(2023, 10, 27),
    "CMTR/59722": date(2023, 12, 12), "CMTR/60338": date(2024, 1, 19),
    "MSD/60340": date(2024, 1, 19), "MSD/60677": date(2024, 2, 14),
    "CMTR/61518": date(2024, 4, 8), "MSD/61893": date(2024, 5, 7),
    "CMTR/64628": date(2024, 10, 19), "CMTR/64960": date(2024, 11, 8),
    "CMTR/65587": date(2024, 12, 13), "CMTR/65729": date(2024, 12, 23),
    "CMTR/70319": date(2025, 9, 22), "CMTR/71775": date(2025, 12, 12),
    "CMTR/72260": date(2026, 1, 12), "CMTR/72349": date(2026, 1, 16),
    "CMTR/76941": date(2026, 10, 19), "CMTR/78111": date(2026, 12, 22),
}

# Weekday closures, by the circular that notified them. Weekend holidays are listed
# only where a Muhurat session was held on them.
_HOLIDAYS = {
    "CMTR/28337": "2015-01-26 2015-02-17 2015-03-06 2015-04-02 2015-04-03 2015-04-14 "
                  "2015-05-01 2015-09-17 2015-09-25 2015-10-02 2015-10-22 2015-11-11 "
                  "2015-11-12 2015-11-25 2015-12-25",
    "CMTR/31297": "2016-01-26 2016-03-07 2016-03-24 2016-03-25 2016-04-14 2016-04-15 "
                  "2016-04-19 2016-07-06 2016-08-15 2016-09-05 2016-09-13 2016-10-11 "
                  "2016-10-12 2016-10-30 2016-10-31 2016-11-14",
    "CMTR/33746": "2017-01-26 2017-02-24 2017-03-13 2017-04-04 2017-04-14 2017-05-01 "
                  "2017-06-26 2017-08-15 2017-08-25 2017-10-02 2017-10-19 2017-10-20 "
                  "2017-12-25",
    "CMTR/36475": "2018-01-26 2018-02-13 2018-03-02 2018-03-29 2018-03-30 2018-05-01 "
                  "2018-08-15 2018-08-22 2018-09-13 2018-09-20 2018-10-02 2018-10-18 "
                  "2018-11-07 2018-11-08 2018-11-23 2018-12-25",
    "CMTR/39612":"2019-03-04 2019-03-21 2019-04-17 2019-04-19 2019-05-01 2019-06-05 "
                  "2019-08-12 2019-08-15 2019-09-02 2019-09-10 2019-10-02 2019-10-08 "
                  "2019-10-27 2019-10-28 2019-11-12 2019-12-25",
    "CMTR/40536": "2019-04-29",
    "MSD/42319": "2019-10-21",
    "CMTR/42877": "2020-02-21 2020-03-10 2020-04-02 2020-04-06 2020-04-10 2020-04-14 "
                  "2020-05-01 2020-05-25 2020-10-02 2020-11-14 2020-11-16 2020-11-30 "
                  "2020-12-25",
    "CMTR/46623": "2021-01-26 2021-03-11 2021-03-29 2021-04-02 2021-04-14 2021-04-21 "
                  "2021-05-13 2021-07-21 2021-08-19 2021-09-10 2021-10-15 2021-11-04 "
                  "2021-11-05 2021-11-19",
    "CMTR/50560": "2022-01-26 2022-03-01 2022-03-18 2022-04-14 2022-04-15 2022-05-03 "
                  "2022-08-09 2022-08-15 2022-08-31 2022-10-05 2022-10-24 2022-10-26 "
                  "2022-11-08",
    "CMTR/54757": "2023-01-26 2023-03-07 2023-03-30 2023-04-04 2023-04-07 2023-04-14 "
                  "2023-05-01 2023-08-15 2023-09-19 2023-10-02 2023-10-24 2023-11-12 "
                  "2023-11-14 2023-11-27 2023-12-25",
    "CMTR/57285": "2023-06-29",  # Moved from 28 June.
    "CMTR/59722": "2024-01-26 2024-03-08 2024-03-25 2024-03-29 2024-04-11 2024-04-17 "
                  "2024-05-01 2024-06-17 2024-07-17 2024-08-15 2024-10-02 2024-11-01 "
                  "2024-11-15 2024-12-25",
    "CMTR/60338": "2024-01-22",
    "CMTR/61518": "2024-05-20",
    "CMTR/64960": "2024-11-20",
    "CMTR/65587": "2025-02-26 2025-03-14 2025-03-31 2025-04-10 2025-04-14 2025-04-18 "
                  "2025-05-01 2025-08-15 2025-08-27 2025-10-02 2025-10-21 2025-10-22 "
                  "2025-11-05 2025-12-25",
    "CMTR/71775": "2026-01-26 2026-03-03 2026-03-26 2026-03-31 2026-04-03 2026-04-14 "
                  "2026-05-01 2026-05-28 2026-06-26 2026-09-14 2026-10-02 2026-10-20 "
                  "2026-11-08 2026-11-10 2026-11-24 2026-12-25",
    "CMTR/72260": "2026-01-15",
    "CMTR/78111": "2027-01-26 2027-03-10 2027-03-22 2027-03-26 2027-04-14 2027-04-15 "
                  "2027-04-19 2027-05-17 2027-06-16 2027-10-29",
}

_FULL_DAY = ("09:15-15:30",)
_DR_SITE = ("09:15-10:00", "11:30-12:30")

# (date, continuous trading hours, phase, circular). The 2027 Muhurat hours have not
# been notified yet.
_SESSIONS = (
    ("2015-02-28", _FULL_DAY, "Special", "CMTR/28939"),  # Union Budget
    ("2015-11-11", ("17:45-18:45",), "Muhurat", "CMTR/31047"),
    ("2016-10-30", ("18:30-19:30",), "Muhurat", "CMTR/33424"),
    ("2017-10-19", ("18:30-19:30",), "Muhurat", "CMTR/35993"),
    ("2018-11-07", ("17:30-18:30",), "Muhurat", "CMTR/39216"),
    ("2019-10-27",("18:15-19:15",), "Muhurat", "CMTR/42483"),
    ("2020-02-01", _FULL_DAY, "Special", "CMTR/43290"),  # Union Budget
    ("2020-11-14", ("18:15-19:15",), "Muhurat", "CMTR/46230"),
    ("2021-11-04", ("18:15-19:15",), "Muhurat", "CMTR/50050"),
    ("2022-10-24", ("18:15-19:15",), "Muhurat", "CMTR/54023"),
    ("2023-11-12", ("18:15-19:15",), "Muhurat", "CMTR/59124"),
    ("2024-01-20", _FULL_DAY, "Special", "MSD/60340"),
    ("2024-03-02", _DR_SITE, "Special", "MSD/60677"),
    ("2024-05-18", _DR_SITE, "Special", "MSD/61893"),
    ("2024-11-01", ("18:00-19:00",), "Muhurat", "CMTR/64628"),
    ("2025-02-01", _FULL_DAY, "Special", "CMTR/65729"),  # Union Budget
    ("2025-10-21", ("13:45-14:45",), "Muhurat", "CMTR/70319"),
    ("2026-02-01", _FULL_DAY, "Special", "CMTR/72349"),  # Union Budget
    # Shares in the closing auction session stop at 15:15; the rest at 15:30.
    ("2026-11-08", ("14:20-15:30",), "Muhurat", "CMTR/76941"),
)


def _session(day, hours, phase, circular):
    start, end = (datetime.combine(day, time.fromisoformat(t), IST) for t in hours)
    issued = datetime.combine(_ISSUED[circular], time(), IST)
    return Session(start=start, end=end, known=issued, source="NSE/" + circular,
                   exchange="NSE", segment="EQ", phase=phase)


def _build():
    days = {}
    for circular, listed in _HOLIDAYS.items():
        for text in listed.split():
            day = date.fromisoformat(text)
            closed = datetime.combine(day, time(), IST)
            days.setdefault(day, []).append(Session(
                start=closed, end=closed + timedelta(days=1),
                known=datetime.combine(_ISSUED[circular], time(), IST),
                source="NSE/" + circular, exchange="NSE", segment="EQ", phase="Holiday",
            ))
    for text, windows, phase, circular in _SESSIONS:
        day = date.fromisoformat(text)
        days.setdefault(day, []).extend(
            _session(day, window.split("-"), phase, circular) for window in windows
        )
    return {day: tuple(rows) for day, rows in days.items()}


_DAYS = _build()


# NSE's closing auction (NSE/CMTR/74466): from 3 August 2026, a stock with derivative
# contracts trades continuously only until 15:15. The stocks are those of NSE's derivative
# list, https://nsearchives.nseindia.com/content/fo/fo_mktlots.csv, as read on the date
# below. Read it again when NSE adds or removes stocks.
CLOSING_AUCTION_FROM = date(2026, 8, 3)
CLOSING_AUCTION_CLOSE = time(15, 15)
CLOSING_AUCTION_SOURCE = "NSE/CMTR/74466; NSE derivative list read 30-12-2026"
CLOSING_AUCTION_SYMBOLS = frozenset("""
360ONE ABB ABCAPITAL ACUTAAS ADANIENSOL ADANIENT ADANIGREEN ADANIPORTS ADANIPOWER ALKEM
AMBER AMBUJACEM ANANDRATHI ANGELONE APARINDS APLAPOLLO APOLLOHOSP ASHOKLEY ASIANPAINT ASTRAL
ATHERENERG AUBANK AUROPHARMA AXISBANK BAJAJ-AUTO BAJAJFINSV BAJFINANCE BANDHANBNK BANKBARODA
BANKINDIA BDL BEL BHARATFORG BHARTIARTL BHEL BIOCON BLUESTARCO BOSCHLTD BPCL BRITANNIA BSE
CAMS CANBK CDSL CGPOWER CHOLAFIN CIPLA COALINDIA COCHINSHIP COFORGE COLPAL CONCOR COROMANDEL
CROMPTON CUB CUMMINSIND CUPID DABUR DATAPATTNS DELHIVERY DIVISLAB DIXON DLF DMART DRREDDY
EICHERMOT ENRIN ETERNAL FEDERALBNK FORCEMOT FORTIS GAIL GLENMARK GMRAIRPORT GODFRYPHLP
GODREJCP GODREJPROP GRASIM GROWW GVT&D HAL HAVELLS HBLENGINE HCLTECH HDFCAMC HDFCBANK
HDFCLIFE HEROMOTOCO HINDALCO HINDPETRO HINDUNILVR HINDZINC HYUNDAI ICICIBANK ICICIGI
ICICILIFE IDEA IDFCFIRSTB INDHOTEL INDIANB INDIGO INDUSINDBK INDUSTOWER INFY IOC IRFC ITC
JINDALSTEL JIOFIN JSWENERGY JSWSTEEL JUBLFOOD KALYANKJIL KARURVYSYA KAYNES KEI KFINTECH
KOTAKBANK KPITTECH LAURUSLABS LENSKART LICHSGFIN LICI LLOYDSME LODHA LT LTF LTM LUPIN M&M
MAHABANK MANAPPURAM MANKIND MARICO MARUTI MAXHEALTH MAZDOCK MCX MFSL MOTHERSON MOTILALOFS
MPHASIS MUTHOOTFIN NAM-INDIA NATIONALUM NAUKRI NAVINFLUOR NBCC NESTLEIND NHPC NMDC NTPC
NYKAA OBEROIRLTY OFSS OIL ONGC PAGEIND PATANJALI PAYTM PERSISTENT PETRONET PFC PGEL
PHOENIXLTD PIDILITIND PIIND PNB PNBHOUSING POLICYBZR POLYCAB POWERGRID POWERINDIA PREMIERENE
PRESTIGE RADICO RBLBANK RECLTD RELIANCE RVNL SAGILITY SAIL SBICARD SBILIFE SBIN SHREECEM
SHRIRAMFIN SIEMENS SOLARINDS SONACOMS SRF SUNPHARMA SUPREMEIND SUZLON SWIGGY SYRMA
TATACONSUM TATAELXSI TATAPOWER TATASTEEL TCS TDPOWERSYS TECHM TIINDIA TITAN TMPV TORNTPHARM
TRENT TVSMOTOR UJJIVANSFB ULTRACEMCO UNIONBANK UNITDSPR UNOMINDA UPL VBL VEDL VMM VOLTAS
WAAREEENER WIPRO WOCKPHARMA YESBANK ZYDUSLIFE
""".split())


def closing_auction(listing, session):
    """The session ending at 15:15 where the stock's closing auction starts then."""
    end = session.end.astimezone(IST)
    if (
        (listing.exchange, listing.segment) != ("NSE", "EQ")
        or session.phase != "Regular"
        or session.instrument == listing.id  # The listing's own record decides.
        or listing.symbol not in CLOSING_AUCTION_SYMBOLS
        or end.date() < CLOSING_AUCTION_FROM
        or end.time() != time(15, 30)
    ):
        return session
    return session.model_copy(update={
        "end": datetime.combine(end.date(), CLOSING_AUCTION_CLOSE, IST),
        "source": CLOSING_AUCTION_SOURCE,
    })


def records(listing, day):
    """The exchange's holiday and special session records for one listing and day."""
    if (listing.exchange, listing.segment) != ("NSE", "EQ"):
        return ()
    return _DAYS.get(day, ())


def uncovered_years(listing, first, last):
    """Years in the range for which Kanasu holds no exchange calendar."""
    if (listing.exchange, listing.segment) != ("NSE", "EQ"):
        return []
    return [y for y in range(first.year, last.year + 1) if not FIRST.year <= y <= LAST.year]
