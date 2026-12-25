# AutoDevFlow · R1 开发交接

2026-12-25 · 后续原型只在 `/Users/heli/MyWorkspace/01__Projects/P-011__AutoDevFlow` 开发。Helio-skills 保留迁移前的材料。先读[原型说明](prototype/README.md)，P06 已通过真人验收，运行名为 p06-01。

## 第一版的取舍

目标是让人定义一次流程，换任务输入后可重复执行，并能在任意两个 Agent 步骤之间独立运行脚本。先让真人体验最短端到端路径（Tracer Bullet），每个原型只回答一个问题，P06 再串联。尚未决定正式配置格式、框架和发布方式。

- 先按可体验的交付目标划分 Round，在反馈点决定是否调整任务、换新会话。Tracer Bullet 可以跨多张工单。
- 保留 to-tickets 的 depends_on，按拓扑顺序在一个 Session 内串行开发。DAG 只给出依赖约束，真正放行要看验收结果。依赖层级不决定体验边界。
- 第一版不做 LLM 自主编排、Swarm 并行或输出 token 预测。模型越强是否越少需要并行仍是待验证假设。Regia 仅作为后续监控面板候选。
- P01 故意使用新会话来验证跨会话交接。P03 验证日常开发中的会话复用。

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
| P03 | 同一 Chat 能否连续接收两张工单？ | 本机 p03-01 通过。同一 Codex Chat、两个不同请求均为 done / own / success。第二轮复述了上轮代号，并用轮间新增的随机值生成正确产物。 |
| P04 | 校验失败能否从断点恢复？ | 本机 p04-01 通过。第二轮回复后移走 result.json，校验失败并记录断点。还原后离线恢复成功，两个请求 ID 未变，Orca 历史仍只有两张工单。 |
| P05 | 真人反馈如何改变下一步？ | 本机 p05-01 通过。展示示例排序后，无反馈恢复被拦截。真人选择“继续”，恢复生成候选 T-02，重复恢复未改写。修改分支用模拟反馈验证，只生成返工要求。未派发工单。 |
| P06 | 最小流程能否完整跑通？ | 本机 p06-01 通过。T-02、T-03 同一 Chat 生成执行清单。缺文件两次退出 1，还原后 T-01 在新 Chat 完整读回清单和随机交接码。三轮均为 done / own / success，另查两份历史分别只有 2 和 1 张工单。无反馈恢复退出 1。真人回复“继续”后离线恢复得到 accepted，重复恢复及复核未改写记录。 |

P03 和 P04 只验证了两张微型工单。P04 只覆盖回执齐全、产物缺失且失败已记录的断点，未验证派发途中中断或回执丢失。实验脚本和复核方式见[原型说明](prototype/README.md)。整批交给 Agent 与逐张派发的取舍仍开放。

## 迁移与复核

原型和研究材料已迁至 .changes/r1。原始 runs/try01 只在本机，已被忽略，指向旧工作区。可在项目根目录离线运行：

```sh
node .changes/r1/prototype/reader.mjs verify try01
node .changes/r1/prototype/order.mjs .changes/r1/prototype/example.md
node .changes/r1/prototype/reuse.mjs verify p03-01
node .changes/r1/prototype/recover.mjs verify p04-01
node .changes/r1/prototype/feedback.mjs verify p05-01
node .changes/r1/prototype/delivery.mjs verify p06-01
node --test .changes/r1/prototype/*.test.mjs
```

P06 的清单在 `prototype/runs/p06-01/checklist.md`。同目录下 decision.json 保存真人反馈，next.json 保存验收结论。本轮限定示例索引和预设的缺文件断点。

新实验使用新的运行名。研究原件只读，早期提案与当前决策有差异时以本交接中的已确认选择为准。

- [Orca CLI 工作流方案](research/20261224-autodev-flow-orca-cli.md)
- [Orca 编排插件](research/20261224-orca-orchestration-plugins.md)
- [多 Agent DAG 与 Swarm](research/20261225-multi-agent-dag-swarm-scheduling.md)
- [SquidAgent 论文](research/2610.08647v1.pdf) 第 6–7、10、23、26–27 页。规划时由模型估值，五次取中位数属于预测评估实验。
