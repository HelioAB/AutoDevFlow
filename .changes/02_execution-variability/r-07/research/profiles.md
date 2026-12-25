# T-01 · V5 配置与启动入口核实

> 日期：2026-12-25（Asia/Shanghai）
> 范围：只读核实 V5 双方配置、Profile、路由、模型 ID、思考强度与受管启动方法；本文件不启动模型、不读取钥匙串、不调用模型列表接口、不打印任何凭据。

## 一、结论

| 角色 | 目标配置 | 启动入口（受管） | 选择方式 | 发前结论 |
|---|---|---|---|---|
| 发起方 `I` | Codex Harness；`codex-ds`；模型 ID `deepseek-flash`（用户已确认对应 DeepSeek-V4.1-Flash）；强度 `high` | `exec env -u CODEX_HOME /Users/heli/.local/bin/codex-ds` | 入口强制 `-p ds -m deepseek-flash`；`ds.config.toml` 的 `model_reasoning_effort = high` 提供强度 | **已放行**：当前会话的进程、TUI 状态与原生记录均已核实 |
| 接收方 `W` | Codex Harness；`codex-glm`；模型 ID `glm-5.3`；强度 `high` | `exec env -u CODEX_HOME /Users/heli/.local/bin/codex-glm` | 入口强制 `-p glm -m glm-5.3`；当前 `glm.config.toml` 的 `model_reasoning_effort = high` 提供强度 | **有条件放行**：启动后、首次投递前必须核实 TUI/原生记录为 `glm-5.3 high`、provider `glm`；否则停止，不改投其他模型 |

**禁止回退**：两侧都只允许上述 provider；不得以 GPT-6.3-Astra 或普通 `codex` 代替任一方。若运行值不符、归属不明或出现意外回退，停止受影响路径并保留现场，按第五节恢复。

## 二、发起方 `codex-ds`

### 1. 入口与覆盖关系

- 安装入口：`/Users/heli/.local/bin/codex-ds` → `/Users/heli/MyWorkspace/01__Projects/P-004__codex-swtich/cli/main.mjs ds "$@"`。
- 启动层（`cli/main.mjs`）在 `execve` 前删除继承的 `CODEX_SWITCH_GLM_KEY` 与 `CODEX_SWITCH_DS_KEY`，通过 `profile.mjs` 的 `inspect('ds')` 校验受管 Profile 归属、连接和模型列表，再通过受管钥匙串入口按需取得 DS 凭据并只注入 `CODEX_SWITCH_DS_KEY`。
- 启动层强制传 `-p ds -m deepseek-flash`（来自 `ds.config.toml` 的 `model`），并拒绝调用方传入 `--profile`、`-c/--config`、`--remote`、`--oss` 等覆盖参数。
- 因此 Profile 与模型 ID 是**主动指定**；思考强度由受管 Profile 的 `model_reasoning_effort = "high"` 匹配，**不是**临时 CLI 参数覆盖。若需要主动覆盖强度，当前 `codex-ds` 入口会拒绝 `-c`；V5 使用已核实为 `high` 的配置即可。

### 2. 当前配置与路由（只读）

文件：`/Users/heli/.codex/ds.config.toml`

| 字段 | 值 |
|---|---|
| `model` | `deepseek-flash` |
| `model_provider` | `ds` |
| `model_reasoning_effort` | `high` |
| `model_catalog_json` | `/Users/heli/.codex/codex-switch/ds.json` |
| `model_providers.ds.base_url` | `https://api.deepseek.com` |
| `model_providers.ds.env_key` | `CODEX_SWITCH_DS_KEY` |
| `model_providers.ds.wire_api` | `responses` |

模型列表 `/Users/heli/.codex/codex-switch/ds.json` 含 `deepseek-flash` 与 `deepseek-v4-pro`，两者均标出 `low/high/max`；`deepseek-flash` 的列表顺序优先。列表默认强度字段不代替 Profile 实际值：本次活动值为 `ds.config.toml` 中的 `high`。用户已确认 `deepseek-flash` 对应 DeepSeek-V4.1-Flash，本轮不再验证版本映射。

### 3. 当前发起终端实测证据

- Orca 终端：`term_bac1c6e3-f4f0-4464-8418-8e77e91bb853`，`incarnationId=1fc061af-f39e-4e01-8b04-ea33b0b8c85c`，工作区 `bf24deb0-a772-451a-8623-85391df2a67f::/Users/heli/MyWorkspace/01__Projects/P-011__AutoDevFlow`。
- 实际进程：PID `77972`，命令 `/opt/homebrew/bin/codex -p ds -m deepseek-flash`。
- TUI 状态行（`orca terminal show` 的 `preview`）：`deepseek-flash high`。
- 原生 rollout：`/Users/heli/.codex/sessions/2026/12/25/rollout-2026-12-25T21-06-43-01a2ad4f-938e-77e1-be8c-35c6c2cdca15.jsonl`；`session_meta.model_provider = "ds"`，`turn_context.model = "deepseek-flash"`，`turn_context.effort = "high"`。
- 结论：当前 DS 发起终端同时满足 Profile、模型 ID、强度、路由和禁止 GPT 回退要求。

### 4. 可复现的受管启动模板

```text
orca terminal create --worktree current --title <RUN>-I --command 'exec env -u CODEX_HOME /Users/heli/.local/bin/codex-ds'
```

`env -u CODEX_HOME` 用来避免 Orca 终端的受管账户环境遮蔽 `~/.codex` 中的 `ds.config.toml`。启动后必须用 `orca terminal show`、`ps` 与原生 rollout 复核；不得将裸 `codex` 或 GPT 回退当成本入口。

## 三、接收方 `codex-glm`

### 1. 入口与覆盖关系

