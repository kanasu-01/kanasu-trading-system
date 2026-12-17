import json
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import pytest

from api import history_service
from api.activity_service import ActivityService
from core.config.app_config import AppConfig
from core.config.historical_source_policy import HistoricalSourcePolicy
from core.entities.candle import Candle
from core.market_data.admission import CheckedHistory, backtest
from core.market_data.archive import Archive, Dataset, PriceBar, combine
from core.market_data.historical_coverage import TimeRange
from core.market_data.history_csv import Import, exchange, export_csv
from core.market_data.history_plan import RequestPlan, inspect
from core.research.activities import Conflict
from core.runtime.dataset_context import DatasetContext
from tests.api.test_activities import run
from tests.api.test_owner_security import browser, signin
from tests.api.test_owner_security import store as owner_store  # noqa: F401
from tests.market_reference import ABC, CASH, END, START, example, seed
from tests.test_backup import env as backup_env  # noqa: F401

MIN = timedelta(minutes=1)
DATA = Dataset(instrument=CASH, source="angelone", interval="1m")
RANGE = TimeRange(START, END)


@pytest.fixture
def rights(tmp_path, monkeypatch):
    path = tmp_path / "rights"
    path.write_text(
        json.dumps(
            {
                "angelone": dict(
                    until="2099-01-01T00:00:00Z",
                    through=END.isoformat(),
                    instruments=[CASH, ABC, "Call1-110"],
                    convention="IST open INR",
                    intervals=["1m", "1d", "15m"],
                    use=True,
                    retain=True,
                    backup=True,
                    export=True,
                    obtain=True,
                    spacing_seconds=1,
                    exchange={CASH: "NSE", ABC: "NSE"},
                    **{"import": True, "from": START.isoformat()},
                )
            }
        )
    )
    monkeypatch.setenv("KANASU_HISTORY_RIGHTS", str(path))
    monkeypatch.setattr(history_service, "connected", lambda: True)
    monkeypatch.setattr(history_service, "backup", lambda: "controlled")
    return path


@pytest.fixture
def service(tmp_path, monkeypatch, rights):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("RESEARCH_DATABASE_PATH", "research.sqlite")
    app = ActivityService(AppConfig(research_database_path="research.sqlite"))
    seed(app.market)
    return app.history


def values(indices, d=DATA):
    for i in indices:
        a = START + i * MIN
        yield (
            d,
            PriceBar(
                start=a,
                end=a + MIN,
                open=100,
                high=102,
                low=99,
                close=101,
                volume=10,
                interest=i,
            ),
            {"source": d.source},
        )


def store(archive, indices):
    with archive.connection(True) as db:
        return archive.write(db, values(indices), 1, "test", confirm=True)


def check(archive, interval="1m"):
    with archive.connection() as db:
        return inspect(
            archive,
            db,
            example(),
            DATA.model_copy(update={"interval": interval}),
            RANGE,
        )


def choice(**kwargs):
    return RequestPlan(
        **(
            {
                "instruments": [CASH],
                "intervals": ["1m"],
                "start": START,
                "end": END,
                "source": "angelone",
            }
            | kwargs
        )
    )


def upload(content, **kwargs):
    return Import(
        **(
            {
                "start": START,
                "end": END,
                "files": [{"name": "sample.csv", "content": content}],
                "unit": "INR",
                "zone": "IST",
                "boundary": "open",
                "dataset": DATA,
            }
            | kwargs
        )
    )


def csv_row(close):
    return upload(
        f"timestamp,open,high,low,close,volume,interest\n{START.isoformat()},100,102,99,{close},10,0"
    )


def apply(service, request):
    preview = exchange(service.market, service.archive, request)
    return exchange(
        service.market,
        service.archive,
        request.model_copy(update={"confirmation": preview["confirmation"]}),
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
        ("1d", 0),
    ],
)
def test_resolution_and_short_close(service, interval, count):
    store(service.archive, range(375))
    result = check(service.archive, interval)
    assert result["verified"] == count
    if count:
        assert result["bars"][-1]["bar"].end == END
        assert result["bars"][-1]["bar"].interest == 374
        assert sum(v["bar"].volume for v in result["bars"]) == 3750
    else:
        assert result["status"] == "Missing"
    combine.cache_clear()
    assert check(service.archive, interval) == result


