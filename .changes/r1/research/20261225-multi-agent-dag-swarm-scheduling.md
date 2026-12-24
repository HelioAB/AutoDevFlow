# 多 Agent DAG 任务调度与 Swarm 模式调研

> 日期：2026-12-25  
> 性质：外部只读参考调研材料（不代表本仓库的架构、规范或约束）

## 核心问题

对于已经拆分成 DAG 依赖关系（工程实施时的显式阻塞依赖 / Blocking Dependency）的任务：

1. 使用 Swarm 模式（编排者按图调度并行 Worker）是否比单 Agent 基线更好？
2. 为什么许多并行多 Agent 系统反而比单 Agent 基线更慢、更贵？
3. 在什么条件下应选串行，什么条件下才适合并行？
4. “串行执行”是指单 Agent 在同一个 session 内连续执行，还是跨 session 交接？

---

## 核心结论

对于已拆成 DAG 的工程任务，**无条件使用 Swarm 并行调度通常并不更优**；当分支间存在隐式耦合时，并行反而可能比单 Agent 串行基线更慢、更贵、成功率更低。

更合理的范式不是“纯串行”或“全并行”，而是：

> **成本感知的混合调度（逐层决定串行还是并行）+ 前置契约对齐 + 增量语义同步**

---

## 一、相关代表性研究

目前这一方向主要集中在三条脉络：

### 1. 成本感知的 DAG 调度与并行决策

