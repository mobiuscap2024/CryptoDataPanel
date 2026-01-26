"""
USDC Premium Data Fetcher

USDC溢价 = (USDC实际价格 - 1) * 100%
- 正溢价：表示市场对美元/避险需求增加（通常与BTC下跌相关）
- 负溢价：表示市场对加密货币需求增加（通常与BTC上涨相关）

数据来源优先级：
1. CryptoCompare (免费API，无需API Key，支持长周期数据)
2. CoinGecko (免费API，有日期限制)
"""

from __future__ import annotations

import datetime as dt
import time
from typing import Optional

import pandas as pd

from ..http import HTTP


def fetch_usdc_price_history(days: int = 1460) -> pd.DataFrame:
    """
    获取USDC的历史价格数据。
    
    参数:
        days: 获取最近多少天的数据，默认1460天（约4年）
    
    返回:
        DataFrame with columns:
          - date: datetime.date
          - usdc_price: float (USDC对美元价格)
          - usdc_premium_pct: float (USDC溢价百分比)
    """
    # 首先尝试CryptoCompare（支持长周期数据）
    df = _fetch_usdc_from_cryptocompare(days)
    if not df.empty and len(df) >= min(days * 0.5, 100):
        return df
    
    # 然后尝试CoinGecko（分批获取）
    df = _fetch_usdc_from_coingecko_batched(days)
    if not df.empty:
        return df
    
    # 最后尝试简单的CoinGecko调用
    df = _fetch_usdc_from_coingecko(min(days, 365))
    return df


def _fetch_usdc_from_cryptocompare(days: int = 1460) -> pd.DataFrame:
    """
    从CryptoCompare获取USDC历史价格。
    CryptoCompare免费API支持2000条日线数据。
    
    API: https://min-api.cryptocompare.com/data/v2/histoday
    """
    base = "https://min-api.cryptocompare.com/data/v2/histoday"
    
    rows: list[tuple[dt.date, float, float]] = []
    oldest_needed = dt.date.today() - dt.timedelta(days=days)
    
    # CryptoCompare每次最多返回2000条，我们分批获取
    to_ts: Optional[int] = None
    
    for _ in range(4):  # 最多4批，覆盖约8000天
        params: dict[str, object] = {
            "fsym": "USDC",
            "tsym": "USD",
            "limit": 2000,
        }
        if to_ts is not None:
            params["toTs"] = to_ts
        
        try:
            data = HTTP.get_json(base, params=params)
        except Exception:
            break
        
        if not isinstance(data, dict):
            break
        
        response_data = data.get("Data", {})
        if isinstance(response_data, dict):
            history = response_data.get("Data", [])
        else:
            history = response_data
            
        if not isinstance(history, list) or not history:
            break
        
        chunk_rows = []
        for item in history:
            try:
                timestamp = int(item.get("time", 0))
                close_price = float(item.get("close", 0))
                if close_price <= 0:
                    continue
                d = dt.datetime.utcfromtimestamp(timestamp).date()
                premium_pct = (close_price - 1.0) * 100
                chunk_rows.append((d, close_price, premium_pct))
            except (ValueError, TypeError, KeyError):
                continue
        
        if not chunk_rows:
            break
            
        rows.extend(chunk_rows)
        
        # 准备下一批（获取更早的数据）
        earliest_date = min(r[0] for r in chunk_rows)
        if earliest_date <= oldest_needed:
            break
            
        # 设置下一批的结束时间戳
        earliest_ts = int(history[0].get("time", 0))
        to_ts = earliest_ts - 1
        
        # 避免请求过快
        time.sleep(0.2)
    
    if not rows:
        return pd.DataFrame(columns=["date", "usdc_price", "usdc_premium_pct"])
    
    df = pd.DataFrame(rows, columns=["date", "usdc_price", "usdc_premium_pct"])
    df = df.drop_duplicates(subset=["date"], keep="last").sort_values("date").reset_index(drop=True)
    
    # 过滤到所需时间范围
    df = df[df["date"] >= oldest_needed].reset_index(drop=True)
    
    df.attrs["source"] = "CryptoCompare (USDC/USD histoday)"
    return df


