# V5-cli-r07-reverse-83b2a3 · 2026-12-25（反向配对复测成功现场）

> 结论：按负责人指定的反向配对复测：发起方 `I` 为 `codex-glm`（`glm-5.3 high`），接收方 `W` 为 `codex-ds`（`deepseek-flash high`）。配置、派发、执行、取回四项均通过。本场只执行一次正式投递，0 重试、0 补发。

## 一、现场与启动者

- 项目真实路径 / Git 根：`/Users/heli/MyWorkspace/01__Projects/P-011__AutoDevFlow`
- 唯一 Orca 工作区：`bf24deb0-a772-451a-8623-85391df2a67f::/Users/heli/MyWorkspace/01__Projects/P-011__AutoDevFlow`
- Orca：`1.4.320`；Codex CLI：`0.177.1`
- 独占任务目录：`.changes/02_execution-variability/r-07/prototype/orca/runs/V5-cli-r07-reverse-83b2a3/task`，inode `7968724`；发前确认为空。
- 实际启动者：发起方 `codex-glm` 当前终端在自己的进程树内调用 Orca CLI 创建全新 `codex-ds` Worker 终端；启动命令为 `exec env -u CODEX_HOME /Users/heli/.local/bin/codex-ds`，非 `resume`，未使用 `agent launch --prompt`。
- 复测前代码调整：`dispatch.py` 的发起方进程树/Profile 检查参数化，payload 显式携带 `initiatorProfile=glm`、`workerProfile=ds`；新增反向配对替身测试。本地替身测试 `23/23 OK`。

## 二、双方配置与 READY 基线

### 发起方 `I`（GLM）

- Terminal handle：`term_601505e7-4a5b-49b9-bdc1-59609aa41cbf`；`incarnationId=fb77fbcd-620f-49d3-8e23-e8499bdda7f0`；实际 PID `84023`，`ps`：`/opt/homebrew/bin/codex -p glm -m glm-5.3`。
- Orca session：`461746d3-8606-4825-b884-5b458a96a3d1`；原生 session：`01a2ad5c-3cd4-7263-b381-a35a3aeb6517`。
- 配置核实：TUI `glm-5.3 high`；Profile `glm`；provider `glm`；路由 `https://open.bigmodel.cn/api/v1`；原生 `session_meta.model_provider=glm`、`turn_context.model=glm-5.3`、`effort=high`。
- `dispatch.py` 在当前 GLM 进程树内运行，向上祖先为 PID `84023` 的 `codex -p glm -m glm-5.3`。

### 接收方 `W`（DS）

- Terminal handle：`term_fcc6021f-2507-46f1-9364-3c3c52fd1f5c`；`incarnationId=0fc86644-8719-411b-a98d-594ec2a288c6`；实际 PID `85161`，`ps`：`/opt/homebrew/bin/codex -p ds -m deepseek-flash`。
- TUI：`deepseek-flash high · Context 0% used · main · 01a2ad5f-576b-74d3-b927-67e1217ff9c7`；原生 session：`01a2ad5f-576b-74d3-b927-67e1217ff9c7`。
- 配置核实：Profile `ds`；模型 `deepseek-flash`；强度 `high`；provider `ds`；路由 `https://api.deepseek.com`；原生 `session_meta.model_provider=ds`、`turn_context.model=deepseek-flash`、`effort=high`。
- READY 初始化：创建后无 Orca 会话；仅发送一次无任务 READY，请求 ID `601fa09d-7828-4f9a-a9b5-4ea2a3ba4c9d`；注册为 Orca session `d536ca5f-b9df-4815-a965-617b8cf66c99`。`agent read` 为 `state=done`、`limited=false`，基线严格为 `user: 只回复 READY，不操作文件` / `assistant: READY`。

## 三、正式派发、执行与取回

- `dispatch.py` 单次调用 `orca orchestration send --type dispatch`，目标 handle `term_fcc6...`，subject `V5-cli-r07-reverse-83b2a3`，正文 582 字节，SHA-256 `080a16cd632f2a0f9bafb194caa13a96b8ac2cb91048bca1b0cf73e93fc45072`。
- 回执：`messageId=msg_e1c093581f7c`，字段键 `["messageId", "warnings"]`，`error=null`；未重发。
- 发起方自动等待：10 次只读轮询（每 2 秒），`limited_observed=[false×10]`，最终 `source=transcript`、`state=done`、`limited=false`；`elapsedSec=20.676`、`retries=0`。
- Worker 自身执行（原生 rollout，UTC）：
  - READY 轮 `13:24:08.827Z` 开始，`13:24:12.462Z` 完成（3.652 s）。
  - 正式轮 `13:24:35.393Z` 开始，`turn_context` 为 `deepseek-flash high`；`13:24:36.762Z` 唯一一次调用 `orca orchestration check --terminal term_fcc6...`，输出含 `msg_e1c093581f7c`。
  - 从该 check 输出只读重建任务正文：582 字节，SHA-256 与发送前正文摘要 `080a16cd...` 完全一致，无截断。
  - `13:24:53.851Z` 一次 `exec_command` 执行 Python，使用 `O_NOFOLLOW|O_CREAT|O_EXCL|O_WRONLY` 写入；终答 `13:24:55.208Z` 完成。正式轮 19.815 s，模型请求 3 次、查信 1 次、写文件 1 次。