def test_gaps_partial_response_retry_and_duplicate(service, monkeypatch):
    store(service.archive, [i for i in range(375) if i not in range(45, 50)])
    request = choice(intervals=["15m"])
    proposal = service.preview(request)
    assert proposal["results"][0]["verified"] == 24
    (task,) = proposal["tasks"]
    assert (
        task["start"] == (START + 45 * MIN).isoformat()
        and task["end"] == (START + 50 * MIN).isoformat()
    )
    calls = []

    def fetch(item, binding, interval, period, exchange):
        calls.append(period)
        return [
            Candle(START + i * MIN, 100, 102, 99, 101, 10)
            for i in (range(45, 49) if len(calls) == 1 else [49])
        ]

    monkeypatch.setattr(history_service, "fetch", fetch)
    j = service.start(request, "one", proposal["token"])
    assert service.start(request, "two", proposal["token"]) == j
    service.control("one", "pause")
    service.step()
    assert not calls
    service.control("one", "resume")
    service.step()
    service.step()
    assert check(service.archive)["verified"] == 374
    assert service.start(request, "one", proposal["token"])["state"] == "partial"
    service.control("one", "retry")
    with service.store.connection(True) as db:
        job = history_service.get(db, "one")
        job["next"] = 0
        history_service.save(db, job)
    service.step()
    service.step()
    assert calls[1].start == START + 49 * MIN and len(calls) == 2
    assert check(service.archive, "15m")["status"] == "Complete"
    assert not service.preview(request)["tasks"]


def test_local_policy_and_independent_daily(service):
    service.service.config.historical_source_policy = HistoricalSourcePolicy.LOCAL_ONLY
    request = choice(intervals=["1m", "1d"])
    assert not service.preview(request)["tasks"]
    service.service.config.historical_source_policy = HistoricalSourcePolicy.LOCAL_FIRST
    assert len(service.preview(request)["tasks"]) == 2
    store(service.archive, range(375))
    assert [r["interval"] for r in service.preview(request)["tasks"]] == ["1d"]
    assert len(service.preview(choice(refresh=True))["tasks"]) == 1


def test_csv_preview_provenance_reimport_and_restricted_export(service, rights):
    req = csv_row(101)
    assert exchange(service.market, service.archive, req)["accepted"] == 1
    assert not service.archive.path.exists()
    assert apply(service, req)["accepted"] == 1
    assert apply(service, req)["duplicates"] == 1
    csv = export_csv(service.archive, example(), DATA, RANGE)
    assert apply(service, upload(csv, zone="offset"))["duplicates"] == 1
    rights.write_text("{}")
    with pytest.raises(Conflict):
        export_csv(service.archive, example(), DATA, RANGE)


@pytest.mark.parametrize(
    "change", ["bad", "103", "-1", "100.011", "NaN", "Infinity", ""]
)
def test_invalid_prices(service, change):
    report = exchange(service.market, service.archive, csv_row(change))
    assert report["rejected"] == 1 and not report["accepted"]


def test_correction_and_pinned_research(service):
    store(service.archive, range(375))
    request = run()
    pin = backtest(service.market, request)
    assert apply(service, csv_row(102))["conflicts"] == 1
    with pytest.raises(Conflict):
        backtest(service.market, request)
    revised = csv_row(102).model_copy(update={"correction": "Exchange notice verified"})
    assert apply(service, revised)["accepted"] == 1
    assert pin == backtest(service.market, request, pin)
    assert (
        pin["archive"]["revision"]
        != backtest(service.market, request)["archive"]["revision"]
    )
    assert (
        len(
            CheckedHistory(None, pin, service.market).retrieve(
                DatasetContext("RELIANCE", "15m", "Asia/Kolkata"),
                TimeRange(request.start, request.end),
            )
        )
        == 5
    )


def test_write_interruption_and_corruption(service):
    archive = service.archive
    store(archive, [0])
    with pytest.raises(InterruptedError), archive.connection(True) as db:
        archive.write(db, values([1]), 1, "test", confirm=True)
        raise InterruptedError
    assert check(archive)["verified"] == 1
    with archive.connection(True) as db:
        db.execute("UPDATE historical_events SET digest='x'")
    with pytest.raises(Conflict):
        check(archive)


