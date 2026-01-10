from __future__ import annotations

import datetime as dt

import pandas as pd

from .fred import fetch_fred_series
from .tga import fetch_tga_opening_balance


def fetch_us_net_liquidity() -> pd.DataFrame:
    """
    US Net Liquidity (macro proxy):

      NetLiquidity = FedTotalAssets - TGA - ReverseRepo

    Data sources:
      - FedTotalAssets: FRED WALCL (Millions of Dollars, weekly)
      - ReverseRepo:    FRED RRPONTSYD (Billions of Dollars, daily-ish) -> converted to Millions
      - TGA:            Fiscal Data API operating_cash_balance (USD millions)

    Returns DataFrame with:
      - date: datetime.date
      - value: float (USD millions)
    """
    today = dt.date.today()
    cosd = today - dt.timedelta(days=730)

    walcl = fetch_fred_series("WALCL", cosd=cosd).rename(columns={"value": "walcl_m"})
    rrp = fetch_fred_series("RRPONTSYD", cosd=cosd).rename(columns={"value": "rrp_b"})
    tga = fetch_tga_opening_balance().rename(columns={"value": "tga_m"})

    if walcl.empty or tga.empty:
        return pd.DataFrame(columns=["date", "value"])

    # Convert RRP from billions to millions; missing values treated as 0 then forward-filled
    if not rrp.empty:
        rrp["rrp_m"] = pd.to_numeric(rrp["rrp_b"], errors="coerce").fillna(0.0) * 1000.0
        rrp = rrp[["date", "rrp_m"]]
    else:
        rrp = pd.DataFrame(columns=["date", "rrp_m"])

    df = walcl.merge(tga, on="date", how="outer").merge(rrp, on="date", how="outer")
    df = df.sort_values("date").reset_index(drop=True)

    # Forward-fill to align weekly/daily series on a daily axis (weekends/holidays will carry forward)
    for col in ["walcl_m", "tga_m", "rrp_m"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
            df[col] = df[col].ffill()

    # If RRP never present, treat as 0
    if "rrp_m" in df.columns:
        df["rrp_m"] = df["rrp_m"].fillna(0.0)
    else:
        df["rrp_m"] = 0.0

    df["value"] = df["walcl_m"] - df["tga_m"] - df["rrp_m"]
    out = df.dropna(subset=["value"])[["date", "value"]].copy()
    out.attrs["source"] = "WALCL (FRED) - TGA (Fiscal Data API) - RRPONTSYD (FRED)"
    return out



