# r-09 T-03 独立复核与负责人亲试指南（补修版）

> 日期：2026-12-28（Asia/Shanghai）
> 方式：只读核对 [evidence.md](../evidence.md)、新旧 `orca/runs/*/record.md`、原生 rollout 非敏感字段与 `continuity.py` / `probe.py` / 本地测试；未改全局配置、P-004 启动器、Orca、账户、权限、旧记录或工单。T-03 新增了受管入口下的 GLM 真实补测与预检记录，并修正了强度自动纠正、身份绑定与会话隔离。
> 目标工作区：`bf24deb0-a772-451a-8623-85391df2a67f::/Users/heli/MyWorkspace/01__Projects/P-011__AutoDevFlow`（Git 根与真实项目根一致、唯一）。目标：DS `ds/deepseek-flash/high/https://api.deepseek.com`；GLM `glm/glm-5.3/high/https://open.bigmodel.cn/api/v1`（`responses`）。

## 一、当前结论摘要

| 侧 | Harness / 入口 | Profile / 模型 / 强度 | 路由核对与边界 | 首次 → 原会话复用 → 新开对照 | 当前判定 |
|---|---|---|---|---|---|
| Orchestrator | Codex CLI `0.177.1`；`env -u CODEX_HOME ~/.local/bin/codex-ds` | `ds` / `deepseek-flash` / `high` | provider `ds`、Profile `base_url=https://api.deepseek.com`；已核对原生 provider，**未验证网络落点** | r-08 显式首轮 → 同进程接票；r-09 默认首轮 `r09-55b8b787d71e` → 同进程后续；r-09 新进程默认已证实 | **已证实**（默认与显式条件分开） |
| Worker | Codex CLI `0.177.1`；`env -u CODEX_HOME ~/.local/bin/codex-glm` | `glm` / `glm-5.3` / `high` | provider `glm`、Profile `base_url=https://open.bigmodel.cn/api/v1`；已核对原生 provider，**未验证网络落点** | r-08 显式首轮/复用/另开评审已证实；r-09 当前默认新进程 `r09-93536d0059ba` 的 READY + 同会话后续轮已证实 | **当前默认入口已证实**；历史 `r09-dbd...`（记录 `max`）保留为历史停止场 |

**当前核心规则（已写入 `continuity.py` 与 `probe.py`）**：

1. **默认命中即省略可选覆盖**：Profile 默认强度已是目标 `high` 时，不传 `-c`，来源记 `profile-default`，不生成虚假漂移记录；DS 与 GLM 当前快照均为 `high`（GLM 配置文件 mtime `17:07:48`，变化来源未知，本任务未写）。
2. **强度不同只自动改本次进程**：默认 `max` 而目标 `high` 时，启动计划自动追加 `-c 'model_reasoning_effort="high"'`，保留其余设置，不改 `~/.codex/*.config.toml`，不需要负责人逐次批准。原始默认、调用者参数、封装后 argv 与运行实值分别记录。
3. **运行中发现仅强度失配**：先拦住该次发送；当前 Codex CLI 无经证实的进程内改 effort 方法，因此在确认无在途请求、旧尝试已结束后，自动新建独占终端并以正确 `-c` 从首轮重验；保留原场，不重投、不换执行端。纠正仍无效则 0 发送并停止。
4. **其他差异不得被强度纠正掩盖**：Profile、模型、provider/`base_url`、受保护配置、入口、Catalog 或身份异常在预检阻断，不创建终端；默认文件仅有 mtime/默认强度变化时重新核实实际进程/TUI/原生值，不因时间戳单独中断。
5. **不是“出错就停”**：普通强度差异自动纠正并继续；只有身份/路由/其他配置漂移、在途请求、重复或不可读原生记录、终答缺失/截断、纠正无效等真正阻塞才暂停受影响路径并记录恢复条件。

## 二、本次补修后的真实证据

### 1. 既有证据只读复核（未改旧记录）

