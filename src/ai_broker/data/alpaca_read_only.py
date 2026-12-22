"""Read-only Alpaca paper-account and IEX quote connectivity."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

PAPER_TRADING_URL = "https://paper-api.alpaca.markets"
MARKET_DATA_URL = "https://data.alpaca.markets"
DEFAULT_SYMBOLS = ("AAPL", "MSFT", "NVDA", "AMD", "TSLA")


class AlpacaConnectionError(RuntimeError):
    """A sanitized Alpaca connectivity or response error."""


def load_local_env(path: str | Path = ".env") -> None:
    """Load KEY=VALUE entries without overriding existing environment values."""
    env_path = Path(path)
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


class AlpacaReadOnlyClient:
    """Fixed-endpoint client with GET-only methods; it cannot submit orders."""

    def __init__(
        self,
        api_key: str,
        secret_key: str,
        opener=urlopen,
        timeout: float = 15.0,
    ) -> None:
        if not api_key.strip() or not secret_key.strip():
            raise AlpacaConnectionError(
                "Missing credentials. Set ALPACA_PAPER_API_KEY and "
                "ALPACA_PAPER_SECRET_KEY in your local .env file."
            )
        self._headers = {
            "APCA-API-KEY-ID": api_key.strip(),
            "APCA-API-SECRET-KEY": secret_key.strip(),
            "Accept": "application/json",
        }
        self._opener = opener
        self._timeout = timeout

    @classmethod
    def from_environment(cls, env_path: str | Path = ".env") -> AlpacaReadOnlyClient:
        load_local_env(env_path)
        return cls(
            os.getenv("ALPACA_PAPER_API_KEY", ""),
            os.getenv("ALPACA_PAPER_SECRET_KEY", ""),
        )

    def _get_json(self, base_url: str, path: str, params: dict | None = None) -> Any:
        query = f"?{urlencode(params)}" if params else ""
        request = Request(
            f"{base_url}{path}{query}",
            headers=self._headers,
            method="GET",
        )
        try:
            with self._opener(request, timeout=self._timeout) as response:
                payload = response.read()
        except HTTPError as exc:
            raise AlpacaConnectionError(
                f"Alpaca returned HTTP {exc.code}. Check the paper API credentials "
                "and account access."
            ) from None
        except (URLError, TimeoutError, OSError):
            raise AlpacaConnectionError(
                "Could not reach Alpaca. Check your internet connection and try again."
            ) from None
        try:
            return json.loads(payload.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise AlpacaConnectionError(
                "Alpaca returned an unreadable response; no account data was displayed."
            ) from None

    def get_account(self) -> dict:
        """Read account status and balances from the fixed paper endpoint."""
        result = self._get_json(PAPER_TRADING_URL, "/v2/account")
        if not isinstance(result, dict):
            raise AlpacaConnectionError("Unexpected account response from Alpaca.")
        return result

    def get_positions(self) -> list[dict]:
        """Read open positions from the fixed paper endpoint."""
        result = self._get_json(PAPER_TRADING_URL, "/v2/positions")
        if not isinstance(result, list) or any(not isinstance(row, dict) for row in result):
            raise AlpacaConnectionError("Unexpected positions response from Alpaca.")
        return result

    def get_latest_quotes(self, symbols: tuple[str, ...] = DEFAULT_SYMBOLS) -> dict:
        """Read latest IEX quotes; the feed is fixed to the free-tier IEX feed."""
        normalized = tuple(
            sorted({symbol.strip().upper() for symbol in symbols if symbol.strip()})
        )
        if not normalized:
            raise AlpacaConnectionError("Provide at least one ticker symbol.")
        result = self._get_json(
            MARKET_DATA_URL,
            "/v2/stocks/quotes/latest",
            {"symbols": ",".join(normalized), "feed": "iex"},
        )
        quotes = result.get("quotes") if isinstance(result, dict) else None
        if not isinstance(quotes, dict):
            raise AlpacaConnectionError("Unexpected latest-quotes response from Alpaca.")
        return quotes

    def connection_snapshot(self, symbols: tuple[str, ...] = DEFAULT_SYMBOLS) -> dict:
        """Read account, positions, and IEX quotes; no write-capable endpoint is used."""
        account = self.get_account()
        positions = self.get_positions()
        quotes = self.get_latest_quotes(symbols)
        return {"account": account, "positions": positions, "quotes": quotes}



def validate_quote(
    quote: dict,
    *,
    max_age_seconds: float = 30.0,
    now: datetime | None = None,
) -> tuple[bool, str]:
    """Reject incomplete, crossed, malformed, or stale latest quotes."""
    if not isinstance(quote, dict):
        return False, "invalid quote payload"
    try:
        bid = float(quote.get("bp", 0))
        ask = float(quote.get("ap", 0))
    except (TypeError, ValueError):
        return False, "non-numeric bid or ask"
    if bid <= 0 or ask <= 0:
        return False, "missing or non-positive bid/ask"
    if ask < bid:
        return False, "crossed market (ask below bid)"
    raw_timestamp = quote.get("t")
    if not isinstance(raw_timestamp, str) or not raw_timestamp:
        return False, "missing quote timestamp"
    try:
        quote_time = datetime.fromisoformat(raw_timestamp.replace("Z", "+00:00"))
    except ValueError:
        return False, "invalid quote timestamp"
    if quote_time.tzinfo is None:
        return False, "quote timestamp has no timezone"
    current_time = now or datetime.now(timezone.utc)
    age = (current_time - quote_time).total_seconds()
    if age < -5:
        return False, "quote timestamp is in the future"
    if age > max_age_seconds:
        return False, f"stale quote ({age:.1f}s old)"
    return True, "valid"
