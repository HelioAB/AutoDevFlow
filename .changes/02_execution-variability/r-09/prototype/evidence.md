# r-09 T-01 证据：V5 受管 CLI 配置延续（复用与新开）

> 日期：2026-12-28（Asia/Shanghai）
> 范围：仅本项目唯一 Orca 工作区内的 V5 受管 Codex CLI：Orchestrator `codex-ds`（`ds`、`deepseek-flash`、`high`、`https://api.deepseek.com`）与 Worker `codex-glm`（`glm`、`glm-5.3`、`high`、`https://open.bigmodel.cn/api/v1`）。
> 边界：未改全局配置、账户或 Orca；未读钥匙串、密码管理器、明文密钥、完整环境或调用模型列表接口；未触碰旧会话或负责人终端；仅新建本目录下证据、检查逻辑、本地模拟测试与专属终端。

## 一、先给结论（已证实 / 失败 / 未验证）

| 侧 | 首次实际轮 | 同进程同原生会话后续轮 | 全新进程无恢复首轮 | r-09 当前状态 |
|---|---|---|---|---|
| Orchestrator `codex-ds` | **已证实**（r-08 显式 + r-09 默认入口实测） | **已证实**（r-08 接票轮 + r-09 同终端后续轮，PID/原生会话不变、逐轮一致） | **已证实**（r-09 新 PID、新原生会话、首轮前 0 历史、无 fork） | 默认省略可选覆盖时四项仍命中目标；无需调用者重选模型/强度 |
| Worker `codex-glm` | r-08 显式条件**已证实**；r-09 当前默认入口**未验证（停止）** | r-08 实施者同进程/同原生会话 3 轮**已证实**（显式条件） | r-08 主持人另开评审者新 PID/新原生会话**已证实**（显式条件） | **失败/停止**：Profile 默认 `model_reasoning_effort` 于 16:50:26 变为 `max`，与目标 `high` 不符；省略覆盖会失配，故未启动 GLM 终端 |

- 已证实：DS 在当前入口（P-004 `0eeabbf`）省略 `-m`/`-c` 时，由受管封装注入 `-m deepseek-flash`，由 Profile 默认给 `high`，新进程四项命中目标，且同进程后续独立轮保持；r-08 双方在显式传参条件下均有首次、复用、新开真实证据。
- 失败/停止：GLM 在当前 Profile 默认值（`max`）下无法安全做“省略可选覆盖”的默认复现，按票面停止，未创建 GLM 终端、未消耗模型调用；这是**配置层漂移**，不是模型或 Orca 失败。
- 未验证：GLM 当前入口的默认省略复现、在 `max` 默认下的显式 `-c` 覆盖效果、非默认值/会话内切换、`resume/fork`、实际网络落点、正式费用与内部重试、r-09 主控 DS 会话按子任务拆分计量。
- 控制器缺陷（不是目标/模型失败）：r-09 检查脚本前三场（`r09-11b4`、`r09-1af`、`r09-52b`）遇到三个本地控制器缺陷（启动等待、解析、比较）并停止，已修复并加本地测试；保留现场，详见第四节。最终干净通过场为 `r09-55b8b787d71e`。

## 二、目标与受管入口核对（只读、非敏感）

### 1. 目标与当前 Profile 实值

| 侧 | 目标 Profile | 目标模型 ID | 目标强度 | 目标路由（provider / base_url） | 当前 `~/.codex/<side>.config.toml`（白名单纯字段） |
|---|---|---|---|---|---|
| `codex-ds` | `ds` | `deepseek-flash` | `high` | `ds` / `https://api.deepseek.com`（`responses`） | `model=deepseek-flash`、`model_reasoning_effort=high`、`model_provider=ds`、唯一 provider `ds`、`wire_api=responses`；**匹配目标** |
| `codex-glm` | `glm` | `glm-5.3` | `high` | `glm` / `https://open.bigmodel.cn/api/v1`（`responses`） | `model=glm-5.3`、**`model_reasoning_effort=max`**、`model_provider=glm`、唯一 provider `glm`、`wire_api=responses`；**`max` 与目标 `high` 漂移** |

- 当前 GLM 配置 mtime 为 `2026-12-28 16:50:26`（Asia/Shanghai），在 r-09 工单创建（16:42）之后、r-09 预检期间发生；r-09 检查器只读该文件，未写入，变化来源/原因未知。r-08 最终场记录（16:15）的 `initiator` 事件里，当时 `managed.profiles()` 读到 `glm.defaultEffort=high`、`ds.defaultEffort=high`；表明 GLM 默认值在 r-08 之后变为 `max`（本轮未写入该文件，变化来源/原因未知）。
- 两侧 Profile 都没有 `profiles` 子表；`model_reasoning_effort` 是顶层默认值。`~/.codex/codex-switch/{ds,glm}.json` 目录是模型清单，其默认强度不代替 Profile 实值。
- 本次只读取白名单字段（`model`、`model_provider`、`model_reasoning_effort`、`model_catalog_json`、`model_providers.*.{name,base_url,env_key,wire_api}`、provider 键、`hasProfiles`），未读文件中的其他内容。

### 2. 受管封装参数处理（P-004 只读核对）