def test_access_loss_cancel_restart_and_limits(service, monkeypatch):
    request = choice()
    plan = service.preview(request)
    service.start(request, "test", plan["token"])
    service.control("test", "cancel")
    service.step()
    service.control("test", "retry")
    monkeypatch.setattr(history_service, "connected", lambda: False)
    service.step()
    with service.store.connection(True) as db:
        job = history_service.get(db, "test")
        assert job["state"] == "failed" and "Reconnect" in job["note"]
        history_service.update(db, job, "running")
    service.recover()
    assert service.start(request, "test", plan["token"])["state"] == "interrupted"
    service.control("test", "retry")
    monkeypatch.setattr("core.market_data.archive.MIN_FREE", 10**30)
    service.step()
    assert "storage" in service.start(request, "test", plan["token"])["note"]


def test_group_and_point_in_time_index(service):
    result = service.preview(choice(instruments=[], index="NIFTY 50"))
    assert {r["instrument"] for r in result["results"]} == {ABC, CASH}


def test_restore_incremental_history(request, rights):
    env = request.getfixturevalue("backup_env")
    archive = Archive(Path("history.sqlite3"))
    store(archive, [0, 1])
    one = env.service.create()
    assert not env.service.create()["new_objects"]
    store(archive, [2])
    two = env.service.create()
    assert two["new_objects"] == 1
    for point, count in [(one, 2), (two, 3)]:

        def inspect_copy(paths, count=count):
            assert check(Archive(paths["history"]))["verified"] == count

        env.service.verify(point["id"], inspect=inspect_copy)


def test_protected_check_and_confirm(service, request):
    owner = request.getfixturevalue("owner_store")
    with browser() as client:
        assert client.get("/api/market/history").status_code in (401, 403)
        signin(client, owner)
        req = csv_row(101).model_dump(mode="json")
        preview = client.post("/api/market/history/import", json=req)
        assert preview.status_code == 200, preview.text
        assert not client.get("/api/market/history").json()["datasets"]
        req["confirmation"] = preview.json()["confirmation"]
        assert client.post("/api/market/history/import", json=req).json()["confirmed"]
        report = client.post(
            "/api/market/history/check", json=choice().model_dump(mode="json")
        )
        assert report.json()["results"][0]["verified"] == 1
        assert not client.get("/api/market/history").json()["jobs"]


def test_csv_lost_reply_and_stale_preview(service):
    request = csv_row(101)
    report = exchange(service.market, service.archive, request)
    confirmed = request.model_copy(update={"confirmation": report["confirmation"]})
    assert exchange(service.market, service.archive, confirmed)["accepted"] == 1
    assert exchange(service.market, service.archive, confirmed)["replayed"]
    with pytest.raises(Conflict):
        exchange(
            service.market,
            service.archive,
            csv_row(102).model_copy(update={"confirmation": report["confirmation"]}),
        )
    assert check(service.archive)["verified"] == 1


def test_close_convention_exact_contract_and_column_mapping(service):
    d = DATA.model_copy(update={"instrument": "Call1-110"})
    req = upload(
        "Time,open,high,low,close,volume\n2026-01-05T03:46Z,100,102,99,101,25",
        boundary="close",
        zone="UTC",
        columns={"timestamp": "Time"},
        dataset=d,
    )
    assert apply(service, req)["sample"][0].start == START
    assert not check(service.archive)["verified"]
    with pytest.raises(Conflict):
        apply(
            service,
            req.model_copy(
                update={"dataset": d.model_copy(update={"instrument": "Call2-110"})}
            ),
        )


def test_daily_comparison_and_adjusted_separation(service):
    store(service.archive, range(375))
    report = apply(
        service,
        csv_row(102).model_copy(
            update={"dataset": DATA.model_copy(update={"interval": "1d"})}
        ),
    )
    assert "differ" in report["coverage"]["warnings"][0]
    assert (
        apply(
            service,
            csv_row(102).model_copy(
                update={"dataset": DATA.model_copy(update={"basis": "adjusted"})}
            ),
        )["accepted"]
        == 1
    )
    assert check(service.archive)["bars"][0]["bar"].close == 101


def test_disputed_minute_never_satisfies_or_repeats_acquisition(service):
    store(service.archive, range(375))
    apply(service, csv_row(102))
    proposal = service.preview(choice(intervals=["15m"]))
    assert not proposal["tasks"] and proposal["results"][0]["disputed"]
    with pytest.raises(Conflict):
        apply(
            service, csv_row(100).model_copy(update={"correction": "Unrecorded price"})
        )


