# R1 节点实验

在本目录逐条运行。每一步由人触发，先体验哪一步值得自动化。使用本机 Node.js 和 Orca，当前 worktree 已被 Orca 管理。所有运行记录保留在本地 runs/，不随原型提交。

## 先试文件交接

给当前写入 Agent 的任务如下。每次换一个新目录名，只用小写英文、数字和短横线。

> 创建 .specs/r1/prototype/runs/try02/plan.json。写一个 JSON 对象，run 为 try02，next 为一句希望体验者观察的行为，marker 为你现场生成的 16 位小写十六进制串。只写一次，不启动下游。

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