- 启动器仓库 `/Users/heli/MyWorkspace/01__Projects/P-004__codex-swtich`，当前提交 `0eeabbf7bf555654a9dc94ba1a673a70c000c885`（2026-12-28 15:57:58 +0800）；`cli/main.mjs` SHA-256 `1561501b0b87563aaf5f314940a452c4313d1b0df279ddcec6d74d43b3849c27`；`cli/args.mjs` SHA-256 `6cde1fb3eee1b8c5ef3305f2fdb66f7d56b713ee1a07b1770db5ce4b447a8527`。两者最后一次功能提交为 `bf7bf11`（2026-12-28 14:18:15 +0800），r-08（16:15）与本轮 r-09 使用同一启动器版本。
- 入口包装 `~/.local/bin/codex-ds`、`codex-glm` 分别为 `exec node .../cli/main.mjs ds "$@"` 与 `... glm "$@"`；SHA-256 分别为 `f7d2747b...2587d` 与 `9915bfb9...c1f223`（完整值见 `r09-55b8b787d71e/record.md` 的 `baseline.launcher`）。
- `cli/main.mjs` 行为（源码只读）：
  1. 清除继承的 `CODEX_SWITCH_DS_KEY`/`CODEX_SWITCH_GLM_KEY`，经受管入口按需读取本家凭据并只注入本家环境变量（本次未自行调用钥匙串或读取凭据）；
  2. 始终先放 `-p <profile>`（Profile 由入口固定）；
  3. 仅当“新会话且调用者未显式给模型”时注入 `-m <state.model>`（即 Profile 的 `model`）——这是**封装注入**，属于该层重新指定，不是进程内继承；
  4. 思考强度不由 `main.mjs` 注入，新进程省略 `-c` 时来自 Profile 默认值；
  5. `args.mjs` 当前拒绝调用者 `-p/--profile` 与受保护配置键（`model_provider*`、`model_catalog*`、`base_url`、`wire_api`、`env_key`、`profile*` 等），允许 `-m` 与非受保护 `-c`（如 `model_reasoning_effort`）。因此路由/Profile 只能由入口与 Profile 决定。
- 条件差异（票面要求分开解释）：r-07（2026-12-25）使用旧封装，当时拒绝调用者 `-c`，实际进程为 `codex -p ds -m deepseek-flash` / `codex -p glm -m glm-5.3`（无 `-c`，强度由 Profile 默认提供）；r-08（2026-12-28 16:15）使用当前封装，调用者显式传 `-m <model> -c model_reasoning_effort="high"`，实际命令含 `-c`。两场只能按各自当场条件解释；r-09 验证当前封装下的默认省略行为。

## 三、已有真实证据复核（只读）

### 1. Orchestrator `codex-ds`：r-08 最终场 `r08-5311a83193dd`

来源：`.changes/02_execution-variability/r-08/prototype/orca/runs/r08-5311a83193dd/record.md`（JSONL）；原生 rollout `~/.codex/sessions/2026/12/28/rollout-2026-12-28T16-15-16-01a2bbb7-d247-7593-a9b4-e0afdd984e2d.jsonl`；独立解析器为 `r-09/prototype/continuity.py`（只读复核）。

- 发起终端：`term_c6551d5f-d02c-4474-8e06-9339788f0064`，incarnation `d135dced-ac71-4f56-bcb8-1543a1601a5c`，PID `27563`，命令 `/opt/homebrew/bin/codex -p ds -m deepseek-flash -c model_reasoning_effort="high"`（r-08 record 第 3 行 `initiator`）；Orca session `d336de4d-d4f7-4ee8-b50c-6262d07c25bf`；原生 session `01a2bbb7-d247-7593-a9b4-e0afdd984e2d`；工作区 `bf24deb0-...::/Users/heli/MyWorkspace/01__Projects/P-011__AutoDevFlow`。
- 原生 `session_meta`：`id=01a2bbb7-d247-7593-a9b4-e0afdd984e2d`、`model_provider=ds`、`cwd` 为项目根、`source=cli`、`thread_source=user`、`originator=codex-tui`、`forked_from_id=null`、`cli_version=0.177.1`。
- 两轮均在同进程同原生会话（`turn_context` 2 条、`thread_settings_applied` 2 条，均 `deepseek-flash / ds / high`；`token_usage_record.model` 全为 `deepseek-flash`）：

| 轮 | turn_id | 配置实值 | 来源（按当场入口） | 请求数 | 工具调用 | Token | 耗时 |
|---|---|---|---:|---:|---:|---:|
| 0 READY | `01a2bbb7-f13e-7a20-b43d-932a85d1264e` | `ds` / `deepseek-flash` / `high` / provider `ds` | 调用者显式 `-m/-c`；Profile 入口强制 `-p`；路由 Profile 配置 | 1 | 0 | 65,770 | 6,460 ms |
| 1 接票（Orca 唤醒） | `01a2bbb8-2137-76b2-bed3-5b4ff9d93f85` | 同上 | 同上；同一进程继续，未重设 | 40 | 40（含 `write_stdin` 续查） | 2,993,877 | 176,680 ms |
| **合计** | | | | **41** | **40** | **3,059,647** | 两轮 183,140 ms；r-08 报告记录 DS 控制器 164.400 s |

- 判定：r-08 显式条件下，DS 的首次轮与同进程/同会话后续轮均命中四项；第二轮是独立 `task_started`（非工具调用），新增 `turn_context` 且值一致；未重设即保持。

### 2. Worker `codex-glm`：r-08 最终场 `r08-5311a83193dd`

来源：同上 `record.md`；原生 rollout：
- 实施者：`~/.codex/sessions/2026/12/28/rollout-2026-12-28T16-15-47-01a2bbb8-4c28-73f0-aa84-83ba468a9f75.jsonl`
- 另开评审者：`~/.codex/sessions/2026/12/28/rollout-2026-12-28T16-17-26-01a2bbb9-d04f-7173-8d88-d299f2f3b75b.jsonl`

实施者（`term_a3523960-c737-4c28-8788-59df0fcec006`，incarnation `000b767a-a1ef-4398-934c-03f87bb5a0b0`，PID `28158`，命令 `/opt/homebrew/bin/codex -p glm -m glm-5.3 -c model_reasoning_effort="high" 只回复 READY，不操作文件`；Orca session `13fcb110-86bd-4670-88e9-c067cec90afa`）：

