# r-09 T-03 证据：自动纠正思考强度与配置延续补修

> 日期：2026-12-28（Asia/Shanghai）
> 范围：本项目唯一 Orca 工作区 `bf24deb0-a772-451a-8623-85391df2a67f::/Users/heli/MyWorkspace/01__Projects/P-011__AutoDevFlow` 内的 V5 受管 Codex CLI：Orchestrator `codex-ds`（`ds`、`deepseek-flash`、`high`、`https://api.deepseek.com`）与 Worker `codex-glm`（`glm`、`glm-5.3`、`high`、`https://open.bigmodel.cn/api/v1`）。
> 边界：本任务只修改 `r-09/prototype/` 下的 `continuity.py`、`probe.py`、本地测试、`evidence.md`、`trial/report.md`，并新增 `orca/runs/<唯一场次>/record.md`。未改全局 `~/.codex/*` 配置、P-004 启动器、Orca、账户、权限、规格、工单、QA 或旧记录；未读钥匙串、密码管理器、明文 Key、完整环境或调用模型列表接口；未触碰旧会话或负责人终端；仅经 `env -u CODEX_HOME` 与 `~/.local/bin/codex-ds`/`codex-glm` 新建专属终端。

## 一、当前结论（已证实 / 失败 / 未验证）

| 侧 | 首次实际轮 | 同进程同原生会话后续轮 | 全新进程无恢复首轮 | T-03 当前判定 |
|---|---|---|---|---|
| Orchestrator `codex-ds` | r-08 显式条件**已证实**；r-09 默认入口 `r09-55b8b787d71e` **已证实** | r-08 接票轮 + r-09 同终端后续轮**已证实**（PID/原生会话不变、逐轮一致） | r-09 `r09-55b8b787d71e` **已证实**（新 PID、新原生会话、首轮前 0 历史、无 fork） | 默认 `high` 命中时省略覆盖；当前入口与证据仍通过 |
| Worker `codex-glm` | r-08 显式条件**已证实**；当前默认入口 `r09-93536d0059ba` **已证实**（新进程首轮 READY） | r-08 实施/补修**已证实**（显式条件）；r-09 `r09-93536d0059ba` 同终端后续轮**已证实** | r-08 另开评审者（显式条件）**已证实**；r-09 `r09-93536d0059ba` 新 PID/新原生会话**已证实** | 当前 Profile 默认 `high` 时省略覆盖并通过；历史停止场 `r09-dbd044ba4e0c-glm-stop`（记录 `max`）完整保留 |

**关键更新**：

1. 执行计划已统一服务于预检、启动、每轮核验与 JSONL 记录，分别保留 `rawDefaults`（原始 Profile 默认值）、`callerArgs`（调用者参数）、`plannedCallerArgs`/`expectedFinalArgs`（计划覆盖与封装最终 argv）及运行实值（进程 argv、TUI、`session_meta`、`turn_context`、`thread_settings`、响应模型）。
2. 默认强度命中目标时省略可选覆盖（**不生成虚假漂移记录**）；只有强度不同时自动为本次进程追加 `-c 'model_reasoning_effort="high"'`，保留其余设置，**禁止修改全局配置**，也**不得为对照启动错误配置**。
3. 启动后/发前若仅强度失配，先拦住该次发送；当前 Codex CLI 没有可验证的进程内改 effort 接口，因此确认无在途请求且旧尝试结束后，自动以正确 `-c` 参数另建独占场次并从首轮重验，保留原场，不重投、不换执行端。纠正后仍无效时零发送并保留现场。
4. 评审发现的身份、轮次与记录隔离缺陷已补修：发前/最终核对创建回执、终端实例、绑定 PID、Harness、原生 UUID 与 Orca 会话；拒绝终端实例换绑、插入对话/轮次、在途请求、同 UUID 多原生文件、不可读记录；普通运行与预检记录共用逐级 `O_NOFOLLOW` 安全写入路径，拒绝软链/越界/目录替换/覆盖。
5. 当前只读快照：`~/.codex/ds.config.toml` 与 `~/.codex/glm.config.toml` 的 `model_reasoning_effort` **均为 `high`**；GLM 文件 mtime 为 `2026-12-28 17:07:48`（Asia/Shanghai，变化来源未知，本任务未写入）。旧 GLM 停止场在 `16:50:26` 的快照为 `max`，该历史事实与记录保留。
6. Orca `1.4.320` 的 `terminal send` 回执实际返回 `send.accepted=true`、`prompt.stages=["input_accepted"]`、`provider="unsupported"`、`observation="unsupported"`（未提供 `turn_started` 或持久 provider 证明）。本任务不把它误报为失败，也不把 `accepted` 单独当成功；成功判定同时要求精确新增的原生轮次、完整提示/终答、Orca transcript 与 `limited=false`。该限制已写入记录与报告。

