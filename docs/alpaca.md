# Alpaca paper-account connectivity (read-only)

This stage connects to the Alpaca **paper** account and reads account status, balances, open positions, and latest stock quotes. It has no order-submission, cancel, replace, or live-account methods.

## Create local credentials

1. In the Alpaca dashboard, switch to or create a **Paper Trading** account.
2. Generate the API key and secret for that paper account.
3. In the repository root, copy `.env.example` to `.env`.
4. Put the paper credentials in these two entries:

```dotenv
ALPACA_PAPER_API_KEY=your_paper_key
ALPACA_PAPER_SECRET_KEY=your_paper_secret
```

Keep the secret private. Do not paste it into chat, source files, screenshots, or GitHub. The repository ignores `.env`; verify it is not staged before committing.

## Run the read-only check

From PowerShell in the repository root:

```powershell
.\.venv\Scripts\python.exe -m ai_broker.cli alpaca-check
```

The client reads `GET /v2/account` and `GET /v2/positions` from the fixed `https://paper-api.alpaca.markets` endpoint. It reads latest quotes from `https://data.alpaca.markets` with `feed=iex` for AAPL, MSFT, NVDA, AMD, and TSLA.

The code uses only Python's standard library for HTTP and environment loading. Credentials are not printed, and HTTP error bodies are not echoed. An HTTP 401 usually means credentials are missing, incorrect, or not paper-account credentials; a 403 may indicate a data entitlement issue.

## Safety boundary

This is deliberately a **read-only connection test**. It cannot submit or modify orders and does not enable automated trading. The paper trading endpoint is fixed in code; there is no live endpoint setting or fallback. A successful quote response confirms access to IEX data, not consolidated SIP coverage or guaranteed executable prices.

Paper account simulation and IEX market data have limitations. See Alpaca's [paper trading documentation](https://docs.alpaca.markets/us/docs/paper-trading), [latest quotes endpoint](https://docs.alpaca.markets/us/reference/stocklatestquotes-1), and [open positions endpoint](https://docs.alpaca.markets/us/reference/getallopenpositions).
