"""One named setup with several stocks (M9.8.13 points 2.2 and 2.6 to 2.10)."""

from datetime import date, timedelta
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from pydantic import ValidationError

from api import backtest_application, named_history
from api.activity_service import ActivityService
from api.main import app
from api.models.backtest_models import BacktestRunRequest
from api.models.backtesting_workflow import StartSetup
from core.config.app_config import AppConfig
from core.entities.candle import Candle
from core.execution.charge_schedule import ChargeProfile
from core.execution.instructions import ExecutionSettings
from core.market_data import nse_lists
from core.market_data.archive import Archive, Dataset, PriceBar
from core.market_data.reference import Catalogue
from core.research.activities import Conflict, configuration
from core.walk_forward import standalone
from core.strategies.library import Action, Binding, NamedSetup, Selection, Stock, manage, save_setup
from core.strategies.policies import Blocked, Size
from tests import test_backup
from tests.api.test_owner_security import browser
from tests.market_reference import ABC, START, example
from tests.research.test_m94d_claimed_research_job_executor import StaticIdentityProvider
from tests.strategies.test_library import example_draft, publish

backup = test_backup.env

XYZ = "XYZ"
LATER = START + timedelta(days=1)


def test_fixed_money_buys_whole_shares_and_says_why_it_cannot():
    size = Size(method="Capital", amount=20000)
    values = dict(stop=None, equity=Decimal(200000), available=Decimal(200000), lot=1,
                  multiplier=Decimal(1), costs=lambda n: (Decimal(0), Decimal(0)))
    assert size.quantity(entry=Decimal(300), unit_funds=Decimal(300), **values) == 66
    with pytest.raises(Blocked, match="more than the ₹20,000.00 set for one trade"):
        size.quantity(entry=Decimal(25000), unit_funds=Decimal(25000), **values)


def test_exit_only_strategy_accepts_fixed_money():
    draft = example_draft(2)
    draft.rules.update(style="Positional", leave=None, cutoff=None)
    draft.rules["long"].update(protectionEnabled=False, protections=[],
                               sizes=[{"method": "Capital", "amount": 1000}])
    draft.resolve()
    draft.rules["long"]["sizes"] = [{"method": "Equity %", "amount": 10}]
    with pytest.raises(ValueError, match="fixed money"):
        draft.resolve()


def test_a_setup_keeps_each_stock_once_and_starts_with_the_first():
    values = dict(name="List", revision=1, exchange="NSE", signal=ABC, interval="5m",
                  capital=1000, settings=ExecutionSettings(resolution="5m"))
    one, two = Stock(instrument=ABC, symbol="ABC"), Stock(instrument=XYZ, symbol="XYZ")
    setup = NamedSetup(**values, stocks=(one, two))
    assert setup.single(XYZ).signal == XYZ and setup.single(XYZ).stocks == ()
    with pytest.raises(Conflict):
        setup.single("Other")
    for wrong in ((one, one), (two, one)):
        with pytest.raises(ValidationError):
            NamedSetup(**values, stocks=wrong)
    with pytest.raises(ValidationError):
        NamedSetup(**values, stocks=(one,), stock_list="NIFTY 50")
    # Earlier setups are stored exactly as before.
    assert "stocks" not in NamedSetup(**values).model_dump(mode="json")


def two_stock_book():
    full = example()
    listing = full.listing(ABC, START)
    session = full.session(listing, START)
    length = timedelta(minutes=60)
    first = listing.model_copy(update={"end": LATER + length})
    second = first.model_copy(update={"id": XYZ, "symbol": "XYZ", "name": "XYZ", "isin": None})
    bindings = [b for b in full.bindings if b.instrument == ABC]
    other = [b.model_copy(update={"id": b.id + "-x", "instrument": XYZ, "token": b.token + "9"})
             for b in bindings]
    coverage = [c.model_copy(update={"end": LATER + length}) for c in full.coverage if c.instrument == ABC]
    return Catalogue.model_validate(full.model_dump() | {
        "listings": [first, second],
        "sessions": [session.model_copy(update={"end": START + length}),
                     session.model_copy(update={"start": LATER, "end": LATER + length})],
        "bindings": [*bindings, *other],
        "membership": (), "prices": (),
        "coverage": [*coverage, *(c.model_copy(update={"instrument": XYZ}) for c in coverage)],
    })