* **SquidAgent** (*Parallelize Wisely, Coordinate Efficiently*, Yexiong Lin et al., NeurIPS 2026, [arXiv:2610.08647](https://arxiv.org/abs/2610.08647))
  * **核心问题**：将并行多 Agent 比单 Agent 慢归因于两大隐藏开销——**重探索成本（$C_{\text{exp}}$）**和**对齐成本（$C_{\text{align}}$）**。
  * **决策准则**：放弃 LLM 难以校准的 wall-clock 时间预测，改用**预测输出 token 数**作为成本代理；在 DAG 的每个拓扑层 $\mathcal{L}_k$ 上比较：
    $$C_{\text{parallel}} = \text{Critical-Path Cost} + C_{\text{exp}} + C_{\text{align}} \quad \text{vs.} \quad C_{\text{serial}}$$
    仅在 $C_{\text{parallel}} < C_{\text{serial}}$ 时并行，否则退回串行。
  * **关键机制**：
    1. 单次规划 pass 估算各子任务和层的 token 预算；
    2. **Session Forking**：从编排者（Orchestrator）的活跃会话状态直接 fork 出 worker，使 $C_{\text{exp}} \approx 0$；
    3. **Shared Convention Block**：并行层启动前由编排者预先生成共享约定块，把不可控的事后 reconcile 转化为事前有界成本。
  * **基准结果**：在 *CompressKit*、*ArcadeBox*、*SlideKit* 等任务上，相对 Claude Code 平均 **wall-time 加速 2.6×**、吞吐提升 **2.2×**（相对最强多 Agent 基线吞吐提升 **2.0×**）。
* **LLMCompiler** (*An LLM Compiler for Parallel Function Calling*, [arXiv](https://arxiv.org/search/?query=LLMCompiler&searchtype=all))
  * 借鉴编译器思想，将任务编译为显式 DAG，由 Task Fetching Unit 与并行 Executor 调度无依赖工具调用（主要面向函数调用，较少处理长程共享状态耦合）。
* **VMAO** (*Verified Multi-Agent Orchestration*, [arXiv](https://arxiv.org/search/?query=VMAO+Verified+Multi-Agent+Orchestration&searchtype=all))
  * 采用 **Plan-Execute-Verify-Replan (PEVR)** 循环，在子问题 DAG 上执行依赖感知的并行调度，并由 LLM Verifier 根据中间结果触发自适应重规划。
* **DynaFlow** (*Learning Free-Form Multi-Agent Orchestration*, [arXiv](https://arxiv.org/search/?query=DynaFlow+Learning+Free-Form+Multi-Agent+Orchestration&searchtype=all))
  * 将自由形式的可执行工作流代码合成纳入主 Agent 的动作空间，动态组合串行、并行与校验循环。

### 2. 多 Agent 规模律与“比单 Agent 更差”的实证

* **Towards a Science of Scaling Agent Systems**（Google Research / DeepMind / MIT, [arXiv:2512.08296](https://arxiv.org/abs/2512.08296)）
  * 系统对比单 Agent（SAS）与 4 种多 Agent 拓扑（Independent / Centralized / Decentralized / Hybrid）。
  * **关键结论**：
    * **任务结构决定成败**：在天然可并行任务（如 *Finance-Agent*）上，多 Agent 相对表现最高提升 **~80%**；但在强顺序依赖任务（如 *PlanCraft*）上反而**下降最高 ~70%**。
    * **能力饱和阈值**：当单 Agent 基线准确率超过 **~45%** 时，增加协作 Agent 的收益递减甚至为负，因为协调税（交互轮次多出 **58%–515%**）吞噬了群体收益。
    * **中心化验证更稳**：缺少中心化验证的拓扑更容易发生误差传播与放大。

### 3. 共享代码库中的隐式耦合与并发控制

* **Passes Alone, Fails Together** (*Benchmarking Semantic Coordination in Parallel LLM-Agent Development*, Haocheng Xia et al., 2026)
  * 提出 **`stale` 基准**，专门评估“每个 patch 单独跑单测都过，合并后失败”的**语义协调失败（Semantic Coordination Failures）**。
  * 在基于真实 Django helper 的强耦合构造任务上，无通信并行 Agent 有 **97%** 的运行出现集成干扰；**只需向受影响 Agent 传递一条描述已完成并发变更的简短消息，即可挽回 82% 的失败**。
* **CoAgent** (*Concurrency Control for Multi-Agent Systems*, SJTU, [arXiv:2606.15376](https://arxiv.org/abs/2606.15376))
  * 传统数据库并发控制不适用于 LLM Agent：2PL（加锁）会因单次推理耗时数分钟导致严重阻塞与死锁；OCC（乐观回滚重试）会直接浪费大量已完成推理的 token。
  * 提出 **MTPO（Monotonic Trajectory Pre-Order）** 协议：启动时固定序列化顺序，写操作推测性就地执行；冲突时不中止任务，而是发送单向通知，让受影响的 LLM 进行**语义判断并局部修补轨迹**（配合工具预注册的逆操作做 saga 级清理）。
* **ParallACT** (*Decentralized Multi-Agent Coordination and Communication in Shared Codebases*)
  * 研究无编排者去中心化并行编码任务。在冲突任务上，Claude Code 的成功率从单 Agent oracle 的 **62% 骤降至 16%**；仅提供基础同伴感知或简单通信通道只能微弱缓解。
* **CodeCRDT** (*Observation-Driven Coordination for Multi-Agent LLM Code Generation*)
  * 利用无锁 CRDT 保证多 Agent 并发写代码的 **100% 语法级收敛（零文本 merge conflict）**，但无法消除**语义冲突**，且在部分任务上因代码生成体积膨胀导致整体变慢。

---

## 二、需要克服的核心问题

| 问题 | 触发原因 | 典型后果 |
| --- | --- | --- |
| **重探索成本（Re-exploration）** | 并行 Worker 从空上下文冷启动，重复读仓库、重建全局理解 | Token 消耗成倍增加（行业基准常见 4×–15×），并行加速被冷启动吃掉 |
| **对齐成本（Alignment）** | 分支独立产出风格、命名、数据结构或错误处理不一致的方案 | 事后 reconcile / repair 轮次拉长关键路径，总耗时反超串行 |
| **隐式依赖与语义冲突** | DAG 只表达显式阻塞边，漏掉共享接口、全局约定与隐式状态假设 | Git worktree 无文本冲突也能合并，但编译或集成测试失败 |
| **动态重规划震荡与误差传播** | 执行中发现代码结构与预期不符，或上游节点产出有误 | 频繁拆图/重排进入 thrashing；错误沿 DAG 扩散，需要昂贵回滚 |

---

## 三、已有解决方案与工程机制

### 1. 决定“是否并行”：层间混合调度
* **SquidAgent 范式**：以输出 token 预算而非 wall-clock 时间做代价评估，按 DAG 拓扑层比较 $C_{\text{serial}}$ 与 $C_{\text{parallel}}$。**默认偏向串行，仅在并行净收益明确为正的层 fan-out。**
* **专属文件所有权（Exclusive File Ownership）**：在规划阶段为并行节点划定互不重叠的可写目录/文件集合，把可预测的写冲突挡在调度前。

### 2. 压低重探索成本（$C_{\text{exp}} \to 0$）
* **Session Forking（会话分叉）**：直接从编排者已探索完上下文的会话状态 fork 出 worker，避免每个分支重复搜代码和理解需求。
* **结构化指针而非全量历史传递**：子 Agent 只继承紧凑的上下文摘要、文件路径与关键决策指针，避免全量 transcript 膨胀。

### 3. 压低对齐成本（将 $C_{\text{align}}$ 变为事前有界）
* **前置共享契约（Shared Convention Block）**：并行层启动前，由编排者预先写死共享接口定义（TypeScript interface / OpenAPI / schema）、命名约定和边界约束。

### 4. 处理隐式依赖与语义冲突
* **轻量变更通知 / Advisory 并发控制**：参考 `stale` 论文与 CoAgent 的 MTPO，当某个分支修改了共享契约或公共 helper 时，向受影响的活跃分支发送简短的增量变更通知，由 LLM 自行局部修补，而非整段回滚重跑。
* **物理隔离 + 串行集成（Worktree + Integrator）**：用独立 Git worktree 隔离未提交改动；合并阶段采用**串行 rebase / Integrator 节点**配合集成测试门禁，逐个暴露语义漂移。
* **局部修图（Dynamic DAG Patching）**：遇到新发现的隐式依赖时，只修改受影响的局部边/节点，而不是推翻整个 DAG 重新规划。

---

## 四、关键概念辨析：「串行执行」指什么？

在 **SquidAgent** 和 **Scaling Agent Systems** 中，“串行执行”默认指**单 Agent 在同一个 session 中连续执行**，而不是“做完一个任务后将上下文交接给另一个新 session”。

| 模式 | 适用场景 | 优点 | 代价 / 风险 |
| --- | --- | --- | --- |
| **同 session 串行** | 中小规模、强隐式耦合、同一模块内连续修改 | $C_{\text{exp}} \approx 0$、$C_{\text{align}} \approx 0$，隐式依赖自然可见，可命中 KV/Prompt cache | 上下文持续变长后可能出现注意力稀释 / context rot |
| **跨 session 串行交接（Sequential Handoff）** | 长周期大任务、阶段边界清晰（如调研→设计→实现→审查），或当前 session 噪声过多 | 定期重置噪声、保持窗口干净 | 成本结构接近多 Agent：交接压缩会丢细节，仍会产生轻量级 $C_{\text{exp}}$ 和信息漂移，需要 Spec/契约/diff 兜底 |
| **多 session 并行 Swarm** | 节点粒度够大、文件与契约边界可提前锁死，且 $C_{\text{parallel}} < C_{\text{serial}}$ | 真正的 wall-time 加速 | 需要 Session Fork + 前置共享约定 + 集成门禁来压住 $C_{\text{exp}}$ 和 $C_{\text{align}}$ |

**经验法则**：只要当前 session 的上下文还干净、未逼近注意力退化阈值，**同一层内强耦合的任务优先留在同一个 session 内连续执行**；只有在跨阶段导致噪声过大时，才在清晰的契约边界切一次 session 做串行交接。

---

## 五、工程落地检查清单

对于一个已经拆出 DAG 的任务，开启 Swarm 并行前依次检查：

1. **分支间是否有明确的契约边界？**（接口、schema、文件所有权可提前写死）
   * 否 → **同 session 串行**。
2. **单个节点工作量是否明显大于“上下文交接 + 集成验证”成本？**
   * 否（小改动 / 强顺序步骤） → **串行执行**。
3. **并行基础设施是否齐备？**
   * 共享前置上下文（fork 或精简上下文包，压低 $C_{\text{exp}}$）；
   * 前置共享约定（锁死接口与风格，限制 $C_{\text{align}}$）；
   * 物理隔离 + 集成校验 + 轻量变更通知（防止“单独全过、合并就炸”）。
