---
id: T-04
---

# T-04: 验证 V5 单次派发、执行与取回

## What to build

只写 r-07/prototype/ 下的调度脚本、测试和 orca/runs/<唯一场次>/record.md 及独占任务目录。读 research/profiles.md、research/launch.md，参考 [r-06 脚本](../../r-06/prototype/dispatch.py)和[测试](../../r-06/prototype/test_dispatch.py)，替换旧身份假设。先用替身测试，再最小真实执行一次。
核实项目真实路径、Git 根、唯一 Orca 工作区及专属发起终端。由 DS 自身进程树主动派发。发前能锁定 GLM 配置且启动接口可用时优先携带 --prompt 创建全新 Worker。否则预先核实独占受管 Worker，必要时仅用无任务 READY 注册，随后 orchestration send 一次，由 Worker 自行查信。两路均记录实际 Profile、模型、强度、路由及会话。发后超时只续查原请求，不切换、不重发。
发起方内存生成互异的 12 字节随机值 A、C，各编码为 24 个小写十六进制字符。Worker 仅在核实 inode 的空目录独占创建 a.txt 写 A，终答为 A、LF、C。文件与终答末尾各可有一个 LF。禁止另存代号。

V5 仅用 codex-ds（`deepseek-flash`，强度 `high`，用户已确认对应 DeepSeek-V4.1-Flash）发起、codex-glm（GLM-5.3 high）接收。禁止 GPT-6.3-Astra 参与或回退。旧现场只读，证据脱敏，不改全局配置、账户或权限。配置、归属或授权不明时暂停受影响操作，报告复现步骤、影响及恢复条件。

## Acceptance criteria

- [ ] 替身覆盖两种回执、配置或身份漂移、旧答、重复轮次、截断、文件不符及链接。limited=true 仅记录，… (truncated) 和 ... (truncated) 均拒绝。
- [ ] 真实现场将启动回执或邮箱消息 ID 关联到目标终端、会话、唯一任务及独立成功轮次。由 DS 等待并取回核对字节，另行只读复核目录仅有普通单链接 a.txt，拒绝跟随链接。受理或末屏不足以通过。
- [ ] 记录脱敏摘要、双方模型请求与查信调用、Token、启动及总耗时、重试和缺失原因。启动路径另记初始历史、正文完整性、READY 与查信情况。分列实际启动者、派发、执行、取回，不能据新会话推定交接。失败保留现场与恢复条件。