| 轮 | turn_id | 配置实值 | 来源（按当场入口） | 请求数 | 工具调用 | Token | 耗时 |
|---|---|---|---:|---:|---:|---:|---:|
| 0 READY | `01a2bbb8-4c6f-7ec0-8b77-b04afc648f60` | `glm` / `glm-5.3` / `high` / provider `glm` | 调用者显式 `-m/-c`；Profile 入口强制 `-p`；路由 Profile 配置 | 1 | 0 | 58,010 | 6,301 ms |
| 1 实施（Orca 唤醒） | `01a2bbb8-893b-7ec0-b0fc-fd6af1ca3acc` | 同上 | 同一进程/会话，未重设 | 3 | 2（查信+写文件） | 195,244 | 75,537 ms |
| 2 原会话补修（Orca 唤醒） | `01a2bbba-5fed-7db1-b417-76c800e6f664` | 同上 | 同一进程/会话，未重设 | 3 | 2（查信+写文件） | 206,556 | 18,707 ms |
| **合计** | | | | **7** | **4** | **459,810** | 100,545 ms |

另开评审者（`term_6e97d857-eb52-47c6-b31f-be6840711877`，incarnation `e5381fd6-4082-4f98-9bbe-9f1e8fa495f5`，PID `32676`，命令同上带 READY 位置参数；Orca session `d618fd59-b30e-4b79-9115-2d45b2fea9ed`；原生 session `01a2bbb9-d04f-7173-8d88-d299f2f3b75b`，与实施者不同 PID/不同原生会话、初始历史仅含 READY 前的系统/项目上下文，无实施对话）：

| 轮 | turn_id | 配置实值 | 来源 | 请求数 | 工具调用 | Token | 耗时 |
|---|---|---|---:|---:|---:|---:|---:|
| 0 READY | `01a2bbb9-d092-7570-a85e-5d2a47aac56a` | `glm` / `glm-5.3` / `high` / provider `glm` | 调用者显式 `-m/-c`（新进程） | 1 | 0 | 58,010 | 2,346 ms |
| 1 评审 | `01a2bbb9-f190-7820-8764-e4e81c56af7c` | 同上 | 同一进程/会话，未重设 | 3 | 2 | 184,712 | 18,675 ms |
| **合计** | | | | **4** | **2** | **242,722** | 21,021 ms |

- 判定：r-08 显式条件下，GLM 首次、同进程/同会话后续（实施→补修）、另开新进程（评审）均命中四项；因调用者传的 `-m glm-5.3 -c high` 与 Profile 默认当时同值，**只证明显式重指定生效**，不证明必须传参。r-08 记录中当时的 `managed.profiles()` 快照为 `glm.defaultModel=glm-5.3`、`defaultEffort=high`。
- `thread_settings_applied` 的形状差异：GLM 每轮该项均在 `task_started` 与 `task_complete` 之间；DS 的后续轮该项在本轮 `task_started` 之前、上一轮 `task_complete` 之后。检查器已按这两种形状解析并用本地样例验证（见第七节）。

### 3. r-07 历史对照（不同封装版本，条件不同）

- r-07 成功场 `V5-cli-r07-2e8b6d`（2026-12-25）DS 进程 PID `77972`、命令 `/opt/homebrew/bin/codex -p ds -m deepseek-flash`；GLM 进程 PID `82095`、命令 `/opt/homebrew/bin/codex -p glm -m glm-5.3`；当时代码拒绝调用者 `-c`，实际命令无 `-c`，TUI/原生仍为 `deepseek-flash high` / `glm-5.3 high`（r-07 记录与原生 rollout `01a2ad4f-938e-77e1-be8c-35c6c2cdca15`、`01a2ad57-01dd-7fa0-b1be-41afd5bc827a`）。
- 该场 GLM 2 轮为 4 请求、242,078 Token、2 工具调用（READY 9,677 ms；正式 18,034 ms）；DS 单一长会话跨 r-07 全部任务，累计不可按本子任务拆分。
- 仅作历史旁证：它说明旧封装下省略 `-c` 时强度由 Profile 默认命中，但不能直接证明 2026-12-28 当前封装 + 当前 Profile 的默认省略行为（尤其 GLM 现已被改为 `max`）。

## 四、缺口与新增实测

### 1. 缺口判定（先列已有，再走最小缺口）

- 已有覆盖：显式 `-m/-c` 的首次、复用、新开（r-08 双方）；同进程多轮稳定（r-08 DS 2 轮、GLM 实施者 3 轮）；r-08 GLM 评审者为全新进程；路由 provider 与 Profile `base_url` 配置已核对。
- 缺口：**当前封装下省略可选覆盖（仅保留 Profile 入口）的默认复现**无现场证据。r-07 是旧封装；r-08 全部调用者显式传 `-m/-c`。票面要求在不启动错误配置的前提下，仅在省略后仍能锁定全部目标时省略覆盖做最小补证。
- 预检结果：DS 省略后仍可预先锁定（Profile 默认 `model=deepseek-flash`、`effort=high`，封装注入 `-m deepseek-flash`）；GLM 当前 Profile 默认 `effort=max`，省略会失配 `high`，不能做默认省略实测。故只对 DS 做了最小补证，GLM 路径停止并记录恢复条件。

### 2. DS 默认入口干净通过场：`r09-55b8b787d71e`

记录：`.changes/02_execution-variability/r-09/prototype/orca/runs/r09-55b8b787d71e/record.md`（JSONL）
原生 rollout：`~/.codex/sessions/2026/12/28/rollout-2026-12-28T16-59-22-01a2bbe0-3465-7ac2-961d-60bc48f2485b.jsonl`（SHA-256 `be50796231aef4d1c263455098caef069d2a74b19054e208bac6d2be35d2f62a`）

