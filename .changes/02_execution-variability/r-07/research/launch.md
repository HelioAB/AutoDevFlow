# T-03 · 新会话首条任务投递条件核实

> 日期：2026-12-25（Asia/Shanghai）
> 范围：只做发前只读判断；不调用 `orca agent launch` 试启动，不向任何新会话发送首条任务。真实首次投递只留给唯一的 V5 调度现场。

## 一、结论与路径选择

**本轮 V5 不采用 `agent launch --prompt` 携带首条任务，改用默认 Orca 邮箱路径。**

原因不是 `--prompt` 不存在，而是当前 `agent launch` 无法锁定独立 `codex-glm` Profile：

1. `orca agent launch --help` 和 `orca agent-context --json` 的 `agent launch` 条目只提供：`--agent`、`--worktree`、`--prompt`、`--model`、`--effort`、`--surface chat|terminal`、`--focus`、`--retry-launch` 等；**不存在 `--profile`、`--command`、`--args` 或额外环境变量选项**。
2. `orca agent installed --json` 只列出 `codex`、`antigravity`、`zcode`、`dsh`，没有 `codex-glm` 或 `codex-ds` 这样的 agent id。
3. `--agent codex` 会启动普通 `codex`（官方/Chat|CLI 的 Codex 入口），并配合 `--model`、`--effort` 使用它自己的模型目录；它不会自动调用 `codex-glm` wrapper，也不会读取 `~/.codex/glm.config.toml` 中的 `glm` provider/路由和 GLM 凭据。把普通 `codex` 加一个模型名当作 `codex-glm` 会产生配置、路由或 GPT 回退风险，违反 V5 门禁。
4. `--surface terminal` 与 `--prompt` 本身存在，且帮助文档说明首条任务可随新终端交给 agent；但“能新建终端并带 prompt”不等于“能用独立 GLM Profile 启动”。在无法锁定 Profile/路由/强度的前提下，不应试启动碰运气。

因此选用已确认可锁定配置的受管终端入口 `exec env -u CODEX_HOME /Users/heli/.local/bin/codex-glm`，创建独占 Worker 终端，必要时只用无任务 READY 注册，然后由当前已核实的 DS 发起方通过默认 `orca orchestration send` 仅派发一次。这样配置确认发生在**首条正式任务发送之前**，且不依赖未证实的 `--model` 映射。

## 二、已知接口与运行待证项

| 项目 | 已知（本机帮助/文档/预检） | 运行待证（留到 V5 现场） |
|---|---|---|
| `agent launch --surface terminal` | 参数存在，强制以终端 CLI 方式启动；结果应报告 `outcome.kind` 与 `receipt.detail` | 本轮不调用；不把普通 codex 误当 codex-glm |
| `agent launch --prompt` | 可携带首条正文；prompt 结果可为 `journaled` 或 `handed-to-terminal`，并能用 `--retry-launch <operationId>` 重放 | 若将来有能锁定 GLM 的 agent id/入口，再验证正文完整交付 |
| `--model` / `--effort` | 对 Codex 是 provider 模型 id 与推理强度；`--effort` 依赖 `--model`；没有 `--profile` | 未知 `--model glm-5.3` 是否会接受、是否仍走普通 Codex 路由；本轮禁止试启动 |
| 独立 GLM Profile | `codex-glm` wrapper 强制 `-p glm -m glm-5.3`，当前配置 `high`；可通过 `terminal create --command` 启动精确命令 | 启动后 TUI、进程、provider、原生 rollout 实际值 |
| 默认 Orca 邮箱 | `orchestration send` 返回消息 ID，目标终端通过自身 `orca orchestration check` 读取；`terminal send` 只用于无任务 READY 初始化 | 消息唯一消费、查信次数、独立成功轮次与终答关联 |

## 三、V5 实际执行模板（默认邮箱路径）

以下模板只用于唯一 V5 现场，执行前先确认工作区和独占目录：

```text
# 1) 只读确认项目与唯一 Orca 工作区
pwd -P
git rev-parse --show-toplevel
orca worktree list --limit 1000 --json   # 仅保留 path == 项目真实路径的唯一条目

# 2) 创建全新、独占的受管 GLM Worker 终端（无 --prompt，非 resume）
orca terminal create \
  --worktree id:bf24deb0-a772-451a-8623-85391df2a67f::/Users/heli/MyWorkspace/01__Projects/P-011__AutoDevFlow \
  --title <RUN>-W \
  --command 'exec env -u CODEX_HOME /Users/heli/.local/bin/codex-glm' \
  --json
```

`terminal create` 回执记录 `result.terminal.handle`、`incarnationId`、`worktreeId`、`tabId`、`leafId`。首条交互前 `orcaSessionId` 应为空，不能凭标题或模型名确认身份。

```text
# 3) 首条交互前核实实际进程、命令与初始 TUI（无任务）
orca terminal show --terminal <HANDLE> --json
ps -axo pid=,ppid=,command= | grep '[c]odex -p glm -m glm-5.3'
```

必须同时看到：

- `terminal show`：`worktreePath` 是项目真实路径、`incumbent` 未变、`connected: true`、`preview` 显示 `glm-5.3 high`；
- 进程：唯一新 PID 的命令为 `/opt/homebrew/bin/codex -p glm -m glm-5.3`（无 GPT/普通 codex provider）；
- 窗口上下文 `0%`（或仅有干净启动屏），没有恢复旧会话/旧历史。