- **r-08 最终场 `r08-5311a83193dd`**（显式 `-m/-c` 条件）：DS 发起方 2 轮、GLM 实施者 3 轮、GLM 另开评审 2 轮均命中 `ds/deepseek-flash/high` 与 `glm/glm-5.3/high`；三者的来源均为 `caller-explicit`（model/effort）、`wrapper-forced`（profile）与 `profile-config`（route）；当时 Profile 默认也均为 `high`。原生 `turn_context`、`thread_settings_applied`、`token_usage_record.model` 逐轮一致。
- **r-09 DS 默认场 `r09-55b8b787d71e`**：`created.command` 仅 `exec env -u CODEX_HOME ~/.local/bin/codex-ds`、`callerArgs=[]`；实际进程 `/opt/homebrew/bin/codex -p ds -m deepseek-flash`（无 `-c`），两轮均 `high`，来源 `model=wrapper-injected`、`effort=profile-default`；同 PID `72610`、同原生会话 `01a2bbe0-...`、同 Orca session；2 请求、0 工具、135,428 Token；两轮终答 `READY`，Orca `limited=false`。
- **历史 GLM 停止场 `r09-dbd044ba4e0c-glm-stop`**：当时预检读到 `model_reasoning_effort=max`（16:50:26），按旧规则停止，0 调用。该历史记录与“当时停止原因”保留，不追认；T-03 的新规则已改为自动进程内覆盖，不再要求负责人手改默认值。

### 2. T-03 新增 GLM 预检与尝试

| 场次 | 结果 | 身份/进程 | 关键观察 |
|---|---|---|---|
| `r09-769789dc285f-preflight-glm` | 预检记录 `result=ok` | 无终端；0 模型调用 | 当前 GLM 默认 `high`，`plannedCallerArgs=[]`、`expectedFinalArgs=['-p','glm','-m','glm-5.3']`、`sources.effort=profile-default`、`defaultDifference=null`；证明匹配时不生成虚假 `max` 漂移记录 |
| `r09-9fe061809920` | 控制器误停（保留，不追认） | `term_79f3cf8f-...` / PID `82143` / 原生 `01a2bc00-...` / Orca `808a85ed-...` | 已发送一次 READY；目标实际完成 1 轮 `glm-5.3/high`、1 请求、59,836 Token、0 工具；旧回执校验把 Orca `provider=unsupported` 误判为阻断。未重发、终端保留；随后修正校验 |
| `r09-93536d0059ba` | **干净通过** | `term_73cbee5a-93d0-4aac-963f-4dcfaaffc60f` / PID `82687` / 原生 `01a2bc01-5732-7232-bc1f-c63a8d770962` / Orca `d559ede0-3f53-44ca-9bef-a8dc08bc81e8` | 标签 `r09-93536d0059ba-glm`；进程 `/opt/homebrew/bin/codex -p glm -m glm-5.3`（无 `-c`）；两轮 READY/回忆均 `READY`、0 工具；2 请求、119,727 Token；Orca `limited=false`、entries 2→4；`forked_from_id=null`；同 PID/原生/Orca session 复用 |

- `r09-93536d0059ba` 两轮：turn 1 `01a2bc01-5d7d-7503-b6e5-bacf483e6088`（59,836 Token，2,309 ms）；turn 2 `01a2bc01-6d12-7e22-a51c-61fb5f43710a`（59,891 Token，1,783 ms）；累计 `totalTokenUsage=119,727`、2 请求、0 工具、0 重投；费用 `null`（原生无账单栏）。
- Orca 回执限制：本机 Orca `1.4.320` 返回 `send.accepted=true`、`stages=["input_accepted"]`、`provider="unsupported"`、`observation="unsupported"`，不返回 `turn_started`。记录中明确 `providerReceiptLimited=true`；判定不单凭该字段，而以**精确新增原生轮次 + 完整提示/终答 + Orca transcript**交叉证明；两者冲突或缺失则停，不输出成功。

### 3. 离线替身与安全回归

在 `r-09/prototype` 执行 `python3 -B -m unittest discover -v` → **55 tests OK**。覆盖：

- 双方默认 `high` 省略覆盖、默认 `max` 自动加 `-c` 且配置对象/文件不变、默认 `max` + 调用者显式 `high` 通过、错误路由叠加强度差阻断；
- 替身贯穿预检/启动/两轮/记录，运行中强度失配自动另建场继续、纠正无效 0 发送、错误路由 0 启动；
- 终端实例换绑、首轮/续轮前插入对话、同 UUID 多原生文件导致受影响发送 0 次；超时不重发；末轮进程消失/WRONG/Orca 缺失/截断/`limited=true` 均不判成功；
- `orca/runs` 软链到场外时普通运行与预检记录均拒绝、场外无写入、已有内容不变；目录替换检测；新场排他创建、冲突不覆盖；
- 这些是**本地合成/替身结果**；真实结论只以 `r09-93536d0059ba` 等真实现场为准，默认 `max` 与新场自动纠正未在本轮真跑。

