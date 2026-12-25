# T-02 · Codex `!` 查信能力验证

> 日期：2026-12-25（Asia/Shanghai）
> 版本：Codex CLI `0.177.1`、Orca `1.4.320`、`codex-glm`（`glm-5.3 high`，provider `glm`）
> 结论：`!` 能直接执行无副作用本地命令并把结果写入后续模型上下文，但**不会自动触发模型推理**。因此不满足“无人干预自动执行后续查信任务”的门禁，不进行独占测试邮件验证；V5 沿用默认 Orca 邮箱。

## 一、隔离测试会话

- 独立测试终端：通过 `orca terminal create` 新建，标题 `r07-T02-glm-1e7a9c`，非 resume，非负责人已有会话。
  - Terminal handle：`term_af3fe808-68e2-4e64-9f2d-57602d393998`
  - `incarnationId`：`c9eeb85d-dd88-44e5-97e8-043ed2df6e6c`
  - 启动命令：`exec env -u CODEX_HOME /Users/heli/.local/bin/codex-glm`
  - 实际进程（PID `79854`）：`/opt/homebrew/bin/codex -p glm -m glm-5.3`
  - TUI 状态行：`glm-5.3 high · Context 0% used · main · 01a2ad52-b249-72b1-b457-2f432cdec16f`
  - 原生 rollout：`/Users/heli/.codex/sessions/2026/12/25/rollout-2026-12-25T21-10-07-01a2ad52-b249-72b1-b457-2f432cdec16f.jsonl`（`session_meta.model_provider=glm`）
- Orca 注册：首次真实模型轮次后该终端注册为 `orcaSessionId=9af7d1a9-3c2a-47df-a207-b1786841c25b`，`agent read` 仅 2 条、`limited=false`。
- 输入方式：只向该独占测试 TUI 通过受支持的 `orca terminal send` 发送以 `!` 开头的无副作用本地命令，以及一条不泄露标记的追问；未使用 `orchestration send` 投递测试内容，未操作任何旧邮箱，未代领邮件，未向 V5 现场投递。

## 二、步骤、输出与模型请求时序

### 1. 首条 `!` 无副作用命令（自动推理观测）

命令（随机标记在会话内生成，值不在追问中出现）：

```text
!python3 -c "import secrets; print('T02BANG_'+secrets.token_hex(8))"
```

观察：

- TUI 立即显示 `You ran python3 -c ...`，随后显示输出 `T02BANG_<redacted>` 和 `Worked for <1s`，仍在 `glm-5.3 high · Context 0% used`。
- `orca terminal send` 回执：`accepted=true`、`stages=["input_accepted"]`；该版本对终端 agent 的提示报告 `provider=unsupported` / `observation=unsupported`，因此以 TUI 和原生 rollout 为实际证据。
- 原生 rollout 时序（UTC）：
  - `13:10:26.073Z` `session_meta`（provider `glm`）
  - `13:10:26.074Z` `task_started`（shell 独立 task）
  - `13:10:26.119Z` `item_completed`（`source=user_shell`，`status=completed`，`exit_code=0`，原始输出 25 字节）
  - `13:10:26.120Z` `response_item` / `role=user`，内容为 `<user_shell_command>` 上下文片段（222 字符），含命令、退出码、耗时与输出
  - `13:10:26.121Z` `task_complete`
- **模型请求**：该 `!` 命令之后没有出现 `turn_context`、`token_count`、`reasoning` 或 assistant 消息；此前也没有模型请求。也就是说，命令前未推理、命令后未自动推理，`limited` 与模型请求计数均为 0。

### 2. 追问标记（证明输出进入上下文）

在不泄露标记的前提下发送：

```text
上一条以 ! 开头的本地命令输出了什么？只回复该命令输出的那一行原文；若看不到就只回复 UNKNOWN。
```

观察：