## 二、目标、入口与当前 Profile 快照（只读、非敏感）

| 侧 | 目标 Profile | 目标模型 | 目标强度 | 目标配置路由（provider / base_url） | 本地支持强度（catalog） | 当前 Profile 默认（白名单字段） |
|---|---|---|---|---|---|---|
| `codex-ds` | `ds` | `deepseek-flash` | `high` | `ds` / `https://api.deepseek.com`（`responses`） | `low`, `high`, `max` | `model=deepseek-flash`、`model_provider=ds`、`model_reasoning_effort=high`、唯一 provider `ds`、`base_url=https://api.deepseek.com`、`wire_api=responses`；**匹配目标** |
| `codex-glm` | `glm` | `glm-5.3` | `high` | `glm` / `https://open.bigmodel.cn/api/v1`（`responses`） | `low`, `high`, `max` | `model=glm-5.3`、`model_provider=glm`、`model_reasoning_effort=high`、唯一 provider `glm`、`base_url=https://open.bigmodel.cn/api/v1`、`wire_api=responses`；**匹配目标（当前快照）** |

- 受管启动器（只读核对）：P-004 提交 `0eeabbf7bf555654a9dc94ba1a673a70c000c885`；`cli/main.mjs` SHA-256 `1561501b...9c27`；`cli/args.mjs` SHA-256 `6cde1fb3...8527`；`~/.local/bin/codex-ds` 为普通可执行文件、SHA-256 `f7d2747b...2587d`；`codex-glm` SHA-256 `9915bfb9...1f223`。两项入口均被核实为 `#!/bin/sh` + `exec <node> <P-004>/cli/main.mjs <profile> "$@"`，非软链；完整哈希写入每场 `record.md` 的 `baseline.launcher`。
- 路由核对边界：`provider` 与 `base_url` 来自 Profile 配置及原生 `session_meta.model_provider` / `thread_settings.model_provider_id`；**未抓包、未查服务端，实际网络落点未验证**。不把配置路由等同于网络实际落点。

## 三、共享执行计划与自动纠正规则

- `continuity.build_execution_plan()` 生成唯一计划；`probe.preflight()`、`probe.Run` 启动、每轮 `guard`/`verified`、最终 `final_guard` 与记录都引用该计划。
- 计划字段分离：
  - `rawDefaults`：Profile 原始 `model`、`model_reasoning_effort`、`model_provider`、连接非敏感字段；
  - `callerArgs`：调用者原始参数（本任务执行路径为空 `[]`）；
  - `plannedCallerArgs` / `expectedFinalArgs`：自动纠正后的调用者参数及封装预期最终 argv；
  - `sources`：分别标明 `wrapper-forced`、`wrapper-injected`/`caller-explicit`、`profile-default`/`auto-override`、`profile-config`；
  - 运行实值：进程 argv、TUI、原生 `session_meta`/`turn_context`/`thread_settings`/`token_usage_record.model` 与 Orca transcript，由 `evaluate`/`verify_native_checkpoint` 交叉核验。
- 自动决策：
  1. 默认强度等于目标 → `plannedCallerArgs=[]`，`action=omit-optional-override`，来源 `profile-default`，**不产生 `defaultDifference`**；
  2. 默认强度与目标不同 → 仅为本次进程加 `-c 'model_reasoning_effort="high"'`，来源 `auto-override`，`defaultDifference` 如实记录 `default` 与 `target`，不写回 Profile 文件；
  3. 调用者显式 `-m/-c high` 且默认不同 → 保留显式参数，来源 `caller-explicit`，不再追加重复覆盖；默认不同本身不阻断；
  4. 调用者显式错误强度 → 替换该 `-c` 为规定的 `high`，保留其余参数；
  5. 入口、Profile、模型、路由、受保护配置、Catalog 支持或身份/结构异常 → 预检即阻断，不建终端；**强度差异不得掩盖错误路由**。
- 运行中：默认文件单独变动（mtime 或默认强度变化）时重新核实结构字段与实际进程/TUI/原生实值，不因时间戳或默认强度单独中断；结构化字段、Profile、模型、路由、Catalog 能力或未知行为变化则保留现场并停止。