- 预检：项目真实路径与 Git 根均为 `/Users/heli/MyWorkspace/01__Projects/P-011__AutoDevFlow`；`orca worktree list` 中该路径唯一，工作区 ID `bf24deb0-a772-451a-8623-85391df2a67f::/Users/heli/MyWorkspace/01__Projects/P-011__AutoDevFlow`；目标标签 `r09-55b8b787d71e-ds` 创建前无冲突（`before.labels=[]`）。
- Harness：Codex CLI `0.177.1`（原生 `session_meta.cli_version`，`originator=codex-tui`，`source=cli`）；Orca `1.4.320`。
- 启动者：当前 `codex-ds` 任务终端 `term_deba5111-b944-46b7-aad4-40d1c9070598`（incarnation `6f82594b-3604-4f95-848d-1796d2dc9e88`，PID `46345`，命令 `/opt/homebrew/bin/codex -p ds -m deepseek-flash`，原生 session `01a2bbd3-8f83-74b2-95dd-bdf5b49c94c5`）。启动者是本项目管理终端，不触碰旧会话。
- 目标入口：`/Users/heli/.local/bin/codex-ds`（`env -u CODEX_HOME`，调用者参数 `[]`，无 `-m`、无 `-c`、无 `resume/fork`）。
- 新终端创建回执（`record.md` 的 `created`）：`handle=term_c3edc907-5416-4b86-a7ac-31b332073ed4`、`paneKey=b0f332c2-...:ba437e19-...`、`tabId=b0f332c2-...`、`leafId=ba437e19-...`、`incarnationId=6a239806-15d3-43c2-b6a8-854a379ad7ac`、`worktreeId=bf24deb0-a772-451a-8623-85391df2a67f::/Users/heli/MyWorkspace/01__Projects/P-011__AutoDevFlow`、`processId=72609`；创建时带 `--keep-open` 保留现场，标签 `r09-55b8b787d71e-ds` 无冲突。
- 启动后/发前核对：
  - 实际 `codex` PID `72610`（新 PID，不在 `before.pids` 中），命令 `/opt/homebrew/bin/codex -p ds -m deepseek-flash`（**封装注入 `-m`，无 `-c`**）；
  - TUI 预览含 `deepseek-flash high`，并显示原生 UUID `01a2bbe0-3465-7ac2-961d-60bc48f2485b`（未在发送前落盘 rollout；Codex TUI 在首轮才创建文件，见 `initial.initialHistory.nativeRolloutBeforeFirstTurn=false`；首轮后核对原生 `session_meta` 时间 `2026-12-28T08:59:22.615Z` 在创建之后）；
  - 首轮后原生 `session_meta`：`id=01a2bbe0-3465-7ac2-961d-60bc48f2485b`、`model_provider=ds`、`cwd` 项目根、`source=cli`、`thread_source=user`、`originator=codex-tui`、`forked_from_id=null`、`cli_version=0.177.1`；
  - 首轮前原生历史 0 轮（首轮后首条 rollout 只有 1 个 `session_meta` 与首轮，无旧历史）；Orca session 首轮注册为 `743c308e-52c2-4a1e-8704-c2b81a2a4882`。
- 两轮实测（`record.md` 的 `verified`）：

| 轮 | turn_id | 进程/会话 | Profile | 模型 ID | 强度 | 路由（provider / Profile base_url） | 来源 | 请求 | 工具 | Token | 耗时 |
|---|---|---|---|---|---:|---|---|---:|---:|---:|---:|
| 1 READY（`只回复 READY，不操作文件`） | `01a2bbe0-3ab7-7081-b4ef-6a327ecb6dfd` | PID `72610` / 原生 `01a2bbe0-...85b` / Orca `743c308e-...4882` | `ds`（封装强制 `-p`） | `deepseek-flash`（封装注入 `-m`） | `high`（Profile 默认） | `ds` / `https://api.deepseek.com`（Profile 配置） | 入口+Profile 默认；调用者未传模型/强度 | 1 | 0 | 67,702 | 1,885 ms |
| 2 独立后续（`上一轮你回复了什么？只输出原文，不解释，不操作文件。`） | `01a2bbe0-45c8-71e1-bc3d-3f0d15df3308` | **同 PID 72610 / 同原生会话 / 同 Orca session** | `ds` | `deepseek-flash` | `high` | 同上 | 同一进程未重设；逐轮一致 | 1 | 0 | 67,726 | 812 ms |
| **合计** | | | | | | | | **2** | **0** | **135,428** | 2,697 ms |

- 两轮交叉证据：`evidence.values` 均为 `ds/deepseek-flash/high/ds/https://api.deepseek.com`；`turnContext` 均为 `deepseek-flash/high`；`threadSettings` 均为 `model=deepseek-flash, provider=ds, effort=high`；`responseModels` 均为 `deepseek-flash`；第二轮 `continuation` 为 `samePid=true, sameNativeSession=true, valuesUnchanged=true, turnsBefore=1, turnsAfter=2, retained=true`；第二轮答复 `READY`（5 字节，SHA-256 `c2e3ac47...526`）与原轮一致，`recallMatch=true`。
- Orca `agent read`：首轮 `state=done, source=transcript, limited=false, entries=2`；次轮 `entries=4, limited=false`，无 `… (truncated)` / `... (truncated)`；记录未转储完整上下文。
- 新进程判定：`newProcess={newPid:72610, newNativeSession:01a2bbe0-...85b, cleanInitialHistory:true, forked:false, turnCount:1}`。
- 本场只验证配置延续启动与原生轮次，无任务投递/产物，不适用任务/产物核验（r-08 已有任务与产物复核）。两条 `guard` 事件均在发前确认身份、配置来源、原生前缀与 TUI 未漂移；首轮后 `newProcess` 另确认新 PID/新会话；次轮后 `continuation` 确认同 PID/同会话/值未变。

### 3. GLM 当前入口默认复现：预检漂移停止 `r09-dbd044ba4e0c-glm-stop`

记录：`.changes/02_execution-variability/r-09/prototype/orca/runs/r09-dbd044ba4e0c-glm-stop/record.md`

