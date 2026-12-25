# r-07 试验报告：V5 配置控制与消息投递验证

> 日期：2026-12-25（Asia/Shanghai）
> 范围：核实 V5 指定配置与启动入口 → 验证 `!` 查信与 `agent launch --prompt` 两项优化 → 一次最小真实 V5 调度（含首次失败后的确认终止与新现场重试）→ 追加一次反向配对复测 → 汇总配置、调度、计量与负责人亲试入口。
> 结论：**在确认首次尝试终止后另建现场的第二次尝试 `V5-cli-r07-2e8b6d` 中，指定配置、派发、执行、取回四项均通过。** 两项投递优化均未接入；默认 Orca 邮箱路径可用，继续作为推荐路径。2026-12-25 追加负责人指定的反向配对复测 `V5-cli-r07-reverse-83b2a3`（GLM 发起、DS 接收），四项同样通过。负责人已于 2026-12-25 确认接受并决定继续（见第七节）。

## 零、反向配对复测（追加）

负责人指定将发起方改为 `codex-glm`（`glm-5.3 high`），接收方改为 `codex-ds`（`deepseek-flash high`）后复测。`dispatch.py` 已参数化双方 Profile 并新增反向配对替身测试（`23/23 OK`）。

| 项目 | 判定 | 证据 |
|---|---|---|
| 配置、派发、执行、取回 | **均通过** | [V5-cli-r07-reverse-83b2a3/record.md](../orca/runs/V5-cli-r07-reverse-83b2a3/record.md) |
| 单次投递 | 1 次 `--type dispatch`，0 重试、0 补发 | 回执 `msg_e1c093581f7c` |
| 字节核验 | 终答 49 字节、`a.txt` 24 字节、SHA-256 均匹配；`limited=false`×10，无截断标记 | 独立只读复核 |
| 范围 | 只证明反向最小任务路径，不扩大到自动启动、复用、交接、Chat 或长期成功率 | 记录第六节 |

## 一、核心判定

| 能力/项目 | 判定 | 证据与说明 |
|---|---|---|
| 发起方配置控制与实际生效 | **已证实（本路径）** | DS 终端实际 `codex -p ds -m deepseek-flash`，TUI `deepseek-flash high`，Profile `ds`，路由 `https://api.deepseek.com`，原生 `model_provider=ds`、`model=deepseek-flash`、`effort=high`；用户已确认模型映射为 DeepSeek-V4.1-Flash（见 [profiles.md](../../research/profiles.md)） |
| 接收方配置控制与实际生效 | **已证实（本路径）** | GLM Worker 实际 `codex -p glm -m glm-5.3`，TUI `glm-5.3 high`，Profile `glm`，路由 `https://open.bigmodel.cn/api/v1`，原生 `model_provider=glm`、`model=glm-5.3`、`effort=high`；无 GPT 回退（见 [profiles.md](../../research/profiles.md)） |
| 主动派发 | **已证实** | DS 自身进程树调用 [dispatch.py](../dispatch.py)，通过 `orca orchestration send --type dispatch` 单次发送；第二场回执 `msg_8f6fdcd3f6e9`，目标终端自身 check 收到 |
| 抵达与执行 | **已证实** | `W` 自身运行 `orca orchestration check` 后，在独占空目录以 `O_NOFOLLOW|O_CREAT|O_EXCL|O_WRONLY` 创建 `a.txt`（24 字节、无 LF、SHA-256 匹配预期 `A`） |
| 完成与取回 | **已证实** | `I` 只读轮询 9 次后自动确认 `done`、READY 基线完整、唯一新增用户轮次、终答 49 字节匹配 `A LF C`、无截断；独立只读复核一致 |
| 优化一：`!` 查信 | **未接入/不满足门禁** | `!` 能直接执行并写入上下文，但**不自动触发推理**；Orca 替换原通知未确认可配置。因此未做测试邮件，保留默认邮箱（见 [bang/report.md](../../research/bang/report.md)） |
| 优化二：`agent launch --prompt` | **未使用/无法锁定 GLM Profile** | 参数存在，但无 `--profile`，`agent installed` 无 `codex-glm`；普通 `codex` 不能视作 `codex-glm`，未试启动（见 [launch.md](../../research/launch.md)） |
| 默认 Orca 邮箱 | **已证实（本 V5 路径）** | 第一场失败后改用 `--type dispatch` 的第二场成功；目标自行消费一次，无代收、无重发 |

**核心成功条件**：双方指定配置实际生效 + V5 派发、执行、取回同时通过。第二场满足；第一场不计入成功。

