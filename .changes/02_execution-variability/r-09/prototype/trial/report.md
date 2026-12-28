# r-09 T-04 独立复核与负责人亲试指南

> 日期：2026-12-28（Asia/Shanghai）
> 方式：只读核对 [evidence.md](../evidence.md)、新旧 `orca/runs/*/record.md`、原生 rollout 非敏感字段与 `continuity.py` / `probe.py` 本地替身；T-04 补齐发送前会话守卫、回执目标绑定、原生/Orca 完整内容核对、双侧预检隔离与独立 `final_guard` 证据。未改全局配置、P-004 启动器、Orca、账户、权限、旧记录或工单。
> 目标工作区：`bf24deb0-a772-451a-8623-85391df2a67f::/Users/heli/MyWorkspace/01__Projects/P-011__AutoDevFlow`（真实项目根与 Git 根一致、唯一）。

## 一、当前结论摘要（分角色）

| 侧 | Harness / 入口 | Profile / 模型 / 强度 | 路由与边界 | 显式 / 默认 / 进程内保留 | T-04 判定 |
|---|---|---|---|---|---|
| Orchestrator | Codex CLI `0.177.1`；`env -u CODEX_HOME ~/.local/bin/codex-ds` | `ds` / `deepseek-flash` / `high` | provider `ds`、Profile `base_url=https://api.deepseek.com`；未抓包，**网络落点未验证** | r-08 显式；`r09-55b8` 默认无 `-c`、同 PID/原生/Orca 保留 | 既有真实证据 + 本次双侧离线通过；未另起 DS 真实验证（无独立必要缺口） |
| Worker | Codex CLI `0.177.1`；`env -u CODEX_HOME ~/.local/bin/codex-glm` | `glm` / `glm-5.3` / `high` | provider `glm`、Profile `base_url=https://open.bigmodel.cn/api/v1`；未抓包，**网络落点未验证** | r-08 显式（实施者 **3 轮 / 3 `turn_context` / 3 `thread_settings_applied`**）；`r09-935` 旧默认（缺 `final_guard`）；**`r09-1522def514b9` 新默认完整链通过** | **已证实**：默认无 `-c`、两轮发送、独立最终复核后成功；旧 `r09-935` 不补写、不追认最终链 |

## 二、T-04 修复后的关键行为

1. **预检共享/侧级隔离**：
   - 共享前提：真实项目与 Git 根、唯一工作区、受管 DS 发起者、共享启动器。共享失败时全量、选 DS、选 GLM 全部 `stop`，不可通过忽略发起者错误实现隔离。
   - 侧级检查：Profile 配置读取/解析、Catalog 支持、入口包装、执行计划逐侧保留脱敏原因；指定角色只要求共享前提与所选侧通过，全量预检要求双方通过。
   - 同一快照驱动公开 JSON、`_preflight_result`、预检记录和普通执行；普通运行预检失败留证不二次预检。预检不建终端、不调用模型。
2. **发送前现场守卫**：
   - 创建前记录工作区 handle、标签/标签摘要、pane、Orca session 清单、既有 Codex PID、可核实原生身份；`createdBefore` 取创建操作之前。
   - 每次 `terminal send` 前复查原始绑定（回执/实例/pane/PID/Harness/原生 UUID/命令/配置）、当前配置结构、原生前缀与精确轮数，以及已注册 Orca 的 `state` 和完整对话；忙碌、额外输入、冲突、关键证据缺失或不可读均禁止发送。
   - 首轮已有原生文件时必须验证唯一可读、`session_meta`、新生时间、身份、零历史和零对话；空壳文件、2020 旧时间戳、额外对话均拒绝。已有 Orca 会话必须是新注册、`done`、`limited=false`、entries 为空；只有原生文件尚未生成且其他条件全新时才允许一次无文件 READY 注册。首轮后锁定唯一新 Orca 会话，续轮不允许未注册例外。
