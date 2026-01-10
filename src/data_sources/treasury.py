from __future__ import annotations

import datetime as dt
import io
import xml.etree.ElementTree as ET

import pandas as pd

from ..config import CONFIG
from ..http import HTTP


ATOM_NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "d": "http://schemas.microsoft.com/ado/2007/08/dataservices",
    "m": "http://schemas.microsoft.com/ado/2007/08/dataservices/metadata",
}


def _parse_treasury_yield_curve_xml(xml_text: str) -> pd.DataFrame:
    root = ET.fromstring(xml_text)

    rows: list[dict[str, object]] = []

    for entry in root.findall("atom:entry", ATOM_NS):
        props = entry.find("atom:content/m:properties", ATOM_NS)
        if props is None:
            continue

        row: dict[str, object] = {}

        for child in list(props):
            # Tag like "{namespace}NEW_DATE" => "NEW_DATE"
            tag = child.tag.rsplit("}", 1)[-1]
            text = (child.text or "").strip()

            if not text or text.lower() == "null":
                continue

            if tag == "NEW_DATE":
                # e.g. "2025-01-02T00:00:00"
                row["date"] = dt.date.fromisoformat(text.split("T", 1)[0])
                continue

            # Rate fields, e.g. BC_10YEAR
            if tag.startswith("BC_"):
                try:
                    row[tag.lower()] = float(text)
                except ValueError:
                    continue

        if "date" in row:
            rows.append(row)

    df = pd.DataFrame(rows)
    if df.empty:
        return df

    df = df.sort_values("date").drop_duplicates(subset=["date"], keep="last").reset_index(drop=True)
    return df


def fetch_daily_treasury_yield_curve() -> pd.DataFrame:
    """
    Returns a DataFrame with:
      - date: datetime.date
      - bc_* columns: float (rates, in percent)
    """
    # 1) Primary: Treasury.gov XML feed
    # Pull by year to avoid huge responses (more reliable than fetching all history at once).
    today = dt.date.today()
    years = [today.year, today.year - 1]

    frames: list[pd.DataFrame] = []
    for y in years:
        xml_text = HTTP.get_text(
            CONFIG.treasury_yield_curve_xml_base_url,
            params={"data": CONFIG.treasury_yield_curve_xml_data_name, "field_tdr_date_value": str(y)},
        ).text
        df = _parse_treasury_yield_curve_xml(xml_text)
        if not df.empty:
            frames.append(df)

    if not frames:
        # As a last attempt, try without year filter (some environments may still allow it).
        xml_text = HTTP.get_text(
            CONFIG.treasury_yield_curve_xml_base_url,
            params={"data": CONFIG.treasury_yield_curve_xml_data_name},
        ).text
        df = _parse_treasury_yield_curve_xml(xml_text)
        if not df.empty:
            df.attrs["source"] = "Treasury.gov (daily_treasury_yield_curve)"
        else:
            df = _fetch_yield_curve_from_fred_fallback(today=today)
        return df

    out = pd.concat(frames, ignore_index=True)
    out = out.sort_values("date").drop_duplicates(subset=["date"], keep="last").reset_index(drop=True)
    out.attrs["source"] = "Treasury.gov (daily_treasury_yield_curve)"
    return out


def _fetch_yield_curve_from_fred_fallback(*, today: dt.date) -> pd.DataFrame:
    """
    Fallback: build a yield-curve dataset by downloading multiple FRED series CSVs (no API key).
    Produces a wide DataFrame aligned by date with bc_* columns.
    """
    # Limit history to reduce payload (we only need recent history + latest curve).
    cosd = (today - dt.timedelta(days=730)).isoformat()

    frames: list[pd.DataFrame] = []
    for series_id, col_name in CONFIG.fred_yield_curve_series:
        csv_text = HTTP.get_text(CONFIG.fred_graph_csv_url, params={"id": series_id, "cosd": cosd}).text
        df = pd.read_csv(io.StringIO(csv_text))
        if df.empty or "observation_date" not in df.columns or series_id not in df.columns:
            continue
        df = df.rename(columns={"observation_date": "date", series_id: col_name})[["date", col_name]]
        df["date"] = pd.to_datetime(df["date"], errors="coerce").dt.date
        df[col_name] = pd.to_numeric(df[col_name], errors="coerce")
        df = df.dropna(subset=["date"]).sort_values("date")
        frames.append(df)

    if not frames:
        return pd.DataFrame()

    out = frames[0]
    for f in frames[1:]:
        out = out.merge(f, on="date", how="outer")

    out = out.sort_values("date").reset_index(drop=True)
    out.attrs["source"] = "FRED (fredgraph.csv, assembled yield curve)"
    return out