## 四、既有真实证据的只读复核（T-03 重新核对）

复核未写入旧记录，仅读取 `r-08` 最终场 `r08-5311a83193dd`、`r-09` DS 默认场 `r09-55b8b787d71e` 的 record 与原生 rollout，并用当前 `continuity.py` 重新解析。

### 1. r-08 最终场 `r08-5311a83193dd`（显式覆盖条件）

| 对象 | 身份/进程 | 调用参数来源 | 原生轮次与配置实值 | 请求/工具/Token | 耗时 |
|---|---|---|---|---:|---:|
| DS 发起方 | `term_c6551d5f-...` / PID `27563` / 原生 `01a2bbb7-...` | 显式 `-m deepseek-flash -c model_reasoning_effort="high"`；Profile 当时默认 `high` | 2 轮；`ds/deepseek-flash/high`，`session_meta.model_provider=ds`，2 条 context/settings，响应模型均 `deepseek-flash` | 41 / 40（含 `write_stdin`）/ 3,059,647 | 6,460 + 176,680 ms |
| GLM 实施者 | `term_a3523960-...` / PID `28158` / 原生 `01a2bbb8-...` | 显式 `-m glm-5.3 -c model_reasoning_effort="high"`；Profile 当时默认 `high` | 3 轮；`glm/glm-5.3/high`，2 条 context/settings 均一致，响应模型均 `glm-5.3` | 7 / 4 / 459,810 | 6,301 + 75,537 + 18,707 ms |
| GLM 另开评审者 | `term_6e97d857-...` / PID `32676` / 原生 `01a2bbb9-...` | 显式 `-m glm-5.3 -c model_reasoning_effort="high"`；新 PID/新原生会话 | 2 轮；`glm/glm-5.3/high`，2 条 context/settings 一致 | 4 / 2 / 242,722 | 2,346 + 18,675 ms |

- 复核结果：三者的 `sources` 均为 `profile=wrapper-forced`、`model/effort=caller-explicit`、`route=profile-config`；r-08 当时记录的两侧默认强度均为 `high`（`initiator.config.*.defaultEffort`）。r-08 只能证明**显式重指定生效**，不能证明默认省略。

### 2. r-09 DS 默认场 `r09-55b8b787d71e`（默认省略）

- 记录：`orca/runs/r09-55b8b787d71e/record.md`；原生 rollout `~/.codex/sessions/2026/12/28/rollout-2026-12-28T16-59-22-01a2bbe0-3465-7ac2-961d-60bc48f2485b.jsonl`（SHA-256 `be507962...f62a`）。
- 身份：`handle=term_c3edc907-...`、PID `72610`、原生 `01a2bbe0-...`、Orca session `743c308e-...`；`created.command='exec env -u CODEX_HOME /Users/heli/.local/bin/codex-ds'`、`callerArgs=[]`；实际进程 `/opt/homebrew/bin/codex -p ds -m deepseek-flash`（无 `-c`）。
- 两轮：均 `ds/deepseek-flash/high`；`turnContext` 2/2、`threadSettings` 2/2、`responseModels` 2/2；`sources` 为 `profile-default`（effort）、`wrapper-injected`（model）；`continuation.retained=true`；2 请求、0 工具、135,428 Token（轮 1 67,702 / 轮 2 67,726），轮耗时 `1,885 + 812 ms`；Orca `limited=false`、entries 2→4、终答均 `READY`。
- 复核结论：当前 `continuity.py` 重新解析通过；默认 `high` 时省略可选覆盖，无虚假漂移。

### 3. 历史 GLM 停止场（保留，不追认）

- `orca/runs/r09-dbd044ba4e0c-glm-stop/record.md`：预检时 `glm.config.toml` 的 `model_reasoning_effort=max`、mtime `2026-12-28 16:50:26.797`（Asia/Shanghai）；当时停止条件将默认强度不同视为阻断，未创建终端、0 请求。该记录与判断历史**原样保留**，不追认；当前已由 T-03 新规则覆盖（默认不同应自动进程内覆盖，而非停止）。
- r-09 早先控制器失败场亦保留、不追认：`r09-11b4df33dfdf`（`term_15a6e2c6-...` / PID 47317 / 原生 `01a2bbda-...`，0 轮 0 请求，启动等待缺陷，空终端保留）；`r09-1af2320638aa`（`term_e81d2f8d-...` / PID 49449 / 原生 `01a2bbdc-...` / Orca `4816dfdd-...`，目标实际 2 轮 READY/high、2 请求、135,468 Token，控制器解析超时）；`r09-52b5d21f4ff4`（`term_a8e9cd59-...` / PID 71908 / 原生 `01a2bbdf-...` / Orca `c06f6ae6-...`，目标实际 2 轮 READY/high、2 请求、134,306 Token，控制器续轮比较缺陷）。

