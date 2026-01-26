#!/usr/bin/env python3
"""
测试USDC溢价与BTC价格分析功能
"""

import sys
sys.path.insert(0, ".")

from src.data_sources.usdc import fetch_usdc_premium
from src.data_sources.crypto import fetch_btcusd
from src.analysis.usdc_btc_analysis import run_full_analysis, generate_summary_report


def main():
    print("=" * 60)
    print("USDC溢价 vs BTC价格 统计分析测试")
    print("=" * 60)
    print()
    
    # 1. 获取USDC数据
    print("正在获取USDC溢价数据...")
    usdc_df = fetch_usdc_premium(days=1460)
    if usdc_df.empty:
        print("❌ 无法获取USDC数据")
        return 1
    print(f"✅ 获取到 {len(usdc_df)} 条USDC数据")
    print(f"   数据源: {usdc_df.attrs.get('source', 'Unknown')}")
    print(f"   日期范围: {usdc_df['date'].min()} ~ {usdc_df['date'].max()}")
    print(f"   溢价范围: {usdc_df['value'].min():.4f}% ~ {usdc_df['value'].max():.4f}%")
    print()
    
    # 2. 获取BTC数据
    print("正在获取BTC价格数据...")
    btc_df = fetch_btcusd()
    if btc_df.empty:
        print("❌ 无法获取BTC数据")
        return 1
    print(f"✅ 获取到 {len(btc_df)} 条BTC数据")
    print(f"   数据源: {btc_df.attrs.get('source', 'Unknown')}")
    print(f"   日期范围: {btc_df['date'].min()} ~ {btc_df['date'].max()}")
    print(f"   价格范围: ${btc_df['value'].min():,.2f} ~ ${btc_df['value'].max():,.2f}")
    print()
    
    # 3. 运行分析
    print("正在运行统计分析...")
    results = run_full_analysis(usdc_df, btc_df, years=4)
    
    if "error" in results:
        print(f"❌ 分析失败: {results['error']}")
        return 1
    
    print(f"✅ 分析完成")
    print()
    
    # 4. 输出报告
    report = generate_summary_report(results)
    print(report)
    
    return 0


if __name__ == "__main__":
    sys.exit(main())
