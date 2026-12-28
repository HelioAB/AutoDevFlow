# r-09 T-04 证据：发送前守卫、回执绑定与双侧预检隔离

> 日期：2026-12-28（Asia/Shanghai）
> 范围：本项目唯一 Orca 工作区 `bf24deb0-a772-451a-8623-85391df2a67f::/Users/heli/MyWorkspace/01__Projects/P-011__AutoDevFlow` 内的 V5 受管 Codex CLI：Orchestrator `codex-ds`（`ds` / `deepseek-flash` / `high` / `https://api.deepseek.com`）与 Worker `codex-glm`（`glm` / `glm-5.3` / `high` / `https://open.bigmodel.cn/api/v1`）。
> 边界：仅修改 `r-09/prototype/` 内的 `probe.py`、`continuity.py`、局部测试、`evidence.md`、`trial/report.md`，并新增唯一场次 `orca/runs/r09-1522def514b9/record.md`。历史现场、其他轮次、启动器、规格、工单、QA 与持久文档未改；未读钥匙串、密码管理器、明文密钥或完整环境；未调用模型列表接口；未操作负责人或旧终端；真实补测只经 `env -u CODEX_HOME` 与 `~/.local/bin/codex-glm` 新建专属终端。

## 一、当前结论（分角色）

| 角色 | 显式重指定出处 | 默认复现出处 | 同进程保留出处 | 配置路由 / 网络落点 | T-04 当前判定 |
|---|---|---|---|---|---|
| Orchestrator `codex-ds` | `r08-5311a83193dd` DS 发起方：调用者显式 `-m deepseek-flash -c model_reasoning_effort="high"` | `r09-55b8b787d71e`：默认入口无 `-c`，`model=wrapper-injected`、`effort=profile-default` | `r09-55b8b787d71e` 同 PID `72610`、同原生 `01a2bbe0-...`、同 Orca `743c308e-...`；`continuation.retained=true` | provider `ds`、Profile/原生 `base_url=https://api.deepseek.com`；**未抓包，实际网络落点未验证** | 既有真实默认/显式/保留证据有效；T-04 以双侧离线回归补充，不另起 DS 真实验证 |
| Worker `codex-glm` | `r08-5311a83193dd` GLM 实施者：调用者显式 `-m glm-5.3 -c model_reasoning_effort="high"`；**3 轮、3 条 `turn_context`、3 条 `thread_settings_applied`** | `r09-93536d0059ba`（旧场，仅两轮值可复用，缺独立 `final_guard`）与 **T-04 新场 `r09-1522def514b9`**（默认无 `-c`，`effort=profile-default`） | `r09-1522def514b9` 同 PID `91575`、同原生 `01a2bc1f-...`、同 Orca `35c7dc08-...`；`continuation.retained=true` | provider `glm`、Profile/原生 `base_url=https://open.bigmodel.cn/api/v1`；**未抓包，实际网络落点未验证** | **T-04 默认入口与完整发前/最终守卫链已真实通过** |

**T-04 关键变化**：

1. 预检分离共享前提与双侧结果：真实项目/Git 根、唯一工作区、受管 DS 发起者与共享启动器属于共享前提；两侧配置读取/解析、Catalog 支持、入口包装与执行计划逐侧保留原因。指定角色只要求共享前提与所选侧通过，全量预检要求双方通过；普通运行只在明确选定角色且预检通过后执行，失败留证复用同一次快照。
2. 发前守卫在每次 `terminal send` 前复核原始绑定、当前配置、原生历史前缀/精确轮数与已注册 Orca 状态/完整对话；忙碌、额外输入、身份冲突、缺失或不可读证据均不发。首轮的原生空文件/零轮、新生时间、无 fork、新 Orca 会话空闲为空均先验证；只有原生文件尚未生成且其余全新条件成立时才允许一次无文件 READY 注册，首轮后必须锁定唯一新 Orca 会话。
3. 回执校验绑定创建目标：核对 `send.accepted`、接受阶段、`send.handle`、`prompt.processIncarnation`、非空唯一 `requestId`；冲突、拒绝或缺失立即记录该次发送已尝试及不确定性并停止，不重发、不换端、不写成功。`input_accepted` + `provider=unsupported` 的受限形态保留为 `providerReceiptLimited=true`，只在与精确原生新增轮和完整 Orca 对话交叉成立时通过。
4. 原生内容核对完整用户输入顺序、启动上下文与终答：仅排除能独立识别的 Codex 启动包装（`skills_instructions` / `permissions instructions` / `apps_instructions`、当前项目根的 `AGENTS.md` 包装、当前项目根且结构可解析的 `<environment_context>`）；任意 `OTHER TASK`、轮外 `response_item`、额外轮次、空壳/旧时间戳记录均拒绝。Orca 逐项核对角色、原文、顺序、条数、`state=done`、`limited=false` 与截断标记。
5. 末轮后从原始绑定独立重读两侧，核对两轮、进程仍存、唯一会话与四项配置一致，依次写 `final_guard` 再写 `complete`。运行中仍只有纯强度失配可走有界自动纠正；身份、历史、回执或 Orca 冲突不能转成纠正重试；错误强度轮次不追认，重设不记为进程内保留；超时只读续查、不重发。
6. 记录携带运行代码摘要（`gitRev`、`probeSha256`、`continuitySha256`）、创建前工作区/进程/原生身份清单、`createdBefore`、每轮 TUI/原生元数据/上下文/线程设置/响应模型/回执/Orca 摘要与两次 `verified` 后的独立 `final_guard`。

