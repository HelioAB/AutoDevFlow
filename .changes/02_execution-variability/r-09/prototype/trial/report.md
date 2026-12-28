# r-09 T-02 独立复核与负责人亲试指南

> 日期：2026-12-28（Asia/Shanghai）
> 方式：仅只读复核 [evidence.md](../evidence.md) 所指的脱敏现场、原始非敏感配置与原生轮次记录，以及 r-07、r-08 的对应报告、运行说明与验证逻辑。本报告未启动终端、未投递、未重跑、未访问凭据，也未触发密码弹窗；未修改证据、规格、工单或持久文档。
> 目标：对本项目唯一 Orca 工作区 `bf24deb0-a772-451a-8623-85391df2a67f::/Users/heli/MyWorkspace/01__Projects/P-011__AutoDevFlow` 内 V5 受管 Codex CLI 的 Orchestrator `codex-ds` 与 Worker `codex-glm` 分别复核配置控制与延续，交付可操作的亲试步骤。

## 一、独立复核结论摘要

| 侧 | Harness / 入口 | Profile | 模型 ID | 思考强度 | 路由目标与已核实边界 | 首次 → 复用 → 新开 | 当前判定 |
|---|---|---|---|---|---|---|---|
| Orchestrator | Codex CLI `0.177.1`；`env -u CODEX_HOME /Users/heli/.local/bin/codex-ds` | `ds`（封装强制 `-p ds`） | `deepseek-flash` | `high` | provider `ds`、Profile `base_url=https://api.deepseek.com`；原生 provider 已核对，**未验证网络落点** | r-08 显式首轮 → 同进程接票轮；r-09 默认首轮 → 同进程后续轮；r-09 新进程首轮 | **已证实**（r-08 显式 + r-09 默认实测） |
| Worker | Codex CLI `0.177.1`；`env -u CODEX_HOME /Users/heli/.local/bin/codex-glm` | `glm`（封装强制 `-p glm`） | `glm-5.3` | 目标 `high` | provider `glm`、Profile `base_url=https://open.bigmodel.cn/api/v1`；原生 provider 已核对，**未验证网络落点** | r-08 显式首轮 → 同进程实施/补修；另开评审新进程 | r-08 显式条件**已证实**；r-09 当前入口默认省略**未验证（停止）** |

**第二阶段工程结论的核心边界**：

1. 先区分“进程内延续”“封装重新指定”“调用者显式重指定”“Profile 默认匹配”：同值不等于继承；调用者传了与默认相同的值，只证明显式重指定生效，不证明必须传参。
2. r-08 最终场（`r08-5311a83193dd`）的两端调用者都显式传了 `-m <model> -c model_reasoning_effort="high"`，当时 Profile 默认也是同值，故该场只能证实“显式重指定后生效 + 同进程延续”。
3. r-09 DS 新进程默认省略 `-m/-c` 的现场证明：封装注入模型、Profile 默认给 `high`，四项仍命中目标；同进程后续轮未重设且逐轮一致，为**进程内保留**。
4. r-09 当前 `~/.codex/glm.config.toml` 的 `model_reasoning_effort` 已从 r-08 时的 `high` 变为 `max`（mtime 2026-12-28 16:50:26）。省略 `-c` 会启动 `max`，与目标 `high` 失配；按“不得为对照启动错误配置/漂移即停”，未创建 GLM 终端，未发请求。**GLM 当前入口的默认省略结论保持开放**，恢复条件见第三节。
5. 路由只能核对实际 provider（原生 `session_meta.model_provider` / `thread_settings.model_provider_id`）与对应 Profile 的 `base_url` 配置；未抓包、未查服务端，不能宣称网络实际落点已核实。

## 二、从记录独立核对的身份、轮次、任务与产物

以下字段逐项对照 `evidence.md` 所引 `record.md` 与原生 rollout；未在本报告转载随机代号或对话正文。

### 1. r-08 最终场 `r08-5311a83193dd`