## 五、T-03 新现场（仅补受影响路径）

### 1. 预检记录 `r09-769789dc285f-preflight-glm`

- 记录：`orca/runs/r09-769789dc285f-preflight-glm/record.md`（`--preflight-record --profile glm`）。
- 结果：`preflight.result=ok`，`terminalCreated=false`，`modelCalls=0`，无 `stop` 事件。
- 计划：`rawDefaults.model_reasoning_effort=high`，`plannedCallerArgs=[]`，`expectedFinalArgs=['-p','glm','-m','glm-5.3']`，`sources.effort=profile-default`，`defaultDifference=null`，`action=omit-optional-override`。证明当前匹配时不会生成虚假 `max` 漂移记录。
- 同时核对了 `ds` 计划（当前默认 `high`，同样省略覆盖）与唯一工作区、发起者、入口及 Git 根。

### 2. 首次 T-03 真实尝试 `r09-9fe061809920`（控制器误停，保留不追认）

- 记录：`orca/runs/r09-9fe061809920/record.md`；终端 `term_79f3cf8f-...`、PID `82143`、原生 `01a2bc00-f4a3-7390-8f2c-4c223ed7b320`；Orca session `808a85ed-aef7-49fc-8b73-a0a0dd6b0958`。
- 实际启动：`exec env -u CODEX_HOME /Users/heli/.local/bin/codex-glm`，进程 `/opt/homebrew/bin/codex -p glm -m glm-5.3`（无 `-c`），TUI `glm-5.3 high`。
- 发生情况：发送 READY 后，旧检查器把 Orca 回执的 `provider="unsupported"`/`observation="unsupported"` 误判为不支持而停止（record 的 `stop` 为 `orca send provider receipt unsupported`）。只读复核原生 rollout 确认目标**实际完成 1 轮 READY**：`turn_context.effort=high`、`thread_settings` 为 `glm/glm/high`、响应模型 `glm-5.3`、0 工具、1 请求、59,836 Token、轮耗时 2,211 ms；Orca transcript `limited=false`、2 条、终答 `READY`。
- 处置：保留该终端与记录，不重发、不追认为通过；本任务随后修正回执校验（记录 `providerReceiptLimited=true`，不单独以 `provider=unsupported` 阻断，而由精确原生轮次与 Orca transcript 交叉证明）。本次失败是 **r-09 检查器对 Orca 回执字段过严**，不是目标配置/模型/Orca 失败。

### 3. GLM 当前默认入口成功场 `r09-93536d0059ba`

- 记录：`orca/runs/r09-93536d0059ba/record.md`；原生 rollout `~/.codex/sessions/2026/12/28/rollout-2026-12-28T17-35-34-01a2bc01-5732-7232-bc1f-c63a8d770962.jsonl`（SHA-256 `da8eb3f45419f7a4696e560dca914545813b85d8521657a9e2e584bdc04344c7`）。
- 工作区：唯一 `bf24deb0-a772-451a-8623-85391df2a67f::/Users/heli/MyWorkspace/01__Projects/P-011__AutoDevFlow`；标签 `r09-93536d0059ba-glm`；创建回执 `handle=term_73cbee5a-93d0-4aac-963f-4dcfaaffc60f`、`paneKey=a8584324-b758-4fc3-8214-74e0f6c0a1eb:414301e4-b980-4de0-9c0f-158eceed734e`、`incarnationId=f27cbf3d-ac58-4e5b-bf02-715075052edd`、`worktreeId` 匹配、`processId=82686`；Codex PID `82687`、`command=/opt/homebrew/bin/codex -p glm -m glm-5.3`（**无 `-c`**，模型由封装注入，强度来自 Profile 默认）、Harness `codex-tui`/CLI `0.177.1`、原生 UUID `01a2bc01-5732-7232-bc1f-c63a8d770962`、Orca session `d559ede0-3f53-44ca-9bef-a8dc08bc81e8`。
- 计划与来源：`rawDefaults.model_reasoning_effort=high`、`callerArgs=[]`、`plannedCallerArgs=[]`、`expectedFinalArgs=['-p','glm','-m','glm-5.3']`、`actualFinalArgs=['-p','glm','-m','glm-5.3']`、`sources={profile:wrapper-forced, model:wrapper-injected, effort:profile-default, route:profile-config}`、`defaultDifference=null`、`action=omit-optional-override`。未出现 `effort_drift`/`correction`，未生成虚假漂移记录。
- 两轮实测（原生 `turn_context`、`thread_settings_applied`、响应模型逐轮一致）：