def test_no_trades_halt_and_incomplete_calendar(service):
    book = example()
    first = book.sessions[0]
    for reason in ("Halt", "No trades", "Break"):
        exception = first.model_copy(
            update={"phase": reason, "start": START + MIN, "end": START + 6 * MIN}
        )
        revised = book.model_copy(update={"sessions": (*book.sessions, exception)})
        data = inspect(service.archive, None, revised, DATA, RANGE)
        assert data["expected"] == 370
        assert data["excluded"][0]["reason"] == reason
    with pytest.raises(Conflict):
        inspect(
            service.archive, None, book.model_copy(update={"sessions": ()}), DATA, RANGE
        )


def test_dated_mapping_boundaries_and_invalid_dates(service):
    book = example()
    item = book.bindings[1]
    cutoff = START + 45 * MIN
    first = item.model_copy(update={"end": cutoff})
    second = item.model_copy(update={"start": cutoff, "token": "two", "id": "new"})
    book = book.model_copy(update={"bindings": (first, second), "verified": END + MIN})
    from core.market_data.archive import rights
    from core.market_data.history_plan import chunks

    parts = list(
        chunks(book, DATA, [{"start": START, "end": END}], rights(DATA.source))
    )
    assert [p["mapping"] for p in parts] == ["b", "new"]
    assert parts[0]["end"] == parts[1]["start"] == cutoff
    req = upload("timestamp,open,high,low,close\n05-01-26 09:15,100,102,99,101")
    assert exchange(service.market, service.archive, req)["rejected"] == 1


def test_research_references_and_earlier_versions_restored(request, rights):
    env = request.getfixturevalue("backup_env")
    service = ActivityService(
        AppConfig(
            research_database_path="research.sqlite3",
            historical_database_path="history.sqlite3",
        )
    )
    seed(service.market)
    store(service.history.archive, range(375))
    request = run()
    pin = backtest(service.market, request)
    service.store.submit(
        str(uuid4()),
        "Backtest",
        {"request": request.model_dump(mode="json"), "market": pin},
    )
    apply(service.history, csv_row(102))
    apply(
        service.history,
        csv_row(102).model_copy(update={"correction": "Checked notice"}),
    )
    point = env.service.create()

    def verify(paths):
        archive = Archive(paths["history"])
        with archive.connection() as db:
            current = archive.read(db, DATA, START, END)
            saved = archive.read(db, DATA, START, END, pin["archive"]["revision"])
            assert saved[START]["bar"].close == 101
            assert current[START]["bar"].close == 102

    env.service.verify(point["id"], inspect=verify)


def test_partial_refresh_retains_old_prices_but_requires_review(service, monkeypatch):
    store(service.archive, range(5))
    request = choice(refresh=True, end=START + 5 * MIN)
    proposal = service.preview(request)
    monkeypatch.setattr(
        history_service,
        "fetch",
        lambda *args: [
            Candle(START + i * MIN, 100, 102, 99, 101, 10) for i in range(4)
        ],
    )
    service.start(request, "refresh", proposal["token"])
    service.step()
    service.step()
    with service.store.connection() as db:
        job = history_service.get(db, "refresh")
        assert job["state"] == "partial"
        assert job["results"][0]["status"] == "Complete"
    retry = service.control("refresh", "retry")
    assert len(retry["tasks"]) == 1
    assert retry["tasks"][0]["start"] == (START + 4 * MIN).isoformat()


def test_saved_result_after_corrected_inputs(service, monkeypatch):
    from api import backtest_application as app
    from core.research.software_identity import SoftwareIdentity
    from tests.api.test_saved_backtest import LocalFixture

    class Identity:
        def resolve(self):
            return SoftwareIdentity("a" * 40, True)

    config = service.service.config
    monkeypatch.setattr(app, "load_app_config", lambda: config)
    header = "timestamp,open,high,low,close,volume\n"
    rows = [
        f"{b.timestamp.isoformat()},{b.open},{b.high},{b.low},{b.close},{b.volume}"
        for b in LocalFixture().retrieve(None, None)
    ]
    dataset = DATA.model_copy(update={"interval": "15m"})
    assert (
        apply(service, upload(header + "\n".join(rows), dataset=dataset))["accepted"]
        == 5
    )

    def execute():
        request = run()
        evidence = backtest(service.market, request)
        return app.execute_backtest_request(
            request,
            app_config=config,
            historical_source=CheckedHistory(None, evidence, service.market),
            software_identity_provider=Identity(),
        )

    previous = execute()
    assert previous.trades
    corrected = upload(header + rows[-1].replace(",105,", ",104,"), dataset=dataset)
    assert apply(service, corrected)["conflicts"] == 1
    assert (
        apply(
            service,
            corrected.model_copy(update={"correction": "Validated closing price"}),
        )["accepted"]
        == 1
    )
    revised = execute()
    assert revised.equity_curve != previous.equity_curve
    saved = app.get_saved_backtest(previous.evidence_id)
    assert saved.model_dump(mode="json") == previous.model_dump(mode="json")
    assert saved.summary.account_pnl == pytest.approx(49.639)
    assert saved.bar_records[-1].financials.total_incurred_charges == 4.53


