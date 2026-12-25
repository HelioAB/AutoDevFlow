# r-04 受管 CLI 亲试报告 · 2026-12-25

|现场（依执行顺序）|主动派发|抵达与执行|完成与取回|路径|
|---|---|---|---|---|
|[V2 普通 Codex → GLM](../orca/runs/V2-cli-3859c627/record.md)|已证实|失败|失败|未通过|
|[V1 GLM → DS](../orca/runs/V1-cli-dbbd8b59/record.md)|已证实|已证实|已证实|本次通过|

V2 的 msg_223b6aab2fd0 已抵达。GLM 未执行写入，直接返回两行正确文本，属本轮模型操作遗漏，深层原因未知。AutoDevFlow 辅助程序读到回复，在空目录处拒绝通过。未见 Harness 或 Orca 丢信证据。保留现场，不补写。必要恢复须确认旧轮结束，另开全新双方及目录，在提示中要求写后读回再答，沿用独立字节检查。V1 的 msg_9e5f51abd67d 已闭环，无需重发。

## 边界与计量

外部 Codex 比对 pwd -P 与 git rev-parse --show-toplevel，均为 /Users/heli/MyWorkspace/01__Projects/P-011__AutoDevFlow。orca worktree list --limit 10000 --json 共 11 项，未截断，realpath 唯一命中各记录所列 ID，instanceId 135c68fd-47f4-4613-8774-09902b3c58fa。逐级排除链接，新建场次与 task。外部仅预开、初始化、给 I 操作指令及复核。I 为发起方，W 为 Worker。生成指令时程序只打印命令，正式分支由 I 进程树调用。

普通入口 /opt/homebrew/bin/codex，Profile 入口 /Users/heli/.local/bin/codex-glm 和 codex-ds 经 P-004__codex-swtich/cli/main.mjs 校验并 execve。ps 父子链见下表，lsof 四端均指向 /opt/homebrew/Caskroom/codex/0.177.1/bin/codex。原生 rollout 仅佐证轮次、操作和计量。双方工具历史未见临时文件、重定向暂存或额外写入，未做系统级审计。

|端|登录 PID → CLI PID|创建调用秒|正式轮秒|正式轮 Token|
|---|---|---:|---:|---:|
|V2 I|43593 → 43607|0.174|27.626|34793|
|V2 W|43613 → 43619|0.076|11.252|119927|
|V1 I|44943 → 44954|0.066|23.823|121303|
|V1 W|44962 → 44966|0.052|11.403|209364|

创建按外部时钟，不含就绪等待。正式轮取 task_started 至 task_complete，Token 为原生累计减 READY，含缓存，双方时间重叠。四端正式请求重试均 0，服务内部重试、费用和币种无独立账单或计量字段。单场不推断价格或长期成功率。

## 负责人亲试

1. 在 Orca 按记录中的完整 I/W 标签定位，用 `orca terminal show --terminal <handle> --json` 对照实例、tab、leaf，再用 `orca agent show <ID> --json` 确认唯一 pane。
2. 用 `orca agent read <ID> --json` 查看 READY 后唯一正式轮。按原生线程及记录中的轮次查看 I 调用与 W 查信结果，核对消息编号、来源、目录、操作和最终两行。勿重新收信或执行派发脚本。
3. 在各场目录执行 `ls -la task`，V2 应为空。V1 用 `wc -c task/a.txt` 和 `shasum -a 256 task/a.txt` 对照记录。原始值仅本地核对。空目录不会随 Git 保存。

工程记录已交齐。建议 Orchestrator 勾选 r-04 两项「双方记录」和「分项判定及受阻说明」。完整六项、自动启动、复用、交接和真人接受仍未验证。手机由负责人自行体验。待核验交付、本人亲试明确接受且另行决定继续后，再安排后续范围。

## 追加复测 · GLM-5.3 high

[新 V2 现场](../orca/runs/V2-cli-7bdc8bb4/record.md) 派发已证实，执行已证实，自动取回失败。任务正文模板未改，沿用 V1 后的日志。原 wrapper 指定模型仍为 low，[预检](../orca/runs/V2-cli-cc931aa2/record.md) 未派发。正式场以[本地启动器](../glm53-high.mjs)复用 P-004 的 Profile 检查和认证，显式指定 high，无全局变更。屏幕和进程参数均匹配。

W 正确写入并回复。I 在轮询时因 transcript 完整性断言停止，外部复查 limited=true，产生该标记的具体原因未知。恢复前应先查明受限范围并证明独立轮次边界，保留原任务不重发。正式派发一次，无人工重试，内部重试和费用币种不可得。模型版本及强度同时改变，单次结果不能判定哪项造成差异。
