# R1 节点实验

在本目录逐条运行。P01 每一步由人触发，先体验哪一步值得自动化。使用本机 Node.js 和 Orca，当前 worktree 已被 Orca 管理。所有运行记录保留在本地 runs/，不随原型提交。

## 先试文件交接

给当前写入 Agent 的任务如下。每次换一个新目录名，只用小写英文、数字和短横线。

> 创建 .changes/r1/prototype/runs/try02/plan.json。写一个 JSON 对象，run 为 try02，next 为一句希望体验者观察的行为，marker 为你现场生成的 16 位小写十六进制串。只写一次，不启动下游。

先用错误路径测试拦截，再改回正确路径。第二条成功后才会打开新的 Codex Chat。后续命令会实际发送一次消息和读取回复。

```sh
node reader.mjs launch missing
node check.mjs runs/try02
node reader.mjs launch try02
node reader.mjs send try02
node reader.mjs wait try02
node reader.mjs read try02
```

- 校验失败时观察 Orca 是否新增标签页。路径错只改参数，内容错只修文件。校验只检查形状和运行名，next 是否合理留给人判断。
- launch 保存会话 ID，send 保存请求 ID。两步都先校验，且拒绝覆盖已有回执。若出现空回执或命令异常，先在 Orca 核实现场，原型不自动恢复。
- wait 超时只重复 wait。其余非独占成功状态停下检查。read 只适用于没有其他消息插入的全新单轮 Chat。发送后不要编辑文件或向该 Chat 追加消息。
- 读者只拿到路径和读取规则。最后一条回复必须与随机值相同。可用 `node reader.mjs verify try02` 离线复核已保存回执。它不能证明读者理解了 next。
- 从 Helio-skills 复制的 try01 仅供离线复核（node reader.mjs verify try01）。请用新运行名在本项目测试。原实验 由当前 Agent 写入，手动用 CLI 启动和发送。错误路径校验失败，纠正路径前后文件摘要一致。首次等待 5 秒超时，同一请求再次等待成功。随后用脚本复核 wait、read、verify，确认重复 send 被拦截。原始回执只在本机可见。

## 单独试工单排序

`node order.mjs example.md` 应输出 T-02 → T-03 → T-01。示例只有索引，不包含真实工单。对真实目录先运行下列命令。

```sh
node ../../../.agents/skills/to-tickets/scripts/validate-index.mjs "$tickets" &&
node order.mjs "$tickets/INDEX.md"
```

环境变量 tickets 指向一个完整工单目录。每次选索引中第一条依赖已排完的工单。排序只给出候选顺序，真实执行仍需确认前置工单已验收。一个可体验的切片内沿用同一 Chat，到真人反馈点再决定是否换会话。这里没有接入自动调度。

## P03 在一个 Chat 里逐张派发

在本目录执行。verify 只读本机记录。run 会打开一个新的 Codex Chat，自动串行派发两张工单，每次需换新运行名。运行时不要插话、清空对话或编辑产物。

```sh
node reuse.mjs verify p03-01
node reuse.mjs run p03-02
```

1. 第一轮创建 plan.json，写入运行名和随机 marker。Agent 在回复中另给一个 8 字母代号。脚本检查回复与文件，保存原件 original.json，通过后给 plan.json 加入新生成的 salt。
2. 第二轮提示不含代号或随机值。Agent 要复述代号，并将文件中的 marker 和 salt 用短横线连接，写入 result.json。脚本核对代号、输入文件和输出内容。第一轮聊天记录在第二轮结束后才写入 read1.json。
3. 每轮分别保存 send、wait、read 回执。检查同一会话、不同请求、独占成功轮次，以及完整历史和两条工单原文。超时只续等原请求。异常或中断后保留现场，原型不支持断点恢复。

本机 p03-01 两轮实测通过。离线复核依赖当时的提示原文及本地 runs/ 记录。代号和文件分开检查，未隔离 Agent 对其他文件或外部历史的访问。实验仅覆盖短对话。

## P04 从第二轮产物校验失败处恢复

在本目录用 `node recover.mjs verify p04-01` 离线复核本机记录。要重新实验，换一个新运行名，逐条执行。前两条预期退出码均为 1。确认报错是 result.json 缺失且已生成 failed.json，再继续。

```sh
node recover.mjs run p04-02
node recover.mjs resume p04-02
mv runs/p04-02/held.json runs/p04-02/result.json
ORCA_CLI_COMMAND=/usr/bin/false node recover.mjs resume p04-02
node recover.mjs verify p04-02
```

- run 调用 P03 的 checkpoint 模式，实际开一个 Chat 并串行派发两次。第二轮回复和输入检查通过、回执落盘后，将 result.json 移到 held.json。缺失产物触发校验失败，failed.json 记录步骤、错误、会话、请求 ID 和上游文件摘要。
- resume 在新进程中比对原始回执和输入的摘要，只重跑 result.json 校验。修复前不会生成 passed.json。修复后写入 passed.json，保留 failed.json 作为历史。已通过的运行用 verify 复核，避免重复写入。verify 还会离线执行 P03 的完整检查。
- 本机 p04-01 实测两轮均为 done / own / success。缺文件时连续两次退出 1，还原后禁用 Orca 命令仍退出 0。恢复后另用 Orca 读回完整历史，与 read2.json 一致，只有两条用户工单。另在副本中改动 send2.json，恢复被拦截。
- 仅验证已记录的产物校验失败。没有 failed.json 时不要尝试重发，先核实现场。离线复核依赖本机记录，无法检查保存回执之后的会话变化。

## P05 真人反馈如何改变下一步

本机 p05-01 用 P02 示例排序做体验点。脚本展示 T-02 → T-03 → T-01 后暂停。此时 resume 退出 1，目录中只有 preview.json 和 paused.json。体验者在对话中回复“继续”，由操作者原样记入 decision.json。新进程恢复后，next.json 给出首张候选工单 T-02。再次恢复时文件编号和修改时间未变。

在本目录运行 `node feedback.mjs verify p05-01` 只读复核。运行 `node --test feedback.test.mjs` 可在临时目录模拟两种选择，无需本机记录或 Orca。

重新体验时换新运行名，逐条执行。第二条预期退出 1。把排序结果展示给体验者，收到反馈后只执行对应的一条 decide。

```sh
node feedback.mjs run p05-02
node feedback.mjs resume p05-02

# 继续
node feedback.mjs decide p05-02 continue '继续'
# 或修改，替换为实际意见
node feedback.mjs decide p05-02 modify '在每个编号旁显示工单名称'

node feedback.mjs resume p05-02
node feedback.mjs resume p05-02
node feedback.mjs verify p05-02
```

- decide 只记录一次决定。modify 必须有非空意见，恢复后只生成 revise-order 和意见，不给出候选工单。
- 暂停、决定和下一步各自保存前一份文件的摘要。恢复和复核会检查关联，重复恢复只比对已有结果。记录不一致时保留现场检查。摘要用于发现意外变化，无法认证反馈人或识别首次恢复前被直接改写的有效决定。
- 本轮只验证下一步的选择和保存。没有调用 Orca、执行返工或验证返工后的再次评审。候选工单仍需经过实际验收门槛才能派发。
