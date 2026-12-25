---
id: T-01
---

# T-01: 核实 V5 配置与启动入口

## What to build

只写 r-07/research/profiles.md。只读追踪两个启动器、独立 Profile、服务路由、可用版本映射及历史运行记录。可查相邻 P-004__codex-swtich 和 r-04/prototype/glm53-high.mjs，识别环境继承与默认值覆盖。为每方给出可复现的受管终端启动方法、实际值复核方法和放行或停止结论。此处不启动模型。

V5 仅用 codex-ds（DeepSeek-V4.1-Flash high）发起、codex-glm（GLM-5.3 high）接收。禁止 GPT-6.3-Astra 参与或回退。旧现场只读，证据脱敏，不改全局配置、账户或权限。配置、归属或授权不明时暂停受影响操作，报告复现步骤、影响及恢复条件。

## Acceptance criteria

- [ ] 逐方列出入口、Profile、版本、强度、路由、证据位置及选择方式，区分默认匹配、主动控制和待运行复核。
- [ ] 仅有 deepseek-flash high、其他 Harness 的列表或旧运行成功均不能证明当前版本。以别名无映射、强度被覆盖和 GPT 回退为反例检查放行条件，列明如何恢复。