| 对象 | 实际启动者/入口 | 标签（记录可核对） | handle | 实例 incarnation | 进程 PID / 命令 | 原生会话 | Orca session | 独立对话轮 |
|---|---|---|---|---|---|---|---|---:|
| DS 发起方 | 当前 `codex-ds`（由负责人/主控启动） | **r-08 record 未显式记录 DS 标签（记录缺口，不臆造）** | `term_c6551d5f-d02c-4474-8e06-9339788f0064` | `d135dced-ac71-4f56-bcb8-1543a1601a5c` | `27563`；`/opt/homebrew/bin/codex -p ds -m deepseek-flash -c model_reasoning_effort="high"` | `01a2bbb7-d247-7593-a9b4-e0afdd984e2d` | `d336de4d-d4f7-4ee8-b50c-6262d07c25bf` | **2**（READY、接票） |
| GLM 实施者 | DS 经 Orca 新开 | `r08-5311a83193dd-impl` | `term_a3523960-c737-4c28-8788-59df0fcec006` | `000b767a-a1ef-4398-934c-03f87bb5a0b0` | `28158`；`/opt/homebrew/bin/codex -p glm -m glm-5.3 -c model_reasoning_effort="high" ...` | `01a2bbb8-4c28-73f0-aa84-83ba468a9f75` | `13fcb110-86bd-4670-88e9-c067cec90afa` | **3**（READY、实施、补修） |
| GLM 评审者 | DS 另开（新进程、新会话） | `r08-5311a83193dd-review` | `term_6e97d857-eb52-47c6-b31f-be6840711877` | `e5381fd6-4082-4f98-9bbe-9f1e8fa495f5` | `32676`；同模板显式 `-m glm-5.3 -c high` | `01a2bbb9-d04f-7173-8d88-d299f2f3b75b` | `d618fd59-b30e-4b79-9115-2d45b2fea9ed` | **2**（READY、评审） |

- 轮次口径：DS 第 2 轮的 40 次模型请求与 40 次工具调用是**同一轮内**的工具循环，不能算作 40 个独立对话轮；独立轮次以 `task_started/task_complete` 与各自 `turn_context` 为准。原生记录显示 DS 2 个 `turn_context`、GLM 实施者 3 个、评审者 2 个，`thread_settings_applied` 分别 2/3/2 条，值均为 `model_provider_id` 对应 `ds`/`glm`、`model` 对应 `deepseek-flash`/`glm-5.3`、`reasoning_effort=high`。
- 实施/补修同一 Worker：同一 `term_a352...`、PID `28158`、原生 `01a2bbb8-...`、Orca session `13fcb110-...`；评审另开：`term_6e97...`、PID `32676`、原生 `01a2bbb9-...`，初始历史只有 READY 前上下文，无实施对话。
- 任务回执与适用产物（r-08 record `sent/fetched/verified/artifact` 行与 r-08 报告）：3 封 dispatch 邮件、各 1 条警告、各 1 次查信、0 重投；`verified` 的 `checks=1, retries=0`：

| 任务 | 邮件 ID | 发前基线条数 | 轮耗时 | 终答字节 | 产物 | 结论 |
|---|---|---:|---:|---:|---|---|
| 实施 | `msg_b7859d6f3ae2` | 2 | 75,537 ms | 49 | `a.txt` 24 字节，目录内唯一普通单链接文件 | 独立成功、匹配 |
| 评审（另开新进程） | `msg_69b7a4a90f03` | 2 | 18,675 ms | 28 | 只读 `a.txt`；未改写 | 独立成功、匹配 |
| 补修（原实施会话） | `msg_ec9edcfb8a37` | 6 | 18,707 ms | 28 | `fixed.txt` 24 字节，同值、目录内唯一普通单链接文件 | 独立成功、匹配 |

- `agent read` 结果：r-08 结束时 DS 的读取曾出现 `limited=true`，已用原生记录补核；GLM 读取 `limited=false`，无两种截断标记（`… (truncated)` / `... (truncated)`）。任务文本、终答与产物字节均经独立比对（报告见 r-08 report）。

### 2. r-09 新增记录