class Prices:
    """ABC trades near ₹100 and XYZ near ₹5,000. Both cross up once on the second day."""

    def retrieve(self, context, period):
        base = 5000 if context.symbol == "XYZ" else 100
        rows = []
        for day in (START, LATER):
            for offset in range(0, 60, 5):
                at = day + timedelta(minutes=offset)
                if period.start <= at < period.end:
                    close = base + 1 if day == LATER and offset == 5 else base
                    rows.append(Candle(at, base, base + 1, base - 1, close, 1000))
        return rows


def test_one_start_tests_every_stock_and_shows_them_together(backup, monkeypatch):
    monkeypatch.setattr(backtest_application, "GitSoftwareIdentityProvider", StaticIdentityProvider)
    monkeypatch.setattr(backtest_application, "create_historical_source", lambda _: Prices())
    service = ActivityService(AppConfig(
        research_database_path="research.sqlite3", historical_database_path="history.sqlite3",
        research_artifact_root="artifacts",
    ))
    book = two_stock_book()
    path = Path("two-stocks.json")
    path.write_text(book.model_dump_json(), encoding="utf-8")
    assert service.market.update(path)
    monkeypatch.setattr(app.state, "activities", service, raising=False)
    client = browser()
    assert client.post("/api/auth/login", json={
        "username": "owner", "password": backup.password,
    }).status_code == 200

    draft = example_draft(2)
    draft.rules.update(style="Positional", leave=None, cutoff=None)
    draft.rules["long"].update(protectionEnabled=False, protections=[],
                               sizes=[{"method": "Capital", "amount": 1000}])
    strategy, key = uuid4(), uuid4()
    setup = NamedSetup(
        name="Both", revision=2, exchange="NSE", signal=ABC, interval="5m", capital=10000,
        settings=ExecutionSettings(resolution="5m", charges=ChargeProfile(name="Zero", mode="Zero")),
        stocks=(Stock(instrument=ABC, symbol="ABC"), Stock(instrument=XYZ, symbol="XYZ")),
    )
    with backup.owner.transaction() as (db, now):
        publish(db, strategy, draft)
        manage(db, strategy, 1, uuid4(), now, Action(kind="Make reusable"), lambda _: (False, False))
        wrong = setup.model_copy(update={"stocks": (setup.stocks[0], Stock(instrument=XYZ, symbol="NO"))})
        with pytest.raises(Conflict, match="Verify NO"):
            save_setup(db, strategy, key, wrong, 2, uuid4(), now, book)
        assert save_setup(db, strategy, key, setup, 2, uuid4(), now, book) == 1

    body = StartSetup(strategy=strategy, setup=key, version=1,
                      first=LATER.date(), last=LATER.date()).model_dump(mode="json")

    def submit(request_id, url="/api/backtesting/setups/start"):
        return client.post(url, json=body, headers={"X-Request-ID": str(request_id)})

    run = uuid4()
    started = submit(run)
    assert started.status_code == 202, started.text
    assert started.json()["run"] == str(run)
    assert submit(run).json() == started.json()
    queued = client.get(f"/api/backtesting/runs/{run}").json()
    assert [(r["symbol"], r["state"]) for r in queued["rows"]] == [("ABC", "queued"), ("XYZ", "queued")]
    assert (queued["stocks"], queued["finished"]) == (2, 0)

    first = service.store.claim()
    assert service.store.claim() is None  # The next stock waits for this one.
    service.execute(first)
    service.execute(service.store.claim())
    for row in service.store.group(str(run)):
        assert row["state"] == "completed", row["reason"]
        assert configuration(row)["group"]["id"] == str(run)
    table = client.get(f"/api/backtesting/runs/{run}").json()
    abc, xyz = table["rows"]
    assert abc["figures"]["trades"] == 1 and abc["figures"]["days"] == 1
    assert abc["figures"]["first"] == abc["figures"]["last"] == LATER.date().isoformat()
    assert xyz["figures"]["trades"] == 0 and xyz["figures"]["profit"] == 0
    assert table["totals"]["tested"] == 2 and table["totals"]["trades"] == 1
    assert table["totals"]["median_return_pct"] == abc["figures"]["average_return_pct"]
    assert table["finished"] == 2
    bought = backtest_application.get_saved_backtest(abc["evidence"])
    trade = bought.trades[0]
    # Whole shares for ₹1,000 at the price paid, which includes slippage.
    assert trade.quantity == int(1000 // trade.entry_price) and bought.initial_capital == 10000
    dear = backtest_application.get_saved_backtest(xyz["evidence"])
    assert not dear.trades
    listed = client.get("/api/backtesting/runs").json()[0]
    assert listed["id"] == str(run)
    assert (listed["done"], listed["waiting"], listed["failed"], listed["stopped"]) == (2, 0, 0, 0)
    assert listed["results"] == [abc["evidence"], xyz["evidence"]]
    shown = client.get("/api/activities").json()["activities"]
    assert {item["run"] for item in shown} == {str(run)}

    again = uuid4()
    assert submit(again).status_code == 202
    stopped = client.post(f"/api/backtesting/runs/{again}/stop", headers={"X-Request-ID": str(uuid4())})
    assert stopped.status_code == 200, stopped.text
    assert {row["state"] for row in service.store.group(str(again))} == {"cancelled"}

    # One Start runs Walk-Forward on each stock (M10 2.4 and 3.1).
    monkeypatch.setattr(standalone, "IN_SAMPLE", 4)
    monkeypatch.setattr(standalone, "OUT_SAMPLE", 2)
    walked = uuid4()
    started = submit(walked, "/api/walk-forward/start")
    assert started.status_code == 202, started.text
    assert submit(walked, "/api/walk-forward/start").json() == started.json()
    assert submit(run, "/api/walk-forward/start").status_code == 409
    waiting = client.get(f"/api/walk-forward/runs/{walked}").json()
    assert [row["state"] for row in waiting["rows"]] == ["queued", "queued"]
    service.execute(service.store.claim())
    service.execute(service.store.claim())
    for row in service.store.group(str(walked)):
        assert row["state"] == "completed", row["reason"]
    table = client.get(f"/api/walk-forward/runs/{walked}").json()
    abc, xyz = table["rows"]
    assert abc["figures"]["windows"] >= 1 and abc["figures"]["first"] <= abc["figures"]["last"]
    assert xyz["figures"]["trades"] == 0 and xyz["figures"]["combined_return_pct"] == 0
    assert table["totals"]["tested"] == 2
    assert table["totals"]["windows"] == abc["figures"]["windows"] + xyz["figures"]["windows"]
    saved = client.get(f"/api/walk-forward/results/{abc['evidence']}")
    assert saved.status_code == 200 and saved.json()["symbol"] == "ABC", saved.text
    # Backtest and Walk-Forward runs are listed apart.
    assert [item["id"] for item in client.get("/api/walk-forward/runs").json()] == [str(walked)]
    assert str(walked) not in [item["id"] for item in client.get("/api/backtesting/runs").json()]
    assert client.get(f"/api/backtesting/runs/{walked}").status_code == 409

    monkeypatch.setattr(nse_lists, "nifty_50", lambda: [("ABC", "unknown"), ("GONE", "x")])
    monkeypatch.setattr(nse_lists, "listing_dates", lambda: {"XYZ": date(2020, 1, 2)})
    found = client.get("/api/backtesting/stocks/nifty50").json()
    # ABC has no ISIN recorded here, so it is matched by its symbol.
    assert found["missing"] == ["GONE"] and found["stocks"][0]["instrument"] == ABC
    picked = client.post("/api/backtesting/stocks/listed", json={"instruments": [XYZ]})
    assert picked.json() == [{"instrument": XYZ, "symbol": "XYZ", "listed": "2020-01-02"}]


def test_nse_lists_are_read_by_their_headings(monkeypatch):
    files = {
        nse_lists.EQUITIES: "SYMBOL,NAME OF COMPANY, SERIES, DATE OF LISTING\nJIOFIN,Jio,EQ,21-AUG-2023\n",
        nse_lists.NIFTY_50: "Company Name,Industry,Symbol,Series,ISIN Code\n"
        + "".join(f"C,I,S{n},EQ,INE{n}\n" for n in range(50)),
    }

    def opened(request, timeout):
        return BytesIO(files[request.full_url].encode())

    monkeypatch.setattr(nse_lists, "urlopen", opened)
    assert nse_lists.listing_dates() == {"JIOFIN": date(2023, 8, 21)}
    assert nse_lists.nifty_50()[:2] == [("S0", "INE0"), ("S1", "INE1")]
    files[nse_lists.NIFTY_50] = "<html>refused</html>"
    with pytest.raises(Conflict, match="could not be read"):
        nse_lists.nifty_50()


@pytest.mark.parametrize("traded_before", [False, True])
def test_a_listed_stock_starts_on_its_listing_date(backup, monkeypatch, traded_before):
    full = example()
    close = timedelta(minutes=375)
    item = full.listing(ABC, START).model_copy(
        update={"start": START, "known": START, "end": LATER + close, "lot": None, "tick": None}
    )
    book = full.model_copy(update={"listings": (item,), "sessions": ()})
    archive = Archive("history.sqlite3")
    dataset = Dataset(instrument=ABC, interval="5m", source="angelone")
    step = timedelta(minutes=5)
    days = (START, LATER) if traded_before else (LATER,)
    stored = [(dataset, PriceBar(start=day + n * step, end=day + (n + 1) * step, open=100,
               high=101, low=99, close=100, volume=10), {"source": "angelone"})
              for day in days for n in range(75)]
    with archive.connection(True) as db:
        archive.write(db, stored, 1, "Fixture", confirm=True, book=book)
    service = SimpleNamespace(market=SimpleNamespace(current=lambda _: (book, 1)),
                              history=SimpleNamespace(archive=archive), config=AppConfig())
    selection = Selection(identity=uuid4(), revision=1, execution=ExecutionSettings(
        resolution="5m", charges=ChargeProfile(name="Fixture zero", mode="Zero")
    ))
    binding = Binding(selection=selection, definition=example_draft(2), values={"trend": "2"})
    request = BacktestRunRequest(
        symbol="ABC", instrument_id=ABC, timeframe="5m", strategy_id=str(selection.identity),
        start=LATER, end=LATER + close, timezone="Asia/Kolkata", initial_capital=10000,
        strategy_params=selection,
    )
    monkeypatch.setattr(named_history, "recover", lambda *args: [])
    scored, market, warmup, _ = named_history.prepare(
        service, request, binding, 1, lambda stage: None, listed=LATER.date()
    )
    assert scored.start == LATER and market["gaps"] == []
    if traded_before:
        # NSE's date is later than the first candles held, so those still prepare indicators.
        assert warmup["start"] == START.isoformat() and "short_history" not in market
    else:
        assert warmup is None and market["short_history"]
    with pytest.raises(named_history.MissingCandles, match="after the chosen dates"):
        named_history.prepare(
            service, request, binding, 1, lambda stage: None, listed=LATER.date() + timedelta(days=9)
        )
