# V1 · 受管入口预检

terminal create --worktree current --title R03-{glm,ds}-99a1f3 --command "env -u CODEX_HOME codex-{glm,ds}" 分别启动。两个 wrapper 分别进入 P-004 cli/main.mjs glm、ds。终端屏幕 Codex 0.177.1，Context 0%。agent list 按 tab 前缀匹配 codex 两行，orcaSessionId 都为 null。原生 ID 分别试 show、read 均 agent_unknown。

[脱敏摘录](receipt.txt) · [任务目录](task/) 空。启动者为当前 Codex。按 handle 查 terminal show 的 tabId，Chat 按 ID 查 show。未操作真人介入。

六项顺序为启动、派发、执行、取回、复用、交接。CLI→CLI、CLI→Chat、Chat→CLI、Chat→Chat 均为六项未证，入口拒绝与启动部分证据如上。无 Worker 请求，0/0，人工重试 0。双方启动耗时、模型请求、内部重试、Token、费用币种未取得独立计量，未发生任务耗时。恢复需支持目标入口、按 pane 绑定新 ID 和可读空历史，再由真实发起方独立派发。邮件受理不能恢复身份链。