| 轮 | turn_id | 配置实值 | 提示 / 终答 | 请求 | 工具 | Token（total） | 轮耗时 | Orca transcript |
|---|---|---|---|---:|---:|---:|---:|---|
| 1 READY | `01a2bc01-5d7d-7503-b6e5-bacf483e6088` | `glm / glm-5.3 / high / glm / https://open.bigmodel.cn/api/v1` | 完整 `只回复 READY，不操作文件` → `READY`（5 字节，SHA-256 `c2e3ac47...526`） | 1 | 0 | 59,836（in 59,834 / cached 59,648 / out 2 / reasoning 0） | 2,309 ms（TTFT 2,264） | `done`, `limited=false`, entries 2 |
| 2 独立回忆 | `01a2bc01-6d12-7e22-a51c-61fb5f43710a` | 同上；同 PID/原生会话/Orca session | 完整 `上一轮你回复了什么？只输出原文，不解释，不操作文件。` → `READY`；`recallMatch=true` | 1 | 0 | 59,891（in 59,857 / cached 59,648 / out 34 / reasoning 32） | 1,783 ms（TTFT 1,072） | `done`, `limited=false`, entries 4 |
| **合计** | | | | **2** | **0** | **119,727**（totalTokenUsage 同值；input 119,691 / cached 119,296 / out 36 / reasoning 32） | 4,092 ms | 两轮均无截断标记 |

- 判定链：新建 PID/原生 UUID 均不在发送前集合；首轮前原生无文件/0 轮；首轮后 `session_meta` 的 `id`、`cwd`、`source=cli`、`thread_source=user`、`model_provider=glm`、`originator=codex-tui`、`forked_from_id` 为空、timestamp `2026-12-28T09:35:34.208Z` 在创建后；Round 1 `newProcess.cleanInitialHistory=true`、无 fork；Round 2 `continuation.samePid=true, sameNativeSession=true, valuesUnchanged=true, retained=true`。两轮均 0 tools、准确 `READY`，Orca transcript 完整且 `limited=false`。
- Orca 发送回执：两次均 `accepted=true`、`stages=["input_accepted"]`、`provider="unsupported"`、`observation="unsupported"`、`providerReceiptLimited=true`、各 1 个 requestId；`processIncarnation` 与终端回执一致。由于本机 Orca 未返回 `turn_started` 证明，成功判定改用原生新增精确轮 + 完整对话交叉验证；记录未重发、未重投。
- 费用/重试：`fee=null`（原生 rollout 无币种/单价栏）；`retries=0`、`sendRetries=0`、`relaunchAttempts=0`、`modelRetries=null`（服务内部自动重试无字段，未知）。

## 六、离线测试（只证明检查逻辑，不替代真实现场）

运行位置：`.changes/02_execution-variability/r-09/prototype`；命令：

```sh
python3 -B -m unittest discover -v
```

结果：**55 tests OK**（本地合成/替身，不访问 Orca、网络或模型）。

覆盖要点：