```text
# 4) 仅用无任务 READY 初始化 Orca 注册（不是正式派发）
orca terminal send --terminal <HANDLE> \
  --text '只回复 READY，不操作文件' --enter --wait-submit 30 --json

# 5) 注册后核对唯一映射与干净基线
orca agent list --json
orca agent show <ORCA_SESSION_ID> --json
orca agent read <ORCA_SESSION_ID> --json
```

首个成功读取的基线必须是 `places: 1`、`paneKey == tabId:leafId`、`agent == codex`、`incarnationId` 与创建时一致，且 `entries` 严格为：

1. `user`：`只回复 READY，不操作文件`
2. `assistant`：`READY`

原生 rollout 只应有一个清洁会话，无前人任务内容。若 READY 后仍无 Orca ID、出现多个 places、基线含旧消息或被裁剪到无法确认，则停止，不发送正式任务。

```text
# 6) 由 DS 发起方在其自身进程树内生成 A、C，并仅派发一次
orca orchestration send --to <W_TERMINAL_HANDLE> \
  --subject <RUN> --body '<唯一任务正文>' --json   # 仅由 dispatch.py 内部调用一次
```

`orchestration send` 回执必须含消息 ID（如 `msg_...`），并与目标 handle、subject 对应；派发后不切换入口、不重发。`I` 每 2 秒只读轮询同一目标会话，观察 `state=done`、基线完整、新增用户轮次恰好 1、身份未变、终答无截断标记、回复和 `a.txt` 的字节摘要严格匹配。

## 四、如何从回执串起身份、正文、READY、查信与终答

1. **终端回执 → handle/pane**：`terminal create` 返回 `handle`、`incarnationId`、`tabId`、`leafId`；`paneKey = tabId + ':' + leafId`。
2. **handle → 会话**：只有 READY 后 `agent list` 才给出 `orcaSessionId`；用 `agent show` 确认唯一 `places` 且 `paneKey`、`worktreeId`、`title`、`incarnationId` 都指回该终端。禁止用标题/模型名或原生线程 ID 猜测身份。
3. **初始历史**：`agent read` 的 READY 两行基线证明没有继承前轮对话。只有在基线完整时才允许正式派发。
4. **首条正文**：
   - 本路径不采用 `launch --prompt`，所以首条正文由 `orchestration send` 的 `--body` 决定，回执给出 `messageId` 和目标 handle；
   - `agent read` 中的用户条目可能是 Orca 注入的“查信”提示，不保证完整正文；正文关联以 `orchestration send` 回执/消息 ID 与 `orchestration inbox --terminal <W_HANDLE> --full`（Orca 自身记录）为准；
   - 禁止由发起方代领邮件；目标 Worker 必须在自身会话中运行 `orca orchestration check` 来消费通知。
5. **查信与一次消费**：Worker 自身的 check 调用消耗该批次（默认 consuming check 标记已处理）；`orca agent read` 的工具记录或原生 rollout 可核对它的 check 次数和 `msg_...` 内容。发起方只能 `--peek` 或只读查询，不得 `--ack`、`check` 或代收。
6. **独立成功轮次与终答**：用 `agent read` 判断基线下新增用户轮次恰好 1、`state=done`、最后一条为 assistant、无 `… (truncated)`/`... (truncated)`，并独立验证 `a.txt` 为普通单链接文件、`O_NOFOLLOW` 打开、字节匹配 `A`（只允许 A 或 A+LF）；终答字节只允许 `A LF C`（末尾可另一个 LF）。
7. **已知限制**：Orca `1.4.320` 对终端 Codex 的 `agent read` 在长工具记录下可能返回 `limited=true`，且可能隐藏部分正文/轮次编号；按 r-05/r-06 判据将 `limited=true` 仅作观察记录，必须同时用基线、唯一新增用户轮次、身份不变与字节摘要交叉验证。

## 五、回执丢失后的只读恢复

- **`agent launch` 回执丢失**（未来若采用）：只在错误给出 `operationId` 时用同一目录、同一主机 `--retry-launch <operationId>` 重放；没有 operationId 时先只读 `terminal list`、`agent list`、`worktree ps` 找唯一新增终端，禁止再发全新 launch。
- **`terminal create` 回执丢失**：只读 `orca terminal list --worktree <id> --json` 找本次唯一标题/命令/创建时间的新终端；如果无法唯一确认则不发送任何输入，保留现场。
- **READY 的 `terminal send` 回执丢失**：先只读 `terminal show`/`agent read` 看是否已经注册或已有 READY 历史；`terminal send` 若给了 `requestId` 可用 `--retry-request <id>` 重放，禁止盲目重发。
- **`orchestration send` 回执丢失**：仅调用 `orca orchestration inbox --terminal <W_HANDLE> --limit 20 --full --json` 做只读定位；找到对应 `msg_` 后继续等待同一请求，不重新发送。若找不到且无法确认，则停止并报告，不补发。
- **等待期间身份/基线漂移**：立即停止并保留现场；不切换目标、不改投 GPT。

## 六、判定

- **`agent launch --prompt` 路径**：**不满足放行条件**（无独立 GLM Profile 绑定、无 `--profile`，普通 Codex 不能冒充 `codex-glm`）。
- **默认 Orca 邮箱 + 预核实独占 GLM 受管终端路径**：**满足发前条件**；在 V5 现场完成 T-01 要求的真实运行值复核后，允许一次单次派发并等待取回。
