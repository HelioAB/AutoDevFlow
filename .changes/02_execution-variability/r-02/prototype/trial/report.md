# 调度试用报告 · 2026-12-25

建议负责人先试 **V2 Codex CLI → codex-glm CLI**。仅此入口有一次完整三轮实证。建议保留 V2 和 CLI → CLI 的勾选，工程结论可交付复核。其余组合、方向和真人验收暂不勾选。未改规格。

## 六项证据

证 = 已证实，败 = 失败，未 = 未验证。每行链接对应本行全部判断，包含双方 ID、操作和停止条件。

|配对与入口|自动启动|主动派发|抵达执行|完成取回|复用|干净交接|
|---|---|---|---|---|---|---|
|[V1 GLM → DS，CLI → CLI](../codex/runs/V1-347221/record.md)|证|证|证|败|未|未|
|[V2 Codex → GLM，CLI → CLI](../../../r-01/prototype/codex/runs/V2-cli-675c/record.md)|证|证|证|证|证|证|
|[V2 Chat → CLI](../codex/runs/V2-8b6848/record.md)|未|未|未|未|未|未|
|[V2 Chat → Chat](../codex/runs/V2-8b6848/record.md)|未|未|未|未|未|未|
|[V3 dsh → ZCode，Chat → Chat](../native/runs/V3-fc60b2/record.md)|未|未|未|未|未|未|
|[V3 Chat → CLI](../native/runs/V3-fc60b2/record.md)|未|未|未|未|未|未|
|[V3 CLI → CLI](../native/runs/V3-fc60b2/record.md)|未|未|未|未|未|未|
|[V4 ZCode → dsh，CLI → Chat](../native/runs/V4-ab3e11/record.md)|未|未|未|未|未|未|
|[V4 CLI → CLI](../native/runs/V4-ab3e11/record.md)|证|证|败|败|未|未|

## 当前 Codex 启动记录

|目标|实际结果与证据|
|---|---|
|Codex GLM / DS CLI|[旧两端](../../../r-01/prototype/codex/runs/V1-675c/record.md)均由当时 Codex 打开并核实。V2 旧发起方另启 GLM 成功。本轮 V1 当前 Codex 启 GLM，GLM 自启 DS，不能重复归功。|
|Codex Chat / Profile Chat|[旧 Codex](../../../r-01/prototype/codex/runs/V2-675c/record.md) 仅受理。旧 GLM、DS 别名均拒绝，普通 Chat 加载 Profile 未试。|
|dsh Chat / CLI|[V3](../../../r-01/prototype/native/runs/V3-675c/record.md) 与 [V4](../../../r-01/prototype/native/runs/V4-675c/record.md) 旧 Chat 分别受理。本轮 V3 新 headless 会话已核实，推理失败。|
|ZCode Chat / CLI|旧 V3 Orca 明确拒绝结构化 Chat，该拒绝归当时 Codex 探测，dsh 自身未试。旧 V3/V4 终端各自显示 GLM-5.3 max。本轮 V4 当前 Codex 启动独立 ZCode CLI。|

## 复核、成本与恢复

