from __future__ import annotations

import datetime as dt
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from streamlit_autorefresh import st_autorefresh

from src.config import CONFIG
from src.data_sources.stooq import fetch_gold_xauusd
from src.data_sources.tga import fetch_tga_opening_balance
from src.data_sources.treasury import fetch_daily_treasury_yield_curve
from src.data_sources.vix import fetch_vix_history
from src.data_sources.net_liquidity import fetch_us_net_liquidity
from src.data_sources.crypto import fetch_btcusd
from src.data_sources.usdc import fetch_usdc_premium
from src.metrics import latest_prev_from_timeseries, make_metric_row
from src.smart_money.service import confirm_add_to_library, normalize_input_address, preview_operations, sync_address
from src.smart_money.storage import SmartMoneyStore
from src.analysis.usdc_btc_analysis import (
    prepare_merged_data,
    calculate_correlation,
    calculate_correlation_with_lag,
    calculate_rolling_correlation,
    calculate_granger_causality,
    calculate_regression,
    calculate_regime_analysis,
    run_full_analysis,
    generate_summary_report,
)


st.set_page_config(page_title="Crypto Macro Data Panel", layout="wide")

st.title("Crypto Macro Data Panel")


def _six_months_ago(today: dt.date) -> dt.date:
    return today - dt.timedelta(days=183)


def _format_pct(x: object) -> str:
    if x is None or (isinstance(x, float) and pd.isna(x)):
        return ""
    return f"{float(x) * 100:.2f}%"


def _format_num(x: object) -> str:
    if x is None or (isinstance(x, float) and pd.isna(x)):
        return ""
    return f"{float(x):,.4f}"


def _format_bp(x: object) -> str:
    if x is None or (isinstance(x, float) and pd.isna(x)):
        return ""
    return f"{float(x):,.2f} bp"

def _format_change_with_arrow(x: object) -> str:
    """
    Format numeric change with an up/down/flat arrow prefix.
    Keeps the sign for clarity.
    """
    if x is None or (isinstance(x, float) and pd.isna(x)):
        return ""
    v = float(x)
    if v > 0:
        arrow = "▲"
    elif v < 0:
        arrow = "▼"
    else:
        arrow = "→"
    return f"{arrow} {v:,.4f}"


def _format_change_bp_with_arrow(x: object) -> str:
    if x is None or (isinstance(x, float) and pd.isna(x)):
        return ""
    v = float(x)
    if v > 0:
        arrow = "▲"
    elif v < 0:
        arrow = "▼"
    else:
        arrow = "→"
    return f"{arrow} {v:,.2f} bp"


@st.cache_data(ttl=CONFIG.default_refresh_minutes * 60)
def _load_yield_curve() -> pd.DataFrame:
    return fetch_daily_treasury_yield_curve()


@st.cache_data(ttl=CONFIG.default_refresh_minutes * 60)
def _load_tga() -> pd.DataFrame:
    return fetch_tga_opening_balance()


@st.cache_data(ttl=CONFIG.default_refresh_minutes * 60)
def _load_vix() -> pd.DataFrame:
    return fetch_vix_history()


@st.cache_data(ttl=CONFIG.default_refresh_minutes * 60)
def _load_gold() -> pd.DataFrame:
    return fetch_gold_xauusd()

@st.cache_data(ttl=CONFIG.default_refresh_minutes * 60)
def _load_net_liquidity() -> pd.DataFrame:
    return fetch_us_net_liquidity()

@st.cache_data(ttl=CONFIG.default_refresh_minutes * 60)
def _load_btcusd() -> pd.DataFrame:
    return fetch_btcusd()

@st.cache_data(ttl=CONFIG.default_refresh_minutes * 60)
def _load_usdc_premium() -> pd.DataFrame:
    return fetch_usdc_premium(days=1460)  # 约4年

