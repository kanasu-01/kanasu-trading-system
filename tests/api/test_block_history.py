"""Block downloads, skipped candles and the NSE calendar for standalone Backtesting."""

import json
from datetime import date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

from api import history_service, named_history
from api.models.backtest_models import BacktestRunRequest
from core.config.app_config import AppConfig
from core.entities.candle import Candle
from core.execution.instructions import ExecutionSettings
from core.market_data import nse_calendar
from core.market_data.archive import Archive, Dataset, PriceBar
from core.market_data.history_plan import periods
from core.market_data.reference import IST
from core.research.activities import Conflict
from core.strategies.library import Binding, Draft, Selection
from tests.market_reference import ABC, START, example

STEP = timedelta(minutes=5)


def at(text):
    return datetime.fromisoformat(text).replace(tzinfo=IST)


def candle(stamp, price=100):
    return Candle(stamp, price, price + 1, price - 1, price, 10)


@pytest.fixture
def market(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    full = example()
    item = full.listing(ABC, START).model_copy(update={"end": at("2030-01-01T00:00")})
    book = full.model_copy(update={"listings": (item,), "sessions": ()})
    rights = Path("historical-access.json")
    rights.write_text(json.dumps({"angelone": {
        "until": "2099-01-01T00:00:00Z", "from": "2019-01-01T00:00:00+05:30",
        "through": "2028-01-01T00:00:00+05:30", "instruments": [ABC],
        "use": True, "obtain": True, "retain": True, "backup": True,
        "convention": "IST open INR", "intervals": ["5m", "1d"],
        "exchange": {ABC: "NSE"}, "spacing_seconds": 0,
    }}))
    monkeypatch.setenv("KANASU_HISTORY_RIGHTS", str(rights))
    monkeypatch.setattr(named_history, "sleep", lambda seconds: None)
    service = SimpleNamespace(history=SimpleNamespace(archive=Archive("history.sqlite3")),
                              config=AppConfig())
    return SimpleNamespace(book=book, item=item, service=service,
                           dataset=Dataset(instrument=ABC, interval="5m", source="angelone"))


def slots_of(market, first, last):
    """Expected 5-minute slots between two dates, both included."""
    day, result = date.fromisoformat(first), []
    while day <= date.fromisoformat(last):
        for s in named_history.session_on(market.book, market.item, day):
            start = s.start
            while start < s.end:
                result.append((start, start + STEP))
                start += STEP
        day += timedelta(days=1)
    return result


def run(market, monkeypatch, wanted, answer, dataset=None):
    requests = []

    def fetch(listing, mapping, interval, period, exchange, *, delay, rejected):
        requests.append((period.start, period.end))
        return answer(period, rejected, len(requests))

    monkeypatch.setattr(named_history, "fetch", fetch)
    failures = named_history.recover(
        market.service, market.book, 1, market.item, dataset or market.dataset,
        periods(wanted), lambda stage: None,
    )
    with market.service.history.archive.connection() as db:
        saved = market.service.history.archive.read(
            db, dataset or market.dataset, at("2019-01-01T00:00"), at("2028-01-01T00:00"))
    return requests, failures, saved


def serve(candles):
    return lambda period, rejected, number: [
        c for c in candles if period.start <= c.timestamp < period.end]


def test_missing_days_are_downloaded_in_broker_sized_blocks(market, monkeypatch):
    wanted = slots_of(market, "2023-01-02", "2023-04-28")  # About 117 days.
    everything = [candle(a) for a, _ in wanted]
    requests, failures, saved = run(market, monkeypatch, wanted, serve(everything))
    assert len(requests) == 2 and not failures and len(saved) == len(wanted)
    assert all(end - start <= timedelta(days=100) for start, end in requests)


def test_saved_candles_are_not_requested_or_rewritten(market, monkeypatch):
    wanted = slots_of(market, "2023-01-02", "2023-01-06")
    middle = [s for s in wanted if s[0].date() == date(2023, 1, 4)]
    with market.service.history.archive.connection(True) as db:
        market.service.history.archive.write(db, [
            (market.dataset, PriceBar(start=a, end=b, open=50, high=51, low=49, close=50,
                                      volume=1), {"source": "angelone"})
            for a, b in middle], 1, "Fixture", confirm=True, book=market.book)
    missing = [s for s in wanted if s not in middle]
    requests, failures, saved = run(
        market, monkeypatch, missing, serve([candle(a) for a, _ in wanted]))
    assert [(a.date().day, (b - timedelta(seconds=1)).date().day) for a, b in requests] == [(2, 3), (5, 6)]
    assert not failures and saved[middle[0][0]]["bar"].open == 50
    assert not any(row["disputed"] for row in saved.values())


def test_one_bad_candle_is_left_out_and_the_download_continues(market, monkeypatch):
    wanted = slots_of(market, "2023-01-02", "2023-01-06")
    bad, unreadable = wanted[80][0], wanted[200][0]
    served = [candle(a) for a, _ in wanted if a not in (bad, unreadable)]

    def answer(period, rejected, number):
        rejected.extend((stamp, "High price cannot be lower than open / close")
                        for stamp in (bad,) if period.start <= stamp < period.end)
        if period.start <= unreadable < period.end:
            rejected.append((unreadable, "The row could not be read."))
        return serve(served)(period, rejected, number)

    requests, failures, saved = run(market, monkeypatch, wanted, answer)
    assert len(saved) == len(wanted) - 2
    reasons = {(start, text) for start, _, text in failures}
    assert (bad, "Downloaded candle left out: High price cannot be lower than open / close") in reasons
    assert (unreadable, "Downloaded candle left out: The row could not be read.") in reasons
    # One block, then one request for the two neighbouring days that still miss a candle.
    assert [a.date() for a, _ in requests] == [date(2023, 1, 2), bad.date()]
    assert requests[1][1].date() == unreadable.date()


def test_the_second_request_covers_runs_of_neighbouring_days_without_follow_ups(
        market, monkeypatch):
    wanted = slots_of(market, "2023-01-02", "2023-02-24")  # Forty trading days.
    held = {a for a, _ in wanted}
    days = sorted({a.date() for a in held})
    # One minute missing on: three days in a row, one day on its own, then 22 days in a row.
    lacking = [*days[2:5], days[9], *days[12:34]]
    gone = {a for a, _ in wanted if a.date() in lacking and a.strftime("%H:%M") == "10:00"}
    everything = serve([candle(a) for a, _ in wanted if a not in gone])
    requests, failures, saved = run(market, monkeypatch, wanted, everything)
    again = [(a.date(), b.date()) for a, b in requests[1:]]
    assert again == [(days[2], days[4]), (days[9], days[9]),
                     (days[12], days[31]), (days[32], days[33])]
    assert len(saved) == len(held) - len(gone) and not failures


def test_a_capped_reply_is_followed_by_requests_for_the_rest(market, monkeypatch):
    wanted = slots_of(market, "2023-01-02", "2023-01-20")
    everything = serve([candle(a) for a, _ in wanted])
    for side in (slice(None, 400), slice(-400, None)):  # Earliest or latest candles kept.
        market.service.history.archive = Archive(f"capped{side.start}.sqlite3")
        requests, failures, saved = run(
            market, monkeypatch, wanted, lambda p, r, n: everything(p, r, n)[side])
        assert len(saved) == len(wanted) and not failures
        assert len(requests) == 3


def test_a_failed_block_does_not_stop_later_blocks_and_is_asked_again(market, monkeypatch):
    wanted = slots_of(market, "2023-01-02", "2023-07-28")  # Three blocks.
    everything = serve([candle(a) for a, _ in wanted])

    def answer(period, rejected, number):
        if number <= 3:  # The first block fails all three attempts.
            raise RuntimeError("AngelOne historical data request failed")
        return everything(period, rejected, number)

    requests, failures, saved = run(market, monkeypatch, wanted, answer)
    assert len(saved) == len(wanted)
    assert failures[0][2].endswith(
        "after three attempts. AngelOne historical data request failed.")


def test_three_failed_blocks_in_a_row_stop_the_download(market, monkeypatch):
    wanted = slots_of(market, "2020-01-01", "2023-12-29")

    def answer(period, rejected, number):
        raise RuntimeError("AngelOne historical data request failed")

    requests, failures, saved = run(market, monkeypatch, wanted, answer)
    assert len(requests) == 9 and not saved
    assert failures[-1][2].startswith("Angel One historical request failed")


def test_authentication_failure_stops_at_once(market, monkeypatch):
    def answer(period, rejected, number):
        raise RuntimeError("Provider authentication required")

    with pytest.raises(Conflict, match="authentication failed"):
        run(market, monkeypatch, slots_of(market, "2023-01-02", "2023-01-06"), answer)


def test_an_expired_session_is_signed_in_again_once(market, monkeypatch):
    wanted = slots_of(market, "2023-01-02", "2023-01-06")
    everything = serve([candle(a) for a, _ in wanted])

    def answer(period, rejected, number):
        if number == 1:
            raise RuntimeError("Provider authentication required")
        return everything(period, rejected, number)

    requests, failures, _ = run(market, monkeypatch, wanted, answer)
    assert failures == [] and requests[0] == requests[1]


def test_a_refused_sign_in_is_not_tried_again(market, monkeypatch):
    asked = []

    def answer(period, rejected, number):
        asked.append(number)
        raise RuntimeError("AngelOne login request failed")

    with pytest.raises(Conflict, match="authentication failed"):
        run(market, monkeypatch, slots_of(market, "2023-01-02", "2023-01-06"), answer)
    assert asked == [1]


def test_daily_candles_stamped_at_midnight_are_saved_for_their_day(market, monkeypatch):
    daily = market.dataset.model_copy(update={"interval": "1d"})
    days = [at(f"2023-01-0{n}T00:00") for n in (2, 3, 4)]
    wanted = [(d.replace(hour=9, minute=15), d.replace(hour=15, minute=30)) for d in days]
    requests, failures, saved = run(
        market, monkeypatch, wanted, serve([candle(d) for d in days]), dataset=daily)
    assert requests[0][0] == days[0] and len(requests) == 1
    assert sorted(saved) == [a for a, _ in wanted] and not failures


def hours(market, day):
    return [(s.start.strftime("%H:%M"), s.end.strftime("%H:%M"))
            for s in named_history.session_on(market.book, market.item, date.fromisoformat(day))]


@pytest.mark.parametrize("day,expected", [
    ("2023-03-03", [("09:15", "15:30")]),
    ("2023-03-07", []),                                     # Holi
    ("2023-06-29", []),                                     # Moved holiday
    ("2023-06-28", [("09:15", "15:30")]),
    ("2021-11-04", [("18:15", "19:15")]),                   # Muhurat on a holiday
    ("2023-11-12", [("18:15", "19:15")]),                   # Muhurat on a Sunday
    ("2024-01-20", [("09:15", "15:30")]),                   # Full Saturday session
    ("2024-03-02", [("09:15", "10:00"), ("11:30", "12:30")]),
    ("2025-02-01", [("09:15", "15:30")]),                   # Budget Saturday
    ("2024-03-09", []),                                     # Ordinary Saturday
    ("2015-02-28", [("09:15", "15:30")]),                   # Budget Saturday
    ("2015-11-11", [("17:45", "18:45")]),
    ("2016-10-30", [("18:30", "19:30")]),
    ("2017-10-19", [("18:30", "19:30")]),
    ("2018-11-07", [("17:30", "18:30")]),
    ("2018-03-30", []),                                     # Good Friday
    ("2020-11-14", [("18:15", "19:15")]),                   # Minute runs keep this session
])
def test_exchange_holidays_and_special_sessions(market, day, expected):
    assert hours(market, day) == expected


def test_calendar_names_its_source_and_the_years_it_lacks(market):
    assert all(s.source.startswith("NSE/") for s in nse_calendar.records(market.item, date(2023, 3, 7)))
    assert nse_calendar.uncovered_years(market.item, date(2014, 5, 1), date(2028, 1, 1)) == [2014, 2028]
    other = market.item.model_copy(update={"segment": "FO"})
    assert nse_calendar.records(other, date(2023, 3, 7)) == ()


def test_a_daily_run_expects_no_candle_for_the_saturday_without_one(market, monkeypatch):
    item = market.item.model_copy(update={"start": at("2019-01-01T00:00"),
                                          "known": at("2019-01-01T00:00")})
    book = market.book.model_copy(update={"listings": (item,)})
    daily = market.dataset.model_copy(update={"interval": "1d"})
    # Every trading day around the 2020 Muhurat: the 14th is a Saturday, the 16th a holiday.
    days = [at(f"2020-11-{n:02}T09:15") for n in (2, 3, 4, 5, 6, 9, 10, 11, 12, 13, 17)]
    with market.service.history.archive.connection(True) as db:
        market.service.history.archive.write(db, [
            (daily, PriceBar(start=d, end=d + timedelta(minutes=375), open=100, high=101,
                             low=99, close=100, volume=10), {"source": "angelone"})
            for d in days
        ], 1, "Fixture", confirm=True, book=book)
    market.service.market = SimpleNamespace(current=lambda _: (book, 1))
    side = {"entry": {"op": ">", "args": [{"op": "close"}, {"op": "number", "value": 1}]},
            "exit": {"op": "<", "args": [{"op": "close"}, {"op": "number", "value": 1}]},
            "sizes": [{"method": "Quantity", "amount": 1}],
            "protections": [{"stop": {"basis": "Points", "amount": {"op": "number", "value": 5}}}]}
    window = {"start": {"basis": "After open", "minutes": 0},
              "end": {"basis": "Before close", "minutes": 0}}
    selection = Selection(identity=uuid4(), revision=1, execution=ExecutionSettings(resolution="1d"))
    binding = Binding(selection=selection, values={}, definition=Draft(
        name="Daily", rules={"style": "Positional", "signal": ABC, "execution": ABC,
                             "interval": "1d", "long": side,
                             "schedules": [{"windows": [window]}]}))
    request = BacktestRunRequest(
        symbol="ABC", instrument_id=ABC, timeframe="1d", strategy_id=str(selection.identity),
        start=at("2020-11-13T00:00"), end=at("2020-11-18T00:00"), timezone="Asia/Kolkata",
        initial_capital=10000, strategy_params=selection,
    )
    monkeypatch.setattr(named_history, "fetch", lambda *a, **k: pytest.fail("Nothing is missing."))
    _, used, _, _ = named_history.prepare(market.service, request, binding, 1, lambda stage: None)
    assert used["gaps"] == []
    assert {s["start"][:10] for s in used["calendar"]}.isdisjoint({"2020-11-14", "2020-11-16"})


def test_one_reply_drops_only_what_cannot_be_trusted():
    period = SimpleNamespace(start=at("2023-01-02T09:15"), end=at("2023-01-02T09:35"))
    a, b, c = (period.start + n * STEP for n in range(3))
    rejected = []
    kept = history_service.usable_reply(
        [candle(b), candle(a), candle(a), candle(c), candle(c, 200),
         candle(period.end), candle(a.replace(tzinfo=None))], period, rejected)
    assert [x.timestamp for x in kept] == [a, b]
    assert rejected == [(None, "The candle time had no time zone."),
                        (c, "Two different candles arrived for one time.")]


@pytest.mark.parametrize("symbol,day,close", [
    ("RELIANCE", "2026-07-31", "15:30"),   # Before the closing auction started.
    ("RELIANCE", "2026-08-03", "15:15"),
    ("BHARATFORG", "2026-12-30", "15:15"),
    ("ABC", "2026-12-30", "15:30"),        # No derivative contracts.
])
def test_closing_auction_stocks_end_continuous_trading_at_1515(market, symbol, day, close):
    listing = market.item.model_copy(update={"symbol": symbol})
    (session,) = named_history.session_on(market.book, listing, date.fromisoformat(day))
    assert session.end.strftime("%H:%M") == close
