# T-01 只读调查：Orca `agent read` 历史受限语义与可核验依据

> 调查对象：`V2-cli-7bdc8bb4`（`msg_bd2e6ee3f9e2`）及本机 Orca `1.4.320` 只读接口与可得实现。
> 约束遵守：未向旧会话发送消息、未查收邮件、未重放任务、未启动新会话、未改动旧现场或配置。

## 一、目标与现场核对（只读）

| 项目 | 记录值（来自 `r-04` 现场） | 本次只读核对结果（2026-12-25） |
|---|---|---|
| 项目工作区 | `bf24deb0-a772-451a-8623-85391df2a67f::/Users/heli/MyWorkspace/01__Projects/P-011__AutoDevFlow` | `orca worktree list --json` 唯一匹配，displayName=`main` |
| I handle / 实例 | `term_d320986e-17af-4288-a0f0-2b6f1d54ae9f` / `5d7bb278-d0b7-4a79-a650-c98bc9aba5b6` | `terminal show`: `orphaned: true`, `connected: false`, `writable: false`, `exitCause.kind: "operator_close"` |
| I Orca 会话 | `d1dca943-a8aa-4b17-bb9e-73f38b615c87` | `agent show`: `places: []`（已不在活动列表） |
| W handle / 实例 | `term_5afb704c-0550-4cc0-bbae-ca672de02dbb` / `04363091-5c11-4d8b-8a5a-42c6a5d5d54c` | `terminal show`: `orphaned: true`, `connected: false`, `writable: false`, `exitCause.kind: "operator_close"` |
| W Orca 会话 | `1b9d5fd5-4508-427d-82ad-85dbf7f35628` | `agent show`: `places: []`（已不在活动列表） |
| 消息 ID | `msg_bd2e6ee3f9e2` | 未做收信或重放查询 |

由于原 Worker 会话在 `orca agent show` 中已返回 `places: []` 且其终端已 `orphaned: true`、`connected: false`、`exitCause: operator_close`，按工单要求**停止**对该原 Worker 执行 `orca agent read`（默认与 `--limit 100` 均不再发起），转为完整静态实现核查。

同时，I 终端 `terminal show` 的末屏 `preview` 可只读观察到：
`.../r-04/prototype/dispatch.py", line 15, in history  assert not r['limited'] and r['source']=='transcript' ... AssertionError`
这与 `r-04` 现场记录一致，说明发起方确实在 `dispatch.py` 第 15 行触发 `AssertionError`，但**仅凭末屏无法区分当时是 `limited=True` 还是 `source != 'transcript'` 失败**（保留为未知；结合实现依据看，`yB_` 对终端 Agent 固定输出 `source: "transcript"`，高度怀疑为 `limited=true`，但未保存当时 JSON 响应，故不写为已证实）。

## 二、分栏对照：当时证据、事后查询与实现依据

| 维度 | 当时证据（`V2-cli-7bdc8bb4` 运行时） | 事后查询（本次 2026-12-25 只读） | 实现依据（Orca `1.4.320` 静态代码） |
|---|---|---|---|
| 版本 / 来源 | Orca CLI；`r-04/prototype/orca/runs/V2-cli-7bdc8bb4/record.md` 与 `r-04/prototype/dispatch.py` | `/Applications/Orca.app/Contents/Resources/bin/orca`（`1.4.320`） | `/Applications/Orca.app/Contents/Resources/orcad-template/orcad-server.js`（`yB_`, `SB_`, `wrA`, `dZc`, `qFE`, `lFy`, `Vqc`, `zqc`, `AFy`） |
| 复现 / 查询命令 | I 轮询执行 `orca agent read <W_ID> --json`；`r-04` 外部复查执行 `orca agent read <W_ID> --limit 100 --json` | `orca worktree list --json`、`orca agent list --json`、`orca agent show <ID> --json`、`orca terminal show --terminal <H> --json`（原会话已关闭，未再调用 `agent read`） | `orca agent read --help` 静态帮助文本与 `orcad-server.js` 源码读取 |
| `source` | 未知（当时响应未落盘） | 不可观测（原会话 `places: []` 已停止查询） | `yB_`（pos `24491408`）对终端 Agent 固定返回 `source: "transcript"` |
| 首尾范围 / 条数 | `r-04` 记录：初始 READY 轮仅 2 条；正式轮外部复查可见终答，未记录具体首尾与条数 | 不可观测（原会话已停止查询） | `agent read --help` 写“default 20, at most 100”；但 `dZc` 调用 `zqc(e.limit)`，实际 **`tSE=40`（默认）、`nSE=50`（上限）**，`--limit 100` 会被静默钳制到 `50` |
| `state` | 当时未知；外部复查见到 `done` | 不可观测 | `SB_` 仅可能返回 `"working"`、`"done"` 或省略（`undefined`，表示未知）；`"done"` 仅要求 `turn.state === "completed"`、`replyIndex === lastIndexInEntries` 且末条为非空 `assistant` 文本 |
| `limited` | 当时未知（第 15 行组合断言失败）；外部复查 `--limit 100` 仍见 `limited=true` | 不可观测 | `qFE` 返回 `limited: i.limited || s.limited`；**CLI 响应剥离了 `clipping` 与 `warnings`**，外部无法仅靠 JSON 区分触发原因 |

