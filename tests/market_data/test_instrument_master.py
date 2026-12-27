import csv
import gzip
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta

import pytest
import requests

from api.activity_service import ActivityService
from core.config.app_config import AppConfig
from core.market_data import instrument_master as module
from core.market_data import nse_instrument_reference as nse
from core.market_data.market_store import verify_market
from core.market_data.reference import Catalogue, IST, Session
from core.research.activities import Conflict
from tests.api.test_owner_security import browser, signin, store  # noqa: F401


@pytest.fixture
def service(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("RESEARCH_DATABASE_PATH", "research.sqlite")
    return ActivityService(AppConfig(research_database_path="research.sqlite"))


def fixture_body():
    return json.dumps([
        {
            "token": token, "symbol": symbol, "name": name,
            "exch_seg": "NSE", "instrumenttype": "",
        }
        for token, symbol, name in (
            ("2885", "RELIANCE-EQ", "RELIANCE"),
            ("10576", "NIFTYBEES-EQ", "NIFTYBEES"),
        )
    ]).encode()


def test_owner_can_download_without_publishing_instruments(service, store, monkeypatch):
    requests_started = []

    def fetch():
        requests_started.append(True)
        return fixture_body(), None

    monkeypatch.setattr(module, "_fetch", fetch)
    url = "/api/market/instrument-master"
    with browser() as client:
        assert client.get(url).status_code in (401, 403)
        assert client.post(url + "/download").status_code in (401, 403)
        assert client.post(url + "/update").status_code in (401, 403)
        assert client.post(url + "/schedule?enabled=true").status_code in (401, 403)
        signin(client, store)
        assert client.get(url).json()["successful"] is None
        assert requests_started == []
        outcome = client.post(url + "/download").json()
        assert outcome["successful"]["nse"] == 2
        assert outcome["latest"]["issue"] is None
        assert client.get("/api/market").json()["version"] == 0
        assert client.get(url).json() == outcome
        assert len(requests_started) == 1


def test_failures_preserve_the_last_success_and_recovery(service, monkeypatch):
    master = service.instrument_master
    body = fixture_body()
    modified = "2026-01-06T00:00:00+00:00"
    monkeypatch.setattr(module, "_fetch", lambda: (body, modified))
    initial = master.download()
    assert initial["successful"]["digest"] == master.download()["successful"]["digest"]
    with service.store.connection() as db:
        assert db.execute("SELECT count(*) FROM instrument_master_snapshots").fetchone()[0] == 1
        module.verify_instrument_master(db)
    monkeypatch.setattr(module, "_fetch", lambda: (body, "2026-01-05T00:00:00+00:00"))
    assert "older" in master.download()["latest"]["issue"]
    monkeypatch.setattr(module, "_fetch", lambda: (b"<html>blocked</html>", modified))
    assert "readable" in master.download()["latest"]["issue"]

    def offline():
        raise requests.Timeout()

    monkeypatch.setattr(module, "_fetch", offline)
    outcome = master.download()
    assert "Could not download" in outcome["latest"]["issue"]
    assert outcome["successful"]["digest"] == initial["successful"]["digest"]
    with service.store.connection(True) as db:
        db.execute(
            "INSERT INTO instrument_master_downloads(source,started) VALUES (?,?)",
            (module.SOURCE, modified),
        )
    with pytest.raises(Conflict, match="already in progress"):
        master.download()
    master.recover()
    assert "interrupted" in master.status()["latest"]["issue"]
    with service.store.connection(True) as db:
        db.execute("UPDATE instrument_master_snapshots SET body=?", (b"damaged",))
        with pytest.raises(ValueError, match="verification failed"):
            module.verify_instrument_master(db)


@pytest.fixture
def dual(service, monkeypatch, tmp_path):
    clock = [datetime(2026, 12, 21, 8, 55, tzinfo=IST)]
    friday = datetime(2026, 12, 18, 9, 15, tzinfo=IST)
    monday = datetime(2026, 12, 21, 9, 15, tzinfo=IST)
    start = friday - timedelta(days=3)
    book = Catalogue(
        source="Verified fixture", verified=start,
        listings=(),
        sessions=tuple(
            Session(
                start=opening, end=opening + timedelta(hours=6, minutes=15),
                known=start, source="Verified fixture", exchange="NSE",
                segment="EQ", phase="Regular",
            )
            for opening in (friday, monday)
        ),
    )
    approved = tmp_path / "authorized-release.json"
    approved.write_text(book.model_dump_json(), encoding="utf-8")
    assert service.market.update(approved)
    monkeypatch.setattr(nse, "ROOT", tmp_path / "InstrumentMaster")
    monkeypatch.setattr(module, "_utc", lambda: clock[0])
    monkeypatch.setattr(module, "rights", lambda source: {
        "verify_current_listings": source == "nse-instrument-master"
    })
    monkeypatch.setattr(module, "_fetch", lambda: (fixture_body(), friday.isoformat()))
    path = nse.report_path(nse.ROOT, friday.date())
    return clock, path, approved


EQUITY = ("RELIANCE", "EQ", "2885", "Reliance Industries", "INE002A01018", "0", "N", "1")
ETF = ("NIFTYBEES", "EQ", "10576", "Nifty Bees ETF", "INF204KB14I2", "4", "N", "1")


def report(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(nse.COLUMNS)
        writer.writerows(rows)


def test_dual_source_apply_preserves_reference_and_replays(service, dual, tmp_path):
    clock, path, approved = dual
    master = service.instrument_master
    assert "Download" in master.apply()["update"]["issue"]
    master.download()
    assert "Save the NSE report" in master.apply()["update"]["issue"]
    assert service.market.current()[1] == 1
    report(path, (EQUITY, ETF))
    original = path.read_bytes()
    outcome = master.apply()
    assert outcome["update"]["issue"] is None
    assert outcome["applied"]["added"] == outcome["applied"]["excluded"] == 1
    first, revision = service.market.current()
    listing = first.listings[-1]
    assert listing.isin == EQUITY[4]
    assert listing.start == clock[0]
    assert listing.lot is listing.tick is None
    assert listing.aliases == ("RELIANCE-EQ",)
    assert first.bindings[0].token == "2885"
    assert first.bindings[0].provider == "angelone"
    calendar_only = service.market.current(1)[0]
    assert not calendar_only.listings
    assert first.sessions == calendar_only.sessions
    with pytest.raises(ValueError, match="requires a market-wide session calendar"):
        Catalogue.model_validate(calendar_only.model_dump() | {"sessions": []})
    assert revision == 2
    assert path.read_bytes() == original
    assert service.market.update(approved)
    clock[0] += timedelta(minutes=1)
    assert master.apply()["applied"]["unchanged"] == 1
    assert service.market.current()[1] == 2
    with service.store.connection() as db, closing(sqlite3.connect(tmp_path / "isolated.sqlite")) as restored:
        db.backup(restored)
        verify_market(restored)
        module.verify_instrument_master(restored)
        restored.execute("UPDATE instrument_master_updates SET digest='incorrect' WHERE outcome IS NOT NULL")
        with pytest.raises(ValueError, match="update record verification failed"):
            module.verify_instrument_master(restored)


def test_new_broker_token_and_corrected_nse_report_are_reviewed_then_applied(service, dual, monkeypatch):
    clock, path, _ = dual
    master = service.instrument_master
    report(path, (EQUITY, ETF))
    master.download()
    master.apply()
    listing = service.market.current()[0].listings[-1]
    clock[0] += timedelta(minutes=1)
    changed = fixture_body().replace(b'"2885"', b'"2886"')
    monkeypatch.setattr(module, "_fetch", lambda: (changed, clock[0].isoformat()))
    master.download()
    assert master.apply()["update"]["issue"].startswith("No ordinary NSE")
    assert service.market.current()[0].bindings[-1].token == "2885"
    report(path, (EQUITY[:2] + ("2886",) + EQUITY[3:], ETF))
    assert master.apply()["applied"]["changed"] == 1
    current, version = service.market.current()
    assert version == 3
    assert current.listings[-1].id == listing.id == current.bindings[-1].instrument
    assert current.bindings[-1].token == "2886"
    assert current.bindings[0].end == clock[0]
    assert service.market.current(2)[0].bindings[-1].token == "2885"


def test_old_snapshot_requires_explicit_selection_and_nse_rights(service, dual, monkeypatch):
    _, path, _ = dual
    report(path, (EQUITY, ETF))
    master = service.instrument_master
    digest = master.download()["successful"]["digest"]
    monkeypatch.setattr(module, "_fetch", lambda: (b"{}", None))
    master.download()
    assert "explicitly select" in master.apply()["update"]["issue"]
    monkeypatch.setattr(module, "rights", lambda _: {})
    assert "reference-use rights" in master.apply(digest)["update"]["issue"]
    assert service.market.current()[1] == 1
    monkeypatch.setattr(module, "rights", lambda _: {"verify_current_listings": True})
    assert master.apply(digest)["applied"]["added"] == 1


def test_owner_initial_load_is_bound_to_report_and_can_succeed_once(service, dual, monkeypatch):
    _, path, _ = dual
    report(path, (EQUITY, ETF))
    _, digest = nse.read_report(path)
    master = service.instrument_master
    master.download()
    monkeypatch.setattr(module, "rights", lambda _: {})
    day = datetime(2026, 12, 18, tzinfo=IST).date()
    assert "owner-authorized date" in master.apply_initial(
        report_date=day - timedelta(days=1), report_digest=digest,
    )["update"]["issue"]
    assert "differs from the owner-authorized report" in master.apply_initial(
        report_date=day, report_digest="0" * 64,
    )["update"]["issue"]
    assert service.market.current()[1] == 1

    applied = master.apply_initial(report_date=day, report_digest=digest)["applied"]
    assert applied["added"] == 1
    assert applied["revision"] == 2
    assert applied["owner_authorization"]["report_date"] == day.isoformat()
    assert applied["owner_authorization"]["file"] == path.name
    assert applied["owner_authorization"]["report_digest"] == digest
    assert "first manual load" in master.apply_initial(
        report_date=day, report_digest=digest,
    )["update"]["issue"]
    assert "reference-use rights" in master.apply()["update"]["issue"]
    assert service.market.current()[1] == 2
    with service.store.connection() as db:
        verify_market(db)
        module.verify_instrument_master(db)


def test_scheduled_update_and_malformed_current_file(service, dual):
    clock, path, _ = dual
    report(path, (EQUITY, ETF))
    master = service.instrument_master
    master.change_schedule(True)
    master.tick(clock[0])
    assert master.status()["applied"]["slot"] == "2026-12-21"
    assert master.status()["applied"]["added"] == 1
    master.tick(clock[0])
    assert master.status()["applied"]["id"] == 1
    today = nse.report_path(nse.ROOT, clock[0].date())
    today.write_bytes(b"invalid current report")
    assert "invalid or incomplete" in master.apply()["update"]["issue"]
    assert service.market.current()[1] == 2
    master.change_schedule(False)
    assert not master.status()["enabled"]


def test_scheduled_restart_recovers_interrupted_slot(service, dual):
    clock, path, _ = dual
    report(path, (EQUITY, ETF))
    master = service.instrument_master
    master.change_schedule(True)
    with service.store.connection(True) as db:
        db.execute(
            "INSERT INTO instrument_master_updates(slot,started) VALUES (?,?)",
            ("2026-12-21", clock[0].isoformat()),
        )
    master.recover()
    assert "interrupted" in master.status()["update"]["issue"]
    clock[0] += timedelta(hours=1)
    master.tick(clock[0])
    state = master.status()
    assert state["update"]["catch_up"] == 1
    assert state["applied"]["revision"] == 2


def test_report_selection_uses_session_date_across_month_boundary(tmp_path):
    at = datetime(2027, 2, 2, 8, tzinfo=IST)
    friday = datetime(2027, 1, 29, 9, 15, tzinfo=IST)
    dates = [friday, friday + timedelta(days=3), friday + timedelta(days=4)]
    calendar = [
        Session(
            start=start, end=start + timedelta(hours=6), known=friday - timedelta(days=2),
            source="Fixture", exchange="NSE", segment="EQ", phase=phase,
        )
        for start, phase in zip(dates, ("Regular", "Holiday", "Regular"))
    ]
    future = nse.report_path(tmp_path, (at + timedelta(days=1)).date())
    report(future, (EQUITY, ETF))
    day, path, required = nse.report_selection(tmp_path, calendar, at)
    assert day == required == friday.date()
    assert path.parent.parts[-2:] == ("2027", "01")
    report(nse.report_path(tmp_path, at.date()), (EQUITY, ETF))
    assert nse.report_selection(tmp_path, calendar, at)[0] == at.date()
    with pytest.raises(Conflict, match="calendar through today"):
        nse.report_selection(tmp_path, calendar[::2], at)


def test_owner_can_apply_and_browse_verified_listing(service, dual, store):
    _, path, _ = dual
    report(path, (EQUITY, ETF))
    url = "/api/market/instrument-master"
    with browser() as client:
        signin(client, store)
        assert client.post(url + "/download").json()["revision"] == 1
        outcome = client.post(url + "/update").json()
        assert outcome["update"]["issue"] is None
        result = client.get("/api/market?historical=true").json()
        assert result["version"] == 2
        assert {row["symbol"] for row in result["items"]} == {"RELIANCE"}


def test_matcher_isolates_ineligible_ambiguous_and_conflicting_rows(tmp_path):
    examples = (
        ("DVR", "396", "IN9175A01010", "0", "1"),
        ("BADISIN", "497", "INE002A01019", "0", "1"),
        ("TESTING", "523", "DUMMYSAN005", "0", "1"),
        ("DOUBLETOKEN", "669", "INE467B01029", "0", "1"),
        ("CONFLICTINGID", "697", "INE040A01034", "0", "1"),
        ("INELIGIBLE", "789", "INE891B01012", "0", "0"),
    )
    path = tmp_path / "fixture.gz"
    report(path, (EQUITY, ETF, *[
        (sym, "EQ", token, sym, isin, flag, "N", eligible)
        for sym, token, isin, flag, eligible in examples
    ]))
    broker = json.loads(fixture_body()) + [
        dict(exch_seg="NSE", symbol=sym + "-EQ", name=sym, instrumenttype="",
             token="698" if sym == "CONFLICTINGID" else token)
        for sym, token, *_ in examples
    ]
    broker += [dict(broker[-3], symbol="ALTERNATE-T0")]
    exchange, digest = nse.read_report(path)
    matched, issues, excluded, _ = nse.pairs(broker, exchange)
    assert list(matched) == ["RELIANCE-EQ"]
    assert issues == {
        "BADISIN-EQ": "Ordinary share class or ISIN could not be verified.",
        "CONFLICTINGID-EQ": "Angel One token and NSE instrument ID differ.",
        "DOUBLETOKEN-EQ": "Invalid or duplicate Angel One token.",
        "DVR-EQ": "Ordinary share class or ISIN could not be verified.",
        "INELIGIBLE-EQ": "NSE listing is ineligible or missing.",
    }
    assert excluded == 2
    assert len(digest) == 64
