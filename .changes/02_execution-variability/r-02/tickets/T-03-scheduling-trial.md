---
id: T-03
---

# T-03: 汇总调度证据并准备负责人亲试

## What to build

仅新建本 Change 的 `r-02/prototype/trial/report.md`。回答负责人在哪些真实入口能可靠派发、取回、复用和干净交接。只读复核 r-01 原始现场及 r-02/prototype 下 codex、native 各自 runs/<配对>-<随机串>/record.md 和关联证据。沿用既有 Codex 对照，保留旧报告。拒绝链接、目标冲突和错误项目。材料缺失、相互矛盾或实际入口无法定位时，列出复现步骤、影响和补证条件，暂停相关结论并反馈，继续独立核查。不得代跑、补写现场、改规格或代替负责人验收。

先在仓库根运行 `python3 .changes/02_execution-variability/r-01/prototype/codex/runs/V2-cli-675c/check.py`，预期 V2 OK。再对照同目录 sender.jsonl、history.jsonl、evidence.json、两份产物与 record.md 核实调用和各时点含义。检查器只验证摘录和当前文件。沿用 V2 CLI → CLI，无需重跑。旧报告按版本或强度停测的判断只作历史记录。本阶段要求 Harness、所需 Profile、工作区与会话归属明确，允许现有默认配置。deepseek-flash high 不证明具体版本，ZCode GLM-5.3 max 也可调度。

按实际入口列 V1 codex-glm → codex-ds、V2 Codex → codex-glm、V3 DeepSeek Harness → ZCode、V4 ZCode → DeepSeek Harness。六项逐格给出已证实、失败或未验证及证据定位。另表追踪当前 Codex 对各端的自动启动，区分已受理、实际验证、拒绝与未试。工程记录完整性和路径成功分开判断。

## References

- [调度与后续边界](../../spec.md) · [上一轮试用报告](../../r-01/prototype/trial/report.md)
- [V2 现场](../../r-01/prototype/codex/runs/V2-cli-675c/record.md) · [离线检查](../../r-01/prototype/codex/runs/V2-cli-675c/check.py)

## Acceptance criteria

- [ ] 从每条成功结论可追到同一路径的全部六项。自动启动须匹配实际启动者、新会话与目标，预开会话只给实际启动者记功。主动派发须由真实 Orchestrator 发出唯一任务，抵达执行须有 Worker 历史和独立产物比对，完成取回须由发起方自行等待、核实所属请求成功并取回正确值。仅受理、共享轮次、过期结果与外部分别驱动双方均不足。
- [ ] 从提示、历史和操作核实首轮写 A 回 A、C，原会话新请求写 B 回 B、C，无读文件或重送代号。新会话未恢复或继承历史，只凭交接路径读回 B，旧产物未变。缺证保留分项结果，不跨入口拼接。CLI → CLI、CLI → Chat、Chat → CLI、Chat → Chat 各列覆盖、限制、未验证部分和恢复条件。
- [ ] 给出每条路径复现步骤、双方可观察配置、耗时、重试、可得 Token 与费用及缺失原因。避免重复累计 resume 或共享上下文用量，不从单次成功推断价格优势或其他配置。区分 Harness、Orca、AutoDevFlow、模型错误与未知，保留 ZCode Chat 拒绝的接入范围。
- [ ] 给负责人一条有证据的亲试路线，含发前核实项目、唯一工作区和双方身份、独占新目录、三步提示与预期、冲突或归属不明即停、超时续等原请求及确认终止后另场重试。让本人实际派发、取回和交接，分别反馈可用路径、是否接受调度结论及是否按计划继续。只报告建议勾选，未获反馈不推定接受。
- [ ] 列出待验证的双方 Harness/Profile、模型版本、强度、CLI/Chat 选择与回退、实际生效和复用或新开后的延续问题，单列 Codex 下 GLM 与 DeepSeek 的入口边界。仅在交付核验、本人亲试明确接受且另行决定继续后，按实际需求规划配置控制。此处不实施配置实验或后续工作流。
