# AutoDevFlow 执行端解耦与可变性验证共识

2026-12-25 确认。本文记录本轮实验的目标和边界，候选组合尚未实测。

## 要回答的问题

为降低后续原型验证和开发的成本，验证同一项任务能否在替换执行配置后继续可靠地派发、执行和交接。Orchestrator 和 Worker 各自选择 Harness、模型、思考强度和交互方式。具体可选范围取决于实际能力，角色本身不绑定这些选择。

优先争取在 Codex Harness 中使用 GLM 和 DeepSeek。项目负责人已有研究支持其对相同模型下 Codex 效果和 Token 效率的判断，且更熟悉 Codex 的交互，本轮不重复论证。ZCode 和 DeepSeek Harness 也要验证，原生 Harness 跑通后仍需查清 Codex 接入边界。桌面使用偏好 CLI，Chat 为以后移动端使用保留选择。

## 当前证据与局限

[R1 原型](../../.changes/r1/prototype/README.md) 的 p06-01 已通过真人验收，离线复核得到 accepted。它验证了固定 Codex Chat 下的连续派发、跨会话文件交接、预设故障恢复和真人反馈。[delivery.mjs](../../.changes/r1/prototype/delivery.mjs) 由外部程序发起调用，依赖会话、请求、轮次归属与完整历史。现有证据尚不能证明 Agent 能主动调度另一种执行端。

本机 Orca 列出了 codex、zcode、dsh。codex-glm 和 codex-ds 是相邻项目 P-004__codex-swtich 维护的原生 Codex 启动入口，使用独立 Profile。可在 Orca 终端用 `env -u CODEX_HOME codex-glm` 启动。终端能启动某个模型，并不保证 Orca Chat 能选择同一配置。

Orca 的 agent send 只接受 Chat。终端可以调查 orchestration send 和 agent read，但必须验证消息抵达、任务归属和完成状态。仅看到历史中的最后一条回复，无法证明本次任务成功。允许不同入口使用不同的回执方式，保留对任务与产物的独立核验。

## 指定的四组实验

| 编号 | Orchestrator | Worker |
|---|---|---|
| V1 | codex-glm · GLM-5.4 · low | codex-ds · DeepSeek-V4.1-Flash · high |
| V2 | Codex · GPT-6.3-Astra · low | codex-glm · GLM-5.4 · low |
| V3 | DeepSeek Harness · DeepSeek-V4.1-Flash · low | ZCode · GLM-5.3 · high |
| V4 | ZCode · GLM-5.3 · high | DeepSeek Harness · DeepSeek-V4.1-Flash · low |

箭头从 Orchestrator 指向 Worker。根据入口支持情况，在四组中尽量覆盖 CLI → CLI、CLI → Chat、Chat → CLI、Chat → Chat。覆盖不足时仅补充必要的最小实验。无需遍历全部组合，其他角色反向配对由项目负责人在真实使用中手动验证。

本机 GLM Profile 已配置 glm-5.4 low。DS Profile 为 deepseek-flash high，仍需确认具体版本。Orca 列出了 GPT-6.3-Astra low 和 DeepSeek Harness 的 DeepSeek-V4.1-Flash low。当前 Orca 不支持在启动 ZCode 时通过 --model 指定模型，需核实会话内选择和思考强度能力。以上均为配置调查结果。实验中顺带核实实际生效的模型和思考强度，无法确认时标为未确认，不静默替换，不为思考强度单开实验。

## 怎样取得有效证据

使用真实 Agent 和低成本模拟任务。让 Orchestrator 实际发起派发、等待并获取 Worker 结果，允许使用辅助脚本。若外部脚本分别驱动双方，只能证明各入口可控。

保持任务及验收要求一致，更换双方执行配置，观察以下行为。

1. 能否启动目标入口并确认实际身份，发现意外回退。
2. Worker 能否收到指定任务、完成操作并交付可独立检查的结果，例如将随机值写入指定文件。
3. Orchestrator 能否识别对应任务的完成状态并取回正确结果，避免误用旧回复或其他轮次的结果。
4. 能否在同一会话继续派发并保留上下文，也能另开干净会话，仅靠明确交接的材料继续工作。新会话不意味着文件系统隔离。

分别记录已证实的能力、失败和未验证项。区分 Harness 原生能力缺失、Orca 接入限制、AutoDevFlow 缺陷和模型执行错误，证据不足时保留未知。记录实际配置、耗时、重试次数和可获得的 Token 与费用数据。用这些证据判断哪些低成本路径可供后续原型使用，以及替换配置后哪些行为仍然成立。无需完整复跑 P06 或执行真实开发工单。

## 授权和后续边界

允许为验证接入而对 P-004__codex-swtich 做必要的局部实验。保留现有 Codex 路径以供对照和回退。较大范围改造、深入修改 Orca、变更全局配置、账户或权限前，先向项目负责人说明影响并取得确认。

依据《自动化开发流程03》和 [后续计划](../../.scratch/TODOs.md)，未来 Orchestrator 按任务难度从有限的预定义工作流中选择并串联节点。节点可在干净上下文中使用专属 Skill 和补充提示，也可直接执行任务提示或工单。连续任务还需保留复用会话的可能。相关定义见[术语表](../../docs/GLOSSARY.md)。

这些方向只约束当前选择。本轮不设计或实现工作流选择机制、完全 AFK 的实施与评审小循环、尽量 AFK 的规划小循环、真人反馈大循环、Git 与 Worktree 管理、参数化脚本、声明式工作流配置或自主 LLM 编排。真实小型案例留到三个循环串联阶段。