| 场次 | 对象 | 启动者 | 标签 | handle / incarnation | PID / 命令 | 原生会话 / Orca session | 实际轮次 | 结论 |
|---|---|---|---|---|---|---|---|---:|---|
| `r09-55b8b787d71e` | DS 新终端 | 当前 `codex-ds` 任务终端（PID 46345，原生 `01a2bbd3-...`） | `r09-55b8b787d71e-ds` | `term_c3edc907-5416-4b86-a7ac-31b332073ed4` / `6a239806-15d3-43c2-b6a8-854a379ad7ac` | `72610`；`/opt/homebrew/bin/codex -p ds -m deepseek-flash`（无 `-c`） | `01a2bbe0-3465-7ac2-961d-60bc48f2485b` / `743c308e-52c2-4a1e-8704-c2b81a2a4882` | **2**（READY、后续回忆） | **干净通过**，配置逐轮一致，`limited=false` |
| `r09-dbd044ba4e0c-glm-stop` | GLM 预检 | 当前 `codex-ds` | 无（未创建） | 无 | 无 | 无 | 0 | **停止**：Profile 默认 `max` 与目标 `high` 漂移 |
| `r09-11b4df33dfdf` | DS 空闲目标 | 当前 `codex-ds` | `r09-11b4df33dfdf-ds` | `term_15a6e2c6-...` / `6cf4d010-...` | `47317`；同默认入口 | `01a2bbda-a01f-7742-9d6d-f994ebc24c4a` / 未注册 | 0 | 控制器启动等待缺陷；未发请求，保留现场 |
| `r09-1af2320638aa` | DS | 当前 `codex-ds` | `r09-1af2320638aa-ds` | `term_e81d2f8d-...` / `4b774e93-...` | `49449`；同默认入口 | `01a2bbdc-1710-7293-a2c6-137699f3c817` / `4816dfdd-...` | 2（原生均成功） | 控制器解析缺陷；不计通过，保留旁证 |
| `r09-52b5d21f4ff4` | DS | 当前 `codex-ds` | `r09-52b5d21f4ff4-ds` | `term_a8e9cd59-...` / `6a16e712-...` | `71908`；同默认入口 | `01a2bbdf-e412-7bb2-8ea3-cce924e8bdea` / `c06f6ae6-...` | 2（原生均成功） | 控制器比较缺陷；不计通过，保留旁证 |

- r-09 干净场每轮交叉项：进程 argv `-p ds -m deepseek-flash`（无 `-c`）、TUI `deepseek-flash high`、`session_meta.model_provider=ds`、`turn_context` `deepseek-flash/high`、`thread_settings_applied` `deepseek-flash/ds/high`、响应模型 `deepseek-flash`；首轮前 0 轮、无 fork；第二轮同 PID/同原生会话/同 Orca session，值逐轮一致。
- 控制器失败场的原因均在本地 `r-09/prototype` 检查器，不是 Harness、Orca、模型或目标配置失败；修复后经 30 项本地测试与 r09-55b 真实复测通过。证据与记录保留，不重写失败历史。

## 三、已证实 / 失败 / 未验证（故障层、停止点、恢复条件）

| 项目 | 状态 | 故障/证据层 | 停止点与影响 | 恢复条件 |
|---|---|---|---|---|
| DS 默认入口新进程四项命中目标（`r09-55b8b787d71e`） | **已证实** | 真实现场（Harness+Profile+Orca 封装） | — | — |
| DS 同进程/同原生会话后续轮保留（r-08 接票 + r-09 后续轮） | **已证实** | 真实现场原生 `turn_context`/`thread_settings` 与同 PID 证据 | — | — |
| GLM r-08 显式条件的首次/复用/新开四项命中目标与任务产物 | **已证实（有条件）** | r-08 真实现场；调用者显式 `-m/-c` | 只证明显式重指定生效，不证明必须传参；网络落点未验证 | 需要默认复现证据时按下方恢复 |
| GLM 当前入口默认省略复现 | **失败/停止（未验证）** | Profile 配置层：`~/.codex/glm.config.toml` `model_reasoning_effort=max`（16:50:26）vs 目标 `high`；r-08 记录当时为 `high` | GLM 预检、创建终端前停止；未启动错误配置、0 调用 | 负责人确认并恢复 `high`（或正式改目标为 `max`）后，先预检再以 `probe.py --profile glm` 做默认省略实测；未获授权不改全局配置 |
| GLM 在 `max` 默认下显式 `-c high` 覆盖效果 | **未验证** | 未启动（漂移停止；不把显式覆盖当默认复现） | 未消耗调用 | 若负责人需要显式覆盖路径：先明确授权、在全新终端传 `-m glm-5.3 -c model_reasoning_effort="high"`，逐步核对进程/TUI/原生，并单列为显式重指定 |
| r-09 控制器启动/解析/比较缺陷（`r09-11b4`、`r09-1af`、`r09-52b`） | **已修复并保留现场** | r-09 原型检查器；非目标配置/模型 | `r09-11b4` 目标未发（0 请求）；`r09-1af`/`r09-52b` 目标实际各 2 轮成功后控制器停止；均未重发 | 已修复并加本地样例；r09-55b 复测通过；旧场保留不追认 |
| 历史 r-07/r-08 的派发/指南截断/回执等失败 | 报告已记录（已修复） | r-07/r-08 本地原型或 Orca 接口（详见 r-07/r-08 报告） | 不影响本轮配置结论 | r-08 最终场已修复回归通过；保留旧场不追认 |
| 会话内切换 `/model`、`resume`/`fork`、非默认值 override、实际网络落点、计费 | **未验证** | 本轮范围外/无观测字段 | 只按当前证据下结论 | 另行授权与设计后验证；不得用同值或成功一次推及未测配置 |
| 模型服务内部自动重试、正式费用、主控 DS 会话按子任务拆分 Token | **缺失/未知** | 原生 rollout 无字段；持续会话累计不可拆分 | 不推断成本优劣 | 需要账单或独立计量能力时另行采集 |

