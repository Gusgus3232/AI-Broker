from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlparse

import pytest

from ai_broker.data.alpaca_read_only import (
    DEFAULT_SYMBOLS,
    AlpacaConnectionError,
    AlpacaReadOnlyClient,
    load_local_env,
    validate_quote,
)


class FakeResponse:
    def __init__(self, payload):
        self.payload = json.dumps(payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return None

    def read(self):
        return self.payload


def test_client_uses_fixed_paper_and_iex_get_endpoints():
    calls = []

    def opener(request, timeout):
        calls.append((request, timeout))
        if request.full_url.endswith("/v2/account"):
            return FakeResponse({"status": "ACTIVE", "equity": "100000"})
        if request.full_url.endswith("/v2/positions"):
            return FakeResponse([])
        return FakeResponse({"quotes": {"AAPL": {"bp": 10.0, "ap": 10.1}}})

    client = AlpacaReadOnlyClient("paper-key", "paper-secret", opener=opener)
    result = client.connection_snapshot(("aapl",))

    assert result["account"]["status"] == "ACTIVE"
    assert result["positions"] == []
    assert result["quotes"]["AAPL"]["ap"] == 10.1
    assert len(calls) == 3
    assert all(call[0].method == "GET" for call in calls)
    assert "paper-api.alpaca.markets" in calls[0][0].full_url
    assert "paper-api.alpaca.markets" in calls[1][0].full_url
    quote_url = urlparse(calls[2][0].full_url)
    assert quote_url.netloc == "data.alpaca.markets"
    assert parse_qs(quote_url.query) == {"symbols": ["AAPL"], "feed": ["iex"]}
    assert calls[0][1] == 15.0


def test_default_symbols_are_project_universe():
    assert DEFAULT_SYMBOLS == ("AAPL", "MSFT", "NVDA", "AMD", "TSLA")


def test_missing_credentials_are_rejected():
    with pytest.raises(AlpacaConnectionError, match="ALPACA_PAPER_API_KEY"):
        AlpacaReadOnlyClient("", "secret")


def test_env_loader_does_not_override_existing_values(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "ALPACA_PAPER_API_KEY=file-key\nALPACA_PAPER_SECRET_KEY='file-secret'\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("ALPACA_PAPER_API_KEY", "existing-key")
    monkeypatch.delenv("ALPACA_PAPER_SECRET_KEY", raising=False)

    load_local_env(env_file)

    assert os.environ["ALPACA_PAPER_API_KEY"] == "existing-key"
    assert os.environ["ALPACA_PAPER_SECRET_KEY"] == "file-secret"


def test_http_error_is_sanitized():
    def opener(request, timeout):
        raise HTTPError(request.full_url, 401, "Unauthorized", {}, None)

    client = AlpacaReadOnlyClient(
        "key-not-for-output", "secret-not-for-output", opener=opener
    )
    with pytest.raises(AlpacaConnectionError) as error:
        client.get_account()
    assert "401" in str(error.value)
    assert "secret-not-for-output" not in str(error.value)



def test_quote_validation_accepts_fresh_complete_two_sided_quote():
    now = datetime.now(timezone.utc)
    quote = {
        "bp": 100.0,
        "ap": 100.1,
        "t": (now - timedelta(seconds=2)).isoformat(),
    }

    assert validate_quote(quote, max_age_seconds=30, now=now) == (True, "valid")


@pytest.mark.parametrize(
    ("quote", "reason"),
    [
        ({"bp": 100.0, "ap": 0, "t": "2026-12-22T21:00:00Z"}, "missing or non-positive bid/ask"),
        ({"bp": 101.0, "ap": 100.0, "t": "2026-12-22T21:00:00Z"}, "crossed market (ask below bid)"),
        ({"bp": 100.0, "ap": 100.1}, "missing quote timestamp"),
        ({"bp": 100.0, "ap": 100.1, "t": "not-a-date"}, "invalid quote timestamp"),
    ],
)
def test_quote_validation_rejects_bad_quotes(quote, reason):
    assert validate_quote(quote, now=datetime(2026, 12, 22, tzinfo=timezone.utc))[1] == reason


def test_quote_validation_rejects_stale_quote():
    now = datetime(2026, 12, 22, tzinfo=timezone.utc)
    quote = {
        "bp": 100.0,
        "ap": 100.1,
        "t": (now - timedelta(seconds=31)).isoformat(),
    }

    valid, reason = validate_quote(quote, max_age_seconds=30, now=now)

    assert not valid
    assert reason.startswith("stale quote")


def test_quote_validation_rejects_future_quote():
    now = datetime(2026, 12, 22, tzinfo=timezone.utc)
    quote = {
        "bp": 100.0,
        "ap": 100.1,
        "t": (now + timedelta(seconds=10)).isoformat(),
    }

    assert validate_quote(quote, now=now) == (False, "quote timestamp is in the future")
