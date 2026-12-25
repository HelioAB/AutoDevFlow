---
id: T-01
---

# 受管 Agent 实测

执行[共用约束与任务](INDEX.md)，只写 r-03/prototype/orca/runs/配对-入口-随机串/，每场独立交付 record.md、脱敏证据和任务子目录。

1. 先核实本机 Orca 的 installed、models、list、show、read 及工作区。已有活跃入口仅用于确认能力。按当前帮助核对新启动回执、真实位置、会话 ID、初始历史和运行时身份。不能从标签推断 Profile。预开的 Worker 可测派发，启动只归实际启动者。
2. 优先 V3 dsh Chat → ZCode 终端、V4 ZCode 终端 → dsh Chat。分开建场。旧 headless 错误不限制 Orca 入口。V1 GLM → DS 和 V2 Codex → GLM 先核实受管终端能否绑定独立 Profile，再检查可用 Chat。普通 Codex 不得代替 GLM 或 DS。仅补受管缺口，不绕回原生 exec。
3. 由受管发起方操作 Orca。Chat 可核 agent send/wait/read 的 requestId、done/own/success 和未截断历史。终端可核 orchestration send、送达状态、agent read 及所属独立轮次。消息待投递、仅通知和外部脚本分别操纵双方均不足。缺少接口时查等效 Orca 入口，记录限制。

## 验收

- [ ] V1～V4 各有逐入口六项判断及复现步骤。可从发起动作追到 Worker 操作、产物和发起方取回。记录双方界面定位及可介入情况。
- [ ] 按规格逐轮保留双方配置和用量、耗时、重试、成功情况及缺失原因，供 T-02 复用。记录失败归因与恢复条件。另列当前 Codex 启动证据。