def render_dashboard() -> None:
    with st.sidebar:
        refresh_minutes = st.selectbox(
            "Auto refresh (minutes)",
            options=[1, 5, 15, 30, 60],
            index=[1, 5, 15, 30, 60].index(CONFIG.default_refresh_minutes),
        )
        auto_refresh = st.checkbox("Enable auto refresh", value=True)

        if st.button("Refresh now"):
            st.cache_data.clear()
            st.rerun()

    if auto_refresh:
        st_autorefresh(interval=int(refresh_minutes * 60 * 1000), key="auto_refresh")

    st.caption(f"Last refresh: {dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    # --- Load data ---
    try:
        yield_curve_df = _load_yield_curve()
        yield_curve_error: str | None = None
    except Exception as e:
        yield_curve_df = pd.DataFrame()
        yield_curve_error = f"Yield curve fetch failed: {e}"

    tga_df = _load_tga()
    netliq_df = _load_net_liquidity()
    btc_df = _load_btcusd()
    vix_df = _load_vix()
    gold_df = _load_gold()

    # --- Build summary table ---
    rows: list[dict[str, object]] = []

    if not yield_curve_df.empty and "bc_10year" in yield_curve_df.columns:
        ten_year = yield_curve_df[["date", "bc_10year"]].rename(columns={"bc_10year": "value"})
        lp = latest_prev_from_timeseries(ten_year)
        if lp:
            yc_source = yield_curve_df.attrs.get("source", "Treasury.gov (daily_treasury_yield_curve)")
            rows.append(
                make_metric_row(
                    metric="US10Y",
                    source=str(yc_source),
                    latest_prev=lp,
                    unit="%",
                    show_bp=True,
                )
            )

    if not tga_df.empty:
        lp = latest_prev_from_timeseries(tga_df)
        if lp:
            rows.append(
                make_metric_row(
                    metric="TGA (Opening Balance)",
                    source="Fiscal Data API (operating_cash_balance)",
                    latest_prev=lp,
                    unit="USD (millions)",
                )
            )

    if not netliq_df.empty:
        lp = latest_prev_from_timeseries(netliq_df)
        if lp:
            rows.append(
                make_metric_row(
                    metric="US Net Liquidity",
                    source=str(netliq_df.attrs.get("source", "WALCL - TGA - RRP")),
                    latest_prev=lp,
                    unit="USD (millions)",
                )
            )

    if not vix_df.empty:
        lp = latest_prev_from_timeseries(vix_df)
        if lp:
            rows.append(
                make_metric_row(
                    metric="VIX",
                    source="CBOE (VIX_History.csv)",
                    latest_prev=lp,
                    unit="index",
                )
            )

    if not gold_df.empty:
        lp = latest_prev_from_timeseries(gold_df)
        if lp:
            rows.append(
                make_metric_row(
                    metric="Gold (XAUUSD)",
                    source="Stooq (xauusd)",
                    latest_prev=lp,
                    unit="USD",
                )
            )

    summary_df = pd.DataFrame(rows)

    st.subheader("Daily Changes (Latest vs Previous)")

    if summary_df.empty:
        st.warning("No data loaded yet. Please check network access and try Refresh.")
    else:
        display_df = summary_df.copy()
        if "ChangePct" in display_df.columns:
            display_df["ChangePct"] = display_df["ChangePct"].map(_format_pct)
        if "ChangeBp" in display_df.columns:
            display_df["ChangeBp"] = display_df["ChangeBp"].map(_format_change_bp_with_arrow)

        for col in ["LatestValue", "PrevValue", "Change"]:
            if col in display_df.columns:
                if col == "Change":
                    display_df[col] = display_df[col].map(_format_change_with_arrow)
                else:
                    display_df[col] = display_df[col].map(_format_num)

    def _arrow_color(val: object) -> str:
        s = "" if val is None else str(val)
        if s.startswith("▲"):
            return "color: #16a34a; font-weight: 600;"  # green
        if s.startswith("▼"):
            return "color: #dc2626; font-weight: 600;"  # red
        if s.startswith("→"):
            return "color: #6b7280; font-weight: 600;"  # gray
        return ""

    styler = display_df.style
    for col in ["Change", "ChangeBp"]:
        if col in display_df.columns:
            styler = styler.map(_arrow_color, subset=[col])

    st.dataframe(styler, use_container_width=True, hide_index=True)

    # --- Charts ---
    today = dt.date.today()
    start_date = _six_months_ago(today)

    col1, col2 = st.columns(2)

    with col1:
        st.subheader("US10Y (last ~6 months)")
        if yield_curve_df.empty or "bc_10year" not in yield_curve_df.columns:
            if yield_curve_error:
                st.error(yield_curve_error)
            st.info("US10Y data unavailable.")
        else:
            ts = yield_curve_df[["date", "bc_10year"]].copy()
            ts = ts[ts["date"] >= start_date]
            fig = px.line(ts, x="date", y="bc_10year", markers=False)
            fig.update_layout(yaxis_title="Yield (%)", xaxis_title="")
            st.plotly_chart(fig, use_container_width=True)

    with col2:
        st.subheader("Treasury Yield Curve (latest)")
        if yield_curve_df.empty:
            if yield_curve_error:
                st.error(yield_curve_error)
            st.info("Yield curve data unavailable.")
        else:
            latest_row = yield_curve_df.sort_values("date").iloc[-1]
            curve_date = latest_row["date"]
            curve_cols = [c for c in yield_curve_df.columns if c.startswith("bc_")]
            curve = pd.DataFrame({"maturity": curve_cols, "yield": [latest_row[c] for c in curve_cols]})

            def _label(m: str) -> str:
                # bc_10year -> 10Y, bc_1month -> 1M
                core = m.replace("bc_", "")
                if core.endswith("month"):
                    return core.replace("month", "M")
                if core.endswith("year"):
                    return core.replace("year", "Y")
                return core.upper()

            curve["label"] = curve["maturity"].map(_label)

            # Reasonable ordering for common tenors
            order = ["1M", "2M", "3M", "4M", "6M", "1Y", "2Y", "3Y", "5Y", "7Y", "10Y", "20Y", "30Y", "30YEARDISPLAY"]
            curve["label"] = pd.Categorical(curve["label"], categories=order, ordered=True)
            curve = curve.sort_values("label")

            fig = px.line(curve, x="label", y="yield", markers=True, title=f"as of {curve_date}")
            fig.update_layout(yaxis_title="Yield (%)", xaxis_title="")
            st.plotly_chart(fig, use_container_width=True)

    col3, col4 = st.columns(2)

    with col3:
        st.subheader("US Net Liquidity (last ~6 months)")
        if netliq_df.empty:
            st.info("Net liquidity data unavailable.")
        else:
            ts = netliq_df[netliq_df["date"] >= start_date].copy()
            fig = px.line(ts, x="date", y="value")
            fig.update_layout(yaxis_title="USD (millions)", xaxis_title="")
            st.plotly_chart(fig, use_container_width=True)

    with col4:
        st.subheader("VIX (last ~6 months)")
        if vix_df.empty:
            st.info("VIX data unavailable.")
        else:
            ts = vix_df[vix_df["date"] >= start_date].copy()
            fig = px.line(ts, x="date", y="value")
            fig.update_layout(yaxis_title="index", xaxis_title="")
            st.plotly_chart(fig, use_container_width=True)

    st.subheader("Gold (XAUUSD, last ~6 months)")
    if gold_df.empty:
        st.info("Gold data unavailable.")
    else:
        ts = gold_df[gold_df["date"] >= start_date].copy()
        fig = px.line(ts, x="date", y="value")
        fig.update_layout(yaxis_title="USD", xaxis_title="")
        st.plotly_chart(fig, use_container_width=True)

    st.subheader("US Net Liquidity vs BTC (last 10 years)")
    if netliq_df.empty or btc_df.empty:
        st.info("Net liquidity or BTC data unavailable.")
        return

    # 10y default window, with interactive date-range selector (zoom in/out)
    min_date = max(netliq_df["date"].min(), btc_df["date"].min())
    max_date = min(netliq_df["date"].max(), btc_df["date"].max())
    default_start = max(min_date, max_date - dt.timedelta(days=3652))

    start, end = st.slider(
        "Window",
        min_value=min_date,
        max_value=max_date,
        value=(default_start, max_date),
        format="YYYY-MM-DD",
    )

    nl = netliq_df[(netliq_df["date"] >= start) & (netliq_df["date"] <= end)].copy()
    btc = btc_df[(btc_df["date"] >= start) & (btc_df["date"] <= end)].copy()

    # Use true datetime64 for consistent Plotly date-axis behavior
    nl["date"] = pd.to_datetime(nl["date"], errors="coerce")
    btc["date"] = pd.to_datetime(btc["date"], errors="coerce")

    # Align by date, forward-fill net liquidity (weekly) over daily BTC axis
    date_index = pd.date_range(pd.to_datetime(start), pd.to_datetime(end), freq="D")
    merged = pd.DataFrame({"date": date_index})
    merged = merged.merge(
        nl.rename(columns={"value": "net_liquidity_m"})[["date", "net_liquidity_m"]],
        on="date",
        how="left",
    )
    merged = merged.merge(
        btc.rename(columns={"value": "btc_usd"})[["date", "btc_usd"]],
        on="date",
        how="left",
    )
    merged["net_liquidity_m"] = pd.to_numeric(merged["net_liquidity_m"], errors="coerce").ffill()
    merged["btc_usd"] = pd.to_numeric(merged["btc_usd"], errors="coerce")

    # Plotly dual-axis with rangeslider for fast zoom/pan
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=merged["date"],
            y=merged["net_liquidity_m"],
            name="US Net Liquidity (USD m)",
            mode="lines",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=merged["date"],
            y=merged["btc_usd"],
            name="BTCUSD",
            mode="lines",
            yaxis="y2",
        )
    )
    fig.update_layout(
        xaxis=dict(
            title="",
            rangeslider=dict(visible=True),
            type="date",
        ),
        yaxis=dict(title="Net Liquidity (USD millions)"),
        yaxis2=dict(title="BTCUSD", overlaying="y", side="right"),
        legend=dict(orientation="h"),
        margin=dict(l=40, r=40, t=30, b=30),
    )
    st.plotly_chart(fig, use_container_width=True)


