# r-05 试验报告：B 组 V2（Codex → codex-glm）自动取回

> 执行日期：2026-12-25
> 范围：T-01 只读调查 → T-02 取回判据与本地样例 → T-03 实测门禁评估。
> **结论摘要：工程交付完成（调查 + 判据 + 本地测试 + 门禁停止记录），真实 V2 路径未复跑（因 Orca `1.4.320` 接口缺口，按 T-03 停止以避免无效消耗）。不宣称路径成功、六项通过、配置控制或负责人接受。**

## 一、三项任务结果

| 工单 | 产物 | 状态 | 核心结论 |
|---|---|---|---|
| **T-01** | [investigation.md](../investigation.md) | 已完成 | 旧场 `V2-cli-7bdc8bb4` 双方会话已关闭（`places: []` / `orphaned: true` / `operator_close`），按规停止 `agent read`；静态核查 Orca `1.4.320` `orcad-server.js` 查明 `limited` 语义、`zqc` 上限 50（非 help 所述 100）及 `wrA` 剥离 `tool-result`/`turnId` 的根因。 |
| **T-02** | [dispatch.py](../dispatch.py)、[test_dispatch.py](../test_dispatch.py)、[criteria.md](../criteria.md) | 已完成 | 保留 `r-04` 的 `instruction()`、进程树约束、派发流程与任务正文模板；实现四态判定（`waiting` / `succeeded` / `failed` / `insufficient_evidence`）、受限证明校验、终答与 `O_NOFOLLOW` 文件字节校验；7/7 本地样例测试通过（仅证明检查逻辑）。 |
| **T-03** | [V2-cli-r05-gated/record.md](../orca/runs/V2-cli-r05-gated/record.md) | 已停止（未耗真实调用） | 复用 T-01/T-02 结论与不改判据约束下，真实 Orca `1.4.320` `agent read` 无法提供 `clipping`/`warnings`、`orchestration check` 返回正文及 `turnId`，无法满足安全放行条件，故停止启动真实双方并保留恢复条件。 |

## 二、V2 分项判定

| 能力 | 判定 | 依据 |
|---|---|---|
| 主动派发 | **未验证** | 本轮门禁停止，未启动真实双方 |
| 抵达与执行 | **未验证** | 本轮门禁停止，未派发任务 |
| 完成与取回 | **未验证（接口受阻）** | Orca `1.4.320` 的 `orca agent read --json` 静态缺口导致无法在不放宽标准的前提下自动取回核验 |

- **本轮路径成功**：否。
- **完整六项 / 配置控制 / 手机体验 / 负责人接受**：均未验证，留给后续。

## 三、工程交付与未验证项

- **已交付（工程证据）**：
  - [investigation.md](../investigation.md)（只读调查与静态实现依据）
  - [dispatch.py](../dispatch.py)（更新后的保守判据脚本）
  - [test_dispatch.py](../test_dispatch.py)（7/7 正反例本地测试，全部通过）
  - [criteria.md](../criteria.md)（真实入口可满足项 vs 欠缺项、停止点与恢复建议）
  - [V2-cli-r05-gated/record.md](../orca/runs/V2-cli-r05-gated/record.md)（发前门禁停止记录）
- **未验证项**：
  - 新建真实 V2（GPT-6.3-Astra low → glm-5.3 high）双方与 READY 注册；
  - 真实 `orchestration send` → `check` → `a.txt` 写入 → 自动取回全链路；
  - 双方真实耗时、Token 用量与费用。
- **未改动项**：未改 `r-01`–`r-04` 历史现场、未改 Orca、未改全局配置、未扩测 V1 或其他路径。

## 四、负责人只读复核指引（不重收、不重跑）

1. 查看调查结论与 Orca `1.4.320` 静态源码证据：[investigation.md](../investigation.md)。
2. 复跑本地样例测试验证判据逻辑（纯本地替身，无网络与 Agent 调用）：
   ```bash
   python3 .changes/02_execution-variability/r-05/prototype/test_dispatch.py -v
   ```
3. 查看门禁停止条件与恢复选项：[V2-cli-r05-gated/record.md](../orca/runs/V2-cli-r05-gated/record.md) 与 [criteria.md](../criteria.md)。
4. 决定下一步路径：是否允许向 Orca 请求/改造暴露 `clipping`、`warnings`、`turnId` 等只读字段，或调整 r-05 对 `limited` 与收信正文的验收约定后再执行一次真实 V2 复测。
