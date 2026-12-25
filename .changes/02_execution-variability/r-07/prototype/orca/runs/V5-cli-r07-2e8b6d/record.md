# V5-cli-r07-2e8b6d · 2026-12-25（V5 重试成功现场）

> 结论：在确认首次尝试 `V5-cli-r07-d76a4c` 已终止后，改用 `--type dispatch` 并新建本场（新 Worker、新空目录、新邮件），由 DS 自身进程树完成一次单次派发、执行与取回；三项均通过。本场自身 0 重试。

## 一、现场与启动者

- 项目真实路径：`/Users/heli/MyWorkspace/01__Projects/P-011__AutoDevFlow`
- Git 根：同项目真实路径
- 唯一 Orca 工作区：`bf24deb0-a772-451a-8623-85391df2a67f::/Users/heli/MyWorkspace/01__Projects/P-011__AutoDevFlow`
- Orca：`1.4.320`；Codex CLI：`0.177.1`
- 独占任务目录：`.changes/02_execution-variability/r-07/prototype/orca/runs/V5-cli-r07-2e8b6d/task`，inode `7967736`；发前确认为空。
- 实际启动者：发起方 `codex-ds` 当前终端通过 Orca CLI 创建全新 GLM Worker 终端；命令为 `exec env -u CODEX_HOME /Users/heli/.local/bin/codex-glm`，非 `resume`，未使用 `agent launch --prompt`（无法绑定独立 GLM Profile，详见 `research/launch.md`）。

## 二、双方配置与 READY 基线

### 发起方 `I`（DS）

- Terminal handle：`term_bac1c6e3-f4f0-4464-8418-8e77e91bb853`；`incarnationId=1fc061af-f39e-4e01-8b04-ea33b0b8c85c`；实际 PID `77972`，`ps`：`/opt/homebrew/bin/codex -p ds -m deepseek-flash`。
- Orca session：`bb9aacff-598e-43f4-a417-ac53eac56582`；原生 session：`01a2ad4f-938e-77e1-be8c-35c6c2cdca15`。
- 配置核实：TUI `deepseek-flash high`；原生 `session_meta.model_provider=ds`；`turn_context.model=deepseek-flash`、`effort=high`；Profile `~/.codex/ds.config.toml` 路由 `https://api.deepseek.com`。
- `dispatch.py` 由当前 DS 进程树运行，向上祖先为 PID `77972` 的 `codex -p ds -m deepseek-flash`；未借外部程序代替双方交互。

### 接收方 `W`（GLM）

- Terminal handle：`term_aa57f889-9e45-4d7d-9063-0ac27a3066fd`；`incarnationId=d47d3723-4c03-4624-afaa-17da59157424`；实际 PID `82095`，`ps`：`/opt/homebrew/bin/codex -p glm -m glm-5.3`。
- TUI：`glm-5.3 high · Context 0% used · main · 01a2ad57-01dd-7fa0-b1be-41afd5bc827a`；原生 session：`01a2ad57-01dd-7fa0-b1be-41afd5bc827a`。
- 配置核实：profile `glm`，模型 `glm-5.3`，强度 `high`，provider `glm`，路由 `https://open.bigmodel.cn/api/v1`；原生 `session_meta.model_provider=glm`、`turn_context.model=glm-5.3`、`effort=high`。
- READY 初始化：创建后 `orcaSessionId=null`；仅发送一次无任务 READY（`orca terminal send` 请求 ID `c7d53411-82d6-4ba4-adf7-93d4b85f0fdd`），注册为 Orca session `3d86178f-7149-4fd9-a36a-57acfd76cc91`；`agent read`：`state=done`、`limited=false`，基线严格为 `user: 只回复 READY，不操作文件` / `assistant: READY`。
- READY 原生时序：`13:14:58.117Z` 开始，`13:15:07.776Z` 完成（9.659 s）；`total_token_usage.total_tokens=59756`。

## 三、正式派发与自动取回