## 三、四项配置 × 三阶段（双方对照）

### A. `codex-ds`

| 阶段 | Profile | 模型 | 强度 | 路由 |
|---|---|---|---|---|
| 首次实际轮（r-08 显式 / r-09 默认） | 目标 `ds` → `ds`；入口强制 `-p ds` | `deepseek-flash`；r-08 调用者 `-m`；r-09 **封装注入** | `high`；r-08 调用者 `-c`；r-09 **Profile 默认，无 `-c`** | `ds` / `https://api.deepseek.com`；原生 `model_provider=ds`，Profile 配置 |
| 原会话复用（同进程同原生会话） | `ds`；未重设 | `deepseek-flash`；逐轮一致 | `high`；逐轮一致 | `ds` / Profile 配置；未重设 |
| 新开对照（全新进程无恢复） | 新终端强制 `-p ds`；新 PID/原生 UUID | `deepseek-flash`；封装注入 | `high`；Profile 默认；首轮前 0 历史 | `ds`；`session_meta.model_provider=ds`、`forked_from_id=null` |

### B. `codex-glm`

| 阶段 | Profile | 模型 | 强度 | 路由 |
|---|---|---|---|---|
| 首次实际轮（r-08 显式 / r-09 当前默认） | 目标 `glm` → `glm`；入口强制 `-p glm` | `glm-5.3`；r-08 调用者 `-m`；r-09 **封装注入** | `high`；r-08 调用者 `-c`；r-09 **Profile 默认，无 `-c`**（当前默认 `high`） | `glm` / `https://open.bigmodel.cn/api/v1`；原生 `model_provider=glm` |
| 原会话复用（同进程同原生会话） | `glm`；未重设 | `glm-5.3`；逐轮一致 | `high`；逐轮一致 | `glm` / Profile 配置；未重设 |
| 新开对照（全新进程无恢复） | 新终端强制 `-p glm`；新 PID/原生 UUID | `glm-5.3`；封装注入 | `high`；Profile 默认；首轮前 0 历史 | `glm`；`session_meta.model_provider=glm`、`forked_from_id=null` |
| 历史停止对照（保留） | `r09-dbd...` 预检，未建终端 | 未启动 | 当时 Profile 记录 `max`，目标 `high`；旧规则停止/0 调用 | 历史事实保留；新规则会自动进程内 `-c`，不手改全局 |

- **自动纠正规则**：只有强度不同才自动加进程级 `-c 'model_reasoning_effort="high"'`，其余字段继续严格核对；如果默认已是 `high` 则省略。若运行中仅强度失配，确认无在途且旧尝试结束后另建独占场次从首轮重验；否则停。**不再要求负责人恢复默认值或逐次批准强度覆盖**。
- **路由 vs 网络**：表中的路由是 provider 与 Profile `base_url`（由原生 provider 字段和配置核对）；未抓包/查服务端，不能宣称实际网络落点已经核实。

## 四、可执行的自动纠正与亲试复核步骤

### 0. 只读预检（不建终端、不调用模型）

在项目根 `/Users/heli/MyWorkspace/01__Projects/P-011__AutoDevFlow` 执行：

```sh
python3 -B .changes/02_execution-variability/r-09/prototype/probe.py --preflight --profile glm
python3 -B .changes/02_execution-variability/r-09/prototype/probe.py --preflight --profile ds
# 需要留下预检证据（仍不建终端、0 模型调用）：
python3 -B .changes/02_execution-variability/r-09/prototype/probe.py --preflight-record --profile glm
```

核对输出 JSON 中的 `status`、`worktreeId`、`launcher.wrappers.<side>.ok`、`profiles.<side>`、`plans.<side>.plan`：