3. **回执绑定本次目标**：
   - 校验 `send.accepted`、`input_accepted` 接受阶段、`send.handle`、`prompt.processIncarnation` 与非空且未复用的 `requestId`。
   - 冲突、拒绝、缺失立即写 `send_attempt` / `send_conflict`（`attempted=true`、结果/不确定性）并停止；不重发、不换端、不写成功。
   - 本机 Orca `1.4.320` 的受限形态 `stages=["input_accepted"]`、`provider="unsupported"`、`observation="unsupported"` 作为正例保留为 `providerReceiptLimited=true`；只有精确新增原生成功轮、完整提示/终答、完整 Orca 对话均交叉成立才通过。
4. **完整内容与最终链**：
   - 原生顺序：首轮仅允许能独立识别的 Codex 启动包装（`skills_instructions` / `permissions instructions` / `apps_instructions`、当前项目根的 `AGENTS.md` 包装、当前项目根 `<environment_context>`）在 READY 之前，之后必须是 READY 提示与 READY 终答；任何 `OTHER TASK`、轮外对话/轮次、空终答或截断均失败。不能按条数、长度或宽泛前缀跳过用户内容。
   - Orca 逐项核对角色、原文、顺序、条数、`state=done`、`limited=false` 与 `… (truncated)` / `... (truncated)`；失败记录只写脱敏原因与必要计数，不抄额外任务正文。
   - 正常场只发送两次；两次 `verified` 后从原始绑定独立重读两侧并核对两轮、进程仍存、唯一会话与四项配置一致，再依次写 `final_guard`、`complete`。
5. **自动纠正边界**：仅纯强度失配才可有界纠正；身份/历史/回执/Orca 冲突不得转为纠正。确认旧尝试结束且两侧无在途后，不能原地恢复则保留原场、另建独占场从首轮验证；错误强度轮次不追认，重设不计进程内保留；超时只读续查、不重发。**自动纠正只做了离线替身验证，不外推为实测。**

## 三、T-04 真实补证与旧证据口径

- **新 GLM 场 `r09-1522def514b9`**（唯一新场，终端保留）：
  - 代码定位：HEAD 基准 `f0b2f77...`；`probe.py` SHA-256 `da3b1f2c...0e24`；`continuity.py` SHA-256 `02dd27cf...9d06`。
  - 发起者 `term_a4aab84e-...` / PID `88246` / 原生 `01a2bc15-...`（DS，`deepseek-flash`）；受管启动器 P-004 commit `0eeabbf7...`，两包装均为普通可执行文件。
  - 目标：标签 `r09-1522def514b9-glm`，handle `term_d049fd86-...`，实例 `1feeb8d6-...`，创建回执 PID `91573`，Codex PID `91575`，命令 `/opt/homebrew/bin/codex -p glm -m glm-5.3`（无 `-c`），原生 `01a2bc1f-...`，Orca `35c7dc08-...`。
  - 结果：两次 `verified`（轮 1 elapsed 5.585，轮 2 8.740）→ `final_guard`（elapsed 9.013）→ `complete`（status ok，attempts 1，corrections 0，sendCount 2）；`continuation.retained=true`、同 PID/原生/Orca；原生 `glm-5.3 high`、2 条 context/settings、响应模型均 `glm-5.3`、Orca entries 2→4、`limited=false`、无截断；进程仍存、会话唯一。
  - 计量：2 请求、0 工具、119,738 Token（59,836 + 59,902）、轮耗时 2,732 + 1,390 ms；费用 `null`、发送重试 0、模型内部重试未知（无字段）。
- **旧 GLM 场 `r09-93536d0059ba`**：两轮实值可复用，但记录从第二次 `verified` 直接到 `complete`，缺独立 `final_guard`；**不补写、不声称执行过当前最终链**。
- **r-08 复审修正**：`r08-5311a83193dd` GLM 实施者为 **3 轮、3 条 `turn_context`、3 条 `thread_settings_applied`**（此前“2 条”为笔误）；其余显式来源与 Token/请求/工具计数按原记录保留。
- **历史失败**：`r09-9fe061809920`（旧回执校验误停，实际 1 轮 READY）、`r09-dbd044ba4e0c-glm-stop`（当时默认 `max`、旧规则停止）、`r09-11b4...`/`r09-1af2...`/`r09-52b5...` 均原样保留、不追认、不重投。

