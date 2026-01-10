# 0001 - MVP Dashboard

## Goal
在本地用 Streamlit 跑起来一个宏观数据看板，自动刷新并展示：
- US10Y（最近半年走势 + 最新收益率曲线）
- TGA
- VIX
- Gold (XAUUSD)

## Acceptance Criteria
- [ ] `streamlit run app.py` 可启动并打开页面
- [ ] 页面显示「最后刷新时间」并支持自动刷新
- [ ] 表格每个指标都有：Latest/Prev/Change/ChangePct（US10Y 额外 ChangeBp）
- [ ] 至少 4 张图：US10Y 走势、收益率曲线、TGA 走势、VIX 走势、Gold 走势

## Implementation Notes
- 代码入口：`app.py`
- 数据源封装：`src/data_sources/*`
- 变动计算：`src/metrics.py`





