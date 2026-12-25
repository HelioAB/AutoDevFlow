# Orca Agent 编排与对话编排插件初期调研报告

> 调研日期：2026-12-24  
> 数据来源：Orca 官方文档（`https://orca.dev/docs`）、社区插件目录 `stablyai/orca-community-plugins`（1,483 个插件），以及各插件在 GitHub / `stablyai/orca-community-mirror` 的公开 README 与清单元数据。  
> 调研范围：初期摸底（重点对比关键功能、能力边界与差异），暂不设计具体工作流实施方案。

## 调研背景与筛选维度

参考流程：[一条主线，三个反馈循环，一大二小](/Users/heli/MyWorkspace/02__Deliverables/D-002__Helio-skills/.worktree/feat-round-planning/docs/knowledge/20261222-development-workflow-and-feedback.md)。

筛选关注点：

1. **手动定义与编排流程**：不要由 LLM 自动规划和调度（避免内置 Orchestration 过高 Token 消耗），但保留 Orca 的多 Coding Agent 管理、Bots、多设备同步等能力。
2. **文件/契约驱动与省 Token**：已有成熟 Skill 与判断逻辑，偏好简洁的显式状态/文件交接。
3. **直接执行脚本（不启动 Agent）**：确定性步骤不消耗 AI Token。
4. **Git 与 Worktree 管理**：支持隔离分支/工作区。
5. **HITL 与 AFK 分离**：HITL 阶段（如 grill-research-prototype）使用纯 Orca 界面；拆出 tickets 后一键触发小循环自动实施与独立评审，需要真人试用（QA）时再返回并提醒。

---

## 核心结论

