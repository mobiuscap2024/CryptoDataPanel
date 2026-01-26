"""
USDC Premium vs BTC Price Statistical Analysis

分析USDC溢价与BTC价格之间的统计学关系：
1. 皮尔逊相关系数 (Pearson correlation) - 线性关系
2. 斯皮尔曼等级相关 (Spearman rank correlation) - 单调关系
3. 格兰杰因果检验 (Granger causality) - 时序因果关系
4. 滚动相关分析 - 关系随时间变化
5. 回归分析 - 定量关系
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import Optional

import pandas as pd
import numpy as np
from scipy import stats


@dataclass
class CorrelationResult:
    """相关性分析结果"""
    pearson_corr: float
    pearson_pvalue: float
    spearman_corr: float
    spearman_pvalue: float
    n_samples: int
    
    def is_significant(self, alpha: float = 0.05) -> bool:
        """检查相关性是否统计显著"""
        return self.pearson_pvalue < alpha or self.spearman_pvalue < alpha
    
    def interpretation(self) -> str:
        """解释相关性强度"""
        abs_corr = abs(self.pearson_corr)
        if abs_corr < 0.1:
            strength = "极弱/无相关"
        elif abs_corr < 0.3:
            strength = "弱相关"
        elif abs_corr < 0.5:
            strength = "中等相关"
        elif abs_corr < 0.7:
            strength = "较强相关"
        else:
            strength = "强相关"
        
        direction = "正相关" if self.pearson_corr > 0 else "负相关"
        sig = "显著" if self.is_significant() else "不显著"
        
        return f"{strength}（{direction}），统计{sig}"


@dataclass  
class GrangerResult:
    """格兰杰因果检验结果"""
    usdc_causes_btc_fstat: float
    usdc_causes_btc_pvalue: float
    btc_causes_usdc_fstat: float
    btc_causes_usdc_pvalue: float
    lag: int
    
    def interpretation(self, alpha: float = 0.05) -> str:
        """解释因果关系"""
        results = []
        if self.usdc_causes_btc_pvalue < alpha:
            results.append(f"USDC溢价对BTC价格有预测作用 (p={self.usdc_causes_btc_pvalue:.4f})")
        if self.btc_causes_usdc_pvalue < alpha:
            results.append(f"BTC价格对USDC溢价有预测作用 (p={self.btc_causes_usdc_pvalue:.4f})")
        if not results:
            return "未发现显著的格兰杰因果关系"
        return "; ".join(results)


@dataclass
class RegressionResult:
    """回归分析结果"""
    intercept: float
    slope: float
    r_squared: float
    std_err: float
    pvalue: float
    
    def interpretation(self) -> str:
        """解释回归结果"""
        direction = "每上升1个百分点" if self.slope > 0 else "每下降1个百分点"
        effect = f"BTC价格变化约{abs(self.slope):.2f}美元"
        fit = f"R²={self.r_squared:.4f}"
        sig = "显著" if self.pvalue < 0.05 else "不显著"
        return f"USDC溢价{direction}，{effect}，{fit}，{sig}"


def prepare_merged_data(
    usdc_df: pd.DataFrame,
    btc_df: pd.DataFrame,
    years: int = 4,
) -> pd.DataFrame:
    """
    合并USDC溢价和BTC价格数据。
    
    参数:
        usdc_df: USDC数据，需要有date和value列
        btc_df: BTC数据，需要有date和value列
        years: 分析的年数
    
    返回:
        合并后的DataFrame，包含date, usdc_premium, btc_price列
    """
    # 确保日期格式一致
    usdc = usdc_df.copy()
    btc = btc_df.copy()
    
    usdc["date"] = pd.to_datetime(usdc["date"]).dt.date
    btc["date"] = pd.to_datetime(btc["date"]).dt.date
    
    # 限定时间范围
    end_date = dt.date.today()
    start_date = end_date - dt.timedelta(days=years * 365)
    
    usdc = usdc[(usdc["date"] >= start_date) & (usdc["date"] <= end_date)]
    btc = btc[(btc["date"] >= start_date) & (btc["date"] <= end_date)]
    
    # 重命名列
    usdc = usdc.rename(columns={"value": "usdc_premium"})
    btc = btc.rename(columns={"value": "btc_price"})
    
    # 内连接合并
    merged = pd.merge(
        usdc[["date", "usdc_premium"]],
        btc[["date", "btc_price"]],
        on="date",
        how="inner"
    )
    
    merged = merged.sort_values("date").reset_index(drop=True)
    merged = merged.dropna()
    
    return merged


def calculate_correlation(merged_df: pd.DataFrame) -> CorrelationResult:
    """
    计算USDC溢价与BTC价格的相关性。
    """
    usdc = merged_df["usdc_premium"].values
    btc = merged_df["btc_price"].values
    
    # 皮尔逊相关 - 线性关系
    pearson_corr, pearson_p = stats.pearsonr(usdc, btc)
    
    # 斯皮尔曼等级相关 - 单调关系（对异常值更稳健）
    spearman_corr, spearman_p = stats.spearmanr(usdc, btc)
    
    return CorrelationResult(
        pearson_corr=pearson_corr,
        pearson_pvalue=pearson_p,
        spearman_corr=spearman_corr,
        spearman_pvalue=spearman_p,
        n_samples=len(merged_df),
    )


def calculate_correlation_with_lag(
    merged_df: pd.DataFrame,
    max_lag: int = 30,
) -> pd.DataFrame:
    """
    计算带滞后的相关性，分析领先/滞后关系。
    
    返回:
        DataFrame with columns: lag, pearson_corr, pearson_pvalue
        正lag表示USDC领先BTC，负lag表示BTC领先USDC
    """
    results = []
    usdc = merged_df["usdc_premium"].values
    btc = merged_df["btc_price"].values
    
    for lag in range(-max_lag, max_lag + 1):
        if lag == 0:
            x, y = usdc, btc
        elif lag > 0:
            # USDC领先：比较USDC[:-lag]与BTC[lag:]
            x = usdc[:-lag]
            y = btc[lag:]
        else:
            # BTC领先：比较USDC[-lag:]与BTC[:-(-lag)]
            x = usdc[-lag:]
            y = btc[:lag]
        
        if len(x) > 10:
            corr, pval = stats.pearsonr(x, y)
            results.append({
                "lag": lag,
                "pearson_corr": corr,
                "pearson_pvalue": pval,
            })
    
    return pd.DataFrame(results)


def calculate_rolling_correlation(
    merged_df: pd.DataFrame,
    window: int = 90,
) -> pd.DataFrame:
    """
    计算滚动相关性，观察关系随时间的变化。
    """
    df = merged_df.copy()
    df["rolling_corr"] = (
        df["usdc_premium"]
        .rolling(window=window)
        .corr(df["btc_price"])
    )
    return df[["date", "rolling_corr"]].dropna()


def calculate_granger_causality(
    merged_df: pd.DataFrame,
    max_lag: int = 7,
) -> Optional[GrangerResult]:
    """
    格兰杰因果检验：检验时序上的因果关系。
    
    注意：这里使用简化的实现，基于回归的F检验。
    """
    try:
        from statsmodels.tsa.stattools import grangercausalitytests
    except ImportError:
        return None
    
    df = merged_df.copy()
    
    # 确保数据按日期排序并去除NaN
    df = df.sort_values("date").dropna()
    
    if len(df) < max_lag * 3:
        return None
    
    # 对数变换BTC价格以稳定方差
    df["btc_log"] = np.log(df["btc_price"])
    
    # 计算收益率/变化率
    df["usdc_diff"] = df["usdc_premium"].diff()
    df["btc_return"] = df["btc_log"].diff()
    
    df = df.dropna()
    
    if len(df) < max_lag * 3:
        return None
    
    # 测试USDC是否Granger-cause BTC
    try:
        test_data_1 = df[["btc_return", "usdc_diff"]].values
        result_1 = grangercausalitytests(test_data_1, maxlag=max_lag, verbose=False)
        best_lag_1 = min(result_1.keys(), key=lambda k: result_1[k][0]["ssr_ftest"][1])
        fstat_1 = result_1[best_lag_1][0]["ssr_ftest"][0]
        pval_1 = result_1[best_lag_1][0]["ssr_ftest"][1]
    except Exception:
        fstat_1, pval_1 = 0.0, 1.0
        best_lag_1 = max_lag
    
    # 测试BTC是否Granger-cause USDC
    try:
        test_data_2 = df[["usdc_diff", "btc_return"]].values
        result_2 = grangercausalitytests(test_data_2, maxlag=max_lag, verbose=False)
        best_lag_2 = min(result_2.keys(), key=lambda k: result_2[k][0]["ssr_ftest"][1])
        fstat_2 = result_2[best_lag_2][0]["ssr_ftest"][0]
        pval_2 = result_2[best_lag_2][0]["ssr_ftest"][1]
    except Exception:
        fstat_2, pval_2 = 0.0, 1.0
        best_lag_2 = max_lag
    
    return GrangerResult(
        usdc_causes_btc_fstat=fstat_1,
        usdc_causes_btc_pvalue=pval_1,
        btc_causes_usdc_fstat=fstat_2,
        btc_causes_usdc_pvalue=pval_2,
        lag=max(best_lag_1, best_lag_2),
    )


def calculate_regression(merged_df: pd.DataFrame) -> RegressionResult:
    """
    简单线性回归：USDC溢价对BTC价格的影响。
    """
    usdc = merged_df["usdc_premium"].values
    btc = merged_df["btc_price"].values
    
    slope, intercept, r_value, p_value, std_err = stats.linregress(usdc, btc)
    
    return RegressionResult(
        intercept=intercept,
        slope=slope,
        r_squared=r_value ** 2,
        std_err=std_err,
        pvalue=p_value,
    )


def calculate_regime_analysis(merged_df: pd.DataFrame) -> pd.DataFrame:
    """
    分区间分析：在不同市场环境下的关系可能不同。
    按BTC价格区间分析相关性。
    """
    df = merged_df.copy()
    
    # 按BTC价格分成四分位
    df["btc_quartile"] = pd.qcut(df["btc_price"], q=4, labels=["Q1_低", "Q2", "Q3", "Q4_高"])
    
    results = []
    for quartile in df["btc_quartile"].unique():
        subset = df[df["btc_quartile"] == quartile]
        if len(subset) > 10:
            corr, pval = stats.pearsonr(subset["usdc_premium"], subset["btc_price"])
            results.append({
                "btc_quartile": quartile,
                "n_samples": len(subset),
                "pearson_corr": corr,
                "pearson_pvalue": pval,
            })
    
    return pd.DataFrame(results)


def run_full_analysis(
    usdc_df: pd.DataFrame,
    btc_df: pd.DataFrame,
    years: int = 4,
) -> dict:
    """
    运行完整的统计分析。
    
    返回包含所有分析结果的字典。
    """
    merged = prepare_merged_data(usdc_df, btc_df, years)
    
    if merged.empty or len(merged) < 30:
        return {
            "error": "数据不足，无法进行有效分析",
            "n_samples": len(merged) if not merged.empty else 0,
        }
    
    results = {
        "merged_data": merged,
        "n_samples": len(merged),
        "date_range": {
            "start": merged["date"].min(),
            "end": merged["date"].max(),
        },
        "correlation": calculate_correlation(merged),
        "lag_correlation": calculate_correlation_with_lag(merged),
        "rolling_correlation": calculate_rolling_correlation(merged),
        "granger_causality": calculate_granger_causality(merged),
        "regression": calculate_regression(merged),
        "regime_analysis": calculate_regime_analysis(merged),
    }
    
    return results


def generate_summary_report(results: dict) -> str:
    """
    生成分析摘要报告。
    """
    if "error" in results:
        return f"分析失败：{results['error']}"
    
    lines = [
        "=" * 60,
        "USDC溢价与BTC价格统计分析报告",
        "=" * 60,
        "",
        f"数据时间范围: {results['date_range']['start']} 至 {results['date_range']['end']}",
        f"样本数量: {results['n_samples']}",
        "",
        "--- 相关性分析 ---",
    ]
    
    corr = results["correlation"]
    lines.extend([
        f"皮尔逊相关系数: {corr.pearson_corr:.4f} (p={corr.pearson_pvalue:.4e})",
        f"斯皮尔曼等级相关: {corr.spearman_corr:.4f} (p={corr.spearman_pvalue:.4e})",
        f"解释: {corr.interpretation()}",
        "",
    ])
    
    # 滞后分析
    lag_df = results["lag_correlation"]
    if not lag_df.empty:
        best_lag_row = lag_df.loc[lag_df["pearson_corr"].abs().idxmax()]
        lines.extend([
            "--- 滞后相关分析 ---",
            f"最强相关滞后: {int(best_lag_row['lag'])}天",
            f"相关系数: {best_lag_row['pearson_corr']:.4f}",
            "（正数表示USDC领先，负数表示BTC领先）",
            "",
        ])
    
    # 格兰杰因果
    granger = results.get("granger_causality")
    if granger:
        lines.extend([
            "--- 格兰杰因果检验 ---",
            f"USDC→BTC: F={granger.usdc_causes_btc_fstat:.2f}, p={granger.usdc_causes_btc_pvalue:.4f}",
            f"BTC→USDC: F={granger.btc_causes_usdc_fstat:.2f}, p={granger.btc_causes_usdc_pvalue:.4f}",
            f"解释: {granger.interpretation()}",
            "",
        ])
    
    # 回归
    reg = results["regression"]
    lines.extend([
        "--- 线性回归 ---",
        f"截距: {reg.intercept:.2f}",
        f"斜率: {reg.slope:.2f}",
        f"R²: {reg.r_squared:.4f}",
        f"解释: {reg.interpretation()}",
        "",
    ])
    
    lines.append("=" * 60)
    return "\n".join(lines)
