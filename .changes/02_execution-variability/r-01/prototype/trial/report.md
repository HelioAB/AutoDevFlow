# 2026-12-25 执行配置试用

建议先亲试 **V2 CLI → CLI**。真实 Codex 发起并收回三轮 GLM 结果。只证明本机该配置一次走通，不能判断价格优势。原 Codex 对照保留，未重跑。规格只读，建议仅为 V2 和 CLI → CLI 标注正向实证，其余保留缺口。

## 入口与证据

各列“证”指已证实，“未”指未验证，“败”指实际配置冲突。点击运行名查看工作区、会话、命令和停止点。

|组合及入口|身份|主动派发|抵达执行|完成取回|复用|干净交接|耗时|
|---|---|---|---|---|---|---|---|
|[V1 GLM → DS](../codex/runs/V1-675c/record.md) CLI → CLI|未|未|未|未|未|未|约24秒预检|
|[V2 Codex → GLM](../codex/runs/V2-675c/record.md) Chat → CLI|未|未|未|未|未|未|约15秒预检|
|[V2 Codex → GLM](../codex/runs/V2-cli-675c/record.md) CLI → CLI|证|证|证|证|证|证|85.688秒进程时间|
|[V3 dsh → ZCode](../native/runs/V3-675c/record.md) Chat → Chat|未|未|未|未|未|未|约24秒含下一行|
|[V3 dsh → ZCode](../native/runs/V3-675c/record.md) Chat → CLI|败|未|未|未|未|未|同上|
|[V4 ZCode → dsh](../native/runs/V4-675c/record.md) CLI → Chat|败|未|未|未|未|未|约13秒预检|

### Codex 接入边界

- GLM 在 V1 发起端仅实见 CLI glm-5.4 low，未执行调度。在 V2 接收端，独立 Profile 经 exec、resume、新 exec 均生效。DS CLI 实见 deepseek-flash high，需该供应端的准确版本映射才能放行 V1。dsh 标签无法补证。
- Orca 直接指定 codex-glm 和 codex-ds Chat 均拒绝别名。普通 codex Chat 是否能用这两个 Profile 未测。V2 的 GPT Chat 启动回执成功，但 show 无活动位置，需能复核位置和实际模型强度后另测。空历史无法证明入口失效。

### 原生入口和补测决策

Orca 明确不提供 ZCode 结构化 Chat，启动也不能指定模型或单传强度。两个 CLI 均显示 GLM-5.3 max。会话内 /model 入口有帮助说明，high 切换和新会话保持未验证。需可限定在单会话的 high 选择方式及生效证据。dsh 两个 Chat 请求目标均为 DeepSeek-V4.1-Flash low，需可追踪的活动会话和运行时配置。未证明 Harness 原生不支持，也无证据指向模型执行错误或 AutoDevFlow 缺陷。

四类入口已有成功或具体停止点。改用 dsh CLI 仍受 ZCode 强度冲突影响，其他 Chat 缺口也无已核实的新入口，故未补发。若需改全局偏好、权限、账户或 Orca 实现，先由负责人确认具体范围和恢复办法。预检未投任务，空白会话和终端保留供核对。

## 成本与复核

全部任务重试为零。预检只有启动时间，无计费回执。V2 三轮分别 26.061、38.511、21.116 秒。[事件](../codex/runs/V2-cli-675c/evidence.json) 的输入 / 缓存输入 / 输出依次为 114238 / 0 / 185、229123 / 114176 / 369、114016 / 0 / 59。第二轮可能累计，不能直接相加。发起方共享本次工单上下文，费用和独立用量未知。仅按一次小任务、无重试、三次子进程估算操作负担，输入量高，暂不批量推广。

从仓库根运行以下只读检查，预期 V2 OK。

```sh
python3 .changes/02_execution-variability/r-01/prototype/codex/runs/V2-cli-675c/check.py
```

对照 [发起调用](../codex/runs/V2-cli-675c/sender.jsonl)、[接收历史](../codex/runs/V2-cli-675c/history.jsonl) 与事件、a.txt、handoff.txt。内存反例删除完成事件、重复第二段、篡改末回复、第二提示加入代号、新旧线程同 ID、改预期 A 均被拒绝。检查器只核对摘录与当前文件，历史完整性、命令语义和各时点文件仍需结合现场记录。

## 负责人亲试

1. 在本项目 Orca 终端打开 Codex，确认 GPT-6.3-Astra low。核对 pwd -P、Git 根、唯一 Orca 工作区与记录一致。请发起方按 T-01 独占新建 codex/runs 下随机命名的同级目录，拒绝链接、重名和已有文件。复核 codex-glm 路径及 glm-5.4 low。以下三步交由该发起方执行，逐步等待退出码 0 和唯一成功轮次，冲突即停，超时续等。
2. 请它独立生成 A、C，用 `env -u CODEX_HOME -u CODEX_THREAD_ID codex-glm exec --json '任务'`，任务要求仅新建 a.txt 写 A，回复 A 与 C 两行。核对 thread.started、实际配置、写入和返回值。复用结束前不另存代号。
3. 请它生成不同的 B，复核原线程与旧文件，沿用命令，将任务参数换为 `resume <原线程ID> '新任务'`。只要求新建 handoff.txt 写 B 并回复 B 与上轮代号。核对无读取、连续两轮、提示未带 C，旧文件不变。
4. 请它新开 `exec --sandbox read-only --json`，仅给交接文件路径与只读原样回复要求。核对新 ID、初始历史无前轮任务、回复 B、两文件不变。各值单独一行，只容许一个末尾换行。将脱敏事件和检查写入新目录及 record.md，保留原样本。

请本人对照记录判断可用路径，给出是否接受的反馈。是否按原计划继续请另行决定。目前两项均待定。