def render_smart_money() -> None:
    st.title("聪明钱地址")

    db_path = str((Path(__file__).parent / "data" / "smart_money.db").resolve())
    store = SmartMoneyStore(db_path=db_path)
    store.init()

    chain_label_to_key = {
        "Hyperliquid": "hyperliquid",
        "Arbitrum": "evm:42161",
        "Optimism": "evm:10",
        "Base": "evm:8453",
    }

    st.subheader("1) 输入地址 → 预览操作 → 确认入库")
    col_a, col_b, col_c = st.columns([2, 4, 4])
    with col_a:
        chain_label = st.selectbox("链/系统", options=list(chain_label_to_key.keys()), index=0)
    with col_b:
        addr_input = st.text_input("地址", placeholder="0x... 或 Hyperliquid 地址")
    with col_c:
        label = st.text_input("备注（可选）", placeholder="例如：macro_whale_01")

    tags = st.text_input("Tags（可选，逗号分隔）", placeholder="macro, whale, perp")

    preview_btn = st.button("预览操作", type="primary")
    if preview_btn:
        chain = chain_label_to_key[chain_label]
        norm_addr = normalize_input_address(chain, addr_input)
        st.session_state["sm_preview_chain"] = chain
        st.session_state["sm_preview_addr"] = norm_addr
        st.session_state["sm_preview_label"] = label
        st.session_state["sm_preview_tags"] = tags

        try:
            prev = preview_operations(chain, norm_addr, limit=50)
            st.session_state["sm_preview_ops"] = prev.ops
            st.session_state["sm_preview_source"] = prev.source
        except Exception as e:
            st.session_state["sm_preview_ops"] = []
            st.error(str(e))

    ops = st.session_state.get("sm_preview_ops")
    if ops is not None:
        st.markdown("#### 预览结果")
        st.caption(f"Source: {st.session_state.get('sm_preview_source', '')}")

        ops_rows = []
        for op in ops:
            ops_rows.append(
                {
                    "ts": op.ts,
                    "chain": op.chain,
                    "type": op.op_type,
                    "asset": op.asset,
                    "amount": op.amount,
                    "direction": op.direction,
                    "tx_id": op.tx_id,
                    "link": op.link,
                }
            )

        df_prev = pd.DataFrame(ops_rows)
        st.dataframe(df_prev, use_container_width=True, hide_index=True)

        if st.button("确认入库", disabled=(len(ops_rows) == 0)):
            chain = st.session_state.get("sm_preview_chain")
            addr = st.session_state.get("sm_preview_addr")
            label_v = st.session_state.get("sm_preview_label")
            tags_v = st.session_state.get("sm_preview_tags")
            address_id = confirm_add_to_library(
                store,
                chain=str(chain),
                address=str(addr),
                label=str(label_v) if label_v else None,
                tags=str(tags_v) if tags_v else None,
                ops=ops,
            )
            st.success(f"已入库（address_id={address_id}），并写入 {len(ops)} 条操作（自动去重）。")
            # Clear preview to avoid double-add
            for k in ["sm_preview_ops", "sm_preview_source", "sm_preview_chain", "sm_preview_addr", "sm_preview_label", "sm_preview_tags"]:
                if k in st.session_state:
                    del st.session_state[k]
            st.rerun()

    st.divider()
    st.subheader("2) 地址库")
    addresses = store.list_addresses()
    if not addresses:
        st.info("地址库为空。请先在上方预览并确认入库。")
    else:
        df_addr = pd.DataFrame(addresses)
        # Keep boolean-ish flags readable/editable
        df_addr["enabled"] = df_addr["enabled"].astype(int)
        if "notify_enabled" in df_addr.columns:
            df_addr["notify_enabled"] = df_addr["notify_enabled"].astype(int)
        edited = st.data_editor(
            df_addr,
            use_container_width=True,
            hide_index=True,
            disabled=["id", "chain", "address", "added_at", "last_synced_at"],
        )
        # Apply edits
        for _, row in edited.iterrows():
            orig = next((a for a in addresses if int(a["id"]) == int(row["id"])), None)
            if not orig:
                continue
            if (
                str(row.get("label") or "") != str(orig.get("label") or "")
                or str(row.get("tags") or "") != str(orig.get("tags") or "")
                or int(row.get("enabled") or 0) != int(orig.get("enabled") or 0)
                or int(row.get("notify_enabled") or 0) != int(orig.get("notify_enabled") or 0)
            ):
                store.update_address_fields(
                    int(row["id"]),
                    label=str(row.get("label") or "") or None,
                    tags=str(row.get("tags") or "") or None,
                    enabled=bool(int(row.get("enabled") or 0)),
                    notify_enabled=bool(int(row.get("notify_enabled") or 0)),
                )

        col_sync, col_del = st.columns([2, 2])
        with col_sync:
            if st.button("同步所有启用地址"):
                inserted_total = 0
                for a in store.list_addresses():
                    if int(a.get("enabled") or 0) != 1:
                        continue
                    try:
                        inserted_total += sync_address(store, address_row=a, limit=200)
                    except Exception as e:
                        st.warning(f"同步失败 @{a.get('address')}: {e}")
                st.success(f"同步完成：新增 {inserted_total} 条（去重后）。")
                st.rerun()

        with col_del:
            del_id = st.selectbox("删除地址（会同时删除其操作）", options=[int(a["id"]) for a in addresses])
            if st.button("删除选中地址", type="secondary"):
                store.delete_address(int(del_id))
                st.success("已删除。")
                st.rerun()

    st.divider()
    st.subheader("3) 操作流水")
    addresses = store.list_addresses()
    addr_opts: dict[str, int] = {}
    for a in addresses:
        label_part = str(a.get("label") or "").strip()
        prefix = (label_part + " ") if label_part else ""
        key = f"{prefix}{a['chain']}:{a['address']} (id={a['id']})"
        addr_opts[key] = int(a["id"])
    selected_addr_labels = st.multiselect("筛选地址", options=list(addr_opts.keys()), default=list(addr_opts.keys())[: min(3, len(addr_opts))])
    selected_addr_ids = [addr_opts[x] for x in selected_addr_labels] if selected_addr_labels else None

    chains = st.multiselect(
        "筛选链",
        options=sorted({str(a["chain"]) for a in addresses}),
        default=sorted({str(a["chain"]) for a in addresses}),
    )

    page_size = st.selectbox("每页条数", options=[50, 100, 200, 500], index=1)
    page_num = st.number_input("页码（从 1 开始）", min_value=1, value=1, step=1)
    offset = int((page_num - 1) * page_size)

    ops_rows = store.query_operations(address_ids=selected_addr_ids, chains=chains, limit=int(page_size), offset=offset)
    if not ops_rows:
        st.info("没有匹配的操作记录。")
    else:
        df_ops = pd.DataFrame(ops_rows)
        # Friendly columns
        keep = ["ts", "chain", "label", "address", "op_type", "asset", "amount", "direction", "tx_id", "link"]
        show_cols = [c for c in keep if c in df_ops.columns]
        st.dataframe(df_ops[show_cols], use_container_width=True, hide_index=True)

    st.divider()
    st.subheader("4) 按币种合并（Hyperliquid fills 汇总）")
    st.caption("为了稳定性，这里不再依赖 userState（持仓/PnL）。只用 fills/已入库操作来回答：买了哪些币、什么时候买的、买卖累计与最近操作。")

    hl_addresses = [a for a in store.list_addresses() if str(a.get("chain")) == "hyperliquid"]
    if not hl_addresses:
        st.info("地址库里还没有 Hyperliquid 地址。添加一个 Hyperliquid 地址后，这里会显示按币种合并的买卖/时间统计。")
        return

    hl_map: dict[str, dict[str, object]] = {}
    for a in hl_addresses:
        label_part = str(a.get("label") or "").strip()
        prefix = (label_part + " ") if label_part else ""
        key = f"{prefix}{a['address']} (id={a['id']})"
        hl_map[key] = a

    selected = st.selectbox("选择 Hyperliquid 地址查看", options=list(hl_map.keys()))
    addr_row = hl_map[selected]
    address_id = int(addr_row["id"])

    if st.button("同步该地址（Hyperliquid）"):
        try:
            inserted = sync_address(store, address_row=addr_row, limit=2000)
            st.success(f"同步完成：新增 {inserted} 条（去重后）。")
        except Exception as e:
            st.error(f"同步失败: {e}")

    ops_all = store.query_operations(address_ids=[address_id], chains=["hyperliquid"], op_types=["PERP_FILL"], limit=5000, offset=0)
    if not ops_all:
        st.info("该地址暂无已入库的 fills。可以先点上面的同步按钮，或通过“预览→确认入库”写入。")
        return

    df = pd.DataFrame(ops_all)
    df["ts"] = pd.to_datetime(df["ts"], errors="coerce")
    df["amount"] = pd.to_numeric(df["amount"], errors="coerce").fillna(0.0)
    df["is_buy"] = df["direction"].astype(str).str.upper().eq("BUY")
    df["buy_amt"] = df.apply(lambda r: r["amount"] if r["is_buy"] else 0.0, axis=1)
    df["sell_amt"] = df.apply(lambda r: r["amount"] if (not r["is_buy"]) else 0.0, axis=1)

    agg = (
        df.groupby("asset")
        .agg(
            操作笔数=("op_key", "count") if "op_key" in df.columns else ("tx_id", "count"),
            买入累计=("buy_amt", "sum"),
            卖出累计=("sell_amt", "sum"),
            最近操作时间=("ts", "max"),
            最早买入时间=("ts", lambda x: x[df.loc[x.index, "is_buy"]].min() if (df.loc[x.index, "is_buy"].any()) else pd.NaT),
            最近买入时间=("ts", lambda x: x[df.loc[x.index, "is_buy"]].max() if (df.loc[x.index, "is_buy"].any()) else pd.NaT),
        )
        .reset_index()
        .rename(columns={"asset": "币种"})
    )
    agg["净买入(估算持有)"] = agg["买入累计"] - agg["卖出累计"]
    agg = agg.sort_values("净买入(估算持有)", key=lambda s: s.abs(), ascending=False)

    st.markdown("#### 币种汇总")
    st.dataframe(agg, use_container_width=True, hide_index=True)