## 四、离线基线与复现（执行即可复核）

在项目根执行：

```sh
cd .changes/02_execution-variability/r-09/prototype
python3 -B -m unittest discover -v
```

- 修改前基线：**55 tests OK**。
- T-04 补修后：**69 tests OK**（隔离替身，不访问真实 Orca、网络或模型；记录基线/复现结果见 [evidence.md](../evidence.md)）。
- 替身已实际核对：创建终端次数、发送目标/次数、退出码、记录事件；例如移除临时 GLM 封装后全量/选 GLM 预检 `stop`(rc 2)、选 DS `ok`(rc 0) 且 0 创建；working Orca/旧时间戳原生文件/Orca-only 插入均为 0 或 1 次发送且无成功；回执 handle/实例/requestId 冲突按轮停止；`OTHER TASK` 在首轮 READY 前被拒；合法启动上下文通过；双侧正常只各发 2 次且 `verified`×2 → `final_guard` → `complete`。

## 五、亲试时如何核对四类状态

### 1. 发前状态（记录中的 `before` / `created` / `guard`）

- `before.inventory`：`handles`、`labels`、`panes`、`sessions`/`sessionList`、`tabs`（含摘要）、`incarnations`；`before.pids` 为既有 Codex PID；`before.nativeIds` 为可核实原生身份；`created.createdBefore` 在创建调用之前。
- 每次 `guard`：`nativeBeforeSend` 应显示 prior turns 与 `inFlight=false`；`orcaBeforeSend` 在首轮无文件时应为 `registered=false` + `allowUnregisteredReady=true`（或新注册 `done`、entries=0），续轮必须 `registered=true`、`state=done`、`limited=false`、`entries=2` 且 sessionId 与首轮锁定值一致。
- 首轮 `initial.initialHistory` 应为 `turns=0`、`forked=false`；若原生文件已存在，`nativeBornAt` 必须晚于 `createdBefore`，且不存在额外 conversation。

### 2. 冲突停止（记录中的 `send_attempt` / `send_conflict` / `stop`）

- `send_attempt` 先记本次目标、轮次、实例、prompt 摘要；回执通过才写 `sent` 与 `verified`。
- 回执拒绝/错 handle/错实例/重复 requestId 会写 `send_conflict`（`attempted=true`、`outcome=rejected|conflict|uncertain`）并出现 `stop`，不得出现后续轮 `guard`/第二次发送、`final_guard` 或 `complete`。
- 原生 `OTHER TASK` 或 Orca 额外输入/`working` 时，守卫在发送前停止；总发送数不增加；失败记录不含额外任务正文。

### 3. 超时只读续查（记录中的 `timeout_recheck`）

- 原生等待有界；超时只写 `timeout_recheck`（`resends=0`）并停止，不重发，不换端；确认原请求无在途、旧尝试结束后才可另建新场。
- 若原请求状态不确定，保留终端/原生/Orca，只读续查后再决定；不得靠再发送探测空闲。

### 4. 最终记录（`verified`×2 → `final_guard` → `complete`）

- 正常场 `sendCount=2`、`attempts=1`、`corrections=0`（无纠正时）；`complete.receipts` 的 `requestId` 唯一，`handle`/`processIncarnation` 与创建回执一致。
- `final_guard` 须晚于两次 `verified`、早于 `complete`；含 `matchesOriginalBinding=true`、四项配置值、`nativeMeta`（provider/cwd/source/thread_source/originator/cli_version/无 fork）、`orcaRead`（`state=done`、`limited=false`、entries=4、contentDigest）；并核对进程仍存、终端实例与唯一会话匹配。
- `r09-1522def514b9/record.md` 即为该顺序的真实样例；旧 `r09-93536d0059ba` 无 `final_guard`，不能当作该链样例。