- 默认 `high`：应看到 `plannedCallerArgs=[]`、`expectedFinalArgs=["-p","<side>","-m","<model>"]`、`defaultDifference=null`、`action.kind=omit-optional-override`；
- 默认 `max`：应看到 `defaultDifference.default="max"`、`action.kind=add-effort-override`、`plannedCallerArgs=["-c","model_reasoning_effort=\"high\""]`；**不要修改 `~/.codex/*.config.toml`**；
- 路由/入口/模型/目录/身份阻断：`status="stop"`，先看 `blockingReason`，不得启动错误配置。

### 1. 自动执行新场（双方相同）

```sh
# GLM（当前默认 high，自动省略覆盖；若 Profile 变 max 将自动加 -c）
python3 -B .changes/02_execution-variability/r-09/prototype/probe.py --profile glm
# DS 对照（新建独立场次；不会改动旧终端）
python3 -B .changes/02_execution-variability/r-09/prototype/probe.py --profile ds
```

脚本会：校验 Git 根/唯一工作区/发起者 → 独占创建 `orca/runs/<run>/record.md` → 经 `exec env -u CODEX_HOME ~/.local/bin/codex-<side>` 新建唯一标签终端 → 核对回执/实例/PID/Harness/TUI/原生 UUID → 发送 READY 与独立回忆轮 → 每轮核对进程/TUI/原生 `session_meta`/`turn_context`/`thread_settings`/响应模型/完整提示与终答/0 工具/Orca `limited` 与截断标记 → 最终按原始绑定复核并写 `complete`。若仅强度失配，自动另建正确场次（旧场保留、不重发）；若纠正仍无效或其他漂移，则记录 `stop` 并保留现场。

### 2. 负责人手工亲试（可选）

如需手工在 Orca 新终端亲试，使用受管入口（不要在旧终端操作）：

```sh
# 当前默认 high 时（DS/GLM 相同，替换 <side>）
exec env -u CODEX_HOME /Users/heli/.local/bin/codex-<side>

# 若当前 Profile 默认强度不是 high：只给本次进程自动加，不改全局
exec env -u CODEX_HOME /Users/heli/.local/bin/codex-<side> -c 'model_reasoning_effort="high"'
```

发送 READY 与回忆提示各一次；每步复核：进程 argv（`-p`、`-m`、`-c` 与来源）、TUI（`<model> <effort>`）、`session_meta`（`model_provider`、`cwd`、`source=cli`、`thread_source=user`、`originator=codex-tui`、无 fork）、`turn_context`（model/effort/cwd）、`thread_settings_applied`（model/provider/effort）、`token_usage_record.model`、Orca `agent read`（`state=done`、`limited=false`、完整 entries、无 `… (truncated)`/`... (truncated)`、终答 `READY`）。两轮均需准确 `READY` 且 0 工具；原会话复用要求同 PID/同原生 UUID/同 Orca session，新开要求新 PID/新原生 UUID 且首轮前 0 轮、无 fork。**若仅强度不同，按第 1 节自动纠正继续；不要要求负责人改默认文件或逐次批准覆盖。**

### 3. 停止与恢复条件

| 情况 | 动作 | 恢复条件 |
|---|---|---|
| 仅默认/运行中强度不同且无其他漂移 | 拦住发送；确认无在途且旧尝试结束后自动新建独占场次、进程级 `-c high`、从首轮重验；保留原场 | 纠正后首轮验证通过即继续；纠正无效停止并保留现场 |
| 默认文件 mtime/默认强度单独变化 | 重新读结构字段并核实实际 argv/TUI/原生值；不因时间戳或默认强度单独中断 | 实际值仍命中目标则继续；结构/路由/模型变化则停 |
| Profile/模型/provider/`base_url`/Catalog/入口异常或 GPT 回退 | 预检或发前阻断，不建终端/不发送 | 修复对应真实配置/入口后重新预检；不由强度覆盖掩盖 |
| 终端实例/回执/PID/原生 UUID/Orca 会话漂移、插入对话/轮次、同 UUID 多原生文件、不可读/在途 | 保留现场，停止受影响路径，不重投 | 只读续查原请求；确认旧尝试结束且阻塞解除后另建新场 |
| 超时或发送回执歧义 | 只读续查原请求，**绝不重发**；无新增完整轮则停 | 原请求终止且确认无在途后重建新场 |
| Orca 回执 `provider=unsupported`、终答缺失/截断/`limited=true` | 记录限制；终答缺失/截断/`limited=true` 不判成功，保留现场 | 以精确原生轮 + Orca transcript 复核；修复/重建后才可判通过 |
| 费用、服务内部重试、网络落点、主控 DS 会话分项 Token | 标未知/未验证，不推断 | 需要时另行采集账单/抓包/独立计量 |