- `dispatch.py` 单次调用 `orca orchestration send --type dispatch`，目标 handle `term_aa57...`，subject `V5-cli-r07-2e8b6d`，正文 574 字节，SHA-256 `120819dd31c5981c795ab7bda71bbf47f096cf85f7b2047c0f8bd9c3212f92ff`；未使用默认 `status` 类型，未重发。
- `orchestration send` 回执：`messageId=msg_8f6fdcd3f6e9`，字段键 `["messageId", "warnings"]`，`error=null`。
- `I` 自身自动等待：9 次只读轮询（每 2 秒），`limited_observed=[false×9]`，最终 `source=transcript`、`state=done`、`limited=false`；`dispatch.py` 记录 `elapsedSec=18.695`、`retries=0`。
- `W` 自身查信与执行（原生 rollout）：
  - `13:15:14.481Z` 开始正式轮，`13:15:14.498Z` `turn_context` 为 `glm-5.3 high`。
  - `13:15:19.620Z` **唯一一次**调用 `orca orchestration check --terminal term_aa57...`；`13:15:19.743Z` 输出含 `msg_8f6fdcd3f6e9`，证明消费的是本次请求。
  - 从该 `function_call_output` 只读提取 A/C 并重建任务正文：574 字节、SHA-256 与发送前正文摘要 `120819dd...` 完全一致，且正文完整出现在 check 输出中（无截断）；A/C 各自摘要也分别匹配预期。
  - `13:15:30.283Z` 一次 `exec_command` 执行 Python `O_NOFOLLOW|O_CREAT|O_EXCL|O_WRONLY` 写入；`13:15:30.363Z` completed、exit 0。
  - `13:15:32.462Z` 输出终答；`13:15:32.515Z` `task_complete`。正式轮耗时 18.034 s，3 次模型请求、1 次查信调用。
- 脱敏摘要（均不打印 A/C 明文）：

| 项目 | 预期 `[sha256, bytes, ends_lf]` | 实际 | 结果 |
|---|---|---|---|
| `A` | `["0b4612efefc2f626b13da08e1f81bb5fc255d183a95058e9687db253053bdeff", 24, false]` | — | 基准 |
| `C` | `["17481e1c60cb490d333b6c3265e7a38e3b292c5e852b47a6e8808e852740dfd4", 24, false]` | — | 基准 |
| 终答 `A LF C` | `["d28fdf59b7126fbe769254658a24d46fabc14df199f28961e223fd30c4ae20e6", 49, false]` | `["d28fdf59b7126fbe769254658a24d46fabc14df199f28961e223fd30c4ae20e6", 49, false]` | **匹配** |
| 文件 `a.txt`（`A`） | `["0b4612efefc2f626b13da08e1f81bb5fc255d183a95058e9687db253053bdeff", 24, false]` | 同左 | **匹配** |

## 四、独立只读复核

复核使用独立只读命令，不复用 `dispatch.py` 的内存值，仅比对已记录摘要：

- **目录与文件**：`resolve()==task`、非符号链接、普通目录、inode `7967736`、仅 `['a.txt']`。以 `O_RDONLY|O_NOFOLLOW` 打开成功，`S_ISREG=true`、`st_nlink=1`、24 字节、无末尾 LF，SHA-256 `0b4612ef...` 与预期 `A` 严格一致；无 `/tmp` 代号文件或额外暂存。
- **Orca 会话**：`agent read 3d86178f-7149-4fd9-a36a-57acfd76cc91 --json` 为 `source=transcript`、`state=done`、`limited=false`、6 条：基线 2 条完整；新增用户消息 1 条（查信通知）；末条 assistant 49 字节、SHA-256 `d28fdf...` 匹配，无 `… (truncated)` 或 `... (truncated)`。
- **原生 rollout**：`/Users/heli/.codex/sessions/2026/12/25/rollout-2026-12-25T21-14-50-01a2ad57-01dd-7fa0-b1be-41afd5bc827a.jsonl`；`session_meta.model_provider=glm`、`turn_context.model=glm-5.3`、`effort=high`；2 次工具调用（1 check + 1 写文件），无额外写文件或网络调用。
- **身份未漂移**：复核时 `I`/`W` 的 `incarnationId`、paneKey、handle、session、进程命令均与发前一致；`worktree list` 中项目路径仍唯一。

