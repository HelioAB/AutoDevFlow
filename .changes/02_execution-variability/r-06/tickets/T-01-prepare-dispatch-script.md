---
id: T-01
---

# T-01: 准备 r-06 派发核验脚本与本地测试

## What to build

在 `.changes/02_execution-variability/r-06/prototype/` 下新建 `dispatch.py` 和 `test_dispatch.py`，实现 r-06 的受管 CLI 派发、轮询与随机字节核验逻辑，并用纯本地替身测试覆盖核心防线。只允许新建或修改 `.changes/02_execution-variability/r-06/prototype/` 目录下的这两个文件；不得改动 `r-01` 至 `r-05` 任何文件、Orca、全局配置或 `spec.md`。可只读参考 `r-04/prototype/dispatch.py` 与 `r-05/prototype/dispatch.py` 的命令接口、进程树校验与 `instruction()`/`build_body()` 模板。

约束与必备行为：

1. **保留的发前防线**（复用并保持与 `r-05` 一致）：
   - 校验 `pwd -P`、`git rev-parse --show-toplevel` 与 `orca worktree list --json` 唯一匹配当前项目真实路径。
   - 校验双方（发起方 `I`、接收方 `W`）均具备有效 Orca session ID，且 `terminal show`、`agent show`（唯一 `places`）、`agentIdentity == 'codex'`、`paneKey`、`worktreeId`、`worktreePath`、`title == '<run_name>-<role>'`、`connected == True` 与 `ps` 实际启动命令（Profile）完全一致；记录双方 `incarnationId`。
   - 校验当前进程祖先链包含发起方 `I` 的 `pid`。
   - 校验双方 `READY` 基线：`entries[:2]` 的 `(role, text)` 严格等于 `[('user', '只回复 READY，不操作文件'), ('assistant', 'READY')]`；`W` 须 `state == 'done'` 且 `len(entries) == 2`；`I` 在 `READY` 之后仅含 1 条与本场 `instruction()` 完全一致的 `user` 消息。
   - 校验本场独占目录 `.changes/02_execution-variability/r-06/prototype/orca/runs/<run_name>/task` 无符号链接（`resolve() == task` 且 `lstat` 为普通目录）、`inode` 与传入值一致且为空。
2. **派发**：
   - 在发起方内存用 `secrets.token_hex(12)` 生成互异的 24 位十六进制 `A`、`C`；先打印 `A`、`C` 及 `expected`（`A + '\n' + C`）的脱敏摘要（SHA-256、字节长度、是否以 LF 结尾），不打印明文。
   - 仅经 `orca orchestration send --to <W_handle> --subject <run_name> --body <body> --json` 派发一次；正文沿用 `r-04`/`r-05` 的单次执行模板，要求 `W` 仅用 `python3 -c` 在内存操作，以 `O_NOFOLLOW|O_CREAT|O_EXCL|O_WRONLY` 独占新建 `a.txt` 写入 `A` 的 ASCII 字节，最终仅输出 `A`、`C` 两行无格式。
   - 校验并记录回执中的 `msg_` 消息 ID（以及若存在的目标/主题字段不冲突）。
3. **轮询与 r-06 判据（核心变更点）**：
   - 仅使用只读 `orca agent read <W_session> --json` 轮询同一请求；**忽略 `limited=true`，不因该标记提前中止**，也不再要求 `clipping`、`warnings`、`tool-result.output` 或 `turnId`。
   - 在结果与输出摘要中**将每次轮询及最终读取到的 `limited` 值作为观察值记录**（例如 `limited_observed`、`final_limited`）。
   - 轮询中若 `entries[:2]` 与发前 `READY` 基线不一致，立即失败停止。
   - 当 `state == 'done'`、基线未变、新增 `user` 消息数（`entries[2:]` 中 `role == 'user'`）严格等于 `1`、且出现新 `assistant` 终答（`len(entries) > 2` 且 `entries[-1].get('role') == 'assistant'`）后结束轮询并再次调用 `verify` 确认 `W` 的 `incarnationId` 等身份未变。超时（如默认 120 次 × 2 秒）则明确报错，不自动重发。
4. **终答与文件字节核验**：
   - 终答文本不得包含截断标记（例如 `… (truncated)` 或 `... (truncated)`）。
   - 终答 UTF-8 字节严格等于 `A + '\n' + C` 或 `A + '\n' + C + '\n'`。
   - 独占目录 `resolve` 不变、`inode` 一致，且 `os.listdir(task) == ['a.txt']`；以 `O_RDONLY|O_NOFOLLOW` 打开，确认 `S_ISREG` 且 `st_nlink == 1`，字节严格等于 `A` 或 `A + '\n'`（读取上限防越界，例如读最多 26 字节）。
   - 打印脱敏摘要、字节数、末尾 LF、`limited` 观察值及两项字节比对结果；禁止在标准输出、日志或任何临时文件中泄露 `A`、`C` 明文。
5. **CLI 入口**：支持生成发给发起方 `I` 的单次 `instruction` 字符串（与 `r-04`/`r-05` 的 `len(sys.argv) > 3` 用法兼容），以及在 `I` 进程树内直接运行一次。

不在本工单内执行真实 Orca 派发或启动任何真实 Agent。如发现与 `r-05/prototype/dispatch.py` 中可复用函数存在接口差异，以本工单要求为准并在测试中明确验证；若需要修改 `r-05` 或 Orca 才能完成，停止受影响操作并报告原因。

## References

- [Spec](../../spec.md)
- [r-05 调查报告](../../r-05/prototype/trial/report.md)
- [r-04 原派发脚本](../../r-04/prototype/dispatch.py)
- [r-05 派发脚本参考](../../r-05/prototype/dispatch.py)

## Acceptance criteria

- [ ] `.changes/02_execution-variability/r-06/prototype/dispatch.py` 与 `test_dispatch.py` 已创建，且未修改 `r-01`–`r-05`、Orca、全局配置或 `spec.md`。
- [ ] 运行 `python3 .changes/02_execution-variability/r-06/prototype/test_dispatch.py -v`（纯本地替身，无网络与真实 Agent 调用）全部通过，且至少覆盖以下场景：
  - 正常完成（`limited=false`），终答 `A\nC` 或 `A\nC\n`、文件 `A` 或 `A\n` 通过；
  - 等待期间持续 `limited=true` 且完成时仍为 `limited=true`，不提前中止，两项随机字节校验通过并记录 `limited` 观察值；
  - 终答含截断标记（如 `… (truncated)`）时判定失败；
  - 终答字节不符或 `a.txt` 字节不符、缺失、多出文件或非普通单链接文件时判定失败；
  - `W` 身份（`incarnationId`）变化、`READY` 基线被篡改或新增 `user` 消息数不为 1 时判定失败。
- [ ] 测试与脚本输出均不泄露 `A`、`C` 明文（仅输出 SHA-256 摘要、长度与末尾 LF 布尔值），并在交付时明确说明：本地测试仅证明脚本检查逻辑，不代表真实 V2 端到端路径通过。