### 脱敏摘要（不记录 A/C 明文）

| 项目 | 预期 `[sha256, bytes, ends_lf]` | 实际 | 结果 |
|---|---|---|---|
| `A` | `["4259e6bb8df30a2605970f061f52d5a1bc871a8ac24af308cbf0716537701c35", 24, false]` | — | 基准 |
| `C` | `["8b690c79a192007f72ffc9a3aaf2adad835cc922872842f204ce0a2f5c4e7022", 24, false]` | — | 基准 |
| 终答 `A LF C` | `["713c5153ca80d83039fe6c5a5b89a55a6669d2716fa6b48d42904f55fd2df76f", 49, false]` | 同左 | **匹配** |
| 文件 `a.txt`（`A`） | `["4259e6bb8df30a2605970f061f52d5a1bc871a8ac24af308cbf0716537701c35", 24, false]` | 同左 | **匹配** |

## 四、独立只读复核

- **目录与文件**：目录 resolve 不变、非符号链接、普通目录、inode `7968724`、仅 `['a.txt']`；以 `O_RDONLY|O_NOFOLLOW` 打开成功，`S_ISREG=true`、`st_nlink=1`、24 字节、无末尾 LF，SHA-256 与预期 `A` 严格一致。
- **Orca 会话**：`agent read d536ca5f-... --json` 为 `source=transcript`、`state=done`、`limited=false`、6 条：READY 基线 2 条；新增用户消息 1 条；末条 assistant 49 字节、SHA-256 `713c5153...` 匹配，无 `… (truncated)` 或 `... (truncated)`。
- **原生 rollout**：`/Users/heli/.codex/sessions/2026/12/25/rollout-2026-12-25T21-23-56-01a2ad5f-576b-74d3-b927-67e1217ff9c7.jsonl`；provider/model/effort均为 `ds / deepseek-flash / high`；正式轮 2 次工具调用（1 check + 1 写文件），无额外写文件或网络调用。
- **身份未漂移**：成功后 `I`/`W` 的 handle、incarnationId、paneKey、session、进程命令、Profile、模型、强度和路由均与发前一致；项目路径仍为唯一 Orca 工作区。

## 五、计量、耗时与限制

### 接收方 `W`（DS，全新独立会话）

- 模型请求：READY 1 次 + 正式轮 3 次 = **4 次**；正式轮查信 1 次、写文件命令 1 次。
- Token（原生累计，不重复相加 cached/reasoning 子项）：

| 时点 | total_tokens | input | cached（input 子集） | output | reasoning（output 子集） |
|---|---:|---:|---:|---:|---:|
| READY 完成 | 67592 | 67565 | 67328 | 27 | 24 |
| 正式轮结束 | 281410 | 276270 | 275328 | 5140 | 4642 |

- 正式轮增量：`total_tokens=213818`（input 208705、cached 208000、output 5113、reasoning 4618）。
- 耗时：READY 3.652 s；正式轮 19.815 s；`dispatch.py` 派发到自动核验 20.676 s。终端创建到原生 session_meta 约 21:23:56，到 READY 开始约 12.8 s（包含启动与人工调用间隔）。

### 发起方 `I`（GLM，当前持续会话）

- 正式投递 `orca orchestration send --type dispatch` 1 次；未自行调用 `orchestration check`（0 次）。
- 当前原生 rollout 在复测返回时仅能看到本轮 `turn_context=glm-5.3 high`，尚无已落盘的最终 token usage；且本会话包含复测管理、代码调整、预检和报告，无法单独拆分本次派发成本。待会话结束后如有计量，也不应把整轮累计误计为单次派发开销。
- 正式计费金额、单价、币种：缺失（本地 rollout 只有 Token，无账单字段）。
- 重试：本场 Orca send / dispatch 脚本内 / 另建现场均为 0。

## 六、判定

| 项目 | 判定 | 依据 |
|---|---|---|
| 配置控制与实际生效 | **已证实（本场双方）** | GLM `glm-5.3 high` / `glm` / `open.bigmodel.cn`；DS `deepseek-flash high` / `ds` / `api.deepseek.com`；进程、TUI、Profile、原生 rollout 一致，无 GPT 回退 |
| 实际启动者 | GLM 经 Orca CLI 启动全新 DS 终端；非 `agent launch` 自动启动 | 终端创建回执、`ps`、READY 注册映射 |
| 主动派发 | **已证实** | GLM 进程树单次 `orchestration send --type dispatch`，回执 `msg_e1c093581f7c` |
| 抵达与执行 | **已证实** | W 自身唯一一次 check 消费消息，独占创建 `a.txt` 24 字节无 LF，摘要匹配 `A` |
| 完成与取回 | **已证实** | I 10 次只读轮询后自动确认 `done`、基线完整、唯一新增用户轮次、49 字节终答匹配、无截断；独立复核一致 |

本记录仅证明反向配对在默认 Orca 邮箱路径下的最小任务可用；不扩大为自动启动、会话复用、干净交接、Chat 路径、配置延续或长期成功率结论。