## 二、四项配置 × 三阶段（分角色）

### A. Orchestrator `codex-ds`

| 阶段 | Profile | 模型 | 强度 | 路由来源 / 核对边界 | 出处 |
|---|---|---|---|---|---|
| 显式重指定 | `ds`（入口强制 `-p ds`） | `deepseek-flash`，调用者 `-m` | `high`，调用者 `-c` | provider `ds`，Profile `base_url=https://api.deepseek.com`；原生 provider 已核对，网络落点未验证 | `r08-5311a83193dd` DS 发起方 |
| 默认复现 | `ds` | `deepseek-flash`，封装注入 | `high`，Profile 默认，省略 `-c` | 同上；`model=wrapper-injected`、`effort=profile-default`、`route=profile-config` | `r09-55b8b787d71e` |
| 进程内保留 | 未重设 | 逐轮保持 `deepseek-flash` | 逐轮保持 `high` | 逐轮原生 `turn_context`/`thread_settings` 一致 | `r09-55b8b787d71e` 同 PID `72610`、同原生/Orca 会话 |

### B. Worker `codex-glm`

| 阶段 | Profile | 模型 | 强度 | 路由来源 / 核对边界 | 出处 |
|---|---|---|---|---|---|
| 显式重指定 | `glm`（入口强制 `-p glm`） | `glm-5.3`，调用者 `-m` | `high`，调用者 `-c` | provider `glm`，Profile `base_url=https://open.bigmodel.cn/api/v1`；原生 provider 已核对，网络落点未验证 | `r08-5311a83193dd` GLM 实施者：3 轮、3 条 `turn_context`、3 条 `thread_settings_applied` |
| 默认复现（旧场） | `glm` | `glm-5.3`，封装注入 | `high`，Profile 默认，无 `-c` | 同上 | `r09-93536d0059ba` 两轮值；记录缺独立 `final_guard` |
| 默认复现（T-04 新场） | `glm` | `glm-5.3`，封装注入 | `high`，Profile 默认，无 `-c` | 同上；两轮 `values` 一致、响应模型 `glm-5.3` | **`r09-1522def514b9`**（两次 `verified` → `final_guard` → `complete`） |
| 进程内保留 | 未重设 | 同 PID/同原生日志逐轮一致 | 同 PID/同原生日志逐轮一致 | 同会话、同 Orca 候选；`continuation.retained=true` | `r09-1522def514b9` 同 PID `91575`、原生 `01a2bc1f-...`、Orca `35c7dc08-...` |

- **来源分层**：`caller-explicit`（显式重指定）、`wrapper-injected`（封装模型参数）、`profile-default`（默认强度省略覆盖）、`auto-override`（仅强度失配的进程级 `-c high`）、`wrapper-forced`（Profile 入口）、`profile-config`（路由配置）。不把来源相同/不同混写。
- **路由与网络**：以上只证明 Profile 与原生元数据中的 provider/base_url 一致；未抓包、未查询服务端，不能宣称实际网络请求落点。

## 三、既有证据只读复核（未改旧记录）

复核未写入旧记录，仅读取记录、原生 rollout 与当前解析器：

