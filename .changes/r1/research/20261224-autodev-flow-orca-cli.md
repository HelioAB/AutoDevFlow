# AutoDev Flow 基于 Orca CLI 的工作流方案

2026-12-24 · 讨论备忘 · 暂定方向，尚未进入实现或定稿

## 已暂时采纳的方向

> 基于 Orca CLI 的声明式 Agent 工作流执行器。用户定义流程，程序负责调度，Agent 负责智能任务，脚本负责确定性任务。

最初有两个需求。

1. **一次编排，多次复用。** 人预先指定每一步做什么、由谁做、按什么顺序执行。每次运行只换任务输入，无需 Lead Agent 重新拆解流程。
2. **脚本是独立步骤。** 可以在任意两个 Agent 步骤之间直接执行本地命令。程序能读取退出码和日志，决定是否继续，无需让模型代为执行或解释结果。

目前只暂定这个分工。配置格式、实现语言、会话策略、首版范围和代码归属仍可讨论。

## 为什么从二开 Pipeline 转向自写执行器

[前一份插件调研](20261224-orca-orchestration-plugins.md)中，Pipeline 最贴近可复用的顺序流程。若只想试用，直接把执行测试写进阶段提示词即可。但这仍依赖 Agent 调用脚本，且多个阶段共享终端会话。要支持独立脚本和隔离评审，需要改动执行逻辑。

核对本机 Orca CLI 后，发现启动 Agent、向 Chat 发消息、等待对应轮次和读取结果已有命令支持。因此可以先用小程序串起这些操作和本地子进程，暂缓插件 UI，也无需先引入实验性的 Orca Orchestration。代价是自己承担状态记录、错误恢复和结果验收。若后续发现必须优先提供图形编辑，再评估二开成本。

| 参考对象 | 值得借鉴的部分 | 需要保留的区别 |
| --- | --- | --- |
| Pipeline | 模板、参数替换、暂停、重试 | 允许步骤使用不同会话 |
| Agent Relay | 文件交接、独立评审、有限修复 | 测试白名单只覆盖部分脚本场景 |
| Scheduled Scripts | 退出码、标准输出和错误日志 | 流程需要等待脚本完成，定时调度可选 |
| Orca Ensemble | Agent 与模型选择、工作区定位 | 流程顺序由用户指定 |
| Decision Gate | 人工确认与恢复 | 等出现实际审批需求再引入 |
| War Room、Regia、Octopus | 拓扑编辑、监控、状态文件 | 先验证执行逻辑，画布能否直接驱动运行仍需核实 |

上述插件仅作设计参考。复用源码前需逐项核对许可证。

## 以一个流程说明分工

下面的 YAML 和命令仅用于讨论接口。假设在已有工作区运行，执行器为每次运行分配独立的产物目录，两个 Agent 通过计划文件交接。

```yaml
name: feature
inputs: [task]
steps:
  - id: plan
    type: agent
    agent: claude
    prompt: "分析 {{task}}，将计划写入 {{run_dir}}/plan.md"
  - id: implement
    type: agent
    agent: codex
    prompt: "读取 {{run_dir}}/plan.md，按计划实现需求"
  - id: test
    type: script
    run: npm test
    on_failure: pause
  - id: review
    type: agent
    agent: claude
    prompt: "对照 {{run_dir}}/plan.md 只读审查当前变更，将结论写入 {{run_dir}}/review.md"
```

```sh
autodev run feature.yaml --task "增加用户登录功能"
autodev run feature.yaml --task "增加数据导出功能"
```

两次运行复用同一份定义，各自保存计划、日志和评审结果。测试返回非零退出码时暂停，保留错误输出。修复后可从测试步骤重试，避免重复执行已完成的开发步骤。独立产物目录只隔离交接文件，同一工作区里的代码变更仍然共享。

## Orca CLI 能力与限制

依据本机 `orca skills get orca-cli` 和命令帮助整理，可从 [Orca CLI 概览](https://orca.dev/docs/cli/overview) 继续查阅。尚未实际启动 Agent 验证端到端流程。

| 操作 | 拟使用的接口 | 判断依据 |
| --- | --- | --- |
| 启动 | `orca agent launch` | 指定 Agent、已有工作区及可选模型。检查返回的 `outcome.kind`，确认实际为 Chat |
| 派发 | `orca agent send` | 向 Chat 发送任务，记录返回的 request ID。接受消息仅表示已接收 |
| 等待 | `orca agent wait` | 传入 send 的 request ID。不能直接拿 launch 的会话 ID 等待首条 prompt |
| 验收 | `orca agent read` 和本地产物检查 | 轮次结束且 outcome 为 success 只说明已回复。还要检查本次产物或测试结果 |
| 执行脚本 | 本地子进程，例如 Node.js 的 child_process | 在明确的工作目录执行，记录退出码、stdout 和 stderr |

建议先验证 Chat 路径。启动时不附任务，确认会话类型后再 send，使用 `--json` 读取回执。等待超时可用原 request ID 继续等待，避免重复派发。若无法确认轮次归属、会话被替换或实际启动了 Terminal，先暂停并保留现场。Terminal 需要另行设计消息与完成判定。

## 下一轮讨论建议

先验证一条最短链路 **Agent 写文件 → 脚本校验 → 新 Agent 读取文件**。让校验分别成功和失败一次，观察失败是否阻止后续派发、重试是否重复触发上游步骤，再决定首版范围。

1. **完成条件**。每步是否需要声明必需产物或验收命令？Agent 回复中途提问时如何暂停？
2. **会话与交接**。默认每步新建 Chat，还是允许复用指定会话？如何确认交接文件属于本次运行？
3. **恢复与副作用**。最少记录哪些运行状态、会话 ID、请求 ID 和退出码？进程中断后，哪些步骤必须由人确认才能重跑？
4. **接口与边界**。是否采用 YAML 加 Node.js/TypeScript？执行器放在独立 CLI 项目还是其他位置？本仓库是否需要 Skill 集成？

候选首版只做顺序执行、参数替换、Agent 与脚本两种步骤、状态记录和失败重试。人工确认节点、条件分支、有限循环、并行和插件 UI 留待后续按实际使用需求评估。