- 安装入口：`/Users/heli/.local/bin/codex-glm` → `/Users/heli/MyWorkspace/01__Projects/P-004__codex-swtich/cli/main.mjs glm "$@"`。
- 启动层在 `execve` 前清除继承的两家 `CODEX_SWITCH_*` 凭据环境变量，通过受管入口按需取得 GLM 凭据并只注入 `CODEX_SWITCH_GLM_KEY`；强制传 `-p glm -m glm-5.3`，拒绝 `--profile` 与 `-c/--config`。
- Profile 与模型 ID 是**主动指定**；强度依靠 `glm.config.toml` 中当前值 `high`。模型列表的默认强度是 `max`，但 Profile 的 `model_reasoning_effort` 显式覆盖为 `high`，所以**不能只看列表默认值**，必须以启动后 TUI/原生记录为准。
- 历史显式覆盖入口 `r-04/prototype/glm53-high.mjs` 仍存在：它清空两家 `CODEX_SWITCH_*` 后直接 `execve(/opt/homebrew/bin/codex, ['codex','-p','glm','-m','glm-5.3','-c','model_reasoning_effort="high"'])`，提供显式强度覆盖；但它是历史一次性脚本，V5 优先使用现有受管 `codex-glm` 入口，避免绕开当前封装。

### 2. 当前配置与路由（只读）

文件：`/Users/heli/.codex/glm.config.toml`

| 字段 | 值 |
|---|---|
| `model` | `glm-5.3` |
| `model_provider` | `glm` |
| `model_reasoning_effort` | `high` |
| `model_catalog_json` | `/Users/heli/.codex/codex-switch/glm.json` |
| `model_providers.glm.base_url` | `https://open.bigmodel.cn/api/v1` |
| `model_providers.glm.env_key` | `CODEX_SWITCH_GLM_KEY` |
| `model_providers.glm.wire_api` | `responses` |

模型列表 `/Users/heli/.codex/codex-switch/glm.json` 含 `glm-5.4` 与 `glm-5.3`；列表默认强度为 `max`，但当前 Profile 显式值为 `high`。该 Profile 中 `model_providers` 只有 `glm`，没有 OpenAI/GPT provider 或回退项。

### 3. 历史证据与本轮校正

- r-03 预检（`.changes/02_execution-variability/r-03/prototype/orca/runs/V1-cli-99a1f3/record.md`）：`env -u CODEX_HOME codex-glm` 可启动，但当时 Orca `orcaSessionId` 为空，不能用原生线程 ID 直接查 `agent show/read`。
- r-04 首次 V2（`.changes/02_execution-variability/r-04/prototype/orca/runs/V2-cli-3859c627/record.md`）实际看到 `glm-5.4 low`，说明旧默认/旧配置不能作为本轮依据。
- r-04 追加测试（`.changes/02_execution-variability/r-04/prototype/orca/runs/V2-cli-7bdc8bb4/record.md`）使用 `r-04/prototype/glm53-high.mjs`，`ps` 为 `codex -p glm -m glm-5.3 -c model_reasoning_effort="high"`，确认 `glm-5.3 high`；r-06（`.changes/02_execution-variability/r-06/prototype/orca/runs/V2-cli-r06-da99cd95/record.md`）复用该启动器并再次观察到同一值。
- 本轮不引用历史值替代运行复核：V5 Worker 启动后仍须看实际 TUI 与原生记录。

### 4. 可复现的受管启动模板

```text
orca terminal create --worktree current --title <RUN>-W --command 'exec env -u CODEX_HOME /Users/heli/.local/bin/codex-glm'
```

启动后、首次正式投递前复核：

1. `orca terminal show --terminal <handle> --json`：`preview` 必须显示 `glm-5.3 high`；
2. `ps -p <实际 codex PID> -o command=`：必须含 `/opt/homebrew/bin/codex -p glm -m glm-5.3`；
3. 原生 rollout 的 `session_meta.model_provider = "glm"`，且首个 `turn_context` 的 `model = "glm-5.3"`、`effort = "high"`（首次交互后读取）；
4. 任一项不符即停止，不得用普通 `codex` 或 GPT-6.3-Astra 回退。

## 四、环境继承与门禁

- 两侧都可能继承父终端中的其他环境变量；`codex-ds`/`codex-glm` 的启动层会先清除两家 `CODEX_SWITCH_*`，再只注入本家凭据，避免把另一家的托管 Key 传给模型进程。`env -u CODEX_HOME` 保证读取 `~/.codex` 的独立 Profile，而不是 Orca 账户目录。
- 两个入口均通过 `inspect()` 验证受管文件归属；不满足时报错退出，不进入猜测式回退。
- 本轮实际启动由受管入口按需访问钥匙串；本调查没有主动执行钥匙串命令、读取明文 Key、调用模型列表或发送模型请求，也没有改动全局配置。
- **反例检查/停止条件**：若观测到模型 ID 不是 `deepseek-flash`/`glm-5.3`、强度不是 `high`、provider 不是 `ds`/`glm`、路由不是上述 URL、屏幕/进程出现 GPT-6.3-Astra，或 `inspect()`/归属校验失败：立即停止该路径，不发送任务、不切换模型、不改全局配置，保留终端与原始输出。

## 五、故障恢复

1. 先只读核对 `~/.codex/{ds,glm}.config.toml`、对应 `codex-switch/*.json`、入口脚本与 `ps`，记录实际偏差。
2. 不能确认配置来源或归属时，保留现场并按工单报告停止点，不读取钥匙串、不调用模型列表接口、不自行修改全局配置。
3. 仅在授权范围内使用既有 `codex-switch update ds|glm` 或重建受管终端；修复后必须重新完成上述实际值复核，再允许 V5 真实投递。