| 现场 | 复核结果 | 说明 |
|---|---|---|
| `r08-5311a83193dd` GLM 实施者 | 3 轮；**3 条 `turn_context`、3 条 `thread_settings_applied`**；响应模型均 `glm-5.3` | 修正此前“2 条 context/settings”的笔误；显式来源为 `caller-explicit`（model/effort）、`wrapper-forced`（profile）、`profile-config`（route） |
| `r08-5311a83193dd` DS 发起方 | 显式 2 轮；来源同上 | 只能证明显式重指定与同进程保留，不能证明默认省略 |
| `r09-55b8b787d71e` DS 默认场 | 2 轮，无 `-c`，`profile-default`；同 PID/原生/Orca 保留 | 现有 DS 默认与复用真实证据 |
| `r09-93536d0059ba` GLM 旧场 | 两轮 `glm-5.3 high`、0 工具、119,727 Token，Orca `limited=false`、entries 2→4；**记录从第二次 `verified` 直接到 `complete`，缺独立 `final_guard`** | 两轮实值可复用；不补写旧记录，不声称执行过当前最终检查链 |
| `r09-9fe061809920` GLM 误停场 | 控制器旧校验把 `provider=unsupported` 误判为阻断；目标实际 1 轮 READY/high | 历史保留不追认；T-04 受限回执正例由替身与 `r09-1522` 重新证明 |
| `r09-dbd044ba4e0c-glm-stop` | 当时默认 `max`，按旧规则停止，0 调用 | 历史事实保留；新规则仅自动进程级覆盖，不改全局配置 |
| `r09-11b4df33dfdf` / `r09-1af2320638aa` / `r09-52b5d21f4ff4` | 旧控制器失败场 | 原样保留，不重投、不纳入通过计数 |

## 四、T-04 离线基线、复现与回归

执行位置：`.changes/02_execution-variability/r-09/prototype`；命令：`python3 -B -m unittest discover -v`。

- **修改前基线**：`55 tests OK`（0.112s）。
- **T-04 补修后**：`69 tests OK`（本地隔离替身，不访问真实 Orca、网络或模型）。

### 关键反例：补修前偏差 → 补修后结果

| 反例 / 场景 | 补修前 | 补修后实测（替身实际调用与落盘） |
|---|---|---|
| 移除临时 GLM 入口封装 | 全量预检/记录误报 `ok`；选 GLM 才停 | 全量与选 GLM 的 `--preflight` / `--preflight-record` 均 `stop`、退出码 2；选 DS 仍 `ok`、退出码 0；0 终端创建、0 模型调用 |
| GLM 配置缺失/TOML 无效 | 选 DS 也出现未处理异常 | 双侧隔离：DS 完成模拟两轮（2 发送、`complete`）；GLM 受控停止、零创建，输出与记录 `blockingReason` 一致 |
| 共享 DS 发起者身份错误 | 可能被侧级检查掩盖 | 全量、选 DS、选 GLM 全部停止；记录与输出原因一致；零创建 |
| 新目标已有 `working` Orca 会话及其他输入、原生文件尚未生成 | 误发 1 次 | **0 次发送**、无 `complete` |
| 已有零轮原生记录但时间 `2020-01-01T00:00:00Z` | 误发 1 次 | 发前按 `createdBefore` 拒绝；**0 次发送**；空壳文件同样 0 次 |
| 首轮核验后只向 Orca 插入待处理消息、原生不变 | 总发送 2 次 | 续轮守卫读到额外输入/`working`，**总发送 2→1**；未追加续轮提示、无 `complete` |
| 首轮回执 `send.handle` 错、或 `processIncarnation` 错 | 发 2 次并成功 | 冲突当轮停止，**总发送 1**；无重发、无换端、无成功 |
| 续轮复用首轮 `requestId` | 发 2 次并成功 | 续轮回执冲突停止，**总发送 2**；无第三次发送、无成功 |
| 首轮原生 READY 前夹带 `OTHER TASK` | 两轮成功 | 首轮验证即停，**总发送 1**；失败记录不含额外任务正文 |
| 合法 Codex 启动上下文（developer 三包装 + 当前根 AGENTS/environment） | 可能误拒或放宽 | 完整顺序核对通过，双侧正常各发 2 次并 `complete` |
| 历史受限回执形态（`input_accepted` + `provider=unsupported`） | 误判失败 | 作为正例保留 `providerReceiptLimited=true`；仅在精确新增原生轮 + 完整 Orca 对话交叉成立时通过 |
| 末轮后进程消失、回忆错误、原生终答为空/截断、Orca 缺失/截断/`limited=true` | 可能落 `complete` | 均不写 `final_guard`/`complete`；总发送不增加 |

