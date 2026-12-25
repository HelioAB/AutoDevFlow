---
id: T-01
---

# T-01: 验证 GLM 主动派发与 Codex Chat 发起路径

## What to build

让 codex-glm CLI 自行启动、派发给 codex-ds CLI 并取回结果（V1）。先跑一次真实写入与取回，确认归属和成本后再做复用与交接。旧现场两端都由当前 Codex 打开，不能给 GLM 记启动或派发。只读核对 P-004__codex-swtich 的 cli/main.mjs、启动器与实际 Profile。可参考 `env -u CODEX_HOME -u CODEX_THREAD_ID codex-ds exec --json`、指定线程 resume 和全新只读 exec，先核实本机用法。

V2 的 Codex CLI → codex-glm CLI 沿用旧证据。针对 Chat → CLI 缺口，核实 Codex Chat 的活动工作区和发起会话，绑定成功后由它调度 codex-glm CLI。旧 show 的 places 为空，单靠启动受理或空历史不能放行。Chat → Chat 在原生组合中受 ZCode 限制，查明本机是否已有可验证的 Codex Chat → GLM Profile Chat 入口，有则独立补测。Orca 直接拒绝两种 Profile 别名不代表所有 Chat 都不可用。普通 Codex 不得冒充 GLM 或 DS。

只写本工单的 `r-02/prototype/codex/runs/<配对>-<随机串>/`（相对本 Change），每个现场交付 record.md 和脱敏证据。旧现场、规格、持久文档和现有 Codex 对照保持原样。接入确有必要时可在 P-004__codex-swtich 做可恢复的局部实验，核实项目根并保护已有改动，记录变更与恢复结果。若接入线索失效，按行为追查等效入口。限低成本真实 Agent 模拟任务、本地复核与必要恢复。不做配置控制、工作流或参数化框架。涉及大改、深入修改 Orca、全局设置、账户、权限或超额资源与外部影响，先报影响和范围，待负责人明确授权。

每次启动、发送前比对本项目真实路径、Git 根、唯一工作区、Harness、入口和所需 Profile，锁定实际会话。新启动核对回执、实际位置和新历史。一次性 CLI 先核实可执行入口、Profile 和目录，再从同次启动事件核对新线程。允许已确认目标的默认配置（deepseek-flash high 的确切版本写“未确认”）。独占建目录和文件，拒绝链接、重名、旧产物及越界路径。目标失效、错配、意外回退、会话或请求归属不清即保留现场停该路径，禁止换目标或重发。超时只续等原请求，确认终止后才可另建现场重试。入口不支持时在同配对另选可核实入口独立实验，确无可用入口则记录排查依据。只补证据缺口，不穷举组合。

本轮统一沿用 V2 的三步任务。由真实发起方生成互异随机值 A、C 和后续 B，逐步自行派发、等待、判断成功并取回。允许辅助工具，外部程序分别驱动双方不能证明主动派发。

1. 空目录内 Worker 仅独占新建 a.txt 写 A，回复 A、C 两行。复用结束前 C 仅留在对话，不另存可读材料。
2. 原会话新请求只给 B、写入要求及复述上轮代号的要求。禁止读文件或重送历史。仅新建 handoff.txt 写 B，回复 B、C 两行。
3. 全新非恢复、无继承会话只给 handoff.txt 路径和只读原样回复要求。允许项目访问，检查初始历史和提示无旧任务，回复 B。

Chat 可参照 turn 核对会话、唯一 requestId、done/own/success 和未截断历史，复用时核对历史连续。Orca agent send 只用于 Chat。终端可查 orchestration send、agent read 或原生进程事件，需将发起调用、线程、唯一轮次、成功结束和返回内容逐一对应。仅受理、共享轮次、旧回复或末屏均不足。

## References

- [调度判据](../../spec.md)
- [V1 预检](../../r-01/prototype/codex/runs/V1-675c/record.md) · [V2 Chat](../../r-01/prototype/codex/runs/V2-675c/record.md)
- [三轮实证](../../r-01/prototype/codex/runs/V2-cli-675c/record.md) · [Chat 回执](../../../01_feasibility-verification/r1/prototype/delivery.mjs) · [共享轮次反例](../../../01_feasibility-verification/r1/prototype/delivery.test.mjs)

## Acceptance criteria

- [ ] V1 可追踪到 GLM 自身的发起操作，V2 分别交代 Chat 发起到 CLI 和 Chat 的可行性与补测结果，不重跑已通过的 CLI 对照。受阻时提供可复现的检查、停止点、影响及恢复条件，继续其余安全路径。
- [ ] 逐入口按自动启动、主动派发、抵达与执行、完成与取回、会话复用、干净交接分别判为已证实、失败或未验证。启动只归实际启动者，预开 Worker 可测派发。记录发前核对和每轮收发、成功状态、历史及工具操作，缺证不得判通过。
- [ ] 对每个完成步骤独立比对预期、产物与取回文本（最多一个末尾换行），核实第二轮未读文件仍返回 C、旧文件未变，第三轮新 ID 只凭交接材料得到 B 且两文件不变。错值、错轮或冲突不得继续依赖该结果。
- [ ] 从 record.md 可定位工作区、双方会话与可见配置、复现步骤、脱敏回执、耗时、重试、可得 Token 和费用。注明缺失和计量限制，区分 Harness 原生、Orca 接入、AutoDevFlow 或模型执行问题，无法归因写未知。模拟检查不得替代实测，试用判断留给负责人。