## 五、计量、费用与累计口径（脱敏）

| 现场 | 结果 | 模型请求 | 工具调用 | Token（total） | 轮耗时 | 费用/重试 |
|---|---|---:|---:|---:|---|---|
| `r09-769789dc285f-preflight-glm` | 预检记录 | 0 | 0 | 0 | 0 | 费用未知；无调用 |
| `r09-9fe061809920` | 控制器误停；目标实际 1 轮 READY `high`，不追认 | 1 | 0 | 59,836 | 2,211 ms | 费用未知；0 重发 |
| `r09-93536d0059ba` | **GLM 当前默认干净通过（2 轮）** | 2 | 0 | 119,727 | 2,309 + 1,783 ms | 费用未知；0 重试/0 重投 |
| r-09 DS 干净场 `r09-55b8b787d71e`（旧） | 通过 | 2 | 0 | 135,428 | 1,885 + 812 ms | 费用未知 |
| r-08 最终场 DS（旧） | 显式通过 | 41 | 40 | 3,059,647 | 6,460 + 176,680 ms | 费用未知 |
| r-08 最终场 GLM 实施者（旧） | 显式通过 | 7 | 4 | 459,810 | 6,301 + 75,537 + 18,707 ms | 费用未知 |
| r-08 最终场 GLM 评审者（旧） | 显式通过 | 4 | 2 | 242,722 | 2,346 + 18,675 ms | 费用未知 |
| r-07 GLM（旧封装） | 历史参照 | 4 | 2 | 242,078 | 9,677 + 18,034 ms | 费用未知 |

- 口径：按每轮 `token_usage_record.usage.total_tokens` 求和（cached input 与 reasoning output 是子集，不重复加）；`totalTokenUsage` 为原生 `token_count` 累计快照。费用无币种/单价字段，标 `null`；模型内部自动重试无字段，标未知；本任务无发送重试。旧场与新场分列，不跨场累加；主控 DS 会话跨工单累计无法按子任务拆分，未并入新目标数字。

## 六、负责人决定与保留现场

- **是否接受配置控制/延续的工程结论**：由负责人亲试后独立决定；建议先看 `r09-93536d0059ba`（GLM 当前默认）、`r09-55b8b787d71e`（DS 默认）、`r08-5311a83193dd`（r-08 显式双方）与 55 项本地测试。
- **是否继续下一阶段/验收**：由负责人另行决定；本报告不代勾选规格或工单，不把模拟结果写成真实生效，不把历史 `r09-dbd...`/`r09-9fe...` 失败场追认为通过。
- **保留现场**：`r09-dbd...`（历史 max 停止，0 调用）、`r09-9fe...`（T-03 首次控制器误停，保留终端/原生 1 轮）、`r09-935...`（GLM 当前默认通过）、`r09-55b...`（DS 默认通过）、r-08/r-07 旧记录及全部控制器失败记录均未改动；所有新终端 `--keep-open`，不关闭、不重投。

## 参考

- [T-03 工单](../../tickets/T-03-repair-continuity-probe.md)
- [T-03 证据](../evidence.md)
- [`r09-93536d0059ba/record.md`](../orca/runs/r09-93536d0059ba/record.md)（GLM 当前默认通过）
- [`r09-769789dc285f-preflight-glm/record.md`](../orca/runs/r09-769789dc285f-preflight-glm/record.md)（预检记录）
- [`r09-9fe061809920/record.md`](../orca/runs/r09-9fe061809920/record.md)（首次控制器误停，保留）
- [`r09-55b8b787d71e/record.md`](../orca/runs/r09-55b8b787d71e/record.md)（DS 默认通过）
- [`r09-dbd044ba4e0c-glm-stop/record.md`](../orca/runs/r09-dbd044ba4e0c-glm-stop/record.md)（历史 GLM 停止场）
- r-08 最终场 `../../../r-08/prototype/orca/runs/r08-5311a83193dd/record.md`
