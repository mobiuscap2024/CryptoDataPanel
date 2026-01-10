from __future__ import annotations

import io
import datetime as dt

import pandas as pd

from ..config import CONFIG
from ..http import HTTP


def fetch_btcusd() -> pd.DataFrame:
    """
    BTCUSD daily history (no API key).

    Primary: Binance public API (BTCUSDT 1d candles) - paginated to cover >=10 years.
    Fallback: Stooq btcusd.

    Returns DataFrame with:
      - date: datetime.date
      - value: float (BTCUSD close)
    """
    try:
        df = _fetch_btcusd_binance()
        # If Binance returns a short history (unexpected), fall back.
        if not df.empty:
            min_date = df["date"].min()
            if min_date and (dt.date.today() - min_date).days >= 3650:
                return df
    except Exception:
        pass

    return _fetch_btcusd_stooq()


def _fetch_btcusd_stooq() -> pd.DataFrame:
    csv_text = HTTP.get_text(CONFIG.stooq_csv_base_url, params={"s": "btcusd", "i": "d"}).text
    if csv_text.strip().lower().startswith("no data"):
        return pd.DataFrame(columns=["date", "value"])

    df = pd.read_csv(io.StringIO(csv_text))
    if df.empty or "Date" not in df.columns or "Close" not in df.columns:
        return pd.DataFrame(columns=["date", "value"])

    df = df.rename(columns={"Date": "date", "Close": "value"})[["date", "value"]].copy()
    df["date"] = pd.to_datetime(df["date"], errors="coerce").dt.date
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    df = df.dropna(subset=["date", "value"]).sort_values("date").reset_index(drop=True)
    df.attrs["source"] = "Stooq (btcusd)"
    return df


def _fetch_btcusd_binance() -> pd.DataFrame:
    """
    Binance public REST API:
      GET /api/v3/klines?symbol=BTCUSDT&interval=1d&limit=1000&endTime=...

    We page backwards from latest to cover >=10 years.
    USDT is treated as USD for this dashboard use-case.
    """
    base = "https://api.binance.com/api/v3/klines"
    end_time_ms: int | None = None

    rows: list[tuple[dt.date, float]] = []
    oldest_needed = dt.date.today() - dt.timedelta(days=3652)

    # Pull up to ~5k days (enough for 10+ years)
    for _ in range(6):
        params: dict[str, object] = {"symbol": "BTCUSDT", "interval": "1d", "limit": 1000}
        if end_time_ms is not None:
            params["endTime"] = end_time_ms

        data = HTTP.get_json(base, params=params)
        if not isinstance(data, list) or not data:
            break

        # Each kline: [ openTime, open, high, low, close, volume, closeTime, ... ]
        chunk: list[tuple[dt.date, float]] = []
        for k in data:
            try:
                open_time = int(k[0])
                close_price = float(k[4])
            except Exception:
                continue

            d = dt.datetime.utcfromtimestamp(open_time / 1000).date()
            chunk.append((d, close_price))

        if not chunk:
            break

        rows.extend(chunk)

        # Prepare next page: go older than the earliest openTime in this chunk
        earliest_open_time_ms = int(data[0][0])
        end_time_ms = earliest_open_time_ms - 1

        if chunk[0][0] <= oldest_needed:
            break

    if not rows:
        return pd.DataFrame(columns=["date", "value"])

    df = pd.DataFrame(rows, columns=["date", "value"])
    df = df.drop_duplicates(subset=["date"], keep="last").sort_values("date").reset_index(drop=True)
    df.attrs["source"] = "Binance (BTCUSDT 1d, USDT≈USD)"
    return df


