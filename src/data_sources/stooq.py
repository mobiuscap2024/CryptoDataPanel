from __future__ import annotations

import io

import pandas as pd

from ..config import CONFIG
from ..http import HTTP


def _fetch_stooq_daily(symbol: str) -> pd.DataFrame:
    params = {"s": symbol, "i": "d"}
    csv_text = HTTP.get_text(CONFIG.stooq_csv_base_url, params=params).text

    if csv_text.strip().lower().startswith("no data"):
        return pd.DataFrame(columns=["date", "value"])

    df = pd.read_csv(io.StringIO(csv_text))
    if df.empty or "Date" not in df.columns:
        return pd.DataFrame(columns=["date", "value"])

    # Standard Stooq OHLC format: Date,Open,High,Low,Close,Volume
    close_col = "Close" if "Close" in df.columns else df.columns[-1]
    df = df.rename(columns={"Date": "date", close_col: "value"})
    df = df[["date", "value"]].copy()

    df["date"] = pd.to_datetime(df["date"], errors="coerce").dt.date
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    df = df.dropna(subset=["date", "value"]).sort_values("date").reset_index(drop=True)
    return df


def fetch_gold_xauusd() -> pd.DataFrame:
    """
    Returns DataFrame with:
      - date: datetime.date
      - value: float (XAUUSD close)
    """
    for sym in CONFIG.stooq_gold_symbols:
        df = _fetch_stooq_daily(sym)
        if not df.empty:
            return df
    return pd.DataFrame(columns=["date", "value"])