## 二、两场 V5 现场与失败恢复

| 场次 | 结果 | 记录 | 关键事实 |
|---|---|---|---|
| `V5-cli-r07-d76a4c` | **失败（保留）** | [record.md](../orca/runs/V5-cli-r07-d76a4c/record.md) | 默认 `status` 邮件；`msg_096d13f33411` 被 W 查信收到，但 W 认为只授权运行 `check`，未写文件；回执 365 字节拒绝文本，非预期 49 字节；目录仍空 |
| `V5-cli-r07-2e8b6d` | **成功** | [record.md](../orca/runs/V5-cli-r07-2e8b6d/record.md) | 修正为 `--type dispatch`，新 Worker、新空目录；`msg_8f6fdcd3f6e9`；一次查信、一次写入、49 字节终答与 24 字节文件均匹配 |

- 失败归因：**AutoDevFlow 本地脚本调用缺陷**（使用默认 `status` 消息类型而不是 `--type dispatch`），不是 Harness、Orca 或模型配置失效。
- 恢复与重试：确认第一场 W 已 `done`、消息已消费、目录为空、无待处理请求后，才修改脚本、重跑本地测试、另建全新现场。两场各自 0 次重发/补发；V5 阶段总计 1 次另建现场重试。未向旧 Worker 重发。
- `limited` 观察：两场 `dispatch.py` 9 次轮询均为 `limited=false`；脚本仍将 `limited=true` 仅作记录，并拒绝 `… (truncated)` 与 `... (truncated)` 两种截断标记。

## 三、逐方计量、请求与耗时

### 口径

- Worker 每场为全新原生会话，`total_token_usage` 可独立计量；`cached_input_tokens` 是 `input_tokens` 子集，`reasoning_output_tokens` 是输出侧子集，**不重复相加**。
- 发起方 DS 在当前单一持续会话中完成整个 r-07 执行流程，无法从原生 rollout 精确拆分某一次 V5 派发的独立 Token；因此只报告累计快照与缺失原因。
- 本机原生 rollout 不含账单单价/实付金额，正式费用缺失；不从单次观测推断节省金额。

### 接收方 `W`（按场次）

| 场次 | 模型请求（READY / 正式） | 正式轮工具调用 | Token 累计（READY → 正式结束） | 正式轮 Token 增量 | READY 耗时 | 正式轮耗时 | 派发到核验耗时 |
|---|---|---|---:|---:|---:|---:|---:|
| `V5-cli-r07-d76a4c`（失败） | 1 / 2 = 3 | 查信 1；写入 0 | 59756 → 180326 | 120570 | 3.167 s | 17.914 s | 18.691 s |
| `V5-cli-r07-2e8b6d`（成功） | 1 / 3 = 4 | 查信 1；写入 1 | 59756 → 242078 | 182322 | 9.659 s | 18.034 s | 18.695 s |
| 两场合计 | 7 | 查信 2；写入 1 | 各场累计终值合计 422404（不把缓存/推理重复加总） | 302892 | — | — | — |

成功场 `W` 明细（原生 `token_count`）：

| 时点 | total_tokens | input | cached（子集） | output | reasoning（子集） |
|---|---:|---:|---:|---:|---:|
| READY 完成 | 59756 | 59754 | 59648 | 2 | 0 |
| 正式轮结束 | 242078 | 240971 | 239104 | 1107 | 737 |

- 成功场 `W` 正式轮收到 1 条 Orca 唤醒消息，自行调用 1 次 `orca orchestration check --terminal term_aa57...`，工具输出含 `msg_8f6fdcd3f6e9`；从该自身查信输出重建的任务正文（574 字节）SHA-256 与发送前一致，正文完整无截断。随后 1 次 Python 写入命令，最终 3 次模型请求产生 49 字节终答。
- 失败场 `W` 也仅查信 1 次、未执行写入；其明确拒绝文本造成取回字节不匹配。
- 启动耗时：成功场终端创建回执 `13:14:49Z`，原生 READY 开始 `13:14:58.117Z`（墙钟约 9.1 s，包含操作者步骤间隔）、READY 轮 9.659 s；正式任务端到端约 18.7 s。整体从终端创建到成功回执约 43.5 s 墙钟。失败场终端创建 `13:13:13Z`、READY 3.167 s、正式轮 17.914 s、整体约 47.4 s 墙钟。

### 发起方 `I`（DS 会话累计）