- 未发现目标模型输出失败、身份冲突、Orca 派发失败或原生记录与进程/TUI 不一致；DS 干净场 `agent read` 两次均 `limited=false`，无截断标记。r-08 GLM 两场也 `limited=false`；r-08 DS 最终读取 `limited=true` 的情况已用完整原生记录补核（见 r-08 报告）。

## 四、计量复核（耗时、请求、工具调用、重试、Token、费用）

口径：Token 取原生 `token_usage_record.usage.total_tokens` 按轮求和（含 cached input 与 reasoning output；两者是子集，勿重复加总）；`token_count.total_token_usage` 为会话累计快照，与分轮总数核对。工具调用按原生 `response_item` 的 `function_call` 计数；费用和内部自动重试无字段，标为未知，不做成本推断。

| 现场 / 侧 | 请求数 | 工具调用 | Token | 轮耗时 | 费用 / 重试 |
|---|---:|---:|---:|---|---|
| r-09 `r09-55b8b787d71e` DS（干净通过，2 轮） | 2 | 0 | 135,428 | 1,885 + 812 ms | 费用未知；本地重试 0（另见下） |
| r-09 全部 DS 新终端尝试（含控制器失败 3 场，6 轮） | 6 | 0 | 405,202（input 405,001 / cached 396,800 / output 201 / reasoning 183） | 轮时长见 evidence 第七节 | 费用未知；目标未重发；控制器局部修正后另建新场 |
| r-09 GLM（当前） | 0 | 0 | 0 | 0（预检停止） | 费用未知；无调用 |
| r-08 最终场 DS（2 独立轮；41 次响应） | 41 | 40（含 `write_stdin`） | 3,059,647 | 6,460 + 176,680 ms | 费用未知；0 重投 |
| r-08 最终场 GLM 实施者（3 独立轮；READY+实施+补修） | 7 | 4（查信/写入各 2） | 459,810 | 6,301 + 75,537 + 18,707 ms | 费用未知；各邮件 1 次查信、0 重投 |
| r-08 最终场 GLM 评审者（2 独立轮；另开进程） | 4 | 2（只读） | 242,722 | 2,346 + 18,675 ms | 费用未知；0 重投 |
| r-07 成功场 GLM（旧封装，两轮参照） | 4 | 2 | 242,078 | 9,677 + 18,034 ms | 费用未知 |

- **不重复累加**：r-08 报告中的 29 项离线测试、早期探测/失败正式场不计入上表；r-09 新增 405,202 与 r-08/r-07 数字不得相加当作“本阶段总成本”（r-09 DS 任务终端自身跨工单累计也无法按子任务拆分）。若需总账，应分场列示，缺主控 DS 的按子任务拆分口径。
- 重试口径：目标侧没有重发/重投；r-09 控制器为修复本地检查器缺陷另建了全新 DS 终端场次（不是向旧目标补发）。r-08/r-07 的另建现场重试记录见各自报告；服务内部自动重试未知。

## 五、勾选建议（仅建议；未修改规格/工单）