def render_usdc_btc_analysis() -> None:
    """USDC溢价与BTC价格统计分析页面"""
    st.title("USDC溢价 vs BTC价格 统计分析")
    st.caption("分析最近四年数据，探索USDC溢价与BTC价格之间的统计学关系")
    
    # 加载数据
    with st.spinner("正在加载数据..."):
        usdc_df = _load_usdc_premium()
        btc_df = _load_btcusd()
    
    if usdc_df.empty:
        st.error("无法获取USDC溢价数据。请检查网络连接。")
        return
    if btc_df.empty:
        st.error("无法获取BTC价格数据。请检查网络连接。")
        return
    
    st.success(f"USDC数据来源: {usdc_df.attrs.get('source', 'Unknown')}")
    st.success(f"BTC数据来源: {btc_df.attrs.get('source', 'Unknown')}")
    
    # 运行分析
    with st.spinner("正在进行统计分析..."):
        results = run_full_analysis(usdc_df, btc_df, years=4)
    
    if "error" in results:
        st.error(results["error"])
        return
    
    merged = results["merged_data"]
    
    # 显示数据概览
    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("数据点数量", f"{results['n_samples']:,}")
    with col2:
        st.metric("开始日期", str(results["date_range"]["start"]))
    with col3:
        st.metric("结束日期", str(results["date_range"]["end"]))
    
    st.divider()
    
    # ========== 1. 价格走势对比图 ==========
    st.subheader("1. USDC溢价与BTC价格走势")
    
    # 转换日期格式
    merged["date_dt"] = pd.to_datetime(merged["date"])
    
    fig1 = go.Figure()
    fig1.add_trace(go.Scatter(
        x=merged["date_dt"],
        y=merged["usdc_premium"],
        name="USDC溢价 (%)",
        mode="lines",
        line=dict(color="#2563eb"),
    ))
    fig1.add_trace(go.Scatter(
        x=merged["date_dt"],
        y=merged["btc_price"],
        name="BTC价格 (USD)",
        mode="lines",
        yaxis="y2",
        line=dict(color="#f59e0b"),
    ))
    fig1.update_layout(
        xaxis=dict(title="", rangeslider=dict(visible=True)),
        yaxis=dict(title="USDC溢价 (%)", side="left", tickformat=".3f"),
        yaxis2=dict(title="BTC价格 (USD)", side="right", overlaying="y", tickformat=",.0f"),
        legend=dict(orientation="h", yanchor="bottom", y=1.02),
        height=500,
        hovermode="x unified",
    )
    st.plotly_chart(fig1, use_container_width=True)
    
    st.divider()
    
    # ========== 2. 相关性分析 ==========
    st.subheader("2. 相关性分析")
    
    corr = results["correlation"]
    col1, col2 = st.columns(2)
    
    with col1:
        st.markdown("##### 皮尔逊相关系数（线性关系）")
        corr_color = "red" if corr.pearson_corr < 0 else "green"
        st.markdown(f"<h2 style='color:{corr_color}'>{corr.pearson_corr:.4f}</h2>", unsafe_allow_html=True)
        sig_text = "✅ 统计显著" if corr.pearson_pvalue < 0.05 else "❌ 不显著"
        st.caption(f"p-value: {corr.pearson_pvalue:.2e} ({sig_text})")
    
    with col2:
        st.markdown("##### 斯皮尔曼等级相关（单调关系）")
        corr_color = "red" if corr.spearman_corr < 0 else "green"
        st.markdown(f"<h2 style='color:{corr_color}'>{corr.spearman_corr:.4f}</h2>", unsafe_allow_html=True)
        sig_text = "✅ 统计显著" if corr.spearman_pvalue < 0.05 else "❌ 不显著"
        st.caption(f"p-value: {corr.spearman_pvalue:.2e} ({sig_text})")
    
    st.info(f"**解释**: {corr.interpretation()}")
    
    # 散点图
    st.markdown("##### 散点图")
    fig2 = px.scatter(
        merged,
        x="usdc_premium",
        y="btc_price",
        trendline="ols",
        labels={"usdc_premium": "USDC溢价 (%)", "btc_price": "BTC价格 (USD)"},
        title="USDC溢价 vs BTC价格散点图（含回归线）",
    )
    fig2.update_layout(height=450)
    st.plotly_chart(fig2, use_container_width=True)
    
    st.divider()
    
    # ========== 3. 滞后相关分析 ==========
    st.subheader("3. 滞后相关分析")
    st.caption("分析USDC溢价和BTC价格在不同时间滞后下的相关性，正数表示USDC领先BTC，负数表示BTC领先USDC")
    
    lag_df = results["lag_correlation"]
    if not lag_df.empty:
        fig3 = go.Figure()
        fig3.add_trace(go.Bar(
            x=lag_df["lag"],
            y=lag_df["pearson_corr"],
            marker_color=["#dc2626" if c < 0 else "#16a34a" for c in lag_df["pearson_corr"]],
        ))
        fig3.add_hline(y=0, line_dash="dash", line_color="gray")
        fig3.update_layout(
            xaxis_title="滞后天数（正数=USDC领先）",
            yaxis_title="皮尔逊相关系数",
            height=400,
        )
        st.plotly_chart(fig3, use_container_width=True)
        
        # 找出最强相关
        best_idx = lag_df["pearson_corr"].abs().idxmax()
        best_row = lag_df.loc[best_idx]
        
        if best_row["lag"] > 0:
            lead_text = f"USDC溢价领先BTC价格 **{int(best_row['lag'])}天** 时相关性最强"
        elif best_row["lag"] < 0:
            lead_text = f"BTC价格领先USDC溢价 **{abs(int(best_row['lag']))}天** 时相关性最强"
        else:
            lead_text = "同期相关性最强"
        
        st.info(f"**发现**: {lead_text}（相关系数: {best_row['pearson_corr']:.4f}）")
    
    st.divider()
    
    # ========== 4. 滚动相关分析 ==========
    st.subheader("4. 滚动相关分析（90天窗口）")
    st.caption("观察相关性随时间的变化，揭示不同市场周期下关系的差异")
    
    rolling_df = results["rolling_correlation"]
    if not rolling_df.empty:
        rolling_df["date_dt"] = pd.to_datetime(rolling_df["date"])
        
        fig4 = go.Figure()
        fig4.add_trace(go.Scatter(
            x=rolling_df["date_dt"],
            y=rolling_df["rolling_corr"],
            mode="lines",
            fill="tozeroy",
            line=dict(color="#8b5cf6"),
        ))
        fig4.add_hline(y=0, line_dash="dash", line_color="gray")
        fig4.update_layout(
            xaxis_title="",
            yaxis_title="90天滚动相关系数",
            height=400,
        )
        st.plotly_chart(fig4, use_container_width=True)
        
        # 统计正负相关的时期
        pos_pct = (rolling_df["rolling_corr"] > 0).mean() * 100
        neg_pct = (rolling_df["rolling_corr"] < 0).mean() * 100
        st.info(f"**统计**: 正相关时期占比 {pos_pct:.1f}%，负相关时期占比 {neg_pct:.1f}%")
    
    st.divider()
    
    # ========== 5. 格兰杰因果检验 ==========
    st.subheader("5. 格兰杰因果检验")
    st.caption("检验时间序列之间的预测因果关系（非真正因果关系，仅表示预测能力）")
    
    granger = results.get("granger_causality")
    if granger:
        col1, col2 = st.columns(2)
        
        with col1:
            st.markdown("##### USDC溢价 → BTC价格")
            sig = granger.usdc_causes_btc_pvalue < 0.05
            st.metric("F统计量", f"{granger.usdc_causes_btc_fstat:.2f}")
            st.metric("p-value", f"{granger.usdc_causes_btc_pvalue:.4f}")
            if sig:
                st.success("✅ USDC溢价对BTC价格有显著预测作用")
            else:
                st.warning("❌ 无显著预测作用")
        
        with col2:
            st.markdown("##### BTC价格 → USDC溢价")
            sig = granger.btc_causes_usdc_pvalue < 0.05
            st.metric("F统计量", f"{granger.btc_causes_usdc_fstat:.2f}")
            st.metric("p-value", f"{granger.btc_causes_usdc_pvalue:.4f}")
            if sig:
                st.success("✅ BTC价格对USDC溢价有显著预测作用")
            else:
                st.warning("❌ 无显著预测作用")
        
        st.info(f"**结论**: {granger.interpretation()}")
    else:
        st.warning("格兰杰因果检验需要statsmodels库，或数据量不足")
    
    st.divider()
    
    # ========== 6. 分区间分析 ==========
    st.subheader("6. 分区间分析")
    st.caption("在不同BTC价格水平下的相关性可能不同")
    
    regime_df = results.get("regime_analysis")
    if regime_df is not None and not regime_df.empty:
        fig5 = go.Figure()
        colors = ["#ef4444", "#f97316", "#22c55e", "#3b82f6"]
        fig5.add_trace(go.Bar(
            x=regime_df["btc_quartile"].astype(str),
            y=regime_df["pearson_corr"],
            marker_color=colors[:len(regime_df)],
            text=[f"n={n}" for n in regime_df["n_samples"]],
            textposition="outside",
        ))
        fig5.update_layout(
            xaxis_title="BTC价格区间（四分位）",
            yaxis_title="皮尔逊相关系数",
            height=400,
        )
        st.plotly_chart(fig5, use_container_width=True)
        
        st.dataframe(
            regime_df.style.format({
                "pearson_corr": "{:.4f}",
                "pearson_pvalue": "{:.4e}",
            }),
            use_container_width=True,
            hide_index=True,
        )
    
    st.divider()
    
    # ========== 7. 回归分析 ==========
    st.subheader("7. 线性回归分析")
    
    reg = results["regression"]
    col1, col2, col3 = st.columns(3)
    
    with col1:
        st.metric("截距 (Intercept)", f"${reg.intercept:,.2f}")
    with col2:
        st.metric("斜率 (Slope)", f"${reg.slope:,.2f}/1%溢价")
    with col3:
        st.metric("R² (决定系数)", f"{reg.r_squared:.4f}")
    
    st.info(f"**解释**: {reg.interpretation()}")
    
    st.divider()
    
    # ========== 8. 总结报告 ==========
    st.subheader("8. 分析总结")
    
    summary = generate_summary_report(results)
    st.code(summary, language=None)
    
    # 关键发现
    st.markdown("### 关键发现")
    
    findings = []
    
    # 基于相关性的发现
    if abs(corr.pearson_corr) > 0.3 and corr.is_significant():
        direction = "负相关" if corr.pearson_corr < 0 else "正相关"
        findings.append(f"📊 USDC溢价与BTC价格存在**显著{direction}**（r={corr.pearson_corr:.3f}）")
        if corr.pearson_corr < 0:
            findings.append("   → 这意味着当市场恐慌（BTC下跌）时，USDC溢价倾向于上升（投资者寻求稳定币避险）")
    else:
        findings.append("📊 USDC溢价与BTC价格之间**没有发现显著的线性关系**")
    
    # 基于滞后分析的发现
    if not lag_df.empty:
        best_idx = lag_df["pearson_corr"].abs().idxmax()
        best_lag = lag_df.loc[best_idx, "lag"]
        if abs(best_lag) > 3:
            if best_lag > 0:
                findings.append(f"⏱️ USDC溢价变化**领先**BTC价格变化约{int(best_lag)}天")
            else:
                findings.append(f"⏱️ BTC价格变化**领先**USDC溢价变化约{abs(int(best_lag))}天")
    
    # 基于格兰杰因果的发现
    if granger:
        if granger.usdc_causes_btc_pvalue < 0.05:
            findings.append("🔮 USDC溢价对BTC价格具有**预测能力**（格兰杰因果显著）")
        if granger.btc_causes_usdc_pvalue < 0.05:
            findings.append("🔮 BTC价格对USDC溢价具有**预测能力**（格兰杰因果显著）")
    
    # 滚动相关发现
    if not rolling_df.empty:
        pos_pct = (rolling_df["rolling_corr"] > 0).mean() * 100
        if pos_pct > 70:
            findings.append("📈 在分析期间，两者**大部分时间呈正相关**")
        elif pos_pct < 30:
            findings.append("📉 在分析期间，两者**大部分时间呈负相关**")
        else:
            findings.append("🔄 关系**随时间变化较大**，可能受市场周期影响")
    
    for finding in findings:
        st.markdown(finding)
    
    st.divider()
    
    # 原始数据预览
    with st.expander("查看原始合并数据"):
        st.dataframe(merged[["date", "usdc_premium", "btc_price"]], use_container_width=True)


# --- Page switch (sidebar) ---
with st.sidebar:
    page = st.radio("切换", ["数据看板", "USDC vs BTC分析", "聪明钱地址"], index=0)

if page == "数据看板":
    render_dashboard()
elif page == "USDC vs BTC分析":
    render_usdc_btc_analysis()
else:
    render_smart_money()