def test_reviewed_legacy_requires_exact_attribution_and_actual_observations(service):
    from core.market_data.reference import LegacyHistory
    from core.market_data.sqlite_candle_store import SQLiteCandleStore
    from tests.market_reference import DAY

    path = service.archive.path
    path.parent.mkdir(exist_ok=True)
    legacy = SQLiteCandleStore(path)
    ctx = DatasetContext("RELIANCE", "1m", "Asia/Kolkata")
    legacy.save_retrieval(ctx, [Candle(START, 100, 102, 99, 101, 10)], [RANGE])
    raw = path.read_bytes()
    assert service.preview(choice())["results"][0]["verified"] == 0
    ref = LegacyHistory(
        instrument=CASH,
        symbol="RELIANCE",
        source="angelone",
        interval="1m",
        timezone="Asia/Kolkata",
        basis="raw",
        start=START,
        end=END,
        known=DAY,
    )
    book = example().model_copy(update={"legacy": (ref,), "verified": END + MIN})
    Path("next.json").write_text(book.model_dump_json())
    assert service.market.update("next.json")
    report = service.preview(choice())["results"][0]
    assert report["verified"] == 1 and report["gaps"] == [
        dict(start=START + MIN, end=END)
    ]
    assert path.read_bytes() == raw
    original = upload(
        f"timestamp,open,high,low,close,volume\n{START.isoformat()},100,102,99,101,10"
    )
    assert apply(service, original)["duplicates"] == 1
    assert apply(service, csv_row(102))["conflicts"] == 1
    assert (
        apply(
            service, original.model_copy(update={"correction": "Original confirmed"})
        )["accepted"]
        == 1
    )


@pytest.mark.parametrize("kind", ["Split", "Dividend", "Bonus", "Contract terms"])
def test_action_and_schedule_revision_preserve_original_release(service, kind):
    from core.market_data.reference import CorporateAction
    from tests.market_reference import DAY

    record = CorporateAction(
        kind=kind,
        announcement="Authorized exchange notice",
        terms="Effective on opening",
        instrument=CASH,
        start=START,
        end=END,
        known=DAY,
        source="Exchange",
    )
    book = example()
    first = book.sessions[0].model_copy(update={"end": END - 15 * MIN})
    new = book.model_copy(
        update={
            "actions": (record,),
            "sessions": (first, *book.sessions[1:]),
            "verified": END + MIN,
        }
    )
    Path("update").write_text(new.model_dump_json())
    assert service.market.update("update")
    assert service.market.current(1)[0].sessions[0].end == END
    data = service.preview(choice())["results"][0]
    assert data["expected"] == 360 and data["actions"][0]["kind"] == kind
    assert not service.market.update("reference.json")
    assert service.market.current()[0].actions == (record,)


def test_registered_research_and_paper_use_one_snapshot(service, monkeypatch):
    from api.research_workers import historical_binding
    from core.market_data.admission import PaperHistory
    from core.research.models.dataset import PriceAdjustmentBasis

    store(service.archive, range(375))
    config = service.service.config
    records = dict(
        instruments=[dict(instrument_id=CASH, symbol="RELIANCE", segment="EQ")],
        bindings=[
            dict(
                binding_id="b",
                instrument_id=CASH,
                provider="angelone",
                provider_instrument_id="one",
            )
        ],
    )
    Path("bindings").write_text(json.dumps(records))
    monkeypatch.setenv("KANASU_RESEARCH_BINDINGS", "bindings")
    _, retrieval = historical_binding(config)
    context = DatasetContext("RELIANCE", "15m", "Asia/Kolkata")

    def read():
        return retrieval.retrieve(
            context,
            RANGE,
            instrument_id=CASH,
            provider="angelone",
            price_adjustment_basis=PriceAdjustmentBasis.RAW,
        )

    result = read()
    assert len(result.candles) == 25 and result.binding_segments[0].binding_id == "b"
    evidence = {"version": 1}
    paper = PaperHistory(
        config.research_database_path,
        None,
        CASH,
        archive_path=config.historical_database_path,
        evidence=evidence,
    )
    assert tuple(paper.retrieve(context, RANGE)) == result.candles
    assert evidence["preparation"][0]["archive"]["versions"] == [1]
    apply(service, csv_row(102))
    with pytest.raises(Conflict):
        read()
    with pytest.raises(Conflict):
        paper.retrieve(context, RANGE)