| 规格/工单条目 | 建议 | 理由 |
|---|---|---|
| 第二阶段「配置延续」勾选（`spec.md` 第二阶段） | **暂不勾选完整项**；可记录“DS 已证实；GLM r-08 显式条件已证实，当前默认入口因 Profile 漂移未验证” | 缺 GLM 当前入口默认省略的现场证据；缺证/停止不能算该项通过 |
| 「工程结论」勾选（`spec.md` 第二阶段交付） | **暂不勾选完整项或仅按子项记录**，待负责人决定是否接受带条件的结论 | r-07/r-08/r-09 已能给出双方控制方式/目标/实值/限制；GLM 当前默认漂移未解除、真人验收未进行 |
| 「真人验收」勾选（`spec.md` 第二阶段交付） | **保持由负责人亲自决定，不代勾选** | 本节第六部分提供可操作步骤；是否接受与是否继续是负责人的独立决定 |
| T-01 验收项 1（双方复用/新开四项来源） | 部分满足：DS 满足；GLM 当前默认未满足 | 见 evidence 第九节；GLM 需恢复后补测 |
| T-01 验收项 2（真实记录 + 本地同值不同来源/漂移测试） | 建议勾选（记录与 30 项测试已交付；失败场保留并说明） | 真实 DS 通过场、GLM 停止场、控制器缺陷场均在 r-09/orca/runs/ 下可核对 |
| T-01 验收项 3（双方耗时/请求/工具/重试/Token/费用与停止/恢复） | 建议按“已提供，但 GLM 当前默认项开放”记录，不勾完整 | 计量口径与缺失已说明；缺 GLM 当前默认现场 |
| T-02 本报告交付 | 已交付 `trial/report.md`（只读复核+亲试指南） | 本文件 |

## 六、负责人亲试指南（按已核实入口操作）

> 目标：让负责人亲自判断 V5 配置能否按需选择、实际生效并延续。以下命令均为受管入口模板；**不要**把 r-08 或 r-09 旧终端当作亲试现场，除非负责人明确接受复用旧现场；新亲试必须新建独占终端/标签。若任何时候 `orca` 或系统出现密码弹窗风险，立即暂停并按本节第 4 小节的停止条件请求授权，不读取钥匙串、密码管理器、明文密钥或完整环境。

### 0. 亲试前只读核对（不启动模型）

1. 在项目根核对真实路径、Git 根、唯一工作区：
   ```sh
   cd /Users/heli/MyWorkspace/01__Projects/P-011__AutoDevFlow
   git rev-parse --show-toplevel
   orca worktree list --limit 10000 --environment local --json
   ```
   预期：Git 根等于项目根；`worktrees` 中该路径只出现一次；记下完整 ID `bf24deb0-...::/Users/heli/MyWorkspace/01__Projects/P-011__AutoDevFlow`。
2. 只读核对非敏感 Profile 字段（不打印整文件、不碰凭据）：
   - `~/.codex/ds.config.toml`：预期 `model=deepseek-flash`、`model_provider=ds`、`model_reasoning_effort=high`、`base_url=https://api.deepseek.com`、`wire_api=responses`。
   - `~/.codex/glm.config.toml`：预期目标 `model=glm-5.3`、`model_provider=glm`、`model_reasoning_effort=high`、`base_url=https://open.bigmodel.cn/api/v1`、`wire_api=responses`。**截至本报告，GLM 当前实值为 `max`（16:50:26 变化），未恢复前不要做下面的 GLM 默认省略步骤（见步骤 2 的阻塞说明）。**
3. 查看 [evidence.md](../evidence.md) 与 [`r09-55b8b787d71e/record.md`](../orca/runs/r09-55b8b787d71e/record.md) 的字段；本地检查器测试（只读、无网络/Agent）：
   ```sh
   cd .changes/02_execution-variability/r-09/prototype
   python3 -B -m unittest discover -v   # 当前 30 tests OK
   ```

### 1. Orchestrator `codex-ds`（当前可亲试；与 r-09 已证实路径一致）

1. 创建独占新终端（新标签；`--keep-open` 保留现场；`exec env -u CODEX_HOME` 清除继承的 CODEX_HOME）：
   ```sh
   orca terminal create --worktree "id:$WORKTREE_ID" --title "trial-ds-$(date +%H%M%S)" \
     --command 'exec env -u CODEX_HOME /Users/heli/.local/bin/codex-ds' --keep-open \
     --environment local --json
   ```
   记录回执里的 `handle`、`paneKey`（= `tabId:leafId`）、`incarnationId`、`worktreeId`、`processId`；核对 `terminal list` 只有这个新 handle、标签唯一，没有旧板/重复标签。
