# V3 · 受管入口预检

agent launch --agent dsh --surface chat，read dsh 空历史，初始 show.places=[]，chat rename 成功，凭新启动的精确工作区、tab、session 及 read 锁定专属会话，未等 show 出现位置即发起预检。运行中 show 单一位置匹配。仅发起端预检 done/own/success，read --limit 100 仍 limited=true，工具详情有缩短。发起方启动 ZCode，独立 terminal show 与屏幕核对一致，无法绑定会话，未派任务。ZCode Chat 显式拒绝。dsh CLI 见 V4。

[脱敏摘录](receipt.txt) · [任务目录](task/) 空。启动者为当前 Codex，其中目标终端由 dsh 启动。按 handle 查 terminal show 的 tabId，Chat 按 ID 查 show。未操作真人介入。

六项顺序为启动、派发、执行、取回、复用、交接。CLI→CLI、CLI→Chat、Chat→CLI、Chat→Chat 均为六项未证，入口拒绝与启动部分证据如上。无 Worker 请求，0/0，人工重试 0。双方启动耗时、模型请求、内部重试、Token、费用币种未取得独立计量，未发生任务耗时。恢复需支持目标入口、按 pane 绑定新 ID 和可读空历史，再由真实发起方独立派发。邮件受理不能恢复身份链。
