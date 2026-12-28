---
id: T-02
---

# T-02: 由 DS 自动创建并核实 GLM 终端

## What to build

当前 Codex 按 r-08/prototype/README.md 实现启动、身份检查及对应测试，只写该原型下相关模块、测试和独占探测记录。复用 r-07/prototype/dispatch.py 的进程树、终端回执、Profile、原生会话核验，参照 r-07/research/profiles.md 和 launch.md。agent launch 无法绑定 GLM Profile，使用 DS 进程树内的 Orca CLI 创建受管终端，经预核实的 env -u CODEX_HOME codex-glm 入口仅做 READY 注册，禁用恢复和历史继承。

先用替身验证，再由真实 DS 最小探测一个新终端。保存脱敏的启动前后清单、回执、标签、handle、初始提示及历史核验结果、原生会话与 READY 成功轮次，供后续调用复核。

本轮仅用本项目唯一 Orca 工作区的受管 Codex CLI，codex-ds（deepseek-flash high）调度 codex-glm（glm-5.3 high）。启动前核实独立 Profile、模型、强度和路由，启动后及派发前复核真实项目、身份和会话。配置不明、回退、目标冲突或失效即停，不换目标。超时仅续查，确认终止后才可另场重试。

旧现场只读。不得读取钥匙串、密码管理器或明文密钥，不触发密码弹窗，不改全局配置、账户或权限。前提缺失或超出本地低成本验证授权时暂停受影响操作，报告复现步骤、影响和恢复条件，扩权须负责人确认。

## Acceptance criteria

- [ ] 替身拒绝伪造发起者、重名、旧会话、错误路由、低强度、回执不符或仅受理未 READY，失败不会派发。
- [ ] 真实 DS 在无人代建下创建一个 GLM，核对启动回执、工作区、进程、TUI 与原生 turn_context 一致。记录耗时、调用、可得 Token 与费用。证据不足先查明限制，不能用预开终端补位。