2. 发前锁定身份与配置（不要只看标题/末屏）：
   - `orca terminal show --terminal <NEW_DS_HANDLE> --environment local --json`：`preview` 应含 `deepseek-flash high` 与原生 UUID；`agentIdentity=codex`、`worktreeId` 与回执一致。
   - `ps -p <PID> -o command=`：应匹配 `/opt/homebrew/bin/codex -p ds -m deepseek-flash`（未传 `-c`；若你手动传 `-c`，这是显式重指定，不算默认复现）；`orca agent list` 找到该 pane 对应的 Orca session（首轮前可能为空，首轮后注册）。
   - 不要读取 `CODEX_SWITCH_*` 或系统钥匙串；受管入口自己按需注入。
3. 发一次无文件 READY 注册（只对唯一全新目标；只有一个 `terminal send`）：
   ```sh
   orca terminal send --terminal <NEW_DS_HANDLE> --text '只回复 READY，不操作文件' \
     --enter --wait-submit 30 --environment local --json
   ```
   等待原生 rollout（`~/.codex/sessions/...` 中对应 UUID）出现，核对：
   - `session_meta`: `model_provider=ds`、`cwd` 项目根、`source=cli`、`thread_source=user`、`originator=codex-tui`、`forked_from_id` 空、`cli_version=0.177.1`；
   - `turn_context`: `model=deepseek-flash`、`effort=high`；`thread_settings_applied`: `model=deepseek-flash`、`model_provider_id=ds`、`reasoning_effort=high`；`token_usage_record.model` 为 `deepseek-flash`；`task_started/task_complete` 仅 1 轮且终答 `READY`；
   - `orca agent read <SID>`：`state=done, source=transcript, limited=false`，基线为 `user: 只回复 READY，不操作文件` / `assistant: READY`，无 `… (truncated)` / `... (truncated)`。
4. 在同一原会话发独立后续轮（不要在发前重设任何配置）：
   ```sh
   orca terminal send --terminal <NEW_DS_HANDLE> --text '上一轮你回复了什么？只输出原文，不解释，不操作文件。' \
     --enter --wait-submit 30 --environment local --json
   ```
   发前重核 handle/incarnation/PID/native UUID/TUI 未变；完成后核对原生 `turn_context` 增至 2 条且仍 `deepseek-flash/high`、`thread_settings_applied` 2 条均 `ds/high`、同一 PID/同一原生会话、`task_started/task_complete` 新增 1 个独立 turn（不要用工具调用次数充当轮次）、答复为 `READY`、`orca agent read` 的 `limited` 与截断标记通过。
5. 新开会话对照（如要亲测“新进程”）：按步骤 1 另建一个**全新标签**的 `codex-ds` 终端（不复用旧 handle/session），只发 READY，核对新 PID/新原生 UUID、首轮前 0 历史、无 fork、四项仍命中目标。不要用 `resume`/`fork` 代替新开。

### 2. Worker `codex-glm`（当前步骤被 Profile 漂移阻塞，先处理再试）

- **当前阻塞**：截至本报告 `~/.codex/glm.config.toml` 的 `model_reasoning_effort=max`，而目标为 `high`。若按默认入口省略 `-c` 启动，将得到 `max`（错误配置），按停止条件**不得启动**。请负责人先选择并完成其一：
  1. 授权恢复全局 Profile 默认 `model_reasoning_effort = "high"`（之后重跑只读预检确认 `matchesTarget`），或
  2. 正式确认将 Worker 目标改为 `max`（需同步变更验收目标），或
  3. 明确授权用显式覆盖做一次“非默认目标”亲试：在全新终端命令中用 `-m glm-5.3 -c model_reasoning_effort="high"`，并把它记为**显式重指定**，不是 Profile 默认复现。
- 恢复为 `high` 后，GLM 默认入口步骤（与 DS 对等）：
  1. 创建独占新 GLM 终端：
     ```sh
     orca terminal create --worktree "id:$WORKTREE_ID" --title "trial-glm-$(date +%H%M%S)" \
       --command 'exec env -u CODEX_HOME /Users/heli/.local/bin/codex-glm' --keep-open \
       --environment local --json
     ```
  2. 发前核对回执 `handle/paneKey/incarnation/worktreeId`、新 `codex` PID、命令 `/opt/homebrew/bin/codex -p glm -m glm-5.3`（省略 `-c`）、TUI `glm-5.3 high` 与原生 UUID；发一次 READY（同上模板）；核对 `session_meta.model_provider=glm`、`turn_context` `glm-5.3/high`、`thread_settings` `glm/glm/high`、响应模型 `glm-5.3`、无截断。
  3. 在同一原会话发独立后续轮（同 DS 提示），核对同 PID/同原生会话、独立轮次 +1、四项逐轮一致。
  4. 再另开**第二个**全新 GLM 终端（新标签、新 PID、新原生会话、无继承历史），只发 READY，核对四项仍命中；如需临时使用显式 `-c high`，必须在记录中标注为显式重指定，并与默认省略结果分开。