| 快照时点 | 累计模型请求 | total_tokens | input | cached（子集） | output | reasoning（子集） | 说明 |
|---|---:|---:|---:|---:|---:|---:|---|
| `13:14:00.647Z`（首次尝试返回后） | 55 | 15378629 | 15283819 | 15058176 | 94810 | 46619 | 整个 r-07 当前会话累计 |
| `13:15:32.792Z`（成功场返回后） | 65 | 19358550 | 19248967 | 19014016 | 109583 | 53315 | 第二次快照前的 10 次请求包含定位失败、改脚本、测试、新场 READY/预检，不能归为单纯 V5 派发成本 |

- 发起方对成功场执行 `orca orchestration send --type dispatch` 1 次；未执行 `orchestration check`（0 次）。在 `13:15:32.792Z` 的最近一次模型请求 `last_token_usage.total_tokens=404740`（input 404151 / cached 403456 / output 589 / reasoning 45）。
- **DS 缺失原因**：当前 Codex 会话同时覆盖 T-01/T-02/T-03、脚本与测试、失败复核、新场派发和报告；原生 rollout 未按子任务切分请求与 Token，无法给出严格单任务账单口径。无独立计费字段，费用缺失。
- 重试统计：Orca `orchestration send` 重试 0；`dispatch.py` 内重发 0；模型服务内部自动重试未在 rollout 中单列（原因：无字段）；V5 阶段另建现场重试 1 次。

## 四、两项投递优化的独立结论

### 1. `!` 命令（详见 [bang/report.md](../../research/bang/report.md)）

- 版本：Codex `0.177.1`、Orca `1.4.320`、独占 GLM 测试会话（`glm-5.3 high`）。
- **直接执行**：已证实。`!python3 -c ...` 立即执行，随机标记输出在 TUI 中可见。
- **输出进入上下文**：已证实。后续不泄露答案的模型轮次准确复述随机标记（SHA-256 一致）。
- **自动触发推理**：**否**。`!` 只有 shell task 事件，没有 `turn_context`、`token_count`、reasoning 或 assistant 模型响应；上下文仍然只在后续用户/外部消息开启模型轮次后才会被模型看到。
- **失败与长输出**：失败退出在原生事件中为 `status=failed`、`exit_code=7`，模型上下文含 `Exit code: 7`；TUI 屏尾不单独显示退出码。60,000 字符输出在模型上下文被截断，带 `Warning: truncated output (original token count: 15001)`，TUI 显示 `+ Show details`；同样不触发模型请求。
- **邮件集成**：未验证/不执行。因自动推理条件不满足，且 Orca 帮助/`agent-context` 未提供把原唤醒通知替换为 `!` 的受支持配置；未修改 Orca，未发测试邮件。**推荐继续使用默认 Orca 邮箱**。
- 恢复条件：若未来 Codex 支持 `!` 后自动开模型轮次且 Orca 提供受支持通知替换，再在独立 GLM 会话与独占测试邮件中复验。

### 2. `agent launch --prompt`（详见 [launch.md](../../research/launch.md)）

- **可用参数**：`orca agent launch` 支持 `--surface terminal`、`--prompt`、`--model`、`--effort`，并有 launch 回执/`--retry-launch`。
- **阻断点**：没有 `--profile`、`--command` 或自定义环境入口；`orca agent installed` 只列 `codex`/`antigravity`/`zcode`/`dsh`，没有 `codex-glm`。`--agent codex` 启动的是普通 `codex`，不能锁定独立 GLM Profile、provider、路由与凭据。按 T-03 门禁未做试启动。
- **结论**：V5 采用**预核实独占受管 GLM 终端 + 默认 Orca 邮箱**路径；`--prompt` 首投路径未验证/不采用。恢复条件：Orca 提供能选择独立 `codex-glm` Profile 的受支持 agent launch 入口后，再做新会话 `--prompt`、初始历史、正文完整交付与回执关联实测。

## 五、失败、未验证项与范围缺口

- **已保留失败**：`V5-cli-r07-d76a4c` 首次派发失败（`status` 邮件类型导致 Worker 拒绝执行）；恢复条件是使用 `--type dispatch` 并在确认终止后另建新现场，已执行并成功。
- **受管六项缺口（V5）**：本轮的派发、执行、取回三项已有真实证据；`agent launch` 自动启动、会话复用、干净交接仍未验证，不勾选完整六项，也不据新会话推定交接。
- **配置控制未覆盖**：未测会话内 `/model` 切换、跨会话配置延续、CLI 显式覆盖强度（`codex-glm`/`codex-ds` 封装拒绝 `-c`）、Chat 交互、其他 Harness、降级与恢复。当前配置为已核实 Profile 默认匹配，非每次临时 CLI 强度覆盖。
- **优化未覆盖**：`!` 查信邮件集成、`agent launch --prompt` 首投、长任务下 `limited=true` 是否裁剪终答。
- **成本**：未取得正式计费单价/币种，未做多模型成本对照、Chat 扩测或长期成功率推断。
- **保留历史与边界**：不改 r-01–r-06 现场，不改全局配置/账户/权限，不把手机端再次列为待办；同路径完整六项、配置延续、Chat 与正式成本对照留待实际需求。

