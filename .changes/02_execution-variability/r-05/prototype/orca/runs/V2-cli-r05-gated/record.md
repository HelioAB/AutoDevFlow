# V2-cli-r05-gated · 2026-12-25（发前门禁停止记录）

> 本记录遵守 T-03 约束：“若无安全验证途径，停止受影响操作，保留可得记录及恢复条件，不消耗真实调用去绕过已知限制。”
> **未新建真实受管终端、未发送 READY、未派发任务、未消耗模型 Token。**

## 一、环境与工作区核对（只读）

- `pwd -P`：`/Users/heli/MyWorkspace/01__Projects/P-011__AutoDevFlow`
- `git rev-parse --show-toplevel`：`/Users/heli/MyWorkspace/01__Projects/P-011__AutoDevFlow`
- `orca worktree list --json`：唯一匹配 `bf24deb0-a772-451a-8623-85391df2a67f::/Users/heli/MyWorkspace/01__Projects/P-011__AutoDevFlow`（`displayName=main`）
- 本机 Orca 版本：`1.4.320`

## 二、复用原型核对

- 调查报告：[investigation.md](../../../investigation.md)
- 取回判据：[criteria.md](../../../criteria.md)
- 调度脚本：[dispatch.py](../../../dispatch.py)
- 本地测试：[test_dispatch.py](../../../test_dispatch.py)（7/7 全部通过，仅证明检查逻辑）

## 三、停止原因（不消耗真实调用）

经 T-01 静态源码核查（`orcad-template/orcad-server.js`）与 T-02 判据验证，当前 Orca `1.4.320` 的 `orca agent read <id> --json` 存在以下硬性接口缺口，在不放宽判据的前提下，真实 V2 复测**无法完成自动取回核验**：

1. **剥离 `clipping` 与 `warnings`**：`qFE` 内部区分 `i.limited`（消息数/扫描窗口，且 `zqc` 将 `--limit 100` 静默钳制为 `50`）与 `s.limited`（`Rsy=512 KiB` 线宽或 `gys/hys/qqc/Psy` 单块裁剪），但 `yB_` 只输出单一布尔值 `limited`。一旦 Worker 工具输出或入参超过 `1200` 字符（第四轮已出现），`limited` 永久为 `true`，无法从 CLI JSON 证明缺失不影响关键关系。
2. **剥离工具结果正文**：`wrA` 过滤了 `tool` / `reasoning` 消息并丢弃 `tool-result.output` 与 `tool-call.input`，发起方无法从 `agent read` 核对 Worker 实际通过 `orchestration check` 收到的任务正文（`missing_checked_body_in_snapshot`）。
3. **剥离消息/轮次标识**：`wrA` 丢弃 `id`、`turnId`、`parentId`，`SB_` 亦不暴露 `turnId` 或 `replyIndex`。

归因区分：
- **Orca 接入限制**：上述 3 项为 `orca agent read` CLI 返回契约的静态缺口。
- **本地检查逻辑**：r-04 `dispatch.py` 第 15 行 `assert not r['limited']` 过于粗暴，已在 r-05 `dispatch.py` 中改为“等待期忽略 `limited`，结束期必须有明确非关键裁剪证明”。
- **Harness / 模型操作**：本场未启动真实双方，无新观测（未知）。

## 四、恢复条件

要让真实 V2 自动取回在不放宽验收标准的前提下安全跑通，至少需要以下之一（均涉及超出本轮只读/原型范围的变更，需项目负责人确认）：

1. **Orca 侧增强**：`orca agent read --json` 透出 `clipping`、`warnings`、`turnId`（以及可选的 `replyIndex`），并提供可核对的收信正文或摘要通道。
2. **或者调整本轮验收约定**：由负责人明确是否允许把“真实正文核对”改为其他受管 Orca 接口（例如 `orchestration` 侧回执/ACK/正文引用），并定义 `limited=true` 时的替代证据等级。

## 五、分项判定

- **主动派发**：未验证（因前置取回契约缺口已证实，按 T-03 停止以避免无效消耗）
- **抵达与执行**：未验证（同上）
- **完成与取回**：受阻（Orca `1.4.320` `agent read` 接口缺少必要可核验字段；不计为路径成功）
- **耗时 / 重试 / Token / 费用**：均未发生真实调用（`0` 次启动、`0` 次派发、`0` Token）