def removal(service, token=None, datasets=(DATA,)):
    from core.market_data.retention import Removal, remove

    return remove(
        service, Removal(datasets=datasets, confirmation=token), history_service.jobs
    )


def test_recheck_removal_for_late_dependencies_and_license(service, rights):
    store(service.archive, range(375))
    proposal = removal(service)
    assert proposal["allowed"] and check(service.archive)["verified"] == 375
    request = run()
    pin = backtest(service.market, request)
    row = service.store.submit(
        str(uuid4()),
        "Backtest",
        dict(request=request.model_dump(mode="json"), market=pin),
    )
    with pytest.raises(Conflict):
        removal(service, proposal["confirmation"])
    policy = json.loads(rights.read_text())
    policy["angelone"].update(
        retain=False, mandatory_removal={CASH: "Verified license expiry"}
    )
    rights.write_text(json.dumps(policy))
    assert not removal(service)["allowed"]
    service.store.cancel(row["id"])
    notice = removal(service)
    assert notice["affected"][0]["dependencies"] == [row["id"]]
    assert removal(service, notice["confirmation"])["deleted"]
    with pytest.raises(Conflict):
        backtest(service.market, request, pin)


def test_unreferenced_removal_is_atomic_and_old_backup_recoverable(request, rights):
    env = request.getfixturevalue("backup_env")
    app = ActivityService(
        AppConfig(
            research_database_path="research.sqlite3",
            historical_database_path="history.sqlite3",
        )
    )
    seed(app.market)
    service = app.history
    store(service.archive, [0])
    old = env.service.create()
    token = removal(service)["confirmation"]
    store(service.archive, [1])
    with pytest.raises(Conflict):
        removal(service, token)
    assert check(service.archive)["verified"] == 2
    assert removal(service, removal(service)["confirmation"])["deleted"]
    assert not service.archive.datasets()
    new = env.service.create()

    def restored(paths):
        assert check(Archive(paths["history"]))["verified"] == 1

    env.service.verify(old["id"], inspect=restored)
    env.service.verify(new["id"])
    assert not service.archive.datasets()


def test_legacy_backup_rejects_wrong_price_even_with_full_coverage(service):
    import sqlite3
    from contextlib import closing

    from core.backup.snapshot import verify_dependencies
    from core.market_data.reference import LegacyHistory
    from core.market_data.sqlite_candle_store import SQLiteCandleStore
    from tests.market_reference import DAY

    path = service.archive.path.resolve()
    path.parent.mkdir(exist_ok=True)
    legacy = SQLiteCandleStore(path)
    ctx = DatasetContext("RELIANCE", "1m", "Asia/Kolkata")
    legacy.save_retrieval(
        ctx,
        [Candle(START + i * MIN, 100, 102, 99, 101, 10) for i in range(75)],
        [RANGE],
    )
    record = LegacyHistory(
        instrument=CASH,
        symbol=ctx.symbol,
        source="angelone",
        interval="1m",
        timezone=ctx.timezone,
        basis="raw",
        start=START,
        end=END,
        known=DAY,
    )
    book = example().model_copy(update={"legacy": (record,), "verified": END + MIN})
    Path("updated.json").write_text(book.model_dump_json())
    assert service.market.update("updated.json")
    request = run()
    market = backtest(service.market, request)
    assert market["archive"]["versions"] == [0]
    service.store.submit(
        str(uuid4()),
        "Backtest",
        dict(request=request.model_dump(mode="json"), market=market),
        archive=service.archive,
    )
    with closing(sqlite3.connect(path)) as db:
        verify_dependencies(service.store.path.resolve(), db)
        db.execute("UPDATE candles SET close_price=102")
        with pytest.raises(Conflict, match="differ"):
            verify_dependencies(service.store.path.resolve(), db)
        db.rollback()
        db.execute(
            "DELETE FROM candles WHERE timestamp_iso=(SELECT MIN(timestamp_iso) FROM candles)"
        )
        with pytest.raises(Conflict):
            verify_dependencies(service.store.path.resolve(), db)
