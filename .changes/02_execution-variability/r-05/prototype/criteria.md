# T-02 取回判据与本地样例验证（criteria.md）

> 对应脚本：[dispatch.py](./dispatch.py)、[test_dispatch.py](./test_dispatch.py)
> 调查依据：[investigation.md](./investigation.md)

## 一、调用方式与模板对照

- 正式模式（仅允许从项目根、在指定发起方 `I` 进程树内运行一次）：
  `python3 .changes/02_execution-variability/r-05/prototype/dispatch.py <run_name> '<json_payload>'`
- 生成指令：
  `python3 .changes/02_execution-variability/r-05/prototype/dispatch.py <run_name> '<json_payload>' --instruction`
- 本地样例测试：
  `python3 -m unittest .changes/02_execution-variability/r-05/prototype/test_dispatch.py`
- 模板对照：`build_body()` 与 `instruction()` 严格保留 `r-04/prototype/dispatch.py` 原文，仅替换场次身份、路径、目录 inode 与随机值（由 `test_template_matches_r04_body_verbatim` 断言）。

## 二、真实 Orca `1.4.320` 入口可满足 vs 仍欠缺的证据

| 判据维度 | 真实 `orca agent read` 可满足部分 | 仍欠缺 / 无法安全放行的部分 | `dispatch.py` 保守策略 |
|---|---|---|---|
| **工作区与身份锁** | `worktree list`、`terminal show`、`agent show`、`ps -p <pid>` 可锁定唯一工作区、handle、incarnationId、paneKey 与命令 | 缺 Orca ID 时无法凭单字段完成 1:1 映射 | 发前缺失或发后变化均返回 `insufficient_evidence` 并停止 |
| **唯一消息绑定** | `orchestration send` 回执提供 `msg_...`、目标 handle 与 subject | `agent read` 条目中无回执 ID 字段 | 先校验回执，缺失/不符则拒绝放行 |
| **实际任务正文** | 可确认 Worker 仅收到 1 条新增 `user` 查信通知 | **`orca agent read` 的 `wrA` 剥离了 `tool-result.output`，无法看见 `orchestration check` 返回的真实正文** | 未提供可验证 `checkedMessages` 时返回 `insufficient_evidence`（`missing_checked_body_in_snapshot`），不虚构字段 |
| **轮次隔离与基线** | 可对照发前基线 `entries[:N]` 与新增 `user` 条目数 | `wrA` 剥离了 `id` / `turnId` / `parentId` | 基线变动或新增 `user` != 1 判 `insufficient_evidence` |
| **受限标记 `limited`** | 等待期间可忽略 `limited=True` 继续只读轮询 | **CLI 剥离了 `clipping` 与 `warnings`，无法区分是工具输出裁剪（>1200 字符）还是终答/历史截断** | 结束时若 `limited=True` 且无明确 `clipping` + 仅非关键 `warnings` + `clippingProof=True`，一律判 `insufficient_evidence` |
| **终答字节与文件字节** | `entries[-1].text` 与磁盘 `O_NOFOLLOW` 只读检查可按字节比对 `A LF C [LF]` 与 `A [LF]` | 若终答或文件异常，均判失败 | 终答与文件两项均须成立，否则非零退出 |

## 三、停止点、影响与恢复建议

- **模拟结果声明**：`test_dispatch.py` 仅证明本地检查逻辑在各类正反例下的分类行为，**不代表真实 Orca 入口已满足自动取回全部前提**。
- **当前真实入口停止点**：
  1. `orca agent read` 不返回 `clipping`/`warnings`，一旦 Worker 执行过程中触发 >1200 字符的工具输出（如读取技能或 CLI 帮助），`limited` 永久为 `true`，新判据会保守停在 `insufficient_evidence`；
  2. `orca agent read` 不返回 `orchestration check` 的工具正文输出，发起方仅凭 `agent read` 无法独立核对 Worker 实际收到的任务正文（`missing_checked_body_in_snapshot`）。
- **恢复建议**：
  - 短期：保留保守判定，不在 `dispatch.py` 中放宽判据或虚构可用字段；在真实复测中如触发上述缺口，如实记录停止点与外部旁证（原生记录只作旁证，不计自动取回）。
  - 长期（需负责人确认是否改造 Orca）：由 Orca `agent read --json` 透出 `clipping`、`warnings`、`turnId` 以及受控的查信摘要/校验值字段。
