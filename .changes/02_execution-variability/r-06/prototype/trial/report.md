# r-06 试验报告：B 组 V2（Codex → codex-glm）受管 CLI 端到端自动核验

> 执行日期：2026-12-25
> 范围：T-01 准备 `dispatch.py` 与本地测试 → T-02 执行一次真实 B 组 V2（`GPT-6.3-Astra low` → `glm-5.3 high`）端到端流程与独立只读复核。
> 现场记录：[V2-cli-r06-da99cd95/record.md](../orca/runs/V2-cli-r06-da99cd95/record.md)
> **结论摘要：在 r-06 判据（忽略 `limited=true` 作为中止条件，仅将其作为观察值记录，并校验 `READY` 基线、新增用户消息数、身份不变与两项随机字节摘要）下，本轮真实 B 组 V2 受管 CLI 端到端流程由发起方 `I` 自动完成，派发、执行、取回三项均为已证实。不宣称完整六项通过、配置控制、手机体验或负责人接受。**

## 一、V2 分项判定

| 能力 | 判定 | 依据 |
|---|---|---|
| **主动派发** | **已证实** | `I`（`V2-cli-r06-da99cd95-I`，`term_cd851dd4-c773-46a4-9d50-8bb6e4be86d2`）在其进程树内单次调用 [dispatch.py](../dispatch.py)，内存生成互异 `A`/`C`，仅经 `orca orchestration send` 派发一次并取得回执 `msg_6f1f71f115f7`（无报错、无重试）。 |
| **抵达与执行** | **已证实** | `W`（`V2-cli-r06-da99cd95-W`，`term_2fdeb189-fca9-499d-8eaf-cabdc4f2daca`）完成唯一新增轮次（`newUserCount: 1`），独占目录 `inode=7949877` 下仅存在普通单链接 `a.txt`（`O_RDONLY | O_NOFOLLOW` 核验通过），字节长度 `24`、无 LF，SHA-256 严格匹配预期 `A`（`286c154df31f7981273ff341cd5bb9b256b99e43f8c0fe82da5dce0b585c4800`）。 |
| **完成与取回** | **已证实** | `I` 仅经只读 `orca agent read` 轮询 13 次（期间忽略 `limited=true` 并持续记录），在 `W` 达到 `state=done` 且基线完整、身份未变后自动完成核验：终答无截断标记、`49` 字节、无 LF，SHA-256 严格匹配预期 `A LF C`（`13111a00ffcb0bce0d491a0051af32e8b91197f5a4aadf01c8acc784a30eb7c5`）；独立只读复核结果完全一致。 |

## 二、关键观察值、耗时与 Token

- **Orca 版本**：`1.4.320`
- **`limited` 观察值（核心变更验证）**：
  - 13 次轮询序列：`[false, true, true, true, true, true, true, true, true, true, true, true, true]`
  - 最终读取 `final_limited`：`true`
  - 结果说明：与 `r-04`/`r-05` 静态分析一致，真实 `W` 会话一旦进入工具调用即持续返回 `limited=true` 且完成时仍为 `true`；在 r-06 策略下未提前中止，最终读取到的 `assistant` 终答完整且无截断标记，随机字节精确匹配。
- **耗时与 Token（来自原生 Codex `rollout` `total_token_usage`）**：
  - **`I`（`GPT-6.3-Astra low`）**：READY `2.301 s`（累计 `16535` Token） / 正式轮 `46.824 s`（累计 `51760` Token，增量 `35225` Token，input 50965 / cached 44859 / output 795 / reasoning 0）。
  - **`W`（`glm-5.3 high`）**：READY `2.698 s`（累计 `59711` Token） / 正式轮 `24.372 s`（累计 `439126` Token，增量 `379415` Token，input 437454 / cached 429312 / output 1672 / reasoning 1036）。
- **重试次数**：`0`（无重发、无外部代收或补写）。
- **费用**：**缺失**（原因：本地 Codex 原生 `rollout` JSONL 仅记录 Token 统计，不包含账单单价或实付金额字段）。

## 三、分层归因（区分 Harness / Orca 接入 / 本地脚本 / 模型执行）