## 六、负责人亲试入口与停止条件

### 只读检查（不会发送消息或重复消费）

1. 查看现场与报告：
   - [成功现场记录](../orca/runs/V5-cli-r07-2e8b6d/record.md)
   - [首次失败现场](../orca/runs/V5-cli-r07-d76a4c/record.md)
   - [配置核实](../../research/profiles.md)、[投递条件](../../research/launch.md)、[`!` 报告](../../research/bang/report.md)
2. 运行本地替身测试（无网络、无 Agent 调用）：
   ```bash
   python3 .changes/02_execution-variability/r-07/prototype/test_dispatch.py
   ```
   预期：`Ran 23 tests ... OK`。
3. 只读核对成功场独占目录（不打印 `A`/`C` 明文）：
   ```bash
   python3 -c "import hashlib,os,pathlib; p=pathlib.Path('.changes/02_execution-variability/r-07/prototype/orca/runs/V5-cli-r07-2e8b6d/task'); d=os.lstat(p); fd=os.open(p/'a.txt',os.O_RDONLY|os.O_NOFOLLOW); s=os.fstat(fd); data=os.read(fd,100); os.close(fd); print(sorted(os.listdir(p)),d.st_ino,s.st_nlink,len(data),data.endswith(bytes([10])),hashlib.sha256(data).hexdigest())"
   ```
   预期：`['a.txt'] 7967736 1 24 False 0b4612efefc2f626b13da08e1f81bb5fc255d183a95058e9687db253053bdeff`。
4. 只读查看 Orca 会话与终端（不会开启新轮次）：
   ```bash
   /opt/homebrew/bin/orca agent read 3d86178f-7149-4fd9-a36a-57acfd76cc91 --json
   /opt/homebrew/bin/orca terminal show --terminal term_aa57f889-9e45-4d7d-9063-0ac27a3066fd --json
   /opt/homebrew/bin/orca terminal show --terminal term_bac1c6e3-f4f0-4464-8418-8e77e91bb853 --json
   ```
   预期：W `state=done`、`limited=false`、基线完整、新增用户 1 条、末条 assistant 49 字节、SHA-256 `d28fdf59b7126fbe769254658a24d46fabc14df199f28961e223fd30c4ae20e6`；TUI 仍显示 `glm-5.3 high`，DS 显示 `deepseek-flash high`。
5. 如需现场亲试新任务，必须确认当前交付验收后另行新建独占 Worker 和任务目录；不要向 `term_aa57...`/`term_d059...` 补发或重发。

### 停止条件

- 任一侧实际进程/TUI/原生 rollout 不再是 `deepseek-flash high`（`ds`）或 `glm-5.3 high`（`glm`），或出现 GPT-6.3-Astra/普通 `codex` 回退：停止，不发送、不切换。
- 终端/Orca 会话的 handle、incarnation、paneKey、session、worktree 任一不一致：停止并保留现场。
- 任务目录不是空目录/inode 不符、含链接/额外文件、`a.txt` 非普通单链接或字节摘要不匹配：拒绝通过。
- 终答含 `… (truncated)` 或 `... (truncated)`、终答字节不符、出现多个新用户轮次/旧答：拒绝通过；`limited=true` 单独仅记录，但需检查截断标记与字节证据。
- 无法确认消息归属、收信后拒绝执行、超时仍无终答：保持原请求只续查；确认终止前不重发，确认终止后才可按规格另建新现场。

## 七、负责人反馈（已确认）

- [x] **是否接受**：2026-12-25 负责人确认接受本轮配置控制与 V5 调度结论（指定配置实际生效、默认邮箱派发/执行/取回通过；两项优化未接入，不影响核心 V5 路径）。
- [x] **是否继续**：确认继续进入后续原型。下一轮 r-08 实测自动启动、会话复用与干净交接；r-09 验证配置延续；Chat 交互方式移出范围，仅保留 CLI；上述完成后负责人进行第二阶段真人验收。

本轮不追加真实调用。