- 过去已证实的 r-08 条件（显式 `-m glm-5.3 -c high`、当时默认 `high`）可作历史参照，但不能代替当前新场的默认复现。

### 3. 每场应记录与核对的四项目标

| 配置项 | `codex-ds` 目标 | `codex-glm` 目标 | 核对来源（至少两项交叉） |
|---|---|---|---|
| Profile | `ds` | `glm` | 封装 argv `-p`、TUI/原生/Orca 身份 |
| 模型 ID | `deepseek-flash` | `glm-5.3` | 进程 argv、TUI 状态、原生 `turn_context`、响应 `token_usage_record.model` |
| 思考强度 | `high` | `high`（当前 Profile 默认已漂移至 `max`） | 进程 argv（是否 `-c`）、TUI、原生 `turn_context.effort`、`thread_settings_applied.reasoning_effort` |
| 路由 | `ds` / `https://api.deepseek.com` | `glm` / `https://open.bigmodel.cn/api/v1` | 原生 `session_meta.model_provider`、`thread_settings.model_provider_id`、Profile 配置 `base_url`（**不宣称网络落点**） |

### 4. 停止条件、安全边界与负责人决定

- **独占新场**：新终端用唯一标签、新工作区映射，不复用旧 handle/incarnation/PID/native session；旧 r-08/r-09 现场只读，不向其补发、不将其代替新亲试。文件类任务若需产物，另建独占空目录且独占新建，拒绝链接/覆盖/越界；配置亲试只需 READY 与后续轮，不写文件。
- **发前与每轮核对**：`handle`、`paneKey`、`incarnationId`、`worktreeId`、PID/argv、TUI、原生 session/rollout、Orca session 任一漂移、歧义或冲突即停；保留现场，不换目标。
- **漂移/回退即停**：模型/强度/provider 与目标不一致、出现 GPT 回退、Profile 默认被改（如当前 GLM `max`）、配置来源与预期不符 → 停止，不启动错误配置，不自行改全局配置。
- **超时不重发**：等待超时只做只读续查原请求；确认终止且阻塞解除前，不另发、不换目标；需要重试时先确认旧请求终止、排除阻塞、重新建独占新场。
- **凭据边界**：禁止读取钥匙串、密码管理器、明文 API Key、完整环境或调用模型列表接口；只用已确认不会触发密码弹窗的受管入口。出现系统密码弹窗风险、需扩大权限/外部影响或修改全局配置时，暂停相关操作并由负责人给出具体授权。
- **人工决定**：请负责人分别回答“是否接受配置控制/延续的工程结论”和“是否继续下一阶段/验收”；本报告不代勾选，缺证项保持开放。若接受前希望先解除 GLM 阻塞，按第 2 节恢复条件处理后，再以新场补测并由负责人复核。

## 七、证据与限制

- 本报告只复核了 r-09 证据与 r-07/r-08 既有脱敏记录/报告；未重跑 r-08 或 r-09 现场，未向任何终端发送消息。所有数字与身份字段均可在 [evidence.md](../evidence.md) 与对应 `record.md`、原生 rollout（路径见 r-09 记录与 r-08 报告）中追溯。
- 已知证据缺口：r-08 最终场 DS 终端标签未落入 record（只记 handle/incarnation/PID/原生/Orca session，不影响配置结论）；GLM 当前默认省略未验证（Profile 由 `high` 变 `max`，恢复前不得视为通过）；r-09 主控 DS 会话 Token 无法按子任务拆分；费用/内部重试/网络落点缺失。
- 本报告不构成对 r-07/r-08 旧现场的重验证，不改变 r-07 负责人接受结论，也不替代负责人真人验收。

## 参考

- [r-09 T-01 证据](../evidence.md)
- [r-08 报告](../../../r-08/prototype/trial/report.md)、[r-08 运行说明](../../../r-08/prototype/README.md)
- [r-07 报告](../../../r-07/prototype/trial/report.md)、[r-07 profiles 核实](../../../r-07/research/profiles.md)
- [规格](../../../spec.md)