- **双方计划与来源**：`ds`、`glm` 默认 `high` 时 `plannedCallerArgs=[]`、省略覆盖、`sources.effort=profile-default`，无 `defaultDifference`；默认 `max` 时自动生成 `-c 'model_reasoning_effort="high"'`、`sources.effort=auto-override`、原 `cfg` 对象未变；调用者显式 `high` + 默认 `max` 通过（修复评审反例）；错误路由叠加强度差仍阻断；不支持目标强度/Catalog 错误阻断；调用者错误强度被替换且其他参数保留。
- **替身贯穿预检→启动→两轮→记录**：双方默认命中；GLM 默认 `max` 自动覆盖且配置文件字节不变；运行中仅强度失配→保留原场、确认无在途、自动新建独占终端并重验两轮；纠正仍无效→0 发送并停止；错误路由→0 终端创建。
- **发送调用保护**：创建后换终端实例、首轮前/续轮前插入额外对话、同一 UUID 匹配两个原生文件，受影响发送调用均为 0（续轮场景只发生首轮 1 次，第二轮 0 次）；超时只读复查、共 1 次发送、不重发。
- **失败不得判成功**：末轮进程消失、回忆答 `WRONG`、Orca 终答缺失/`… (truncated)`/`limited=true` 均无 `complete.status=ok`。
- **现场安全**：将 `orca/runs` 软链到场外时，普通运行与预检记录入口均拒绝、场外无新增、已有内容未变且 0 终端；越界运行名拒绝；目录替换在下次写入前被检测；正常新场独占创建 `record.md`，同名冲突不覆盖；预检记录按角色报告真实计划（默认 `max` 时仅计划覆盖、不写 `stop`）。
- 这些均为本地合成结果；**真实模型证据仅以第五节的 `r09-93536d0059ba` 为准**，模拟的“默认 max 实跑/运行中纠正”不冒充真实现场。

## 七、四项配置 × 三阶段（双方）

单元格：目标 → 实值；来源；证据。DS/GLM 目标均为 Profile `codex-ds`→`ds`、`codex-glm`→`glm`；模型 `deepseek-flash`/`glm-5.3`；强度 `high`；路由 provider `ds`/`glm`，配置 `base_url` 分别为 `https://api.deepseek.com`、`https://open.bigmodel.cn/api/v1`（网络落点未验证）。

### A. Orchestrator `codex-ds`

| 阶段 | Profile | 模型 | 强度 | 路由 | 证据 / 动作 |
|---|---|---|---|---|---|
| 首次实际轮（r-08 显式） | `ds`；入口强制 `-p ds` | `deepseek-flash`；调用者 `-m` | `high`；调用者 `-c` | `ds` / `https://api.deepseek.com`；原生 provider `ds`，Profile 配置 | `r08-5311a83193dd/record.md`；原生 `01a2bbb7-...` turn0 |
| 首次实际轮（r-09 默认，当前入口） | `ds`；入口强制 | `deepseek-flash`；封装注入 `-m` | `high`；**Profile 默认**，省略 `-c` | `ds` / `https://api.deepseek.com`；原生 provider `ds` | `r09-55b8b787d71e/record.md`；原生 `01a2bbe0-...` turn0 |
| 同进程同原生会话后续轮 | `ds`；未重设 | `deepseek-flash`；未重设 | `high`；未重设，逐轮一致 | `ds` / Profile 配置；逐轮一致 | r-08 同 PID `27563`；r-09 同 PID `72610`/原生 `01a2bbe0-...`；`continuation.retained=true` |
| 全新进程无恢复首轮 | `ds`；新终端/入口 | `deepseek-flash`；封装注入 | `high`；Profile 默认；首轮前 0 历史 | `ds`；原生 `model_provider=ds` | `r09-55b8b787d71e` 新 PID `72610`/新原生 UUID；`forked_from_id=null`、`thread_source=user` |

### B. Worker `codex-glm`

| 阶段 | Profile | 模型 | 强度 | 路由 | 证据 / 动作 |
|---|---|---|---|---|---|
| 首次实际轮（r-08 显式） | `glm`；入口强制 `-p glm` | `glm-5.3`；调用者 `-m` | `high`；调用者 `-c`（当时默认也 `high`） | `glm` / `https://open.bigmodel.cn/api/v1`；原生 provider `glm` | `r08-5311a83193dd` 实施者原生 `01a2bbb8-...` turn0 |
| 首次实际轮（r-09 当前默认） | `glm`；入口强制 | `glm-5.3`；封装注入 `-m` | `high`；**Profile 默认**，省略 `-c` | `glm` / Profile 配置；原生 provider `glm` | `r09-93536d0059ba` turn1；`r09-93536d0059ba/record.md` `created/initial/verified` |
| 同进程同原生会话后续轮 | `glm`；同一终端未重设 | `glm-5.3`；未重设 | `high`；未重设，逐轮一致 | `glm` / Profile 配置；逐轮一致 | r-08 实施者同 PID `28158`；r-09 同 PID `82687`/原生 `01a2bc01-...`；`continuation.retained=true` |
| 全新进程无恢复首轮 | `glm`；新终端/入口 | `glm-5.3`；封装注入 | `high`；Profile 默认；首轮前 0 历史 | `glm`；原生 `model_provider=glm` | r-08 评审者 `01a2bbb9-...`；r-09 `r09-93536d0059ba` 新 PID `82687`/新原生 UUID，`forked_from_id=null` |
| 默认 `max`（历史停止场，保留） | `glm`；历史预检 | 未启动 | 记录 `max` vs 目标 `high`；当时停止、0 调用 | Profile 配置只读 | `r09-dbd044ba4e0c-glm-stop/record.md`；不追认；新规则下将自动进程内覆盖（本地模拟） |