### 其余回归覆盖（69 项中）

- 双侧默认 `high` 省略可选覆盖、无虚假漂移；默认 `max` 自动追加进程级 `-c 'model_reasoning_effort="high"'` 且配置字节不变；默认 `max` + 显式 `high` 通过；错误路由叠加强度差仍阻断。
- 运行中仅强度失配：确认身份/历史/两侧无在途后另建独占场从首轮验证；纠正无效或叠加路由/身份冲突时零发送停止；错误强度轮次不追认。
- 实例换绑、插入原生轮次/对话、重复 UUID、重复 Orca pane/session 映射、超时不重发、软链外指、目录替换、独占记录冲突不覆盖既有内容。
- 安全写入：普通运行与预检记录共用从真实根逐级核验、`O_NOFOLLOW`、空目录排他创建路径；路径可疑时不建终端、不向该处写失败记录。

## 五、T-04 新 GLM 真实补证 `r09-1522def514b9`

- 记录：`orca/runs/r09-1522def514b9/record.md`（唯一新场；终端 `--keep-open`，未操作旧会话）。
- 运行代码：工作树基于 `f0b2f77f03a06e26565db4f5a9104ec3898d76b4`；`probe.py` SHA-256 `da3b1f2cbba90db616d10978f499044ab48c6d57c2fac0d855c90b559d810e24`；`continuity.py` SHA-256 `02dd27cfd93d562c225652076438f2ffa13bd12a3a74c5cb49603ab3928e9d06`。
- 发起者：`term_a4aab84e-9453-4718-a7de-729a827d8f8e` / PID `88246` / 原生 `01a2bc15-2c70-7702-b9f4-8af920a54523` / 实例 `ceb325fa-0c4c-45aa-8b41-c06eb7599b0b`；Profile `ds`、模型 `deepseek-flash`、工作区唯一匹配。
- 受管启动器：P-004 commit `0eeabbf7bf555654a9dc94ba1a673a70c000c885`；`mainSha256=1561501b...9c27`、`argsSha256=6cde1fb3...8527`；`codex-ds` `f7d2747b...2587d`、`codex-glm` `9915bfb9...1f223`。
- 创建前清单：工作区 handle 1、pane 1、Orca session 1、既有 Codex PID 5、可核实原生身份 468（含当前发起者与全部已知 rollout 文件名）；`createdBefore=1798452515.12814` 取自创建调用前。
- 目标绑定：标签 `r09-1522def514b9-glm`；`handle=term_d049fd86-d680-432f-8d34-6c8434739e95`；`paneKey=2c3c3fe2-c04b-4e27-a23b-e2819d3a924e:70ff591b-825c-4c03-a599-0e85261c5173`；实例 `1feeb8d6-fe4f-4a11-8a77-2eacd49983f4`；创建回执 `processId=91573`；Codex PID `91575`；命令 `/opt/homebrew/bin/codex -p glm -m glm-5.3`（无 `-c`）；原生 UUID `01a2bc1f-9293-7242-b20d-ffd70ae71bca`；Orca session `35c7dc08-7b35-4b90-b8ea-d323591d7996`。原生 SHA-256 `7c152842b1ab172a74b9d6c1de8cedd8d2b3beaed8c9dc56de4924dec070b437`。
- 默认值/来源：`rawDefaults.model_reasoning_effort=high`、`callerArgs=[]`、`plannedCallerArgs=[]`、`expectedFinalArgs=['-p','glm','-m','glm-5.3']`、`actualFinalArgs=['-p','glm','-m','glm-5.3']`、`sources={profile:wrapper-forced, model:wrapper-injected, effort:profile-default, route:profile-config}`、`defaultDifference=null`、`action=omit-optional-override`；无 `effort_drift`/`correction`。
- TUI：`glm-5.3 high`，原生 UUID 与 TUI 一致；原生 `session_meta`：`id` 匹配、`model_provider=glm`、`cwd` 为本项目根、`source=cli`、`thread_source=user`、`originator=codex-tui`、`cli_version=0.177.1`、`forked_from_id=null`、`timestamp=2026-12-28T10:08:35.488Z`（晚于 `createdBefore`）。

### 两轮交叉核对

