# r-08 受管终端分步试验

## 旧路径与边界

对照 [实现](../../r-07/prototype/dispatch.py)、[23 项测试](../../r-07/prototype/test_dispatch.py)和[报告](../../r-07/prototype/trial/report.md)。正向 V5-cli-r07-2e8b6d 的 GLM 已由外部建好，READY 后才有 Orca session。main 核对进程树、唯一工作区、live_identity、两条 READY 基线和空目录，生成 A/C，经 send_task 发 msg_8f6fdcd3f6e9。用户消息只是唤醒通知，正文在 check 输出。poll_until_terminal 只读 9 次后见 done，核对新增用户、身份、49 字节回答与 24 字节 a.txt。反向场不作正向证据。

复用其配置、进程树、终端和邮件回执、身份、send_task、截断与 READY 检查。旧 poll 和文件检查绑定单次基线、单文件与固定答案，本轮改成按请求保留前缀、原生 turn、查信正文和工具轨迹，目录用描述符固定。不能只凭入队、退出、标题、末屏或历史中曾经出现目标模型放行。

## 调用契约

仅由本项目唯一 Orca 工作区内的受管 codex-ds 在项目根以持续 TTY 运行 python3 -B .changes/02_execution-variability/r-08/prototype/steps.py 。每次输入一行，等一条 JSON 判定，再自行决定下一步。程序不自动推进。每场独占 orca/runs/<随机名>/。record.md 以 JSON 行记录真实路径、工作区、DS、角色、标签、handle、pane、incarnation、进程、Orca/原生会话、基线长度、请求和轮次、耗时与判定。预期值、完整邮件、快照和目录描述符只驻本进程内存，退出后禁止从历史重建预期值。任务材料仅允许 A。

|输入|先决条件及成功结果|
|---|---|
|launch impl|核对双方配置、DS 身份，独占新 GLM，核对空历史与唯一 READY 成功轮。探测场至此 quit|
|send impl|重新核对身份、READY 与空目录，生成互异 A/C，单投实施|
|wait 然后 fetch 然后 verify（各一行）|只查原请求，新增一次唤醒及唯一 done，取回原始终答，核对邮件和工具，a.txt 为 A，答 A LF C|
|launch review|实施已验证，新 GLM，无继承，仅 READY|
|send review|新基线，单投固定读取命令，只读 a.txt。分别 wait、fetch、verify，答 A LF FIX|
|send fix|原实施者原会话，基线含上次实施。只发固定要求，独立空目录写 fixed.txt 为 A。分别 wait、fetch、verify，答 FIX LF C|
|quit|结束本地控制器，不终止远端请求|

各字节串末尾仅容许一个 LF。ok 才能继续，pending 只能再次 wait。stop 冻结现场，包括回执不明、共享轮、错项目、配置或身份漂移、证据缺失和截断；禁止换目标或重投。仅在确认终止并解除阻塞后另开新场。独立复核只读原生证据，不将代号转抄进报告。离线入口为本目录 python3 -B -m unittest discover -v 。真实终端标签、进程映射、READY 注册时序、原生历史形状和邮件包装均需实测。

## 执行与复核

2026-12-28 从项目根执行以下只读门禁和离线测试。测试用临时目录和本地 Python 子进程实际读写测试文件，Orca 适配器由替身隔离。29 项通过。静态门禁通过后仍须核实真实运行值。不要打印配置全文。

```sh
cd .changes/02_execution-variability/r-08/prototype
python3 -B -m unittest discover -v
python3 -B -c 'import managed as m; print(m.workspace()); print(m.profiles())'
```

已核对 ~/.local/bin/codex-ds 和 codex-glm 分别交给受管 main.mjs 的 ds 和 glm 分支。DS 要求 deepseek-flash high、https://api.deepseek.com，GLM 要求 glm-5.3 high、https://open.bigmodel.cn/api/v1。探测结果见[报告](trial/report.md)。两个 Profile 必须同时通过，且受管启动无需系统密码交互。仅按票面用 -m 和 -c 指定本次会话值。默认值单独记录，核验目录支持目标强度、路由、完整进程参数、TUI 和原生上下文。不得修改全局配置、凭据或权限。

