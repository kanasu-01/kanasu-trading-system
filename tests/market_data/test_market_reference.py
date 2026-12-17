from datetime import time, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from api.activity_service import ActivityService
from core.config.app_config import AppConfig
from core.market_data.admission import CheckedHistory, backtest, paper_window
from core.market_data.historical_coverage import TimeRange
from core.market_data.historical_retrieval import IncompleteHistoricalCoverageError
from core.market_data.market_store import MarketStore, Save, verify_market
from core.market_data.reference import Catalogue, Rule
from core.market_data.selection import (
    Observation,
    Selection,
    aggregate,
    inspect_selection,
    related,
    role_status,
    schedule,
    sessions,
)
from core.research.activities import Conflict
from tests.api.test_activities import run
from tests.api.test_owner_security import browser, signin
from tests.api.test_owner_security import store as owner_store  # noqa: F401
from tests.api.test_saved_backtest import LocalFixture
from tests.market_reference import ABC, CASH, DAY, END, START, example, seed

HALF = START + timedelta(minutes=30)
RANGE = TimeRange(START, END)


def change(book, **fields):
    return Catalogue.model_validate(book.model_copy(update=fields).model_dump())


@pytest.fixture
def service(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("RESEARCH_DATABASE_PATH", "research.sqlite")
    app = ActivityService(AppConfig(research_database_path="research.sqlite"))
    seed(app.market)
    return app


def rule(**fields):
    return Rule(
        **(
            dict(underlying="N50", kind="Option", expiry="Nearest", side="Call")
            | fields
        )
    )


def test_listing_identity_lifecycle_and_units():
    b = example()
    eq = b.listings[0]
    assert b.listing("BSE-EQ-R", START).id != eq.id
    assert not b.listing("N50", START).executable(START)
    assert b.listing("N50", START).active(START)
    for update in [
        dict(price_unit="paise"),
        dict(exchange="NYSE"),
        dict(lot=0),
        dict(tick=-10),
    ]:
        with pytest.raises(ValueError):
            type(eq).model_validate(eq.model_dump() | update)
    for update in [
        dict(status=s)
        for s in ("Suspended", "Unknown", "Delisted", "Expired", "Pending")
    ] + [dict(listed=END.date() + timedelta(days=1)), dict(tick=None)]:
        assert not eq.model_copy(update=update).executable(START)
    first = eq.model_copy(update=dict(end=HALF))
    later = eq.model_copy(
        update=dict(start=HALF, symbol="NEW", lot=10, tick=Decimal(1))
    )
    b = change(b, listings=(first, later, *b.listings[1:]))
    assert b.listing(CASH, START).lot == 1
    assert b.listing(CASH, HALF).lot == 10
    assert (
        b.registry(HALF)
        .resolve_symbol(symbol="NEW", exchange="NSE", at=HALF)
        .instrument_id
        == CASH
    )
    with pytest.raises(ValueError):
        change(b, listings=(*b.listings, eq))


def test_provider_changes_no_overlap_gaps_reuse():
    book = example()
    a, b = book.bindings
    first = a.model_copy(update=dict(end=HALF))
    second = a.model_copy(update=dict(id="new", token="new", start=HALF))
    reuse = a.model_copy(update=dict(id="reuse", instrument=CASH, start=HALF))
    with pytest.raises(ValueError):
        change(book, bindings=(a, second))
    with pytest.raises(ValueError):
        change(book, bindings=(a, reuse))

    def resolve(rows):
        return (
            change(book, bindings=rows)
            .registry(END)
            .resolve_bindings(instrument_id=ABC, provider="angelone", request=RANGE)
        )

    assert [
        r.binding.provider_instrument_id for r in resolve((first, second, reuse))
    ] == [a.token, "new"]
    with pytest.raises(ValueError):
        resolve((first, second.model_copy(update=dict(known=END))))


@pytest.mark.parametrize(
    "side,money,steps,want",
    [
        ("Call", "ATM", 0, 110),
        ("Put", "ATM", 0, 110),
        ("Call", "OTM", 1, 130),
        ("Put", "OTM", 1, 100),
        ("Call", "ITM", 1, 100),
        ("Put", "ITM", 1, 130),
    ],
)
def test_step_direction_and_no_lookahead(side, money, steps, want):
    b = example()
    original = b.prices[0]
    b = change(
        b,
        prices=(
            original,
            original.model_copy(update=dict(at=HALF, known=HALF, price=Decimal(130))),
        ),
    )
    contract, price = b.resolve(rule(side=side, money=money, steps=steps), START)
    assert price == original and contract.strike == want
    assert b.resolve(rule(), HALF)[0].strike == 130 and contract.strike == want


@pytest.mark.parametrize(
    "expiry,idx", [("Near month", 1), ("Next month", 2), ("Far month", 3)]
)
def test_known_expiries(expiry, idx):
    b = example()
    f, price = b.resolve(Rule(underlying="N50", kind="Future", expiry=expiry), START)
    assert f.id == f"F{idx}" and not price
    fixed = rule(expiry="Fixed", date_of_expiry=f.expiry, money="Fixed", strike=100)
    assert change(b, prices=()).resolve(fixed, START)[0].id == f"Call{idx}-100"
    assert (
        b.resolve(rule(expiry="Next monthly"), START)[0].expiry
        == b.listing("F2", START).expiry
    )
    assert not f.active(f.cutoff)


def test_missing_not_substituted_and_role_checks():
    b = example()
    for choice in [
        rule(expiry="Current weekly"),
        rule(money="Fixed", strike=101),
        rule(money="OTM", steps=2),
    ]:
        with pytest.raises(ValueError):
            b.resolve(choice, START)
    with pytest.raises(ValueError, match="Spot"):
        change(b, prices=()).resolve(rule(), START)
    for left, right, valid in [
        ("N50", "F1", True),
        ("F1", "Put1-110", True),
        ("F1", "F2", False),
        ("N50", "N50", False),
        (CASH, "F1", False),
        ("Put1-110", "Put1-110", True),
        ("Put1-110", "Call1-110", False),
    ]:
        assert related(b.listing(left, START), b.listing(right, START)) == valid
    result = inspect_selection(
        b, Selection(signal="N50", rule=rule(), at=START, through=END), END
    )
    assert (
        result["execution"]["id"] == "Call1-110"
        and result["simulation"] == "Unsupported"
    )
    assert set(result["data"].values()) == {"Available"}
    with pytest.raises(ValueError):
        inspect_selection(b, Selection(signal="N50", execution="N50", at=START), END)


def test_membership_and_knowledge():
    b = example()
    old = b.membership[0]
    before = old.model_copy(update=dict(end=HALF))
    after = old.model_copy(update=dict(start=HALF, members=(ABC,), reconstructed=True))
    choice = Selection(
        signal=CASH, execution=CASH, at=START, through=END, index="NIFTY 50"
    )
    data = inspect_selection(change(b, membership=(before, after)), choice, END)
    assert [CASH in s["members"] for s in data["membership"]] == [True, False]
    with pytest.raises(ValueError, match="membership"):
        inspect_selection(
            change(
                b,
                membership=(
                    before,
                    after.model_copy(update=dict(known=HALF + timedelta(minutes=1))),
                ),
            ),
            choice,
            END,
        )


@pytest.mark.parametrize(
    "phase",
    ["Holiday", "Pre-open", "Auction", "Post-market", "Break", "Halt", "No trades"],
)
def test_closed_and_interruptions(phase):
    b = example()
    event = b.sessions[0].model_copy(
        update=dict(phase=phase, start=HALF, known=HALF, instrument=CASH)
    )
    b = change(b, sessions=(*b.sessions, event))
    assert b.session(b.listing(CASH, START), START).end == END
    with pytest.raises(ValueError):
        b.session(b.listing(CASH, HALF), HALF)
    assert list(sessions(b, CASH, RANGE)) == [TimeRange(START, HALF)]
    with pytest.raises(ValueError, match="Calendar"):
        list(sessions(change(b, sessions=()), CASH, RANGE))


def test_schedule_special_and_settlement():
    s = (
        example()
        .sessions[0]
        .model_copy(
            update=dict(
                phase="Muhurat",
                settlement_holiday=True,
                end=END.replace(hour=13, minute=0),
            )
        )
    )
    assert schedule(s, before=15, expiry=DAY.date()).time() == time(12, 45)
    assert schedule(s, after=30, weekdays=[0]) == HALF
    assert schedule(s, fixed=time(9, 45)) == HALF
    with pytest.raises(ValueError):
        schedule(s, fixed=time(14, 0))
    with pytest.raises(ValueError):
        schedule(s, after=10, weekdays=[1])


def bars():
    for i in range(375):
        a = START + timedelta(minutes=i)
        end = a + timedelta(minutes=1)
        yield Observation(
            start=a,
            end=end,
            available=end,
            instrument=CASH,
            basis="raw",
            open=i + 1,
            close=i + 2,
            high=i + 3,
            low=i,
            volume=10,
            interest=i,
        )


@pytest.mark.parametrize(
    "interval,count",
    [
        ("1m", 375),
        ("3m", 125),
        ("5m", 75),
        ("10m", 38),
        ("15m", 25),
        ("30m", 13),
        ("1h", 7),
        ("1d", 1),
    ],
)
def test_observations(interval, count):
    s = example().sessions[0]
    rows = list(aggregate(s, bars(), interval, END))
    assert len(rows) == count and all(r[2] == "Complete" for r in rows)
    last = rows[-1][3]
    assert (last.close, last.high, last.interest, last.end) == (376, 377, 374, END)
    if interval == "1h":
        assert (last.volume, last.open, last.low) == (150, 361, 360)


def test_gaps_forming_and_incompatible():
    s = example().sessions[0]
    rows = list(bars())
    assert next(aggregate(s, rows, "1h", HALF))[2:] == ("Forming", None)
    assert next(aggregate(s, rows[1:], "1h", END))[2:] == ("Incomplete", None)
    coarse = next(aggregate(s, rows, "1h", END))[3]
    with pytest.raises(ValueError):
        list(aggregate(s, [coarse], "5m", END))
    with pytest.raises(ValueError):
        list(
            aggregate(
                s,
                [rows[0].model_copy(update=dict(basis="split")), *rows[1:]],
                "1h",
                END,
            )
        )
    with pytest.raises(ValueError):
        Selection(signal=CASH, execution=CASH, at=START, strategy="5m", resolution="3m")


def test_admission_and_coverage(service):
    b = example()
    c = b.coverage[0]
    assert role_status(b, CASH, "3m", RANGE, END) == "Unknown"
    assert (
        role_status(
            change(b, coverage=(c.model_copy(update=dict(end=HALF)),)),
            CASH,
            "5m",
            RANGE,
            END,
        )
        == "Partially available"
    )
    assert paper_window(service.store.path, "RELIANCE", START, "one").end == END
    with pytest.raises(ValueError):
        paper_window(service.store.path, "RELIANCE", START, "wrong")
    with pytest.raises(ValueError):
        paper_window(service.store.path, "RELIANCE", END, "one")
    with pytest.raises(Conflict):
        service.submit(
            str(uuid4()), run().model_copy(update={"instrument_id": "BSE-EQ-R"})
        )
    request = run()
    guard = CheckedHistory(LocalFixture(), backtest(service.market, request))
    assert len(guard.retrieve(request, RANGE)) == 5
    with pytest.raises(IncompleteHistoricalCoverageError):
        CheckedHistory(
            LocalFixture(),
            backtest(service.market, request.model_copy(update=dict(timeframe="5m"))),
        ).retrieve(request.model_copy(update=dict(timeframe="5m")), RANGE)


def test_versions_conflicts_and_recovery(service, tmp_path, monkeypatch):
    s = service.market
    g = Save(key=uuid4(), version=0, name="Original", members=[CASH])
    assert s.save(g) == s.save(g)
    with pytest.raises(ValueError):
        Save(key=uuid4(), version=0, name="Twice", members=[CASH, CASH])
    choice = Selection(
        signal=CASH, execution=CASH, at=START, group=str(g.key), revision=1
    )
    pinned = s.save(Save(key=uuid4(), version=0, name="Pinned", selection=choice))
    edit = g.model_copy(update=dict(version=1, name="Revision", members=(ABC,)))
    s.save(edit)
    with pytest.raises(Conflict):
        s.save(edit.model_copy(update=dict(name="Lost")))
    s.save(edit.model_copy(update=dict(version=2, deleted=True)))
    assert s.records()[0][-2] == pinned
    assert not s.update(tmp_path / "missing")
    b = example()
    path = tmp_path / "next"
    path.write_text(
        change(b, verified=END + timedelta(minutes=1), coverage=()).model_dump_json()
    )
    assert not s.update(path)
    path.write_text(change(b, verified=END + timedelta(minutes=1)).model_dump_json())
    with monkeypatch.context() as m:

        def fail(*args):
            raise RuntimeError("interrupt before commit")

        m.setattr("core.market_data.market_store.check", fail)
        with pytest.raises(RuntimeError):
            s.update(path)
    reopened = MarketStore(service.store)
    assert reopened.current() == (b, 1)
    assert (
        reopened.update(path)
        and reopened.current()[1] == 2
        and reopened.current(1)[0] == b
    )
    with service.store.connection() as db:
        verify_market(db)


def test_private_preview_no_execution(service, request):
    owner = request.getfixturevalue("owner_store")
    with browser() as client:
        assert client.get("/api/market").status_code in (401, 403)
        signin(client, owner)
        items = client.get("/api/market", params=dict(at=START.isoformat())).json()[
            "items"
        ]
        assert len(items) == len(example().listings)
        choice = Selection(signal="N50", at=START, rule=rule())
        assert (
            client.post(
                "/api/market/preview", json=choice.model_dump(mode="json")
            ).json()["execution"]["id"]
            == "Call1-110"
        )
        assert (
            client.put(
                "/api/market",
                json=Save(
                    key=uuid4(), version=0, name="Test", selection=choice
                ).model_dump(mode="json"),
            ).status_code
            == 200
        )
        assert not client.get("/api/market").json()["items"]
        assert not service.store.history()


def test_paper_session_evidence_and_late_ticks(service):
    from core.market_data.admission import eligible_update, record_paper
    from core.market_data.market_store import read

    data = {}
    window = paper_window(service.store.path, "RELIANCE", START, "one", evidence=data)
    assert eligible_update(window, START, START, "5m")
    assert not eligible_update(window, START, HALF, "5m")
    assert not eligible_update(window, HALF, START, "5m")
    assert not eligible_update(window, END, END + timedelta(seconds=1), "5m")
    record_paper(service.store.path, "live-sample", data)
    record_paper(service.store.path, "live-sample", data)
    with service.store.connection() as db:
        verify_market(db)
        assert read(db, "paper:live-sample")["market"]["execution"] == CASH
    assert service.market.records()[0] == []


def test_session_choices_and_warmup():
    b = example()
    choice = Selection(
        signal=CASH,
        execution=CASH,
        at=START,
        relative="Before close",
        minutes=15,
        weekday="Monday",
        warmup=DAY - timedelta(days=1),
    )
    report = inspect_selection(b, choice, END)
    assert report["at"] == (END - timedelta(minutes=15)).isoformat()
    assert (
        report["data"]["Signal"] == "Available"
        and "Calendar unknown" in report["data"]["Warm-up"]
    )
    with pytest.raises(ValueError):
        inspect_selection(b, choice.model_copy(update={"expiry_day": True}), END)
    for index in ("SENSEX", "NIFTY BANK"):
        members = b.membership[0].model_copy(update=dict(index=index))
        assert (
            change(b, membership=(members,)).universe(index, RANGE)[0].snapshot.members
        )


def test_minute_history_drives_existing_backtest_inputs():
    from core.entities.candle import Candle
    from core.market_data.admission import history
    from core.runtime.dataset_context import DatasetContext

    b = example()
    coverage = b.coverage[0].model_copy(update=dict(interval="1m"))
    b = change(b, coverage=(coverage,))
    period = TimeRange(START, HALF)
    evidence = history(b, 1, "RELIANCE", "15m", period)

    class Minutes:
        def retrieve(self, context, request):
            assert context.timeframe == "1m"
            return [
                Candle(row.start, row.open, row.high, row.low, row.close, row.volume)
                for row in list(bars())[:30]
            ]

    results = CheckedHistory(Minutes(), evidence).retrieve(
        DatasetContext("RELIANCE", "15m", "Asia/Kolkata"), period
    )
    assert len(results) == 2 and results[0].close == 16 and results[1].volume == 150


def test_unsupported_ambiguous_and_recheck(service, tmp_path):
    b = example()
    copy = b.listings[0].model_copy(update=dict(id="another"))
    from core.market_data.admission import history

    with pytest.raises(Conflict):
        history(change(b, listings=(*b.listings, copy)), 1, "RELIANCE", "15m", RANGE)
    data = backtest(service.market, run())
    path = tmp_path / "release"
    path.write_text(change(b, verified=END + timedelta(minutes=1)).model_dump_json())
    assert service.market.update(path)
    with pytest.raises(Conflict, match="changed"):
        backtest(service.market, run(), data)
    assert not service.market.update("reference.json")
    assert service.market.current()[1] == 2
    with pytest.raises(Conflict):
        paper_window(service.store.path, "RELIANCE", START, "one")


def test_missing_volume_and_last_verified_interest():
    rows = list(bars())
    rows[0] = rows[0].model_copy(update=dict(volume=None))
    rows[4] = rows[4].model_copy(update=dict(interest=None))
    first = next(aggregate(example().sessions[0], rows, "5m", END))[3]
    assert first.volume is None and first.interest == 3


def test_resolved_contract_reconciles_existing_ledger_without_retargeting(tmp_path):
    from core.execution.brokerage_model import BrokerageResult
    from core.execution.execution_feedback import ConfirmedExecution
    from core.portfolio.financial_records import Account, Allocation
    from core.portfolio.paper_records import PaperChange, PaperFinancialStore

    account = Account(1, "PAPER", "example")
    book = example()
    initial, reference = book.resolve(rule(), START)
    ledger = PaperFinancialStore(tmp_path / "isolated", owner_id=1)
    ledger.initialize(PaperChange(account, "initial", START, "OPEN", amount=1000))
    allocation = Allocation(account, "sample", "rev-1", initial.id, "one")

    def event(action, at, price, net=None):
        fill = ConfirmedExecution(
            action,
            initial.id,
            at,
            price,
            price,
            initial.lot,
            BrokerageResult(1, 1, 2),
            net,
        )
        return PaperChange(account, action, at, "FILL", allocation, action, fill=fill)

    entry = event("BUY", START + timedelta(minutes=1), 10)
    first = ledger.append(entry)
    assert first.available == 748 and ledger.append(entry) == first
    later = reference.model_copy(update=dict(price=Decimal(130), known=HALF, at=HALF))
    changed = change(book, prices=(reference, later))
    assert changed.resolve(rule(), HALF)[0].id != initial.id
    assert ledger.recover(account).holdings[0].allocation.symbol == initial.id
    expected = (12 - 10) * initial.lot * initial.multiplier - 4
    final = ledger.append(event("SELL", HALF, 12, float(expected)))
    assert (
        final.realized_pnl == expected
        and final.available == 1046
        and not final.holdings
    )