## 八、自动纠正与复核步骤（可执行）

1. **只读预检（不建终端）**：在项目根执行
   ```sh
   python3 -B .changes/02_execution-variability/r-09/prototype/probe.py --preflight --profile glm
   # 或 --profile ds；需要落盘预检证据时加 --preflight-record --profile <ds|glm>
   ```
   查看 `status`、`launcher.wrappers`、`profiles`、`plans.<side>`：`rawDefaults` 是原始默认，`plannedCallerArgs` 是本次进程覆盖，`expectedFinalArgs` 是封装后 argv，`sources` 标明来源，`defaultDifference` 只在默认不同出现。默认 `high` 时计划必须省略 `-c`；默认 `max` 时计划只加进程内 `-c 'model_reasoning_effort="high"'`，不得改 `~/.codex/*.config.toml`。
2. **新场实测（自动纠正、自动复核、独占记录）**：
   ```sh
   python3 -B .changes/02_execution-variability/r-09/prototype/probe.py --profile glm
   python3 -B .changes/02_execution-variability/r-09/prototype/probe.py --profile ds
   ```
   脚本在本项目唯一工作区经 `exec env -u CODEX_HOME ~/.local/bin/codex-<side>` 新建唯一标签终端；发前核对回执、实例、PID、Harness、原生 UUID、TUI、argv；完成 READY 与独立回忆两轮；每轮核对原生前缀/精确轮数/完整提示/终答/0 工具、Orca 回执与 transcript（`limited`、截断标记）；最后按原始绑定复核并写 `orca/runs/<run>/record.md` 的 `complete`（当前代码另记 `final_guard`；`r09-935...` 已完成同一最终复核）。不会改全局配置，不需要人工逐次批准强度覆盖。
3. **运行中仅强度失配的自动处置**：脚本先拦住该次发送；若原生轮次无在途请求且旧尝试已结束，自动新建独占终端并在新进程 argv 中带 `-c 'model_reasoning_effort="high"'`，从首轮重验；旧终端与旧记录保留、不重投、不换执行端。纠正仍无效则不发送并停止；记录 `effort_drift`、`correction`/`stop` 与恢复条件。
4. **手动/负责人亲试时的复核**：若用 Orca 手工新开终端，命令仍经 `exec env -u CODEX_HOME /Users/heli/.local/bin/codex-<side>`；若当前默认强度不是 `high`，只在本次命令后加 `-c 'model_reasoning_effort="high"'`，不需要修改 Profile 或请求逐次授权。发送前和最终分别检查：进程 argv（`-p`/`-m`/`-c` 来源）、TUI `model effort`、`session_meta`（provider/cwd/source/thread_source/originator/无 fork）、`turn_context`（model/effort/cwd）、`thread_settings_applied`（model/provider/effort）、`token_usage_record.model`、Orca `agent read`（`limited=false`、entries 完整、无截断、终答 `READY`）。两轮都必须 `READY` 且 0 工具；同 PID/同原生会话才可判为原会话复用，新 PID/新原生会话且首轮前 0 历史才可判为新开。
5. **停止/恢复**：身份漂移、其他配置/路由漂移、意外 GPT 回退、在途请求、重复/不可读原生记录、Orca 终答缺失/截断、纠正仍无效时，保留现场，不重发、不追认，只读续查原请求；确认旧尝试结束且阻塞解除后，再新建独占场次。恢复条件写入 `record.md` 的 `stop.recovery`，由负责人按现场决定是否重测。

## 九、失败、未验证与层级归因

