---
id: T-01
---

# T-01: 查明 Orca 历史受限时可核验的证据

## What to build

只写 r-05/prototype/investigation.md，给出 B 组 V2 发起方能安全使用的读取依据。只读第四轮相关现场、当前本机 Orca 接口说明和可得实现。先核对追加场 V2-cli-7bdc8bb4 的 msg_bd2e6ee3f9e2。发起方在 Worker 查信前中止，旧 history 同时断言 source 为 transcript 和 limited 为假。事后外部读到正确回复，不能据此反推当时哪个条件失败。

沿记录的项目真实路径、唯一工作区、handle、实例、pane、会话核对目标。仅对可确认的原 Worker 用 orca agent read <ID> --json 与加 --limit 100 的同一查询对照，可用 list、show 只读核实。原会话消失或归属不明就停止该查询，记录缺口，继续静态核查。禁止替换目标、发消息、查收邮件、重放任务、启动新会话或改动旧现场及配置。仅保存脱敏结论和复核步骤。

## References

- [追加场记录](../../r-04/prototype/orca/runs/V2-cli-7bdc8bb4/record.md)
- [旧检查](../../r-04/prototype/dispatch.py)

## Acceptance criteria

- [ ] 分栏记录当时证据、事后查询和实现依据，列出版本或来源、复现命令、两种读取的 source、首尾范围、条数、状态及 limited，无法观测的项说明原因。解释扩大条数后仍受限的已知原因或尚不能排除的解释，区分条目窗口、工具正文裁剪及其他限制与本地断言。
- [ ] 从 READY 后的查信通知追到实际收信正文、独立轮次和终答，逐项列出能证明身份、唯一消息、实际任务、轮次隔离、成功结束、终答完整的 Orca 字段或可复核关系，标出可能缺失处。明确哪些情况只能等待或暂停、影响及补证方式。原生旁证和旧场外部复核均不计自动取回，不能复原处写未知。