## 六、可执行命令与负责人手工复核

### 0. 只读预检（不建终端、0 模型调用）

在项目根执行：

```sh
python3 -B .changes/02_execution-variability/r-09/prototype/probe.py --preflight --profile glm
python3 -B .changes/02_execution-variability/r-09/prototype/probe.py --preflight --profile ds
python3 -B .changes/02_execution-variability/r-09/prototype/probe.py --preflight
# 留证（同一快照写 record；仍不建终端、不调用模型）：
python3 -B .changes/02_execution-variability/r-09/prototype/probe.py --preflight-record --profile glm
```

核对 JSON 的 `status`、`blockingReason`、`shared.ok/errors`、`plans.<side>.ok/reason/plan`、`launcher.wrappers`、`profiles`：

- 当前默认 `high`：`plannedCallerArgs=[]`、`expectedFinalArgs=["-p","<side>","-m","<model>"]`、`defaultDifference=null`、`action.kind=omit-optional-override`；
- 默认 `max`：`plannedCallerArgs=["-c","model_reasoning_effort=\"high\""]`，仅进程参数，不改 `~/.codex/*.config.toml`；
- 移除临时 GLM 入口：全量及选 GLM 的 `--preflight`/`--preflight-record` 应 `stop`、退出码 2；选 DS 应 `ok`、退出码 0；记录 `blockingReason` 与输出一致；0 创建。
- GLM 配置缺失/无效：全量/选 GLM `stop`；选 DS 仍 `ok`；DS 可完成模拟两轮，GLM 零创建；共享发起者错误时所有角色 `stop`。

### 1. 自动新场（仅新建独占终端）

```sh
# GLM（当前默认 high，省略 -c）：
python3 -B .changes/02_execution-variability/r-09/prototype/probe.py --profile glm
# DS 可选：
python3 -B .changes/02_execution-variability/r-09/prototype/probe.py --profile ds
```

脚本使用 `exec env -u CODEX_HOME ~/.local/bin/codex-<side>`；默认命中时不再追加 `-c`；只有强度不同才追加进程级 `-c 'model_reasoning_effort="high"'`。新场只做两轮 READY/回忆；若发现冲突/忙碌/超时/回执异常则保留现场停止，不重发。**不得调用真实错误配置或干扰旧终端。**

### 2. 负责人手工亲试（可选）

只在新专属终端，经已确认无密码弹窗风险的受管入口启动：

```sh
exec env -u CODEX_HOME /Users/heli/.local/bin/codex-<side>
# 仅当当前 Profile 默认不是 high 时，给本次进程加：
# exec env -u CODEX_HOME /Users/heli/.local/bin/codex-<side> -c 'model_reasoning_effort="high"'
```

发送 READY 与回忆提示各一次，逐步核对：进程 argv（`-p`/`-m`/`-c` 与来源）、TUI（`<model> <effort>`）、`session_meta`（provider/cwd/source/thread_source/originator/无 fork）、`turn_context`（model/effort/cwd）、`thread_settings_applied`（model/provider/effort）、响应模型、Orca `agent read`（`state=done`、`limited=false`、完整 entries、无截断）；两轮均准确 `READY`、0 工具；原会话复用须同 PID/同原生 UUID/同 Orca session。不以手工发送探测空闲。

## 七、计量、费用与累计口径（脱敏）