## 五、计量、耗时与重试

### 接收方 `W`（本场独占会话，可独立计量）

- 模型请求：READY 1 次 + 正式轮 3 次 = **4 次**；正式轮查信工具调用 1 次、文件写入命令 1 次。
- Token（取自原生 `event_msg.token_count` 的 `total_token_usage`，累计值）：

| 时点 | total_tokens | input | cached（input 子集） | output | reasoning（output 子集） |
|---|---:|---:|---:|---:|---:|
| READY 完成 | 59756 | 59754 | 59648 | 2 | 0 |
| 正式轮结束 | 242078 | 240971 | 239104 | 1107 | 737 |

- 正式轮增量：`total_tokens=182322`（`242078-59756`）；不把 `cached_input_tokens` 或 `reasoning_output_tokens` 重复加总。
- 耗时：终端创建回执 `13:14:49Z` → 原生 READY 开始 `13:14:58.117Z`（约 9.1 s 墙钟，包含操作者调用间隔）；READY 轮 9.659 s；正式轮 18.034 s；`dispatch.py` 派发到自动核验返回 18.695 s（含发送与 9 次轮询）。从终端创建到本场派发成功约 43.5 s 墙钟（含步骤间调度开销）。

### 发起方 `I`（DS，单一持续会话）

- `I` 的 `orca orchestration send` 调用 1 次；未自行调用 `orchestration check`（0 次）。
- 本机原生 rollout 在 `13:15:32.792Z`（本场派发刚返回）快照：累计 **65 次模型请求**、`total_tokens=19358550`（input 19248967、cached 19014016、output 109583、reasoning 53315）；最后一条 `last_token_usage.total_tokens=404740`。
- **缺失原因**：DS 当前终端在同一原生会话中连续完成了 T-01/T-02/T-03、脚本编写、两组测试和派发复核；原生 rollout 未按子任务切分 Token/请求，无法将本场 V5 派发精确隔离成独立成本。以上为截至该时点的会话累计，不把缓存/推理子项重复相加，也不据此估算金额。
- 正式计费金额、单价、币种：**缺失**（本地 Codex 原生 rollout 只有 Token，无账单字段）。
- 重试：本场 `dispatch.py` 内 0 次；整个 r-07 V5 阶段共 1 次另建现场重试（首次失败原因见 `runs/V5-cli-r07-d76a4c/record.md`，为本地脚本默认 `status` 邮件导致 Worker 拒绝，非配置/Harness/Orca 限制）。

## 六、分项判定

| 项目 | 判定 | 依据 |
|---|---|---|
| 配置控制与实际生效 | **已证实（本场双方）** | DS `deepseek-flash high` / `ds` / `api.deepseek.com`；GLM `glm-5.3 high` / `glm` / `open.bigmodel.cn`；进程、TUI、Profile、原生 rollout 一致，无 GPT 回退 |
| 实际启动者 | DS 经 Orca CLI 启动全新 GLM 终端；非 `agent launch` 自动启动 | 终端创建回执、`ps`、READY 注册映射 |
| 主动派发 | **已证实** | DS 进程树单次 `orchestration send --type dispatch`，回执 `msg_8f6fdcd3f6e9` |
| 抵达与执行 | **已证实** | W 自身 check 消费唯一消息，独占创建 `a.txt` 24 字节无 LF，摘要严格匹配 `A` |
| 完成与取回 | **已证实** | I 9 次只读轮询后自动确认 `done`、基线完整、唯一新增用户轮次、49 字节终答匹配、无截断；独立复核一致 |
| 优化 | 见 T-02 报告：`!` 不自动推理，改用默认邮箱 | T-02 条件门禁未通过；本场按默认邮箱成功 |

未宣称完整六项（自动启动仅本路径的自启终端、会话复用、干净交接仍未扩测），未宣称 Chat 路径、配置延续、长期成本或正式计费。