门禁通过后，在项目根重新核实工作区，使用返回的唯一完整 ID。以下是 DS 受管入口模板，先做独立探测，正式场另启 DS。启动后核对 terminal show、agent list/show、ps、原生 turn_context，确认 DS 身份后才交票。DS 注册使用 terminal send 的 READY。正式票由协调方一次交付 T-05 路径，DS 自行阅读，不代为运行控制器，不中途提示。

```sh
orca terminal create --worktree "id:$WORKTREE_ID" --title "$UNIQUE_DS_LABEL" --command 'exec env -u CODEX_HOME /Users/heli/.local/bin/codex-ds -m deepseek-flash -c model_reasoning_effort=\"high\"' --environment local --json
orca terminal send --terminal "$NEW_DS_HANDLE" --text '只回复 READY，不操作文件' --enter --wait-submit 30 --environment local --json
```

DS 在自身 exec_command 中用 tty=true 启动下列命令，建议 exec_command 和 write_stdin 均用 yield_time_ms=1500，保留 session_id，每次 write_stdin 只输入表中一个操作加换行。工具仍在运行且没有新结果时，仅以空输入取输出，不能重复输入上条命令。探测只做 launch impl，收到 READY 后 quit。正式试验由 DS 独立作出逐步决定。控制器不会输出代号。

```sh
python3 -B .changes/02_execution-variability/r-08/prototype/steps.py
```

GLM 由 launch 在 DS 进程树内调用 terminal create，命令为 exec env -u CODEX_HOME /Users/heli/.local/bin/codex-glm -m glm-5.3 -c 'model_reasoning_effort="high"' '只回复 READY，不操作文件'。唯一位置参数即初始提示，不传 resume、fork 或任务。标签从 visualLayouts 匹配，pane 关联 agent list，唯一新增 GLM PID 配合 TUI UUID 与原生创建时间复核。与 r-07 的分开发送 READY 不同，此处已实测受管入口、标签、ps 与注册。create 回执的 paneKey 拆分后与 show 的 tabId、leafId 及 agent 位置交叉核对。历史结构、命令或邮件格式发生变化时保守停止，查清后再改适配器。工具轨迹检查覆盖原生记录可见的行为，不能证明未记录的外部操作。

### 证据定位

- record.md 的 before、created、after、READY 对照工作区、进程、回执、原生 UUID 和首轮。按 nativeSessionId 在 ~/.codex/sessions 下唯一定位 rollout，核对 session_meta、所有 turn_context、token_usage_record 与 task_started/task_complete。原生记录和 Orca 邮箱可能包含代号，不转储。
- intent 在投递前写入，记录 subject、目标、基线和目录设备号及 inode。sent 关联邮件，read 单列 limited。按 sessionId 只读 orca agent read，核对增量、唤醒通知、一次 check 的 call_id、输出中的邮件 ID、发起者、主题和正文，再查唯一允许的文件命令、输出及终答。verified 记录 turn 和用量。独立复核只判断一致性，不从旧记录恢复控制器。
- 响应条数取 token_usage_record，responseTokens 为所读区间合计，tokens 为最后一次累计值。DS 为采样快照，须按差值计量，最后一次采样后的开销另查 DS 原生记录。费用和内部重试若无字段均记未知。
- launch 最多查 60 次，超时后只读原标签、handle 和会话。wait 每次最多查 15 次，pending 仅续 wait。丢失创建回执只查 terminal list，丢失投递回执按原目标和 subject 只读核查，不自动恢复成功。保留原目录、终端及记录，确认终止、完成修复和回归后由 DS 另场重测。

### 实测兼容性

交票时明确只读 T-05 和本 README，使用分步接口，不列目录、不读索引和旧记录。回执存在警告时记录数量，唯一 messageId 仅允许等待，错误、目标冲突、重复或多 ID 仍停。必须查到对应 Worker 真实消费的邮件。允许原生技能清单更新和查信前按白名单加载 Orca 指南。查信只接受原命令的文本或 --json 单消息结构。正文、发送者、类型、主题、ID 及后续唯一执行命令均须匹配。详见 evidence.py 和试用报告。