- V1 按 [sender](../codex/runs/V1-347221/sender.jsonl) 定位 item_5 与 [Worker](../codex/runs/V1-347221/worker.jsonl)。GLM glm-5.4 low 调 DS deepseek-flash high（具体版本未确认）。首轮文件和两行结果一致。GLM 将代号与回执落在目录外，监督中止并清理。不能认定 GLM 自行取回。复测须另场全程内存传值，不执行摘录中的临时文件命令。约58秒含 DS 6.92秒，输入/缓存/输出分别为 293975/176960/1004 和 129695/13568/689。
- V2 在仓库根执行 `python3 .changes/02_execution-variability/r-01/prototype/codex/runs/V2-cli-675c/check.py` 得 V2 OK。检查器覆盖摘录及当前文件。另核同目录 sender.jsonl 的三次调用、history.jsonl 的两线程三轮与 evidence.json 的成功事件。首轮独占写 A 回 A、C。第二段 stdout 缺开头，结合记录、指定 ID resume 和独立 turn 确认连续，提示未重送 C，只有 noclobber 写 B 回 B、C。新 exec 初始任务只含交接路径和读回要求，仅 cat 回 B。两个当前文件各24字节，与预期一致。各时点 inode、未改写及发起方等待退出0依据现场记录，离线检查无法重建全历史。
- V2 进程秒数 26.061 / 38.511 / 21.116，输入/缓存/输出依次 114238/0/185、229123/114176/369、114016/0/59。无重试。发起方上下文共享，resume 可能累计，不相加。未获计费账单，单次结果不能证明可靠率或价格优势。
- Chat 复查按各记录 ID 执行 orca agent show、read、list，当前均缺唯一活动位置。需绑定 W 并能验证独占 requestId、done/own/success 与完整历史后再试。ZCode Chat 需 Orca 提供结构化入口。旧 V1/V2/V3/V4 预检约24/15/24/13秒，本轮只读检查未独立计时。
- V3 用 dsh headless --json 调 ZCode，首轮秒级报 MISSING_CREDENTIAL，无用量。需授权可用的原生凭据。V4 ZCode GLM-5.3（强度未确认）通过 headless 成功发出一次请求，dsh 同错，无产物。主轮与通知续轮分别 193.815 和 44.021 秒，输入/缓存/输出见 V4 记录，均无重试。V3 记录中的 Chat 启动失败指旧 Orca 探测，按实际发起方在本表列未验证。
- 现有证据分别指向 Orca 接入限制、原生凭据和模型操作偏差。Chat 位置缺失原因未知，未发现可归因于 AutoDevFlow 的故障。

## 负责人亲试

1. 本人在本项目 Codex CLI 核实 GPT-6.3-Astra low，pwd -P、Git 根和 Orca 唯一工作区与 V2 记录一致。每次调用前核对 ~/.local/bin/codex-glm、glm Profile、目标目录和会话。独占新建随机同级运行目录，拒绝链接、重名、旧文件、越界。请发起方在内存生成互异 A、C，稍后再生成不同的 B。
2. 让 Codex 调 `env -u CODEX_HOME -u CODEX_THREAD_ID codex-glm exec --json` 加提示“仅独占新建〈目录〉/a.txt 写〈A〉，不读文件，只回〈A〉与〈C〉两行”。替换为实际值，代号仅留对话。核对 thread.started、glm-5.4 low、唯一轮次、工具操作、turn.completed、退出0、文件和发起方取回值，每步均需本人确认，最多容许一个末尾换行。
3. 同启动器用 `exec --json resume 〈原线程ID〉`，只发“独占新建〈目录〉/handoff.txt 写〈B〉，禁止读文件，回复〈B〉及上轮第二行代号两行”。检查新轮无读取、旧文件未变、正确返回 B 和 C。
4. 用 `exec --sandbox read-only --json` 全新启动，只发“只读〈目录〉/handoff.txt，原样回复内容”。核实新 ID、无继承或旧任务、仅返回 B、两文件未变。冲突、回退、归属或结果不明即停。超时续等原请求，确认终止后方可另场重试。
5. 请分别反馈实际可用入口、是否接受调度结论、是否决定继续配置控制。

## 后续待验证

交付核验、本人亲试明确接受并另行决定继续后，才按实际需要规划。逐对核查双方 Harness、Profile、模型版本、强度、CLI/Chat 选择、回退检测、运行时生效、复用与新开后的延续。Codex GLM CLI 已见 glm-5.4 low，DS CLI 仅见 deepseek-flash high，两者 Chat 均缺可验证 Profile 入口。dsh 账户与原生 headless 路由不能互证。ZCode 默认 max 可用于调度，指定 high 及保持情况待查。
