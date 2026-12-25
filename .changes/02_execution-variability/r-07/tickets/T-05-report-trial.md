---
id: T-05
---

# T-05: 汇总 V5 试用证据与调用开销

## What to build

只写 r-07/prototype/trial/report.md。读取本轮 research/{profiles.md,launch.md,bang/report.md} 和 prototype/orca/runs/ 下对应 V5 现场，按场次核对身份与摘要。优化或真实调用被阻断时引用已记录停止点。复用 [r-06 报告](../../r-06/prototype/trial/report.md)作历史参考，不追加调用。

V5 仅用 codex-ds（`deepseek-flash`，强度 `high`，用户已确认对应 DeepSeek-V4.1-Flash）发起、codex-glm（GLM-5.3 high）接收。禁止 GPT-6.3-Astra 参与或回退。旧现场只读，证据脱敏，不改全局配置、账户或权限。配置、归属或授权不明时暂停受影响操作，报告复现步骤、影响及恢复条件。

## Acceptance criteria

- [ ] 分别判定双方配置控制与实际生效、派发、执行、取回及两项优化。逐项链接证据，列出失败、未验证项和恢复条件。核心成功须指定配置和三项调度同时通过。
- [ ] 逐方列出模型请求、查信工具调用、Token、启动和端到端耗时、重试与计量口径。缺失注明原因，不重复累计缓存，不从单次推断节省金额。
- [ ] 提供负责人亲试入口、预期结果和停止条件，单列是否接受及是否继续两项待反馈决定。保留受管六项缺口、配置延续、Chat 和正式成本对照，待实际需求再开展。
