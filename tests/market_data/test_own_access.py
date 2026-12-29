"""The owner's own Angel One data needs no permission file (M9.8.7 point 3.8)."""

import pytest

from api.live_service import channel_for
from core.market_data.archive import Dataset, permit, provider_exchange
from core.research.activities import Conflict
from tests.market_reference import CASH, START, example


@pytest.fixture(autouse=True)
def no_file(monkeypatch):
    monkeypatch.delenv("KANASU_HISTORY_RIGHTS", raising=False)


@pytest.mark.parametrize("interval", ["1m", "5m", "1h", "1d"])
def test_angel_one_data_is_got_kept_used_and_backed_up_without_a_file(interval):
    any_stock = Dataset(instrument="any-stock", source="angelone", interval=interval)
    grant = permit(any_stock, "obtain", "use", "retain", "backup")
    assert interval in grant["intervals"] and grant["spacing_seconds"] >= 1


@pytest.mark.parametrize("action", ["import", "export"])
def test_csv_import_and_export_keep_their_rules(action):
    with pytest.raises(Conflict, match="source rights"):
        permit(Dataset(instrument=CASH, source="angelone", interval="1m"), action)


def test_another_source_still_needs_the_file():
    with pytest.raises(Conflict, match="source rights"):
        permit(Dataset(instrument=CASH, source="other", interval="1m"), "use")


def test_live_prices_of_any_listing_need_no_entry():
    book = example()
    for listing in ("NSE-EQ-ABC", "BSE-EQ-R"):
        item = book.listing(listing, START)
        try:
            _, channel, seconds = channel_for(book, listing, START, depth=True)
        except Conflict as exc:  # a listing with no Angel One token in the example
            assert "permission" not in str(exc)
            continue
        assert channel.mode == 3 and seconds == 60
        assert channel.exchange == {"NSE": 1, "BSE": 3}[item.exchange]


def test_angel_one_exchange_names_follow_the_listing():
    book = example()
    names = [provider_exchange(book.listing(key, START)) for key in ("NSE-EQ-ABC", "BSE-EQ-R", "F1")]
    assert names == ["NSE", "BSE", "NFO"]