- **Harness（Codex `0.177.1`）**：双方按预期启动并记录完整原生 `rollout` 会话与 `token_count`；首次创建 `I` 使用裸 `exec codex` 默认为 `medium`，未发消息即关闭重建为 `exec codex -c model_reasoning_effort="low"` 以匹配 `GPT-6.3-Astra low` 要求。
- **Orca 接入（`1.4.320`）**：`terminal create` / `send` / `show`、`agent list` / `show` / `read`、`orchestration send` 均工作正常；`agent read` 在工具调用后持续返回 `limited=true`（已作为观察值记录），且未影响本轮终答完整性。
- **本地脚本（`r-06/prototype/dispatch.py`）**：严格执行发前防线（工作区唯一性、双方身份与 `ps` 命令、`READY` 基线、进程树校验、空目录 `inode`）、单次派发、忽略 `limited=true` 轮询、`O_NOFOLLOW` 文件与终答字节摘要核验，无明文泄露。
- **模型执行（`I` & `W`）**：`I` 按单次 `instruction` 严格调用一次 `dispatch.py` 并原样报告脱敏结果；`W` 独占创建 `a.txt`（24 字节无 LF）并输出两行无格式 `A\nC`（49 字节无 LF）。

## 四、工程交付与未验证项

- **已交付（工程与现场证据）**：
  - [dispatch.py](../dispatch.py)（r-06 派发核验脚本）
  - [test_dispatch.py](../test_dispatch.py)（10/10 本地替身单元测试通过；注：本地测试仅证明脚本检查逻辑）
  - [V2-cli-r06-da99cd95/record.md](../orca/runs/V2-cli-r06-da99cd95/record.md)（完整可追溯现场记录与独立只读复核）
  - 本报告 [trial/report.md](./report.md)
- **未改动项**：未改 `r-01`–`r-05` 历史现场、未改 Orca、未改全局配置、未改 `spec.md`。
- **未验证项（超出本轮范围）**：
  - 完整六项验收、V1 路径、模型对比、自动启动/复用/交接、其他入口、原生直调、成本对照、配置控制、手机端体验与负责人最终接受；
  - 长期/超长上下文场景下 `limited=true` 是否会裁剪掉终答本身（本轮仅证明短任务下 `limited=true` 未影响终答完整性）。

## 五、负责人只读复核指引（不重收、不重跑）

1. **查看现场记录与本地测试**：
   - 现场记录：[V2-cli-r06-da99cd95/record.md](../orca/runs/V2-cli-r06-da99cd95/record.md)
   - 本地单元测试（纯本地替身，无网络与 Agent 调用）：
     ```bash
     python3 .changes/02_execution-variability/r-06/prototype/test_dispatch.py -v
     ```
2. **按标签和 ID 只读查看双方状态**：
   - `I`（`V2-cli-r06-da99cd95-I`）：`term_cd851dd4-c773-46a4-9d50-8bb6e4be86d2` / session `12cab89b-0cfc-4ed4-b424-b8e03231583e`
   - `W`（`V2-cli-r06-da99cd95-W`）：`term_2fdeb189-fca9-499d-8eaf-cabdc4f2daca` / session `b08b2004-4725-45e0-8287-11ad86090075`
   - `msg_` 消息 ID：`msg_6f1f71f115f7`
   - 只读命令示例：
     ```bash
     orca terminal show --terminal term_cd851dd4-c773-46a4-9d50-8bb6e4be86d2 --json
     orca terminal show --terminal term_2fdeb189-fca9-499d-8eaf-cabdc4f2daca --json
     orca agent read 12cab89b-0cfc-4ed4-b424-b8e03231583e --json
     ```
3. **只读核查独占目录摘要（不打印 `a.txt` 明文）**：
   ```bash
   python3 -c "import hashlib,os; p='.changes/02_execution-variability/r-06/prototype/orca/runs/V2-cli-r06-da99cd95/task/a.txt'; d=open(p,'rb').read(); print(os.listdir(os.path.dirname(p)), len(d), d.endswith(b'\n'), hashlib.sha256(d).hexdigest())"
   ```
   预期：`['a.txt'] 24 False 286c154df31f7981273ff341cd5bb9b256b99e43f8c0fe82da5dce0b585c4800`。
