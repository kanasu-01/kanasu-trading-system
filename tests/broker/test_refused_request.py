"""A refused broker request keeps the sign-in unless the reply says it is over (M9.8.7 5.7)."""

from datetime import datetime, timedelta
from unittest.mock import Mock

import pytest

from core.broker import angelone, market_api
from core.broker.angelone_config import AngelOneConfig

SECRET = "reply text that must never be recorded"


def answer(status, body=None, text=""):
    response = Mock(status_code=status, text=text)
    response.json.return_value = body if body is not None else {"status": True, "data": []}
    return response


def broker_with(monkeypatch, replies):
    """A signed-in broker whose requests receive these replies in order."""
    monkeypatch.setattr(market_api.requests, "request", lambda *a, **k: replies.pop(0))
    broker = angelone.AngelOneBroker(
        AngelOneConfig("key", "client", "pin", "A" * 32, symbol_token_map={"ABC": "1"}),
        enable_historical_api=True,
    )
    broker._api = market_api.SmartConnect(api_key="key")
    broker._api.access_token = "token"
    broker._auth_token, broker._feed_token, broker._logged_in = "token", "feed", True
    records, waits = [], []
    monkeypatch.setattr(angelone, "emit", lambda code, *a, **fields: records.append(fields))
    monkeypatch.setattr(angelone.time, "sleep", waits.append)
    monkeypatch.setattr(angelone, "security_store", Mock())
    return broker, records, waits


def candles(broker):
    now = datetime.now()
    return broker.get_historical_candles("ABC", "1m", now, now + timedelta(minutes=1))


def test_too_many_requests_waits_asks_again_and_keeps_the_sign_in(monkeypatch):
    busy = answer(403, text="Access denied because of exceeding access rate")
    busy.json.side_effect = ValueError
    broker, records, waits = broker_with(monkeypatch, [busy, answer(200)])
    assert candles(broker) == [] and broker.authenticated()
    assert waits == [2]
    assert records == [dict(
        service="Historical Data", module="core.broker.angelone", http_status=403,
        category="ABC · no error code · too many requests",
    )]


def test_other_refusal_keeps_the_sign_in_and_records_no_reply_text(monkeypatch):
    refused = answer(403, {"status": False, "errorcode": "AB1004", "message": SECRET}, SECRET)
    broker, records, waits = broker_with(monkeypatch, [refused])
    with pytest.raises(RuntimeError, match="data request failed"):
        candles(broker)
    assert broker.authenticated() and not waits
    assert records[0]["http_status"] == 403 and records[0]["category"] == "ABC · AB1004"
    assert SECRET not in str(records)


@pytest.mark.parametrize("reply", [
    answer(401),
    answer(403, {"status": False, "errorcode": "AG8001"}),
    answer(200, {"status": False, "errorcode": "AB1010"}),
])
def test_reply_saying_the_sign_in_is_over_ends_it(monkeypatch, reply):
    broker, records, _ = broker_with(monkeypatch, [reply])
    with pytest.raises(RuntimeError, match="authentication required"):
        candles(broker)
    assert not broker.authenticated() and len(records) == 1