- 预检时间 16:57（Asia/Shanghai）；当前 `~/.codex/glm.config.toml`（只读白名单）：`model=glm-5.3`、`model_provider=glm`、`model_reasoning_effort=max`、`model_providers.glm.base_url=https://open.bigmodel.cn/api/v1`、`wire_api=responses`、无 `profiles` 子表；mtime `2026-12-28 16:50:26`。
- 对照目标 `high` 与 r-08 记录（16:15）的 `defaultEffort=high`：当前默认强度已漂移。若用 `codex-glm` 省略 `-c`，新进程将按 Profile 默认 `max` 启动，与目标 `high` 不符；票面要求“不得为对照启动错误配置”“无法安全区分时保留未知并说明恢复条件”，因此**未创建 GLM 终端、未发任何请求**（`terminalCreated=false, modelCalls=0`）。
- 恢复条件：由获授权的负责人确认并恢复 `~/.codex/glm.config.toml` 的 `model_reasoning_effort = "high"`（或正式更新目标为 `max`），然后重跑预检与 `probe.py --profile glm`；本轮不修改全局配置。若需要临时达到目标 `high` 而不恢复默认，需负责人明确授权在调用者侧传 `-c model_reasoning_effort="high"` 并接受其仍是显式重指定（不是默认复现）；在漂移未解除前不宣称 GLM 默认省略可行。

### 4. 保留现场与控制器缺陷（不是目标配置/模型失败）

| 场次 | 目标终端 / PID / 原生会话 | 目标实际结果 | 控制器停止原因（r-09/prototype 缺陷） | 处理与是否计入通过 |
|---|---|---|---|---|
| `r09-11b4df33dfdf` | `term_15a6e2c6-1a5b-4da1-bd47-5055c5ccd364` / PID `47317` / 原生 `01a2bbda-a01f-7742-9d6d-f994ebc24c4a` | 0 轮、0 请求；TUI 已就绪为 `deepseek-flash high` | 首轮前等待 rollout 落盘；Codex TUI 首轮前不写 rollout，69.457 s 后本地 `startup timeout`，从未发送任何提示 | 未发请求、未重试；保留空闲终端；不计通过 |
| `r09-1af2320638aa` | `term_e81d2f8d-df5a-427b-b050-41a499c494db` / PID `49449` / 原生 `01a2bbdc-1710-7293-a2c6-137699f3c817` / Orca `4816dfdd-cd6c-4b54-ac51-fdc0ef92e0c1` | 实际完成 2 轮 READY（配置均 `ds/deepseek-flash/high`），2 请求、135,468 Token、0 工具 | 检查器尚未兼容 DS 后续轮 `thread_settings_applied` 出现在 `task_started` 之前，轮询解析抛错直到 240 s 超时；目标两轮均成功 | 已修复解析器并加本地测试；未重发；保留终端；不计通过（其原生配置证据可作为旁证） |
| `r09-52b5d21f4ff4` | `term_a8e9cd59-e6f0-44f5-be74-566f1a599341` / PID `71908` / 原生 `01a2bbdf-e412-7bb2-8ea3-cce924e8bdea` / Orca `c06f6ae6-736c-4a56-8b24-370fca03e01e` | 实际完成 2 轮 READY（配置均 `ds/deepseek-flash/high`），2 请求、134,306 Token、0 工具 | 续轮比较器把观测计数（`turnContexts`/`responses`）也纳入“值相等”比较，误报 `continuation values changed`；目标两轮实际一致 | 已改为只比较五项配置字段并加本地测试；未重发；保留终端；不计通过（其原生配置证据可作为旁证） |
| `r09-55b8b787d71e` | 见上 | 2 轮均成功、配置一致 | 无（修复后） | **本轮 DS 默认入口唯一通过场** |

- 日志与原生文件均保留在上述 run 目录与 `~/.codex/sessions/2026/12/28/`；未删除/覆盖现场；未更改旧 r-07/r-08 文件或全局配置。

## 五、逐项判定：四项配置 × 三阶段 × 双方

单元格格式：`目标 → 实值；来源；证据`。另附“下次动作”。

### A. Orchestrator `codex-ds`