def _fetch_usdc_from_coingecko_batched(days: int = 1460) -> pd.DataFrame:
    """
    从CoinGecko分批获取USDC数据。
    CoinGecko免费API对于90天以上的数据有限制，所以我们分批获取。
    """
    all_rows: list[tuple[dt.date, float, float]] = []
    batch_days = 90
    
    end_date = dt.date.today()
    start_date = end_date - dt.timedelta(days=days)
    
    current_end = end_date
    
    while current_end > start_date:
        # 计算这一批的天数
        batch_start = max(current_end - dt.timedelta(days=batch_days), start_date)
        fetch_days = (current_end - batch_start).days
        
        if fetch_days <= 0:
            break
        
        url = "https://api.coingecko.com/api/v3/coins/usd-coin/market_chart"
        params = {
            "vs_currency": "usd",
            "days": str(fetch_days),
        }
        
        try:
            data = HTTP.get_json(url, params=params)
        except Exception:
            break
        
        if not isinstance(data, dict) or "prices" not in data:
            break
        
        prices = data["prices"]
        if not prices:
            break
        
        for item in prices:
            try:
                timestamp_ms = int(item[0])
                price = float(item[1])
                d = dt.datetime.utcfromtimestamp(timestamp_ms / 1000).date()
                premium_pct = (price - 1.0) * 100
                all_rows.append((d, price, premium_pct))
            except (ValueError, TypeError, IndexError):
                continue
        
        current_end = batch_start - dt.timedelta(days=1)
        
        # CoinGecko有速率限制
        time.sleep(1.5)
    
    if not all_rows:
        return pd.DataFrame(columns=["date", "usdc_price", "usdc_premium_pct"])
    
    df = pd.DataFrame(all_rows, columns=["date", "usdc_price", "usdc_premium_pct"])
    df = df.drop_duplicates(subset=["date"], keep="last").sort_values("date").reset_index(drop=True)
    df.attrs["source"] = "CoinGecko (usd-coin market_chart, batched)"
    return df


def _fetch_usdc_from_coingecko(days: int = 365) -> pd.DataFrame:
    """
    从CoinGecko获取USDC数据（简单版本）。
    """
    url = "https://api.coingecko.com/api/v3/coins/usd-coin/market_chart"
    params = {
        "vs_currency": "usd",
        "days": str(min(days, 365)),
    }
    
    try:
        data = HTTP.get_json(url, params=params)
    except Exception:
        return pd.DataFrame(columns=["date", "usdc_price", "usdc_premium_pct"])
    
    if not isinstance(data, dict) or "prices" not in data:
        return pd.DataFrame(columns=["date", "usdc_price", "usdc_premium_pct"])
    
    prices = data["prices"]
    if not prices:
        return pd.DataFrame(columns=["date", "usdc_price", "usdc_premium_pct"])
    
    rows: list[tuple[dt.date, float, float]] = []
    for item in prices:
        try:
            timestamp_ms = int(item[0])
            price = float(item[1])
            d = dt.datetime.utcfromtimestamp(timestamp_ms / 1000).date()
            premium_pct = (price - 1.0) * 100
            rows.append((d, price, premium_pct))
        except (ValueError, TypeError, IndexError):
            continue
    
    if not rows:
        return pd.DataFrame(columns=["date", "usdc_price", "usdc_premium_pct"])
    
    df = pd.DataFrame(rows, columns=["date", "usdc_price", "usdc_premium_pct"])
    df = df.drop_duplicates(subset=["date"], keep="last").sort_values("date").reset_index(drop=True)
    df.attrs["source"] = "CoinGecko (usd-coin market_chart)"
    return df


def fetch_usdc_premium(days: int = 1460) -> pd.DataFrame:
    """
    便捷函数：获取USDC溢价数据。
    
    返回:
        DataFrame with columns:
          - date: datetime.date
          - value: float (USDC溢价百分比, e.g., 0.5 表示0.5%溢价)
    """
    df = fetch_usdc_price_history(days)
    if df.empty:
        return pd.DataFrame(columns=["date", "value"])
    
    result = df[["date", "usdc_premium_pct"]].rename(columns={"usdc_premium_pct": "value"}).copy()
    result.attrs["source"] = df.attrs.get("source", "Unknown")
    return result