| 轮 | turn_id | 配置实值 | 提示/终答 | 请求 | 工具 | Token（total） | 轮耗时 / TTFT | Orca 对话与回执 |
|---|---|---|---|---|---:|---:|---:|---|---|
| 1 READY | `01a2bc1f-9983-7521-aeb3-0ad979559359` | `glm / glm-5.3 / high / glm / https://open.bigmodel.cn/api/v1` | 完整 READY 提示 → `READY`（5 字节，SHA-256 `c2e3ac47...526`） | 1 | 0 | 59,836（in 59,834 / cached 33,792 / out 2） | 2,732 ms / 2,664 ms | `state=done`, `limited=false`, entries 2；`requestId=146fbabc-...af1c`，`stages=[input_accepted]`，`provider=unsupported`，`providerReceiptLimited=true` |
| 2 独立回忆 | `01a2bc1f-a9c9-7a93-a279-14d454701c57` | 同上；同 PID/原生日志/Orca 会话 | 完整回忆提示 → `READY`；`recallMatch=true` | 1 | 0 | 59,902（in 59,857 / cached 59,648 / out 45 / reasoning 43） | 1,390 ms / 618 ms | `state=done`, `limited=false`, entries 4；`requestId=f1f1ce47-...2cbc`，`stages=[input_accepted]`，`providerReceiptLimited=true` |
| **合计** | | | | **2** | **0** | **119,738**（`totalTokenUsage.total_tokens` 同值；input 119,691 / cached 93,440 / out 47 / reasoning 43） | 4,122 ms | 两轮均无截断；Orca contentDigest `9df914b0...23d5`（327 bytes） |

- 事件顺序：`verified`（轮 1，elapsed 5.585）→ `verified`（轮 2，elapsed 8.740）→ 独立 `final_guard`（index 16，elapsed 9.013）→ `complete`（index 17，elapsed 9.013，`status=ok`，`attempts=1`，`corrections=0`，`sendCount=2`）。
- 继续条件：`continuation={samePid:true, sameNativeSession:true, valuesUnchanged:true, turnsBefore:1, turnsAfter:2, retained:true}`；`newProcess.cleanInitialHistory=true`、无 fork。
- 最终只读复核：进程 PID `91575` 仍存；终端回执实例匹配；Orca session 唯一且 `state=done`、`paneKey` 匹配；Native UUID 仍在新终端 TUI；`final_guard.matchesOriginalBinding=true`、四项配置一致、`orcaRead.entries=4`、`limited=false`。
- 旧场 `r09-93536d0059ba` 未被补写；T-04 只把新场 `r09-1522def514b9` 作为“两次 `verified` 后同一场独立 `final_guard` 再 `complete`”的真实证据。

## 六、已证实、失败、未验证与恢复条件

| 项目 | 层级 / 状态 | 影响或边界 | 恢复条件 |
|---|---|---|---|
| T-04 离线回归 69 项 | 已证实（隔离替身） | 覆盖预检隔离、发前守卫、冲突回执、原生/Orca 完整内容、最终链、纠正与安全写入；不替代真实模型 | 保持 `python3 -B -m unittest discover -v` 全绿 |
| T-04 新 GLM 场 `r09-1522def514b9` | **已证实**（真实默认入口） | 2 请求、0 工具、0 重发，两次 `verified` + 独立 `final_guard` + `complete`；受管默认 `high` 无 `-c` | 保留现场；不重投 |
| DS 默认/显式/同进程保留 | 已证实（既有真实场） | `r09-55b8` 与 `r08-5311`；T-04 未另起 DS 真实验证，因无独立且必要缺口；本次双侧离线均已覆盖 | 若需独立 DS T-04 `final_guard` 实时记录，可另行授权新场 |
| `r09-93536d0059ba` 旧 GLM 场 | 两轮实值可复用，**未执行当前独立最终链** | 记录从第二次 `verified` 到 `complete`，缺 `final_guard`；不补写、不声称 | 新场 `r09-1522def514b9` 已补足；旧场保留 |
| `r09-9fe061809920` / `r09-dbd...` / 旧控制器失败场 | 历史失败/误停，**保留不追认** | 不纳入通过，不重投 | 仅作审计；如需复测另开新场 |
| 运行中仅强度漂移自动纠正、默认 `max` 自动覆盖 | 仅离线模拟 | 未在真实错误配置上运行；不外推为实测 | 仅在纯强度失配、身份/历史/两侧无在途时；否则停止并保留原场 |
| 实际网络落点、费用、模型内部自动重试、主控 DS 子任务 Token 拆分 | 观测缺失 / **未验证** | 无抓包、无账单字段、无内部重试字段；不推断 | 需单独授权采集或另行测量 |
| 任意 `resume/fork`、`/model` 会话内切换、非默认模型/目录 | 范围外、**未验证** | 本探针仍拒绝 resume/fork 与未授权配置变更 | 另行设计与授权 |