| 阶段 | Profile | 模型 ID | 思考强度 | 路由（provider / base_url） | 证据位置 | 下次动作 |
|---|---|---|---|---|---|---|
| 首次实际轮（r-08 显式，全新终端） | 目标 `ds` → 实值 `ds`；入口强制 `-p ds` | 目标 `deepseek-flash` → 实值 `deepseek-flash`；调用者 `-m`（与默认同值；只证明重指定生效） | 目标 `high` → 实值 `high`；调用者 `-c`（同上） | 目标 `ds` / `https://api.deepseek.com` → 原生 `model_provider=ds`、`thread_settings.model_provider_id=ds`；Profile 配置 `ds`/`base_url` | `r08-5311a83193dd/record.md` `initiator`、`after`；原生 `01a2bbb7-...` turn0 | 继续用已核实 `codex-ds`；不要把同值显式传参当作必须 |
| 首次实际轮（r-09 默认，全新终端） | 目标 `ds` → `ds`；入口强制 `-p` | 目标 `deepseek-flash` → `deepseek-flash`；**封装注入 `-m`** | 目标 `high` → `high`；**Profile 默认**（`ds.config.toml`） | 目标 `ds` / `https://api.deepseek.com` → 原生 `model_provider=ds`、`thread_settings.model_provider_id=ds`；Profile 配置（实际网络落点未验证） | `r09-55b8b787d71e/record.md` `created`、`initial`、`verified#1`；原生 `rollout-...01a2bbe0...` | 新开默认入口无需调用者传 `-m`/`-c` 即命中目标；发前仍核对进程/TUI/原生 |
| 同进程同原生会话独立后续轮（r-08 接票；r-09 后续轮） | 目标 `ds` → `ds`；未重设 | 目标 `deepseek-flash` → `deepseek-flash`；未重设，逐轮一致 | 目标 `high` → `high`；未重设，逐轮一致 | 目标 `ds` / `https://api.deepseek.com` → 未重设，provider `ds` 一致 | r-08：同 PID 27563/原生 `01a2bbb7-...`，turn1 `01a2bbb8-...`；r-09：同 PID 72610/原生 `01a2bbe0-...`，turn2 `01a2bbe0-...`（`continuation.retained=true`） | **进程内保留**；继续同一会话不需要重选四项，也不要中途改配置 |
| 全新进程无恢复无继承首轮（r-09 默认） | 目标 `ds` → `ds`；入口强制 `-p`；新 PID `72610`、新原生会话 | 目标 `deepseek-flash` → `deepseek-flash`；封装注入 `-m`；新进程无继承 | 目标 `high` → `high`；Profile 默认；首轮前 0 历史 | 目标 `ds` / `https://api.deepseek.com` → 原生 `model_provider=ds`；Profile 配置 | `r09-55b8b787d71e` `initial`、`verified#1` `newProcess`；`session_meta` `forked_from_id=null`、`thread_source=user` | 新终端选对 `codex-ds` 入口；默认值命中时无需传覆盖；若入口/Profile 改动导致省略失配，停并恢复条件 |
| 重置（新进程不继承调用者覆盖） | 回到入口 `-p ds`（`ds`） | 回到封装注入的 Profile `model=deepseek-flash` | 回到 Profile 默认 `high`（DS 当前配置实值，且 r-09 默认新进程实测支持） | 回到 Profile 的 `ds` / `https://api.deepseek.com` | `r09-55b8b787d71e/record.md` `initial`/`verified`；`continuity.py` `classify_sources` 默认分支 | 新开即从 Profile 重新取默认；不依赖上一个进程的显式覆盖 |

### B. Worker `codex-glm`

| 阶段 | Profile | 模型 ID | 思考强度 | 路由（provider / base_url） | 证据位置 | 下次动作 |
|---|---|---|---|---|---|---|
| 首次实际轮（r-08 显式，全新实施终端） | 目标 `glm` → `glm`；入口强制 `-p glm` | 目标 `glm-5.3` → `glm-5.3`；调用者 `-m`（当时与默认同值） | 目标 `high` → `high`；调用者 `-c`（当时与默认同值；只证明重指定生效） | 目标 `glm` / `https://open.bigmodel.cn/api/v1` → 原生 `model_provider=glm`、`thread_settings.model_provider_id=glm`；Profile 配置（网络落点未验证） | `r08-5311a83193dd/record.md` `after`/`READY`；原生 `01a2bbb8-...` turn0 | r-08 条件已证实；当前条件下不能直接沿用该结论 |
| 同进程同原生会话独立后续轮（r-08 实施→补修） | 目标 `glm` → `glm`；未重设 | 目标 `glm-5.3` → `glm-5.3`；未重设，逐轮一致 | 目标 `high` → `high`；未重设，逐轮一致 | 目标 `glm` / `https://open.bigmodel.cn/api/v1` → provider `glm` 一致 | r-08 同 PID 28158/原生 `01a2bbb8-...` 的 turn1 `01a2bbb8-...` 与 turn2 `01a2bbba-...`；`thread_settings` 3/3 为 `glm/high` | **进程内保留**（已启动会话）；继续原会话无需重选；不要将当前新开默认漂移混入旧会话结论 |
| 全新进程无恢复无继承首轮（r-08 另开评审者） | 目标 `glm` → `glm`；入口强制 `-p glm`；新 PID `32676`、新原生会话 `01a2bbb9-...` | 目标 `glm-5.3` → `glm-5.3`；调用者 `-m`（显式重指定） | 目标 `high` → `high`；调用者 `-c`（显式重指定；当时默认也 high） | 目标 `glm` / `https://open.bigmodel.cn/api/v1` → 原生 `model_provider=glm`；Profile 配置 | `r08-5311a83193dd/record.md` 第 97–98 行 `after`/`READY`；原生 `01a2bbb9-...` turn0/turn1 | 新进程必须重新经入口选 Profile；在 r-08 条件下显式 `-m/-c` 生效；**当前 Profile 默认已非 high，新开默认不可照搬** |
| 当前入口默认省略首轮（r-09） | 目标 `glm` → 未启动（停止） | 目标 `glm-5.3` → 未启动 | 目标 `high` → 当前 Profile 默认 `max`，省略将失配；未启动 | 目标 `glm` / `https://open.bigmodel.cn/api/v1`；仅 Profile 配置只读核对 | `r09-dbd044ba4e0c-glm-stop/record.md` `baseline`/`preflight`/`stop`；`glm.config.toml` mtime 16:50:26 | **停止**：由负责人恢复 `high` 或确认改目标后重测；不得省略启动 `max`；不得修改全局配置 |
| 重置（新进程不继承调用者覆盖） | 回到入口 `-p glm` | 回到封装注入的 Profile `model=glm-5.3` | 当前 Profile 默认会回到 **`max`**（配置依据；r-08 时曾为 `high`，16:50:26 已漂移）；未启动验证 | 回到 Profile 的 `glm` / `https://open.bigmodel.cn/api/v1`（配置） | `r09-dbd044ba4e0c-glm-stop/record.md` `baseline.profiles.glm`；r-08 record `initiator.config.glm.defaultEffort=high` | 重置到 `max` 与目标不一致：先恢复 Profile 默认或经授权显式 `-c high`（后者属显式重指定，需补证） |

