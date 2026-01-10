from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AppConfig:
    # --- Refresh / caching ---
    default_refresh_minutes: int = 5

    # --- Yield curve (Treasury.gov XML) ---
    treasury_yield_curve_xml_base_url: str = (
        "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xml"
    )
    treasury_yield_curve_xml_data_name: str = "daily_treasury_yield_curve"
    # FRED fallback (public CSV download, no API key required)
    fred_graph_csv_url: str = "https://fred.stlouisfed.org/graph/fredgraph.csv"
    # Map FRED series IDs -> our standard column names (bc_* in percent)
    fred_yield_curve_series: tuple[tuple[str, str], ...] = (
        ("DGS1MO", "bc_1month"),
        ("DGS2MO", "bc_2month"),
        ("DGS3MO", "bc_3month"),
        ("DGS6MO", "bc_6month"),
        ("DGS1", "bc_1year"),
        ("DGS2", "bc_2year"),
        ("DGS3", "bc_3year"),
        ("DGS5", "bc_5year"),
        ("DGS7", "bc_7year"),
        ("DGS10", "bc_10year"),
        ("DGS20", "bc_20year"),
        ("DGS30", "bc_30year"),
    )

    # --- TGA (Fiscal Data API, Operating Cash Balance) ---
    fiscaldata_base_url: str = "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1"
    operating_cash_balance_path: str = "/accounting/dts/operating_cash_balance"
    tga_account_type: str = "Treasury General Account (TGA) Opening Balance"

    # --- VIX (CBOE public CSV) ---
    cboe_vix_history_csv_url: str = "https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv"

    # --- Gold (Stooq CSV) ---
    stooq_csv_base_url: str = "https://stooq.com/q/d/l/"
    stooq_gold_symbols: tuple[str, ...] = ("xauusd",)

    # --- Networking ---
    http_timeout_seconds: int = 25
    user_agent: str = "CryptoMacroDashboard/1.0"


CONFIG = AppConfig()




