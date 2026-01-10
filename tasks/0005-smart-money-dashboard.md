# 0005 - 聪明钱地址操作看板（Hyperliquid + EVM L2）

## Goal
新增一个“聪明钱地址”页面：支持 **Hyperliquid** 与 **EVM L2（Arbitrum/Optimism/Base）** 地址的录入、预览、确认入库与持续同步展示。

## v1 Scope
- 支持链/系统：
  - Hyperliquid（`userFills`）
  - EVM L2：Arbitrum / Optimism / Base（Covalent 交易流水）
- 地址入库流程：
  - 输入地址 → 预览最近 N 条操作 → 你点击确认 → 写入地址库
- 地址库管理：
  - label / tags（备注）
  - 启用/禁用
  - 同步按钮（拉取最新操作）

## Acceptance Criteria
- [ ] 左侧 sidebar 可切换：`数据看板` / `聪明钱地址`（数据看板展示不变）
- [ ] 输入 Hyperliquid 地址可预览 fills，点击确认后入库
- [ ] 输入 EVM L2 地址可预览交易，点击确认后入库
- [ ] 地址库与操作流水可持久化（SQLite：`data/smart_money.db`）
- [ ] 同步失败有明确错误提示（尤其是缺少 Covalent API Key 时）

## Notes / Next
- 后续增强：
  - 增量同步（按 `last_synced_at` 拉新）
  - 更细粒度操作类型（ERC20 transfers、DEX swaps、perp actions）
  - 告警：大额转账/开仓、频繁换仓
  - 多链扩展（Solana 等）

