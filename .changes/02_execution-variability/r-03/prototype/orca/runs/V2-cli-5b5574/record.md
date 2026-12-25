# V2 · 受管入口预检

agent launch --agent codex --surface chat 新建，agent read 确认 codex/[]/limited=false，记录库 location 匹配。另开 --surface terminal 屏幕 GPT-6.3-Astra low。GLM 终端绑定见 [V1](../V1-cli-99a1f3/record.md)。其初始历史无法通过 Orca ID 读取。Chat 模型清单只有 GPT，launch 无 Profile 参数。

[脱敏摘录](receipt.txt) · [任务目录](task/) 空。启动者为当前 Codex。按 handle 查 terminal show 的 tabId，Chat 按 ID 查 show。未操作真人介入。

六项顺序为启动、派发、执行、取回、复用、交接。CLI→CLI、CLI→Chat、Chat→CLI、Chat→Chat 均为六项未证，入口拒绝与启动部分证据如上。无 Worker 请求，0/0，人工重试 0。双方启动耗时、模型请求、内部重试、Token、费用币种未取得独立计量，未发生任务耗时。恢复需支持目标入口、按 pane 绑定新 ID 和可读空历史，再由真实发起方独立派发。邮件受理不能恢复身份链。