## 三、扩大 `--limit` 后 `limited` 仍为 `true` 的原因分析

根据 `orcad-server.js` 的 `qFE`、`lFy`、`Vqc`、`Psy`、`sSE`、`gys`、`hys`、`qqc`（pos `14671870`–`15910975`）：

1. **三类不同限制被折叠到同一个布尔值 `limited`**：
   - `i.limited`（`clipping` 中对应 `"message_limit_or_scan_window"`）：消息总数超过 `limit`（经 `zqc` 钳制为默认 `40`、上限 `50`），或触及扫描窗口边界。
   - `s.limited` 的 `n.cut`（`clipping` 中对应 `"transcript_payload"`）：序列化后的响应体超过线宽上限 **`Rsy = 512 * 1024` 字节（512 KiB）**。
   - `s.limited` 的 `n.clipped`（`clipping` 中同样对应 `"transcript_payload"`）：单条消息或字段触发裁剪：
     - 文本 / `tool-result.output` 超过 **`Kqc = 1200` 字符**（`gys`，追加 `\n… (truncated)`）；
     - 元数据超过 **`vsy = 512` 字符**（`hys`）；
     - `tool-call.input` 超过 **`Kqc = 1200` 字符** 或 **`oSE = 100` 节点**（`qqc`）；
     - 单条消息 `blocks.length > rSE = 6`（`Psy`）；
     - 出现本地图片路径被省略；
     - 敏感能力令牌脱敏（仅加 warning，注意 `Zto` 不一定设 `clipped`）。
2. **为何扩大 `--limit 100` 仍为 `true`**：
   - `zqc` 将 `limit` 上限钳制在 **`nSE = 50`**，而非帮助文本所述的 `100`；
   - 更关键的是：**`Vqc` 在 `wrA` 过滤掉 `reasoning`/`tool` 消息和 `tool-call.input`/`tool-result.output` 之前执行！** 即使最终返回的 `entries` 中没有任何消息被截断（例如总共只有 4 条可见消息），只要 Worker 调用过读取技能/工具且产生了超过 `1200` 字符的 `tool-result` 输出或工具入参，`n.clipped` 就会变成 `true`，导致 **`limited` 永久保持 `true`**，扩大 `--limit` 完全无效。
3. **本地断言的问题**：
   - `r-04/prototype/dispatch.py` 第 15 行 `assert not r['limited'] and r['source']=='transcript'` 将 Orca 的“任意裁剪折叠布尔值”直接等同于“历史不可用”，一旦 Worker 在执行中读过稍长工具输出或等待期间产生工具记录，就会**提前中止发起方**。
4. **尚不能排除的解释（针对 `V2-cli-7bdc8bb4` 历史现场）**：
   - 因为未保存当时 `agent read` 原始 JSON，无法 100% 排除：
     - 当时是否恰好为某条 `user`/`assistant` 文本被截断；
     - 当时是否出现过瞬时扫描窗口或 `512 KiB` 线宽裁剪；
     - 当时 `r['state']` 是否尚未进入 `done` 或 `limited=true` 出现在 W 查信前的哪条工具输出上。

## 四、从 READY 后查信通知到终答：可核验关系与缺口

`orca agent read <id> --json` 实际返回字段仅包含：
`orcaSessionId`, `kind`, `agent`, `source`, `entries`（每项 `{kind: "message", role, text, tools?: [{name, state?}]}`）, `limited`, 以及可选的 `state`（`"working"` / `"done"`）。