| 现场 | 结果 | 请求 | 工具 | Token（total） | 耗时 | 费用 / 重试 |
|---|---|---:|---:|---:|---|---|
| **`r09-1522def514b9`（T-04 新 GLM）** | 通过 2 轮 | 2 | 0 | **119,738**（in 119,691 / cached 93,440 / out 47 / reasoning 43） | 2,732 + 1,390 ms（TTFT 2,664 + 618） | 费用 `null`；发送重试 0；模型内部重试未知 |
| `r09-93536d0059ba`（旧 GLM） | 两轮值可复用；缺 `final_guard` | 2 | 0 | 119,727 | 2,309 + 1,783 ms | 费用 `null`；0 重发 |
| `r09-55b8b787d71e`（DS 旧默认） | 通过 | 2 | 0 | 135,428 | 1,885 + 812 ms | 费用 `null` |
| `r09-9fe061809920`（历史误停） | 1 轮，不追认 | 1 | 0 | 59,836 | 2,211 ms | 费用 `null` |
| r-08 DS 发起方（旧） | 显式通过 | 41 | 40 | 3,059,647 | 6,460 + 176,680 ms | 费用未知 |
| r-08 GLM 实施者（旧） | 显式 3 轮 / 3 contexts / 3 settings | 7 | 4 | 459,810 | 6,301 + 75,537 + 18,707 ms | 费用未知 |
| r-08 GLM 评审者（旧） | 显式通过 | 4 | 2 | 242,722 | 2,346 + 18,675 ms | 费用未知 |

- 口径同 [evidence.md](../evidence.md)：按每轮 `token_usage_record.usage.total_tokens` 求和；cached/reasoning 为子集；`totalTokenUsage` 为会话末累计；仅新目标终端，不含主控 DS 会话；不跨场相加。费用无账单字段，记 `null`；模型内部自动重试不可见，记未知；发送重试/重投为 0。

## 八、已证实 / 失败 / 未验证与恢复条件

- **已证实**：69 项本地隔离测试全绿；T-04 新 GLM 场 `r09-1522def514b9` 默认 `high` 无 `-c`、2 请求/0 工具/0 重发、两次 `verified` 后独立 `final_guard` 再 `complete`；旧 DS/GLM 显式、默认与同进程保留的既有真实证据；旧场计数更正。
- **失败/保留**：`r09-9fe061809920`（旧校验误停）、`r09-dbd...`（历史 max 旧规则停止）、旧控制器失败场；`r09-93536d0059ba` 缺独立 `final_guard`，均不追认、不重投、不补写。
- **未验证**：T-04 的 DS 独立真实新场（无独立必要缺口，以既有 DS 证据 + 双侧离线覆盖）；默认 `max` 真跑自动覆盖、运行中自动纠正（仅离线替身）；实际网络落点、费用、模型内部重试、主控 DS 子任务 Token 拆分；`resume/fork`、`/model` 切换等范围外行为。
- **恢复条件**：身份/配置/路由/入口/回执/原生/Orca 冲突、忙碌、缺证据、不可读、超时或无法证明唯一新目标 → 保留现场、只读续查、不重发；确认旧请求结束且阻塞解除后另建独占场。若弹窗风险、缺受管入口或超出低成本授权 → 暂停受影响路径，保留未验证并报告所需授权。

## 九、负责人决定与参考

- **是否接受配置控制/延续的工程结论**：由负责人亲试后独立决定；建议先核对新场 `r09-1522def514b9/record.md`、既有 `r09-55b8b787d71e`（DS 默认）、`r08-5311a83193dd`（显式双方）及 69 项本地测试。
- **是否继续下一阶段/验收**：由负责人另行决定；本报告与证据不代勾选规格或工单。
- 保留现场：`r09-1522def514b9`（新 GLM 通过，终端保持打开）、`r09-93536d0059ba`、`r09-9fe061809920`、`r09-dbd...`、`r09-55b...`、r-08/r-07 与全部旧控制器失败记录均未改。
- [T-04 工单](../../tickets/T-04-guard-continuity-sends.md) · [T-04 证据](../evidence.md) · [`r09-1522def514b9/record.md`](../orca/runs/r09-1522def514b9/record.md) · [`r09-93536d0059ba/record.md`](../orca/runs/r09-93536d0059ba/record.md) · [`r09-55b8b787d71e/record.md`](../orca/runs/r09-55b8b787d71e/record.md)