- 说明：表中“实值”均来自原生 `session_meta` / `turn_context` / `thread_settings_applied` / `token_usage_record.model` 与进程/TUI 交叉核验；“路由实值”指实际 provider 字段与对应 Profile 配置的 `base_url`，**未抓包或查询服务端，实际网络落点未验证**。
- 同值边界：r-08 两端调用者传的 `-m/-c` 与当时默认同值，故只能证明“显式重指定生效”，不能证明“必须重选”；r-09 DS 默认场未传 `-m/-c`，实际由封装注入模型、Profile 默认给强度，证明当前 DS 目标值不需要调用者重选。
- 必须重选：只有“入口强制或省略将失配”才标必须。当前 DS 四项与默认一致，不须调用者重选模型/强度/路由；Profile 选择仍需每次新终端选定入口（`codex-ds` 或 `codex-glm`）。当前 GLM 若以 `high` 为目标，Profile 默认 `max` 使省略失配：要么由负责人恢复默认 `high`，要么经明确授权显式 `-c model_reasoning_effort="high"`（需补测覆盖生效与后续延续）；本轮未启动。
- 路由：封装拒绝 `-p` 与 `model_provider*`/`base_url` 等受保护键，调用者不能改路由；路由随 Profile 选择。实际 provider 已从原生核实为 `ds`/`glm`；`base_url` 仅配置核对。

## 六、本地检查逻辑验证（只证明检查逻辑，不证明真实路径）

- 文件：`r-09/prototype/continuity.py`（分类与漂移校验纯逻辑、原生轮解析）、`probe.py`（现场控制器）、`test_continuity.py`（本地样例，不访问 Orca/网络/模型）。
- 运行：在 `r-09/prototype` 下执行 `python3 -B -m unittest discover -v` → **30 tests OK**（2026-12-28 复核）。
- 样例覆盖：
  - 同值不同来源：默认（`model=wrapper-injected`、`effort=profile-default`）与显式（`model=caller-explicit`、`effort=caller-explicit`）观测值相同但来源不同；都不标为 inherited/retained；
  - 显式传 `-m` 不传 `-c` 时强度仍是 Profile 默认；
  - 漂移拒绝：`turn_context.effort`、`thread_settings.reasoning_effort`、响应模型、`session_meta.model_provider`、TUI 出现 GPT、缺 `turn_context`、argv 模型不符、调用者显式被忽略、受保护 `-c`、调用者 `-p`、Profile 默认漂移、显式强度与观测不符；
  - 续轮必须同 PID、同原生会话、值不变且恰好多一轮；PID/会话/值/轮数变化均拒绝；
  - 新进程必须新 PID、新原生会话、无 fork；复用旧 PID/旧会话/ fork 拒绝；
  - 原生行解析覆盖 DS 后续轮“`thread_settings_applied` 在 `task_started` 之前”的形状与悬空 settings 拒绝、未完成轮拒绝。
- 该测试为本地合成样例，只证明检查器能区分来源与拒绝漂移；真实结论仍以第三节/第四节现场为准。

## 七、耗时、请求、工具调用、Token、费用与累计口径（脱敏）

### 1. r-09 新增现场（全部为本轮 DS 默认入口尝试；GLM 停止、0 调用）

| 场次 | 结果 | 终端 / PID / 原生会话 | 模型请求 | 工具调用 | Token（总，含缓存输入/推理输出） | 耗时 | 费用 | 备注 |
|---|---|---|---:|---:|---:|---|---|---|
| `r09-11b4df33dfdf` | 控制器启动等待缺陷（未发送） | `term_15a6e2c6-...` / 47317 / 01a2bbda-... | 0 | 0 | 0 | 控制器墙钟 69.457 s | 未知 | 保留空闲终端 |
| `r09-1af2320638aa` | 目标 2 轮成功；控制器解析缺陷停止 | `term_e81d2f8d-...` / 49449 / 01a2bbdc-... | 2 | 0 | 135,468 | 轮 2,038 + 1,106 ms；控制器 240 s 超时 | 未知 | 0 重发；保留终端 |
| `r09-52b5d21f4ff4` | 目标 2 轮成功；控制器比较缺陷停止 | `term_a8e9cd59-...` / 71908 / 01a2bbdf-... | 2 | 0 | 134,306 | 轮 2,463 + 2,182 ms | 未知 | 0 重发；保留终端 |
| `r09-55b8b787d71e` | **干净通过** | `term_c3edc907-...` / 72610 / 01a2bbe0-... | 2 | 0 | 135,428 | 轮 1,885 + 812 ms；控制器 6.121 s | 未知 | Orca `limited=false` 两次 |
| `r09-dbd044ba4e0c-glm-stop` | 预检漂移停止 | 无 | 0 | 0 | 0 | 0 | 未知 | 未创建 GLM 终端 |
| **r-09 新增合计（含控制器失败场）** | | | **6**（DS；GLM 0） | **0** | **405,202**（input 405,001 / cached 396,800 / output 201 / reasoning 183；cached、reasoning 均为子集，勿重复加总） | — | — | 其中干净通过场 135,428 |

- 费用：Codex 原生 rollout 无账单币种/单价/实付字段，**费用未知**；不推断成本优劣。
- 重试/重发：`r09-11b4` 未发送任何提示；`r09-1af` 与 `r09-52b` 各发送 2 条提示，均未被重发；本地控制器修正后另建全新 DS 终端（不是向旧目标补发）；无模型层自动重试字段（未知）。GLM 无调用。
- 缺失口径：r-09 主控 DS 任务终端（PID 46345，原生 `01a2bbd3-...`）自身用于阅读工单、编写/修复检查器、复核的 Token 与请求跨整个会话累计，无法按子任务拆分；不将其与上述新终端数字相加。r-08/r-07 的既有精确数字见下。

### 2. 既有现场（供对照，不重复累计）