- **没有现成的单一插件能 100% 满足全部诉求**，但已有多个插件各自覆盖了关键拼图，且大量源码结构清晰（多为 `trusted-worker` 零构建或轻量 Node/TS），适合作为自研参考或拆分复用。
- **能力归属区分**：
  - **官方原生支持**：多 Coding Agent 与 Bots、多设备同步、Git Worktree 隔离管理（[worktrees](https://orca.dev/docs/model/worktrees)）、`orca.yaml` 工作区初始化脚本（[orca-yaml](https://orca.dev/docs/model/orca-yaml)）、CLI 与定时任务（[cli/overview](https://orca.dev/docs/cli/overview)、[cli/automations](https://orca.dev/docs/cli/automations)）、实验性内置 Orchestration 原语（[cli/orchestration](https://orca.dev/docs/cli/orchestration)）。
  - **可通过插件/组合实现**：手动定义分阶段/多角色流程、基于文件契约交接（省 Token）、不启动 Agent 直接执行本地脚本、从看板/Ticket 一键派发到新 Worktree、独立于聊天框的 HITL 决策门禁与提醒。
  - **Orca 插件宿主当前受限（社区插件实测验证）**：
    - 插件无法直接向**已打开的 Chat 会话输入框**写入草稿。
    - `contributes.skills` 为保留字段（插件不能直接注册运行时 Skill）。
    - Agent 无法通过插件 API 主动推送数据给插件（社区插件普遍采用“内置本地 HTTP MCP Server”或“文件/状态变更监听”绕过）。

---

## 一、重点点名插件深度对比

| 维度 | [cryptosecco/orca-regia-plugin](https://github.com/cryptosecco/orca-regia-plugin) (`cryptosecco.regia`) | [DueGin/orca-ensemble](https://github.com/DueGin/orca-ensemble) (`duegin.orca-ensemble`) |
| --- | --- | --- |
| **目录最新版本（镜像）** | `0.9.6` | 见 GitHub 主仓库 |
| **定位** | **只读控制室 / 监控面板**（Bots 态势总览与决策队列） | **多 Agent 团队协作与派发引擎**（主动编排运行） |
| **核心视图/功能** | • **Overview**：人与 Bots、Worker、PR 的流向图<br>• **Queue**：待人工拍板的问题队列（带选项按钮，默认仅复制并跳转，可选直发给提问 Bot）<br>• **Flows**：Bot/协调器/Worker 消息流<br>• **Office**：按项目分房间的俯视状态地图<br>• **Hierarchy**：团队汇报层级编辑器<br>• **Context**：读取可选状态文件展示上下文占用 | • 5 种模式：**Team**（共享看板+互评+文件认领）、**Delegation**（协调器拆包分发）、**Swarm**（点对点 `handoff`）、**Auto**（自动选）、**None**<br>• 可视化团队编辑器（`.agents/teams/*.team.json`）<br>• 实时数据流图与全宽运行报告<br>• 面板启动或终端 `@team` 触发<br>• 原生对接 `orca agent launch` / `orchestration task-create` |
| **是否是“编排器”** | **否**。不负责启动 Agent、不管理流程状态机，只负责**看状态 + 可选回传点击选项** | **是，但偏 LLM 自主编排**。由 Lead Agent 负责拆解需求与驱动协作，支持关闭人工确认（`autoApprove: true`） |
| **手动定义流程** | 无（仅可配置 Bot 层级与汇报规则） | 部分支持（可手写 `.team.json` 定义固定角色、模型、目录、说明、禁用项，但流程拓扑仍固定在 Team/Delegation/Swarm 模式内） |
| **不经 Agent 跑脚本** | 不支持 | 不支持 |
| **Git / Worktree 管理** | 仅跳转已有工作区 | 支持在启动团队时选择当前工作区或**新建 Worktree** |
| **对后续开发的参考价值** | **适合参考其 Queue/通知/多 Bot 态势视图**（以及可选状态文件读取模式），不适合作为执行引擎 | **适合参考其 `.team.json` 角色配置、模型列表拉取、原生 `worker_done` 联动与 Worktree 启动逻辑** |

---

## 二、社区目录中值得重点参考的插件

### 1. 手动流程 / 顺序交接 / 省 Token 管道类

#### `carlosmanueldiaz.agent-relay`（`0.1.0`，最值得重点研究）
- **定位**：围绕 **Git + 简短 `.relay.md` 契约文件**做串行交接，不传膨胀的聊天记录。
- **核心流程**：`Plan（含 Scope 与 Edge Cases） → Implement（干净会话 A） → Read-Only Review（干净会话 B） → 上限修复轮数（0/1/2） → Human Gate（Accept / Replan / Commit Handoff）`。
- **关键特性**：
  - Review 阶段**直接运行真实测试脚本**（内置白名单，如 `npm test` / `pytest` / `php artisan test`），收集过滤后的 `git diff` 并做 **Scope Drift** 检测。
  - 支持 `autoReview: true`（监听 `agent.status.changed`，Implement 结束后自动触发 Review）。
  - 提供 `.relay.md` 可视化编辑器 + 侧边栏控制面板，支持多 CLI（Claude / Codex / Gemini / agy / Cursor / OpenCode / 自定义 CLI 模板）。
  - 局限：状态机本身为预设的 Plan/Implement/Review/Fix 闭环，若要完全自定义节点拓扑需二开。

#### `augustovicente.pipeline`（`0.12.2`）
- **定位**：固定顺序的多阶段提示词管道（默认含 `Feature: plan→build→test→review`、`QA`、`Bug fix`）。
- **关键特性**：
  - 可在面板中**自由编辑/新增流程与阶段提示词**，支持 `{{task}}` 占位符。
  - 按 `agent.status.changed` 自动推进下一阶段；遇到阻塞自动暂停并通知，提供 *Carry on / Retry stage / Skip stage*。
  - 支持多条管道并发（默认上限 5）。
  - 局限：所有阶段共享同一个终端会话，不天然隔离 Implement 与 Review 的上下文。

#### `zaneway.war-room`（`0.1.1`）
- **定位**：`trusted-worker` 多 Bot 战情室，零构建、零外部依赖。
- **关键特性**：
  - **可视化拓扑画布**（可拖拽卡片、手动拉线、草稿保护）与 **因果 DAG**。
  - **File-First Handoff（文件化交接）**：内置 `01-facts.md`、`02-decisions.md`、`04-summary.md` 与 `HANDOFF_LATEST.md` 等产物机制，专门解决多 Bot 交接 Token 膨胀问题。
  - 多维度 Token 统计、膨胀会话诊断与额度恢复倒计时监控。

---

### 2. Ticket / Markdown 看板 → 一键派发 Worktree 执行类

#### `dixitram.ticket-board`（`0.1.2`）
- 看板拖到 `In Progress` 自动**创建新 Git Worktree 并启动对应 Agent**。
- 内置本地 MCP Server（`http://127.0.0.1:47821/mcp`），提供 `get_ticket`、`set_tasks`、`update_task`、`post_comment`、`ask_question`、`complete_ticket` 等工具，完成后自动移到 `Review` 并通知。

#### `sciencemj.task-docs`（`0.2.0`）
- 直接读取仓库里的本地 Markdown 任务文档（`tasks/T<n>/<ID>.md`）渲染成看板。
- 用户在文档内回答问题后，后台通过 `orca orchestration send` 将汇总结果一次性发给指定 Run；文档变更实时同步。

#### `cnzgray.mattpocock-workflow`（`0.9.4`）
- 围绕 `mattpocock/skills` 的侧边栏 Ticket 面板（支持 GitHub / GitLab / Gitea / 本地 Markdown）。
- 提供依赖树视图、环境检查、复制 Skill Prompt 动作、以及通过 `orca worktree create` 一键建 Worktree。
- 其 README 中明确记录了 Orca 插件 API 的多项实际边界（见文末第四节）。

#### 同类参考
- **`samfaina.kickoff`**（`0.8.3`）：GitHub / Jira / Linear 任务侧边栏 → 一键建 Worktree 启动指定 Agent、模型与 Prompt 模板。
- **`mrksoftware.pod`**（`0.5.0`）：任务队列 → 派发到新 Worktree / 目录 / Bot，支持 Telegram 提醒与手机回复。
- **`carlosmanueldiaz.task-bridge`**（`0.3.5`）：统一 Issue-to-Worktree 派发器（Linear / Jira / Notion），支持 `.task-bridge.json` 与 `SKILL.md` 工作流。

---

### 3. 不启动 Agent、直接执行脚本类

#### `prakashmaheshwaran.scheduled-scripts`（`0.9.0`）
- macOS 上通过 `launchd` 定时或手动（**Run now**）执行 Python 脚本，**完全不启动 Agent、不消耗 AI Token**。
- 按 Orca 项目和 Bot 分组管理，支持自定义 cron、批量添加、退出码与 stdout/stderr 日志查看，并提供 `node src/agent.mjs` 供脚本或 Agent 调用。

---

### 4. HITL 决策门禁、快捷触发与可观测画布

- **`tsdsj.decision-gate`**（`0.1.0`）：内置零依赖本地 MCP Server（`http://127.0.0.1:47831/mcp`），提供结构化人工决策卡片（选项/利弊/推荐项/关联文档预览），支持**抗超时双模等待**（先返回 `pending` 避免 Agent MCP 调用超时）和自动追加写入 ADR 文件（如 `.orca/decisions.md`）。
- **`yohangwak.quick-prompts`**（`1.0.11`）：把常用 Prompt、Slash 命令（如触发 Skill）、终端模板做成一键按钮/快捷键，支持发送到原生 Chat 或终端。
- **`sokpisethnhoeun.agent-flow`**（`0.2.3`）：n8n 风格的实时画布（`Hierarchy` + `Workflow DAG` 两种视图），展示 Agent、Subagent、Worktree、交接消息与依赖关系，附带控制操作。
- **`steinlabz.octopus`**（`1.3.0`）：只读侧边栏仪表盘，**附带公开数据契约**，适合未来直接对接自定义运行时状态文件。

---

## 三、关键能力横向对比矩阵

| 插件 | 手动定义/控流 | 文件/契约交接 | 不经 Agent 跑脚本 | Git / Worktree | HITL 门禁与提醒 | 定位倾向 |
| --- | :---: | :---: | :---: | :---: | :---: | --- |
| `cryptosecco.regia` | ❌ | 仅可选读状态 | ❌ | 仅跳转 | ✅（队列/通知） | 监控与队列面板 |
| `duegin.orca-ensemble` | ⚠️ 角色可配，流程由 Lead 定 | ⚠️ 黑板/简报 | ❌ | ✅ 新建 Worktree | ✅（确认简报） | 多 Agent 团队编排 |
| `carlosmanueldiaz.agent-relay` | ✅ 固定精简状态机 | ✅ `.relay.md` | ✅ 白名单测验 | ✅ diff/Scope 检查 | ✅（Human Gate） | 串行实施/评审闭环 |
| `augustovicente.pipeline` | ✅ 可自定义阶段与 Prompt | ❌ 同会话延续 | ❌ | ⚠️ 依赖已有工作区 | ✅（阻塞暂停/继续） | 单会话多阶段管道 |
| `zaneway.war-room` | ✅ 可拖拽连线拓扑 | ✅ 多份交接 md | ❌（仅预扫脚本） | ⚠️ 关联工作区 | ✅（安全暂停/决策账本） | 可视化多 Bot 战情室 |
| `dixitram.ticket-board` | ⚠️ 状态流固定 | ⚠️ MCP 回传 | ❌ | ✅ 自动建 Worktree | ✅（线程提问/Review） | 看板派发执行 |
| `sciencemj.task-docs` | ⚠️ 读写 md 状态 | ✅ `tasks/*.md` | ❌ | 读取主仓 | ✅（文档内批量拍板） | Markdown 任务看板 |
| `prakashmaheshwaran.scheduled-scripts` | ✅ cron / 手动触发 | — | ✅ 原生跑 `.py` | ❌ | ❌（仅日志/状态） | 纯脚本调度 |
| `tsdsj.decision-gate` | — | ✅ ADR 记录 | ❌ | — | ✅（MCP 决策卡） | 独立 HITL 门禁 |

---

## 四、Orca 插件平台能力边界与开发避坑提示

综合 [plugins/overview](https://orca.dev/docs/plugins/overview)、[cli/overview](https://orca.dev/docs/cli/overview) 与上述社区插件实测实现：

1. **执行权限**：需要 `trusted-worker` 权限的插件才能通过 `node:child_process` 直接执行本地脚本和 `orca` CLI。
2. **Agent → 插件通信**：Orca 插件 API 目前没有让 Agent 直接向插件推送数据的通道；主流可靠方案只有两种：
   - **本地文件监听**（如 `.relay.md`、`tasks/*.md`、状态文件）
   - **插件内启动本地 HTTP MCP Server**（如 `ticket-board` 端口 `47821`、`decision-gate` 端口 `47831`）
3. **Chat 会话与终端差异**：
   - 插件无法直接写入已打开的 Chat 输入框草稿（通常退化为复制到剪贴板）。
   - `agent.launch` 启动的终端 Agent 与 Chat UI 会话的钩子行为不同（如 `orca-ensemble` 指出终端模式才走启动钩子）。
4. **Worktree 管理**：新建 Worktree 应统一调用 `orca worktree create` 而非裸调 `git worktree`，否则无法被 Orca 正确追踪和同步。
5. **Skill 注册**：`contributes.skills` 在插件清单中仍为保留字段，社区插件通常把 Skill 文件随包分发，再由环境检查/脚本安装到对应 Agent 目录。

---

## 五、相关参考链接

- Orca 官方文档：
  - [Overview](https://orca.dev/docs)
  - [Worktrees](https://orca.dev/docs/model/worktrees)
  - [`orca.yaml`](https://orca.dev/docs/model/orca-yaml)
  - [CLI Overview](https://orca.dev/docs/cli/overview)
  - [CLI Automations](https://orca.dev/docs/cli/automations)
  - [CLI Orchestration](https://orca.dev/docs/cli/orchestration)
  - [Plugins Overview](https://orca.dev/docs/plugins/overview)
  - [Plugin Catalogs](https://orca.dev/docs/plugins/catalogs)
  - [Bots](https://orca.dev/docs/bots)
- 社区插件目录与重点仓库：
  - [stablyai/orca-community-plugins](https://github.com/stablyai/orca-community-plugins)
  - [cryptosecco/orca-regia-plugin](https://github.com/cryptosecco/orca-regia-plugin)
  - [DueGin/orca-ensemble](https://github.com/DueGin/orca-ensemble)
  - 其余社区插件均托管于 `stablyai/orca-community-mirror` 对应 tag 下（安装命令：`orca plugin install <owner>/<repo>` 或通过社区目录安装）。
