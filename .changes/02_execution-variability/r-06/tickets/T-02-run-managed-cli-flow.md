---
id: T-02
---

# T-02: 执行一次真实受管 CLI V2 端到端流程并出报告

## What to build

使用已就绪的 `.changes/02_execution-variability/r-06/prototype/dispatch.py`，在新建的独占现场执行一次真实的 B 组 V2（普通 Codex `GPT-6.3-Astra low` → `codex-glm` `glm-5.3 high`）受管 CLI 端到端流程，完成独立只读复核并输出试验报告。只允许写入 `.changes/02_execution-variability/r-06/prototype/orca/runs/<唯一场名>/`（含 `record.md` 与独占空 `task/` 目录）和 `.changes/02_execution-variability/r-06/prototype/trial/report.md`。不得修改 `r-01`–`r-05` 历史现场、Orca、全局配置、`spec.md` 或 `dispatch.py`。

具体步骤与约束：

1. **发前锁定与新建双方**：
   - 核对 `pwd -P`、`git rev-parse --show-toplevel` 与完整 `orca worktree list --json`，须唯一匹配当前项目真实路径。
   - 独占新建 `.changes/02_execution-variability/r-06/prototype/orca/runs/<唯一场名>/task` 空目录，确认无符号链接并记录 `inode`（禁止覆盖或复用旧目录）。
   - 新建两个专属终端会话，禁止向负责人现有会话投递，不凭标题或模型名猜测身份：
     - 发起方 `I`：普通 Codex，`GPT-6.3-Astra low`；
     - 接收方 `W`：`codex` 的 `glm` Profile，`glm-5.3 high`（可只读参考并复用 `r-04/prototype/glm53-high.mjs` 局部启动器）。
   - 若外部预开终端，启动者只记实际操作者。用 `terminal show`、进程链（`ps` 命令）、`agent list`/`agent show`/`agent read` 核实并记录双方标签、启动命令、handle、`incarnationId`、`paneKey`、工作区、会话 ID 与 Harness/Profile。
   - 对照首次交互前后的 `agent list`/`show`/`read`。仅当新建端无 Orca ID 且确认唯一归属、未恢复旧会话时，经 Orca 最多发一次「只回复 READY，不操作文件」（不含正式任务内容、不计入派发通过），记录投递与注册变化。
   - 正式派发前确认双方均有有效 Orca ID 且 `READY` 基线完整（`W` 须 `state == 'done'` 且 `entries` 仅 2 条）；遇冲突、重名、回退、归属不清或目标失效即停止，保留现场并报告。
2. **派发与自动等待核验（仅经受管发起方 `I`）**：
   - 外部只向 `I` 提供 `dispatch.py` 生成的单次 `instruction` 字符串（仅含本场身份、路径、`inode`），不强化提示或增加 `W` 操作，禁止外部代跑 `dispatch.py`、代收信、补写文件或重复派发。
   - `I` 在自己进程树内调用一次 `r-06/prototype/dispatch.py`，内存生成互异 24 位十六进制 `A`、`C`，仅经 `orca orchestration send` 向 `W` 派发一次。
   - 等待期间忽略 `limited=true`（不因该标记提前中止），持续只读轮询同一请求；超时仅续等原请求，归属不明时不重发。
   - 当 `state == 'done'`、基线未变、新增 `user` 消息为 1 条且出现新 `assistant` 终答后，核对两项随机字节：
     - 终答不包含截断标记（如 `… (truncated)` 或 `... (truncated)`），且 UTF-8 字节严格等于 `A LF C` 或 `A LF C LF`；
     - 独占目录仅含普通单链接 `a.txt`（无跟随链接打开），字节严格等于 `A` 或 `A LF`。
   - 将 `limited` 仅作为观察值记录。
3. **独立只读复核与报告**：
   - 任务结束后，另行只读核查独占目录身份（`resolve`、`inode`）、目录内容（仅普通单链接 `a.txt`）与文件摘要（SHA-256、字节数、末尾 LF），与 `I` 输出的脱敏预期摘要比对，不公开 `A`、`C` 明文或凭据。
   - 写入 `record.md` 与 `trial/report.md`：记录双方身份与启动者、注册变化、`msg_` 消息 ID、轮询与最终 `limited` 观察值、脱敏摘要比对结果、耗时/重试/可得 Token 与费用（缺失写明原因）。
   - 分别判定**主动派发**、**抵达与执行**、**完成与取回**为已证实、失败或未验证；当上述两项随机字节校验均匹配且流程由 `I` 自动完成，即算本轮三项通过。
   - 若中途受阻或失败，停止受影响操作，保留现场与已达步骤，说明失败原因、复现依据、影响与恢复条件；不扩测 V1、模型对比、自动启动、复用、交接、其他入口、原生直调、成本对照或配置控制。

涉及扩大资源、外部影响、深入修改 Orca、变更账户、权限或全局配置时，必须停止并报告具体影响，等待项目负责人确认范围。

## References

- [Spec](../../spec.md)
- [r-05 调查报告](../../r-05/prototype/trial/report.md)
- [r-04 V2 追加场基线](../../r-04/prototype/orca/runs/V2-cli-7bdc8bb4/record.md)
- [局部启动器 glm53-high.mjs](../../r-04/prototype/glm53-high.mjs)

## Acceptance criteria

- [ ] `r-06/prototype/orca/runs/<唯一场名>/record.md` 记录完整可追溯的现场信息：项目真实路径、Git 根、唯一 Orca 工作区、独占 `task` 目录 `inode`、双方标签/命令/handle/`incarnationId`/`paneKey`/会话 ID/实际启动者/Profile、`READY` 基线与注册变化、`I` 单次调用、`msg_` 消息 ID、轮询与最终 `limited` 观察值、脱敏摘要与字节比对结果。
- [ ] 独立只读复核确认独占目录仅有普通单链接 `a.txt`（无跟随链接、无越界暂存），其字节严格匹配预期 `A` 或 `A LF`；终答不含截断标记且字节严格匹配预期 `A LF C` 或 `A LF C LF`；所有记录均未泄露 `A`、`C` 明文或凭据。
- [ ] `r-06/prototype/trial/report.md` 链接现场 `record.md`，明确分别判定派发、执行、取回为已证实、失败或未验证（两项随机字节匹配且由 `I` 自动完成即算三项通过），如实记录 `limited` 观察值、双方耗时、重试、可得 Token/费用与缺失原因，并区分 Harness、Orca 接入、本地脚本与模型执行。
- [ ] 报告单列工程交付、未验证项与负责人按标签和 ID 只读复核的亲试指引（不重收、不重跑）。不宣称完整六项通过、配置控制、手机体验或负责人接受；不复跑 V1 或扩测其他范围。