| 验收要素 | 可用 Orca 字段 / 可复核关系 | 可能缺失 / 盲区 | 不能单独放行的理由 |
|---|---|---|---|
| **身份（双方与工作区）** | `terminal show --terminal <h>`（`incarnationId`, `worktreeId`, `worktreePath`, `tabId`, `leafId`, `title`, `connected`, `agentIdentity`）+ `agent show <id>`（`places` 匹配 `paneKey`、`worktreeId`、`title`）+ `ps -p <pid> -o command=` | 原生线程与 `orcaSessionId` 无直接强绑定字段返回给 `agent read` | 仅凭 handle、原生 ID、标题或末屏均不足 |
| **唯一消息绑定** | `orchestration send` 回执中的 `msg_<id>`、目标 `--to <handle>`、主题 `--subject <name>` | `agent read` 的 `entries` 中**不保证**包含完整 `msg_<id>`，W 在终端侧仅看到查信通知，实际正文需通过查信返回 | 仅靠回执或查信通知不能证明 W 实际收到的任务正文 |
| **实际任务正文** | W 的 `entries` 中 `tools` 仅含 `{name, state?}`，**不含 `tool-call.input` 或 `tool-result.output`** | **`orca agent read` 默认无法看到 W `orchestration check` 返回的真实正文** | 必须标出此证据缺口；不可虚构字段假装已核对正文 |
| **独立轮次与轮次隔离** | 对照发前基线 `entries[:N]` 精确一致；`entries[N:]` 中仅新增 1 条 `user` 消息（无并发/共享轮次），且该轮新增终答 | `wrA` 剥离了 `id`, `turnId`, `parentId`，无法直接用 Orca 字段校验 `turnId` | 不能仅凭 `len(entries) > N` 或最后一条消息判为本轮独立结果 |
| **成功结束** | `state == "done"` 且发前后 `verify()` 的 `incarnationId` / `paneKey` / 进程命令不变 | `SB_` 不暴露 `turnId` 或 `replyIndex`；`state` 缺失表示未知，绝非完成 | `done` 不能单独证明任务成功（可能执行了错误操作或旧轮次） |
| **终答完整性** | `entries[-1].role == "assistant"`，去除可明确分离的进度/工具项后字节级匹配 `A LF C`（允许末尾再加一个 `LF`） | **当 `limited == true` 时，Orca 不返回 `clipping` 或 `warnings`，无法从 JSON 证明裁剪只发生在工具记录而非终答文本** | 任何时候 `limited=true` 都必须先检查是否有明确证明缺失不影响关键关系；无证明时不能凭“看起来完整”放行 |

## 五、判定边界：等待、暂停、影响与补证方式

1. **继续只读等待（不重发）**：
   - 目标 `verify()` 未变化、`entries[:N]` 基线未变，且 `state == "working"` 或 `state` 缺失（尚未出现新 `assistant` 终答）。
   - 等待期间如 `limited == true` 但尚未结束，只继续只读轮询原请求，不因 `limited=true` 提前中止。
2. **明确暂停（证据不足）**：
   - 身份变化（`incarnationId`、`paneKey`、`worktreeId`、`pid` 命令不一致）、基线历史 `entries[:N]` 变动、新增超过 1 条 `user` 消息（疑似共享轮次）。
   - `agent read` 持续 `limited == true` **且**接口未提供 `clipping`/`warnings` 足以证明缺失不影响身份、消息、任务、轮次、成功状态或终答完整性时，**不能放行**（在 r-05 的 `dispatch.py` 中应保守地记录为 `insufficient_evidence` 或按受限证明规则判定）。
   - `entries` 中无法看到 `orchestration check` 返回的真实正文、或无法明确分离进度说明与终答时。
   - 轮询超时时暂停并保留现场，**绝不重发**，只允许续等归属明确的原请求。
3. **补证方式（不计入自动取回）**：
   - 外部只读复核原生会话记录（`tool-result` / `turn_id` / `task_complete`）仅作**旁证**，用于定位是 Orca 接口裁剪还是模型执行异常，**不得计作发起方自动取回通过**。
   - 若要让发起方在 Orca `agent read` 层彻底区分“工具输出裁剪”与“终答/历史截断”，需 Orca 向上游/CLI 暴露 `clipping`、`warnings`、`turnId` 等只读字段（属 Orca 侧改进，超出本轮授权）。
