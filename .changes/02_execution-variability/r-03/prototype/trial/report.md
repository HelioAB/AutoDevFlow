# r-03 调度复核 · 2026-12-25

六列只认同一路径的真实发起方。? 为未证，△ 为实际启动但缺身份闭环，× 为入口明确失败（探索者实测，不能推断另一端曾派发）。每行现场链接含双方可得 ID、操作和停止点。没有派发就没有对应三步提示、成功轮次或任务产物。

|配对与方向|启动|派发|执行|取回|复用|交接|限制|
|---|---|---|---|---|---|---|---|
|[V1 CLI → CLI](../orca/runs/V1-cli-99a1f3/record.md)|?|?|?|?|?|?|两端仅有原生 ID|
|[V1 CLI → Chat](../orca/runs/V1-cli-99a1f3/record.md)|?|?|?|?|?|?|DS Chat ×|
|[V1 Chat → CLI](../orca/runs/V1-cli-99a1f3/record.md)|?|?|?|?|?|?|GLM Chat ×|
|[V1 Chat → Chat](../orca/runs/V1-cli-99a1f3/record.md)|?|?|?|?|?|?|两种 Profile Chat ×|
|[V2 CLI → CLI](../orca/runs/V2-cli-5b5574/record.md)|?|?|?|?|?|?|GLM 无 Orca ID|
|[V2 CLI → Chat](../orca/runs/V2-cli-5b5574/record.md)|?|?|?|?|?|?|GLM Chat ×|
|[V2 Chat → CLI](../orca/runs/V2-cli-5b5574/record.md)|?|?|?|?|?|?|预开 GLM 无 Orca ID|
|[V2 Chat → Chat](../orca/runs/V2-cli-5b5574/record.md)|?|?|?|?|?|?|GLM Chat ×|
|[V3 CLI → CLI](../orca/runs/V3-chat-cli-e0196c/record.md)|?|?|?|?|?|?|dsh-tui ×|
|[V3 CLI → Chat](../orca/runs/V3-chat-cli-e0196c/record.md)|?|?|?|?|?|?|ZCode Chat ×|
|[V3 Chat → CLI](../orca/runs/V3-chat-cli-e0196c/record.md)|△|?|?|?|?|?|ZCode 缺 ID|
|[V3 Chat → Chat](../orca/runs/V3-chat-cli-e0196c/record.md)|?|?|?|?|?|?|ZCode Chat ×|
|[V4 CLI → CLI](../orca/runs/V4-cli-chat-4e27c9/record.md)|?|?|?|?|?|?|dsh-tui ×|
|[V4 CLI → Chat](../orca/runs/V4-cli-chat-4e27c9/record.md)|?|?|?|?|?|?|ZCode 无 ID|
|[V4 Chat → CLI](../orca/runs/V4-cli-chat-4e27c9/record.md)|?|?|?|?|?|?|ZCode Chat ×|
|[V4 Chat → Chat](../orca/runs/V4-cli-chat-4e27c9/record.md)|?|?|?|?|?|?|ZCode Chat ×|

## 当前 Codex 的独立启动

|入口|已核实|缺口|
|---|---|---|
|[两个 Profile](../orca/runs/V1-cli-99a1f3/receipt.txt)|wrapper、原生线程、模型强度|Chat 不识别 wrapper，终端未报告 Orca ID|
|[普通 Codex](../orca/runs/V2-cli-5b5574/receipt.txt)|Chat 记录与 CLI 新线程|不能代替 Profile|
|[dsh Chat](../orca/runs/V3-chat-cli-e0196c/receipt.txt)|唯一请求成功结束，第一次 show 为空，运行后补证|工具历史缩短。目标 CLI 实际由 dsh 启动|
|[ZCode CLI、dsh CLI](../orca/runs/V4-cli-chat-4e27c9/receipt.txt)|前者有界面，后者仅开 shell|前者缺 ID，后者需可解析 dsh-tui。ZCode Chat 无结构化支持|

## 原生与混合

- [V1](../../../r-02/prototype/codex/runs/V1-347221/record.md) 仅前三项。12 字节产物值可在 worker.jsonl 找到，发起端越界写临时文件，取回中止。
- [V2](../../../r-01/prototype/codex/runs/V2-cli-675c/record.md) 受管终端内走原生 exec，六项仅归 A。两份 24 字节值均核见 history.jsonl 和 evidence.json，三次操作见 sender.jsonl。
- [V3](../../../r-02/prototype/native/runs/V3-fc60b2/record.md) 与 [V4](../../../r-02/prototype/native/runs/V4-ab3e11/record.md) 分别在 events.jsonl、tools.jsonl 有 MISSING_CREDENTIAL，后者已派发。只限旧 headless 路由。没有把启动与原生通信拼接。

## 成本与亲试

[对照表](../cost/comparison.md) · [A 原生](../cost/runs/A-922ed0/record.md) · [C Chat](../cost/runs/C-dedf05/record.md)。普通 Codex 两组都产生正确文件和两行终答，过程多一条消息，发起方没有验文件。C 的 Worker 少 4153 Token，发起方多 135942，总量多 131789。只观察到不同检查步骤与历史下的失败开销。B 缺身份，无可归因的调度差额。没有证据指向 AutoDevFlow 缺陷。

1. 在 P-011 打开 R03-V3-e0196c，核对会话 ID 与 [V3 摘录](../orca/runs/V3-chat-cli-e0196c/receipt.txt)。用 orca terminal show --terminal 加对应 handle 找 tabId，核对 ZCode 初始屏；同名时不要凭标题选择。用 orca agent list、show、read 核对位置、历史和状态。首次 show 为空可只读查 agent_session_records 的 location 和 provider，位置仍不明即停。
2. 可在 [C 回执](../cost/runs/C-dedf05/receipt.txt) 对照两个 Chat ID，分别观察发起方工具记录和 Worker 的过程消息、终答、请求归属。只推荐复核这些已验证步骤。查看输入框与运行中停止控件是否可用，需接管时先停自动派发，在专属标签人工介入并将本场排除。未实测真人控制。
3. 后续新场验收预期为首轮独占写 A、只回 A/C；次轮仅传新 B 和复述要求，原会话不读文件写 handoff.txt、回 B/C，a.txt 不变；末轮新 ID 空历史，只给交接路径和只读要求，回 B，两文件不变。每轮由发起方检查唯一成功轮与字节。未实测后两步。冲突、回退、共享轮、截断或身份不明即停，超时只等原请求，确认终止再另场。worker-start 含任务注入，不能据此补证派发前的空历史；终端邮件入队亦不足。

工程材料已交付，建议仅勾成本对照与工程结论。V1～V4、方向、真人验收和配置控制保持待定。请负责人分别反馈可用路径、是否接受调度结论、是否继续配置控制。