- `13:10:37.839Z` `task_started`，`13:10:39.457Z` `turn_context`：`model=glm-5.3`、`effort=high`。
- `13:10:39.454Z` 有新的用户消息；此前 `response_item` 已保留 `<user_shell_command>` 记录。
- `13:10:41.757Z` assistant 回复 24 字节，其 SHA-256 与首条命令输出标记的 SHA-256 **完全一致**；无截断标记。
- `13:10:41.760Z` `token_count`：`input_tokens=59854`、`cached_input_tokens=1536`、`output_tokens=59`、`reasoning_output_tokens=45`、`total_tokens=59913`（本次模型轮次 1 次请求）。
- 结论：`!` 输出确实进入模型上下文，但只有后续用户输入（或等价的外部消息）开启模型轮次时模型才看到它；`!` 自己不会发起模型请求。

### 3. 失败退出

命令：

```text
!python3 -c "import sys; print('T02_FAIL_STDOUT'); print('T02_FAIL_STDERR_9f3a', file=sys.stderr); sys.exit(7)"
```

观察：

- TUI 显示命令、stdout `T02_FAIL_STDOUT`、stderr `T02_FAIL_STDERR_9f3a`，以及 `Worked for <1s`；**纯文本屏尾未单独显示退出码**。
- 原生 rollout `item_completed`：`source=user_shell`、`status=failed`、`exit_code=7`；模型上下文 `<user_shell_command>` 明确包含 `Exit code: 7` 和合并输出。
- 该命令执行前后 `turn_context` 与 `token_count` 均未增加，说明失败命令也**不会自动触发模型推理**；ui/native 的差异来自 TUI 展示层，不应据屏幕的 `Worked` 当作成功判据。

### 4. 长输出裁剪

命令：

```text
!python3 -c "print('L'*60000)"
```

观察：

- 原生 `item_completed` 保留原始聚合输出 60,001 字节（`exit_code=0`，completed），TUI 屏尾标记 `truncated=true` 并显示 `+ Show details`，只渲染有限预览。
- 持久化给模型的 `<user_shell_command>` 片段长度 40,261 字符，开头为：
  `Warning: truncated output (original token count: 15001)`
  并保留命令、`Exit code: 0`、耗时和截断后的片段。
- 执行前后 `turn_context` / `token_count` 未增加：长输出同样不触发模型请求。
- 结论：`!` 的输出不是无限进入模型上下文；Codex 按模型截断策略（本配置模型列表 `truncation_policy=tokens, limit=10000`）截断并标注，原始输出仍可在事件/展示层查看。

## 三、条件门禁与邮件集成判定

T-02 要求在“能自动执行后续任务且 Orca 支持替换原通知”时才做独占测试邮件验证。本次结果：

1. **自动执行后续任务：不满足**。`!` 只执行本地 shell 并写入上下文；没有模型请求，不会自行读取邮箱或继续任务。若要它查信，仍要由外部用户/Worker 新轮次驱动；这不等同于无人干预自动查信。
2. **Orca 替换原通知：未确认可配置**。本机 Orca `1.4.320` 的帮助与 `agent-context` 显示邮箱由 `orchestration check` 消费，`orchestration send` 只负责投递，未提供将终端唤醒提示替换为 `!` 命令的受支持选项；按照本轮约束不修改 Orca。
3. **因此没有发送独占测试邮件**，没有发生邮件代领、重复通知或旧邮箱操作；既不能报告查信集成通过，也不能报告 Orca 侧一次消费/结果关联通过（这两项为未验证）。

## 四、判定与恢复条件

| 项目 | 结论 |
|---|---|
| `!` 直接执行无副作用命令 | **已证实** |
| 输出进入后续模型上下文 | **已证实**（后续模型轮次准确复述随机标记） |
| 命令前 / 命令后自动推理 | **均无**；`!` 不发起模型请求 |
| 失败退出记录 | **已证实**：原生 `status=failed`、`exit_code=7`、上下文含 `Exit code: 7`；TUI 屏尾不显示退出码 |
| 长输出裁剪 | **已证实**：TUI 预览 + 模型上下文中带截断 header 的片段 |
| 邮件自动查信 | **未验证/不支持当前路径**；默认 Orca 邮箱仍是推荐路径 |
| 恢复条件 | 未来 Codex 版本支持 `!` 后自动发起模型轮次，且 Orca 提供受支持的提醒替换机制后，再在独立 GLM 测试会话 + 独占测试邮件中复验；在此之前不自建轮询或改 Orca |

未读取钥匙串、未打印凭据；报告中的随机标记仅记录 SHA-256 验证思路，不记录明文。
