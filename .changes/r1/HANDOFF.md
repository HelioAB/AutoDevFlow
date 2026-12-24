# AutoDevFlow · R1 开发交接

2026-12-25 · 后续原型只在 `/Users/heli/MyWorkspace/01__Projects/P-011__AutoDevFlow` 开发。Helio-skills 保留迁移前的材料。先读[原型说明](.specs/r1/prototype/README.md)，下一个待验证问题是 P03。

## 第一版的取舍

目标是让人定义一次流程，换任务输入后可重复执行，并能在任意两个 Agent 步骤之间独立运行脚本。先让真人体验最短端到端路径（Tracer Bullet），每个原型只回答一个问题，P06 再串联。尚未决定正式配置格式、框架和发布方式。

- 先按可体验的交付目标划分 Round，在反馈点决定是否调整任务、换新会话。Tracer Bullet 可以跨多张工单。
- 保留 to-tickets 的 depends_on，按拓扑顺序在一个 Session 内串行开发。DAG 只给出依赖约束，真正放行要看验收结果。依赖层级不决定体验边界。
- 第一版不做 LLM 自主编排、Swarm 并行或输出 token 预测。模型越强是否越少需要并行仍是待验证假设。Regia 仅作为后续监控面板候选。
- P01 故意使用新会话来验证跨会话交接。P03 才验证日常开发中的会话复用。

## 五个分别验证的模块

| 模块 | 已选方式 | 验证问题 |
|---|---|---|
| 工作流编排 | 人工定义，程序执行 | 依赖未满足时能否阻止执行？ |
| Orca 交互 | Orca CLI | 能否对应到正确的会话和轮次？ |
| Agent 交接 | 文件 | 新会话能否独立读到本轮产物？ |
| 验收机制 | 脚本、退出码、产物检查 | 回复成功但缺产物时能否拦截？ |
| 运行状态 | 本地 JSON 文件 | 中断后能否定位断点并避免重复派发？ |

## 工作流、Orca、Agent 与文件系统

```mermaid
sequenceDiagram
    participant W as 工作流
    participant O as Orca
    participant A as Agent
    participant F as 文件系统
    W->>O: agent launch（新会话时）
    O-->>W: sessionId
    W->>O: agent send
    O-->>W: accepted + requestId
    W->>F: 保存会话与请求回执
    O->>A: 执行任务
    A->>F: 写入本轮产物
    W->>O: agent wait(requestId)
    opt timed_out
        O-->>W: 仍在排队或执行
        W->>O: 用原 requestId 继续等待
    end
    O-->>W: done + own + success
    W->>O: agent read(sessionId)
    O-->>W: 回复内容
    W->>F: 脚本校验本轮产物
    F-->>W: 读取结果
    alt 验收通过
        W->>F: 记录通过，允许下一步
    else 校验失败
        W->>F: 保存错误，暂停派发
    end
```

工作流主动调用 CLI 并读取 JSON，无需先搭建回调服务。accepted 仅表示接收，done 和 success 只证明该轮已回复。若轮次归属不明、会话被替换或出现共享轮次，先保留回执暂停。图中状态保存与恢复是目标行为，尚未全部实现。

## 原型进度与下一次实验

| 编号 | 单一问题 | 进度与证据 |
|---|---|---|
| P01 | 文件能否跨会话交接？ | 旧工作区实测通过。当前 Agent 写入，错误路径被拦截，修正路径后新 Codex Chat 读回提示词未提供的随机值。首次 5 秒超时，同一请求续等成功。只验证读回，未验证语义理解。 |
| P02 | DAG 能否展开为串行顺序？ | 示例得到 T-02 → T-03 → T-01，环被拒绝。尚未用完整真实工单执行。 |
| P03 | 同一 Chat 能否连续接收两张工单？ | 下一项。复用 sessionId，分别记录 requestId。 |
| P04 | 校验失败能否从断点恢复？ | 故意让脚本失败，修复后只重跑校验，核对上游派发次数。 |
| P05 | 真人反馈如何改变下一步？ | 在可体验点停下，记录继续或修改决定，检查恢复行为。 |
| P06 | 最小流程能否完整跑通？ | 将前五项串成一次真实交付，保留验收和人工反馈记录。 |

P03 建议先用两张有依赖的微型工单。第一轮写文件并在回复中给出一个未写入文件的代号。脚本验收后，第二轮只要求复述上一轮代号并使用文件完成下一步。核对同一会话、两个不同请求、两次独立验收和正确代号。P01 的 reader.mjs 限制单轮，另写 P03 实验，避免放宽 P01 的断言。整批交给 Agent 与逐张派发的取舍仍开放。

## 迁移与复核

保留 .specs/r1 结构。原始 runs/try01 只在本机，已被忽略，指向旧工作区。可在项目根目录离线运行：

```sh
node .specs/r1/prototype/reader.mjs verify try01
node .specs/r1/prototype/order.mjs .specs/r1/prototype/example.md
```

新实验使用新的运行名。新项目尚未重新派发真实 Chat。研究原件只读，早期提案与当前决策有差异时以本交接中的已确认选择为准。

- [Orca CLI 工作流方案](.specs/r1/research/20261224-autodev-flow-orca-cli.md)
- [Orca 编排插件](.specs/r1/research/20261224-orca-orchestration-plugins.md)
- [多 Agent DAG 与 Swarm](.specs/r1/research/20261225-multi-agent-dag-swarm-scheduling.md)
- [SquidAgent 论文](.specs/r1/research/2610.08647v1.pdf) 第 6–7、10、23、26–27 页。规划时由模型估值，五次取中位数属于预测评估实验。
