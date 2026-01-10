# Crypto Macro Data Panel (Local)

一个**本地运行**的简洁数据看板，用于汇总并观察宏观指标，并计算“最新值 vs 前一日”的变动：

- 十年期美债收益率（含最近半年走势 + 最新收益率曲线）
- 美国财政部账户余额（TGA）
- VIX（波动率指数）
- 黄金价格（XAUUSD）

## 本地启动

```bash
# macOS 上通常是 python3 / pip3
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

## 常见报错

### 1) zsh: command not found: python / pip / streamlit

优先按上面的方式使用 `python3` 创建虚拟环境，并在激活后用：

- `python -m pip ...`（不要直接用 `pip`）
- `python -m streamlit ...`（不要直接用 `streamlit`）

如果你的系统连 `python3` 都没有：

- **Homebrew**：`brew install python`
- 或去 Python 官方安装包（`python.org`）安装后重开终端

然后重新执行“本地启动”的命令即可。

## 数据来源（无需 API Key）

- **美债收益率曲线**：Treasury.gov `daily_treasury_yield_curve` XML feed
- **TGA**：U.S. Treasury Fiscal Data API `accounting/dts/operating_cash_balance`
- **美国市场净流动性（US Net Liquidity）**：
  - FRED `WALCL`（Fed Total Assets，单位：USD millions）
  - FRED `RRPONTSYD`（Overnight RRP，单位：USD billions；代码中已换算为 USD millions）
  - 计算：`WALCL - TGA - RRPONTSYD`
- **VIX**：CBOE CSV `VIX_History.csv`
- **黄金**：Stooq CSV `xauusd`
- **BTC 价格**：Stooq CSV `btcusd`

> 说明：这些数据大多为日频/准日频，“实时更新”在本项目中定义为**定时刷新获取最新可用数据**，并在表格中展示 `LatestDate`。

## 维护

- 任务清单与后续迭代请看 `tasks/` 目录。


