from __future__ import annotations

import datetime as dt

import pandas as pd

from ..config import CONFIG
from ..http import HTTP


def fetch_tga_opening_balance() -> pd.DataFrame:
    """
    Fetches TGA opening balance from Fiscal Data API (Operating Cash Balance).

    Returns DataFrame with:
      - date: datetime.date
      - value: float (USD millions, as published by the API)
    """
    url = CONFIG.fiscaldata_base_url + CONFIG.operating_cash_balance_path
    payload = HTTP.get_json(
        url,
        params={
            "format": "json",
            "sort": "-record_date",
            "page[size]": 400,
            "page[number]": 1,
        },
    )

    data = payload.get("data", [])
    if not isinstance(data, list) or not data:
        return pd.DataFrame(columns=["date", "value"])

    df = pd.DataFrame(data)
    if df.empty:
        return pd.DataFrame(columns=["date", "value"])

    # Filter to the specific TGA line item
    if "account_type" in df.columns:
        df = df[df["account_type"] == CONFIG.tga_account_type]

    if df.empty:
        return pd.DataFrame(columns=["date", "value"])

    df = df.rename(columns={"record_date": "date", "open_today_bal": "value"})
    df = df[["date", "value"]].copy()

    def _parse_date(x: str) -> dt.date:
        return dt.date.fromisoformat(str(x))

    df["date"] = df["date"].map(_parse_date)
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    df = df.dropna(subset=["value"]).sort_values("date").reset_index(drop=True)
    return df





