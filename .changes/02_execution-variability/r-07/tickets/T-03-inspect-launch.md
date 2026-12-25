---
id: T-03
---

# T-03: 核实新会话首条任务的投递条件

## What to build

只写 r-07/research/launch.md。结合 research/profiles.md、本机 orca agent launch --help、已安装入口与本地实现，核查 --surface terminal、--prompt、--model、--effort 及独立 GLM Profile 的绑定方式。不得假定存在 --profile 或把普通 codex 当作 codex-glm。只做发前判断，真实首次投递留给唯一的 V5 调度现场。

V5 仅用 codex-ds（`deepseek-flash`，强度 `high`，用户已确认对应 DeepSeek-V4.1-Flash）发起、codex-glm（GLM-5.3 high）接收。禁止 GPT-6.3-Astra 参与或回退。旧现场只读，证据脱敏，不改全局配置、账户或权限。配置、归属或授权不明时暂停受影响操作，报告复现步骤、影响及恢复条件。

## Acceptance criteria

- [ ] 提供可复核的参数模板和证据，说明如何在首次发送前锁定项目、全新终端、Profile、版本、强度和路由。不能锁定时明确选默认邮箱，禁止试启动碰运气。
- [ ] 列明如何从启动回执关联 handle、会话、初始历史、首条正文、READY、查信及独立终答。区分已知接口、运行待证及回执丢失后的只读恢复方式。
