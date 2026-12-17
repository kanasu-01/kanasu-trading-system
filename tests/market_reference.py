"""Isolated authorized reference examples for admission and browser tests."""

from datetime import timedelta
from pathlib import Path

from core.market_data.reference import (
    Binding,
    Catalogue,
    Coverage,
    Listing,
    Members,
    Session,
    Spot,
)
from tests.api.test_saved_backtest import START

DAY = START.replace(hour=0, minute=0)
END = START + timedelta(minutes=375)
FACT = dict(
    start=DAY, end=DAY + timedelta(days=1), known=DAY, source="Fixture exchange"
)
CASH = "NSE-EQ-RELIANCE"
ABC = "NSE-EQ-ABC"


def example():
    def equity(key, symbol, exchange="NSE"):
        return Listing(
            **FACT,
            id=key,
            symbol=symbol,
            name="Reliance Industries" if symbol == "RELIANCE" else symbol,
            kind="Equity",
            exchange=exchange,
            segment="EQ",
            lot=1,
            tick="0.05",
            status="Active",
        )

    listings = [
        equity(CASH, "RELIANCE"),
        equity("BSE-EQ-R", "RELIANCE", "BSE"),
        equity(ABC, "ABC"),
        Listing(
            **FACT,
            id="N50",
            name="Nifty 50",
            symbol="NIFTY",
            exchange="NSE",
            segment="EQ",
            kind="Index",
            status="Active",
        ),
    ]
    for n in (1, 2, 3):
        expiry = END + timedelta(days=28 * n)
        terms = dict(
            **FACT,
            name="Nifty contract",
            exchange="NSE",
            segment="FO",
            underlying="N50",
            lot=25,
            tick="0.05",
            multiplier=1,
            status="Active",
            settlement="Cash",
            cutoff=expiry,
            expiry=expiry.date(),
            cycles=("Monthly",),
        )
        listings.append(
            Listing(**terms, id=f"F{n}", symbol=f"NIFTY{n}FUT", kind="Future")
        )
        for side in ("Call", "Put"):
            for strike in (100, 110, 130):
                code = f"{side}{n}-{strike}"
                listings.append(
                    Listing(
                        **terms,
                        id=code,
                        symbol="NIFTY" + code,
                        kind="Option",
                        strike=strike,
                        side=side,
                    )
                )
    return Catalogue(
        source="Controlled fixture",
        verified=END,
        listings=listings,
        bindings=[
            Binding(
                **FACT,
                id="a",
                instrument=ABC,
                provider="angelone",
                token="provider-abc",
            ),
            Binding(**FACT, id="b", instrument=CASH, provider="angelone", token="one"),
        ],
        sessions=[
            Session(
                start=START,
                end=END,
                known=DAY,
                source="Fixture calendar",
                exchange=exchange,
                segment=segment,
                phase="Regular",
            )
            for exchange, segment in (("NSE", "EQ"), ("BSE", "EQ"), ("NSE", "FO"))
        ],
        membership=[Members(**FACT, index="NIFTY 50", members=[CASH, ABC])],
        coverage=[
            Coverage(
                **FACT, interval=t, instrument=k, revision="sample-1", state="Available"
            )
            for t in ("5m", "15m")
            for k in (CASH, "N50", ABC, "Call1-110")
        ],
        prices=[
            Spot(
                instrument="N50", at=START, known=START, price=105, source="Sample spot"
            )
        ],
    )


def seed(store):
    path = Path("reference.json")
    path.write_text(example().model_dump_json())
    assert store.update(path)