| 项 | 层级 | 状态/影响 | 恢复/边界 |
|---|---|---|---|
| r-09 原 GLM 停止场 `r09-dbd...`（默认 `max`） | Profile 配置层（当时快照） | 历史停止、0 调用；**保留不追认** | 当前快照已为 `high`；若再次变为 `max`，新规则自动进程内覆盖，不需人工手改默认值 |
| T-03 首次实测 `r09-9fe...` 控制器误停 | r-09 检查器对 Orca legacy provider 字段过严 | 实际 READY 完成（1 请求/59,836 Token/high）；控制器停止、保存现场，不计通过 | 已修正回执校验并加本地回归；新场 `r09-935...` 通过；旧场不重投 |
| Orca `send.prompt.provider=unsupported`/`stages=[input_accepted]` | Orca 1.4.320 观测层 | 无 `turn_started`/持久 provider 回执；`providerReceiptLimited=true` | 不单独以该字段判失败，也不单独判成功；以精确原生新增轮 + Orca transcript 交叉核验；若两者冲突则停 |
| 默认 `max` 真跑自动覆盖 | 离线模拟 | 当前实际默认 `high`，未启动故意错误配置；**仅模拟，未真实验证** | 若未来默认变 `max`，先 `--preflight` 看 `defaultDifference/action/plannedCallerArgs`，再由新场按计划执行；不得改全局文件 |
| 运行中仅强度失配自动另建场 | 离线模拟 | 真实 GLM 场未触发（全程一致）；**仅模拟** | 仅在仅强度、无在途、身份绑定通过时自动新建；否则停 |
| 实际网络落点、费用、服务内部重试、主控 DS 会话按子任务拆分 Token | 观测/计费缺失 | 未抓包/无字段；不推断成本 | 需要账单/抓包/独立计量时另采；不混入本表总数 |
| 未测范围：`resume/fork`、`/model` 会话内切换、非默认值、任意网络/模型目录变化 | 范围外 | 未验证，不作结论 | 另行授权/设计；不得用本次结果外推 |

## 十、计量、费用与累计口径

- **T-03 新增 GLM 调用（仅新目标终端，不含主控 DS 会话）**：

| 场次 | 结果 | 终端 / PID / 原生会话 | 模型请求 | 工具 | Token（total） | 轮耗时 | 费用/重试 |
|---|---|---|---:|---:|---:|---|---|
| `r09-769789dc285f-preflight-glm` | 预检记录，未建终端 | 无 | 0 | 0 | 0 | 0 | 费用未知；0 调用 |
| `r09-9fe061809920` | 控制器误停；目标实际 1 轮 READY high，保留不追认 | `term_79f3cf8f-...` / 82143 / `01a2bc00-...` | 1 | 0 | 59,836（in 59,834 / cached 59,648 / out 2） | 2,211 ms（TTFT 2,161） | 费用未知；0 重发 |
| `r09-93536d0059ba` | **干净通过（2 轮）** | `term_73cbee5a-...` / 82687 / `01a2bc01-...` | 2 | 0 | 119,727（in 119,691 / cached 119,296 / out 36 / reasoning 32） | 2,309 + 1,783 ms | 费用未知；0 重试/0 重投 |
| **T-03 新增合计** | | | **3** | **0** | **179,563**（含误停场 1 轮；通过场 119,727） | — | 费用未知；模型内部自动重试未知 |

- 旧现场（r-08/r-09 既有，不重复累计）：r-08 DS 41 请求/40 工具/3,059,647 Token；r-08 GLM 实施者 7/4/459,810；r-08 GLM 评审者 4/2/242,722；r-07 GLM 旧封装 4/2/242,078；r-09 DS 干净场 2/0/135,428。
- 口径：Token 取每轮 `token_usage_record.usage.total_tokens` 合计（含 cached input 与 reasoning output，二者是子集，不重复相加）；`token_count.total_token_usage` 为会话累计快照；费用为 `null`（无账单字段）；`modelRetries=null`（模型服务内部重试不可见）；本地发送无重试/无重投。r-09 主控 DS 会话（当前任务终端）Token 跨工单累计、无法按子任务拆分，未加入新目标数字。新旧现场不跨场相加。

## 十一、保留的事实与参考

- 旧记录（未改）：`r09-55b8b787d71e`（DS 默认通过）、`r09-dbd044ba4e0c-glm-stop`（历史 max 停止）、`r09-11b4df33dfdf`/`r09-1af2320638aa`/`r09-52b5d21f4ff4`（旧控制器失败）、r-08 最终场及 r-07 记录。
- 新记录（本次）：`r09-769789dc285f-preflight-glm/record.md`、`r09-9fe061809920/record.md`（误停保留）、`r09-93536d0059ba/record.md`（GLM 通过）。
- 规范参考：`continuity.py`（计划、来源、原生解析、安全存储）、`probe.py`（现场控制器）、`test_continuity.py` / `test_probe.py`（55 项本地测试）、`trial/report.md`（亲试指南）。
