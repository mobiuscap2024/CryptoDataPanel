# AGENTS.md

## Cursor Cloud specific instructions

### Project overview

Crypto Macro Data Panel — a Streamlit dashboard showing macroeconomic and crypto indicators (US10Y yield, TGA, VIX, Gold, US Net Liquidity, BTC) plus a "Smart Money" address tracker for Hyperliquid and EVM L2 chains. See `README.md` for data source details.

### Running the app

```bash
source .venv/bin/activate
python -m streamlit run app.py --server.headless true --server.port 8501
```

The app serves on `http://localhost:8501`. The existing `.venv` was originally created on macOS; on Linux VMs it must be recreated with the system Python (`python3 -m venv .venv`). The update script handles this automatically.

### Key caveats

- **No automated test suite or linter** exists in this repo. The only test-like script is `scripts_smoketest.py` which fetches live yield curve data.
- **`python3.12-venv`** must be installed on Ubuntu (`sudo apt-get install -y python3.12-venv`) before creating the venv. The update script handles this.
- All data is fetched live from public APIs (Treasury.gov, FRED, CBOE, Stooq, Binance, Hyperliquid). Internet access is required.
- Optional secrets: `COVALENT_API_KEY` (for EVM L2 smart money), `TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID` (for notifications). Core dashboard works without any secrets.
- SQLite database is local at `data/smart_money.db`; no external DB server needed.