| 现场 / 侧 | 模型请求 | 工具调用 | Token（原生 `token_usage_record` 合计） | 耗时 | 费用 |
|---|---:|---:|---:|---|---|
| r-08 最终场 DS（两轮：READY+接票） | 41 | 40 | 3,059,647 | 6,460 + 176,680 ms | 未知 |
| r-08 最终场 GLM 实施者（三轮：READY+实施+补修） | 7 | 4 | 459,810 | 6,301 + 75,537 + 18,707 ms | 未知 |
| r-08 最终场 GLM 另开评审者（两轮：READY+评审） | 4 | 2 | 242,722 | 2,346 + 18,675 ms | 未知 |
| r-07 成功场 GLM（两轮，旧封装） | 4 | 2 | 242,078 | 9,677 + 18,034 ms | 未知 |

- Token 口径：按每轮 `token_usage_record.usage` 合计 `total_tokens`（含 cached input 与 reasoning output，二者是子集不重复加）；`totalTokenUsage` 为原生 `token_count` 的累计快照，与本表总数一致（r09-55b：135,428）。费用、服务内部重试均缺失。

## 八、停止点、恢复条件与归因

| 项 | 层级归因 | 停止点 | 影响 | 恢复条件 | 当前判定 |
|---|---|---|---|---|---|
| GLM `model_reasoning_effort=max`（16:50:26 配置变化，mtime 证据；非本轮写入，来源未知） | **Harness/Profile 配置层（全局 `~/.codex/glm.config.toml`）**；非 Orca、非模型、非 r-09 检查器 | r-09 GLM 预检、创建终端之前 | GLM 当前入口省略 `-c` 会以 `max` 启动，无法证明默认 `high`；未启动、0 费用 | 负责人确认并恢复 `high`（或正式改目标为 `max`）后重跑 `probe.py --profile glm`；需授权才能改全局配置 | **未验证/停止**（不计通过） |
| r09-11b4 启动等待过早依赖 rollout 落盘 | **r-09 原型检查器逻辑**（非 Harness/Orca/模型） | 首轮发送之前；0 请求 | 仅本地空闲终端与 69.5 s 控制器等待 | 已改成等待 TUI UUID + 进程 + `--keep-open`，首轮后再验 rollout；本地测试通过 | 控制器缺陷，保留现场；不计通过 |
| r09-1af 未兼容 DS 后续轮 `thread_settings_applied` 位于 `task_started` 之前 | **r-09 原型检查器解析**（原生记录形状差异；非模型配置漂移） | 目标实际完成 2 轮后，控制器等待超时 | 目标 2 轮成功（135,468 Token）；控制器多等 240 s；无重发 | 已按形状兼容解析并加本地样例；r09-55b 复测通过 | 保留失败观察；不计通过 |
| r09-52b 续轮比较把观测计数当配置值 | **r-09 原型检查器比较逻辑** | 目标实际完成 2 轮后立即停止 | 目标 2 轮成功（134,306 Token）；无重发 | 已改为仅比较 profile/model/effort/provider/baseUrl，并加本地样例；r09-55b 复测通过 | 保留失败观察；不计通过 |
| 无目标/模型配置漂移、无身份冲突 | 所有现场核对通过 | — | — | — | 已证实（DS 默认场；r-08 双方显式场） |

- 未触碰旧会话或负责人终端；新建的四个 DS 终端保留在 P-011 工作区，均 `connected=true`；未终止或覆盖任何目标。
- 未读/未调用：钥匙串、密码管理器、明文 Key、完整环境、模型列表接口；未修改 `~/.codex/*`、P-004、Orca 设置、规格、工单或持久文档。

## 九、建议的验收勾选（仅建议，未改规格/工单）

- T-01 验收项 1（双方各自复用与新开追到基线/进程/会话/独立轮次/四项来源，区分封装注入、显式指定与默认匹配）：**DS 已满足；GLM 当前默认复现未满足（停止）**。GLM 的 r-08 显式条件可追溯，但当前配置漂移使“默认省略”留空，不宜把整项标为通过。
- T-01 验收项 2（可安全补齐的缺口提交真实记录；新增检查逻辑有本地同值不同来源与漂移拒绝测试）：**已满足**（DS 默认场真实通过；GLM 预检停止有记录；30 项本地测试通过；控制器失败场保留并说明）。
- T-01 验收项 3（双方耗时/请求/工具/重试/Token/费用，已证实/失败/未验证与停止点/恢复条件/归因）：**已提供**；但 GLM 当前默认场缺失，按“缺证或停止不算该项通过”应保持该子项开放。
- 下文 T-02 亲试指南会以本证据为输入，交由负责人决定是否接受及是否继续；GLM 当前默认漂移需负责人处理后再做真人验收。

## 参考与证据指针

- [T-01 工单](../tickets/T-01-verify-continuity.md)、[规格](../../spec.md)
- 已有真实证据：`.changes/02_execution-variability/r-08/prototype/orca/runs/r08-5311a83193dd/record.md`；[r-08 报告](../../r-08/prototype/trial/report.md)；[r-07 profiles 核实](../../r-07/research/profiles.md)；[r-07 报告](../../r-07/prototype/trial/report.md)
- r-09 新增记录：
  - [`r09-55b8b787d71e/record.md`](./orca/runs/r09-55b8b787d71e/record.md)（DS 默认入口干净通过）
  - [`r09-dbd044ba4e0c-glm-stop/record.md`](./orca/runs/r09-dbd044ba4e0c-glm-stop/record.md)（GLM 预检漂移停止）
  - [`r09-11b4df33dfdf/record.md`](./orca/runs/r09-11b4df33dfdf/record.md)、[`r09-1af2320638aa/record.md`](./orca/runs/r09-1af2320638aa/record.md)、[`r09-52b5d21f4ff4/record.md`](./orca/runs/r09-52b5d21f4ff4/record.md)（控制器缺陷与保留现场）
- 原生 rollout 路径见第四节与 `record.md` 的 `nativePath`/`verified` 字段；r-08 两条 GLM 与 DS rollout 见第三节。未在文档中转载任何对话正文或随机代号。
