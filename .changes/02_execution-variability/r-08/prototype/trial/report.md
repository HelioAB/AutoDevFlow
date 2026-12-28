# r-08 试用报告 · 真实启动前暂停

2026-12-28 12:18（上海）复核。**受管 GLM 的实际配置为 glm-5.4 low，未满足 glm-5.3 high。** 按工单停在 T-02 真实探测前。T-01、T-03 及 T-04 的离线工作已完成，T-02 仅有实现和替身证据，T-05 未交付执行，T-06 尚无真实现场可验收。

## 现场与判定

Orca 本地工作区唯一，ID 为 `bf24deb0-a772-451a-8623-85391df2a67f::/Users/heli/MyWorkspace/01__Projects/P-011__AutoDevFlow`。只读复核受管入口、独立 Profile、目录与连接字段。

|入口|Profile 与路由|实测配置文件值|判定|
|---|---|---|---|
|env -u CODEX_HOME /Users/heli/.local/bin/codex-ds|~/.codex/ds.config.toml，ds，https://api.deepseek.com|deepseek-flash high|静态符合，运行身份未验证|
|env -u CODEX_HOME /Users/heli/.local/bin/codex-glm|~/.codex/glm.config.toml，glm，https://open.bigmodel.cn/api/v1|glm-5.4 low|静态不符合。目录中有 glm-5.3，未选中|

本轮未启动 DS 或 GLM，未创建真实 runs 现场。两端模型请求、邮件、查信、重试均为 0。无试验轮次、耗时、Token 或账单记录。未修改全局配置，未主动读取凭据。阻塞来自受管 Profile 当前选择。没有证据归因为 Orca 投递故障、Harness 回退或模型执行错误。

|能力|真实结论|仍缺证据|
|---|---|---|
|自动启动|未验证|DS 进程树、两个新终端、真实回执与 READY|
|派发|未验证|三次发前基线、目标及唯一邮件的消费关联|
|执行|未验证|独立成功轮次、原生产物命令和文件 inode|
|取回|未验证|三次 transcript 与原生终答字节一致、截断检查|
|复用|未验证|同一实施会话补修，未重送、查档或额外读取|
|干净交接|未验证|新评审首轮历史和唯一材料来源|
|全场自主性|未验证|DS 在同一场独立作出全部调用决定|

## 可复现结果与恢复

按[运行说明](../README.md)执行 unittest discover，24 项全部通过。[替身联测](../test_steps.py)在临时目录实际执行限定读写命令，模拟两个 READY、三封邮件和五个独立轮次。覆盖身份漂移、配置错误、历史污染、重复及丢失回执、超时续查、两种截断、越界工具、链接和目录替换。替身不能验证真实的 Orca 唤醒格式、CLI 参数、模型遵循命令的能力或成本。[r-07 正向场](../../../r-07/prototype/trial/report.md)仅证明预核实目标上的单次路径，反向场也不补本轮证据。

从本目录执行以下命令可复现静态停止点，不启动终端。

```sh
cd ..
python3 -B -c 'import managed as m; print(m.workspace()); print(m.profiles())'
```

当前结果为 `managed.Stop: glm profile`。由负责人通过受管渠道恢复指定配置后重新运行门禁。没有本轮在途请求。先由真实 DS 独立完成单终端探测，核实后再由 DS 另场执行 [T-05](../../tickets/T-05-run-autonomous-dispatch.md)，最后按 README 逐项只读复核。保留 r-09 配置延续及其后的负责人真人验收，本报告不签收或推进阶段。