- **停止与恢复**：身份/配置/路由/入口/回执冲突、Orca 忙碌或额外对话、原生额外内容/截断、超时或无法证明唯一新目标时，保留现场、只读复核原请求、不重发；确认旧尝试结束且阻塞解除后才可新建独占场。`r09-1522def514b9` 无冲突、无超时。
- **负责人决定**：是否接受上述配置控制/延续的工程结论，以及是否继续下一阶段，由负责人亲试后分别决定；本证据不代勾选工单或规格。

## 七、计量、费用与累计口径

| 现场 | 结果 | 终端 / PID / 原生 / Orca | 模型请求 | 工具 | Token（total） | 轮耗时 | 费用 / 重试 |
|---|---|---|---:|---:|---:|---|---|
| **`r09-1522def514b9`（T-04 新 GLM）** | **通过（2 轮）** | `term_d049...` / 91575 / `01a2bc1f-...` / `35c7dc08-...` | 2 | 0 | **119,738**（in 119,691 / cached 93,440 / out 47 / reasoning 43） | 2,732 + 1,390 ms | 费用 `null`；发送重试 0；模型内部重试未知 |
| `r09-93536d0059ba`（旧 GLM，缺 `final_guard`） | 两轮值可复用，不追认最终链 | `term_73cb...` / 82687 / `01a2bc01-...` / `d559ede0-...` | 2 | 0 | 119,727（in 119,691 / cached 119,296 / out 36 / reasoning 32） | 2,309 + 1,783 ms | 费用 `null`；0 重发 |
| `r09-9fe061809920`（历史误停） | 1 轮实际 READY，保留不追认 | `term_79f3...` / 82143 / `01a2bc00-...` | 1 | 0 | 59,836 | 2,211 ms | 费用 `null`；0 重发 |
| `r09-55b8b787d71e`（DS 旧默认） | 通过 | `term_c3ed...` / 72610 / `01a2bbe0-...` | 2 | 0 | 135,428 | 1,885 + 812 ms | 费用 `null` |
| `r08-5311a83193dd` DS 发起方（旧） | 显式通过 | `term_c655...` / 27563 / `01a2bbb7-...` | 41 | 40 | 3,059,647 | 6,460 + 176,680 ms | 费用未知 |
| `r08-5311a83193dd` GLM 实施者（旧） | 显式通过；**3 轮 / 3 contexts / 3 settings** | `term_a352...` / 28158 / `01a2bbb8-...` | 7 | 4 | 459,810 | 6,301 + 75,537 + 18,707 ms | 费用未知 |
| `r08-5311a83193dd` GLM 评审者（旧） | 显式通过 | `term_6e97...` / 32676 / `01a2bbb9-...` | 4 | 2 | 242,722 | 2,346 + 18,675 ms | 费用未知 |
| `r07` GLM（旧封装） | 历史参照 | — | 4 | 2 | 242,078 | 9,677 + 18,034 ms | 费用未知 |

- **口径**：`responseTokens` 为每轮 `token_usage_record.usage.total_tokens` 求和（cached input 与 reasoning output 是子集，不重复加）；`totalTokenUsage` 取会话末 `token_count.total_token_usage` 快照。T-04 新场两轮合计 119,738 与本会话 `totalTokenUsage.total_tokens` 同值。费用字段为空，记 `null`；模型服务内部自动重试无字段，记未知；发送重试/重投为 0。仅计新目标终端，不含主控 DS 会话；不跨场累计、不并入旧 r-08/r-09 数字。

## 八、保留现场与参考

- 历史记录未改：`r09-55b8b787d71e`、`r09-93536d0059ba`、`r09-9fe061809920`、`r09-dbd044ba4e0c-glm-stop`、`r09-11b4df33dfdf`、`r09-1af2320638aa`、`r09-52b5d21f4ff4`、r08/r07 记录。
- T-04 新记录：`orca/runs/r09-1522def514b9/record.md`（GLM 默认入口两轮，含独立 `final_guard`）。
- 代码与测试：`continuity.py`、`probe.py`、`test_continuity.py`、`test_probe.py`；亲试指南：`trial/report.md`。
- 工单：`../../tickets/T-04-guard-continuity-sends.md`；参考 `T-03-repair-continuity-probe.md`。
