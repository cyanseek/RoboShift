# 哪间客房可以登记已送达？

[English](README.md) · [上游样例解析结果](reports/published.json) · [合成续例](reports/synthetic.json) · [来源与许可](THIRD_PARTY.md)

厨房已完成取货，车正前往 203 室送汽水，随后到 521 室送水。**仅凭这份快照，两间都不能登记。** 203 室卸货事件仍在等待，521 室阶段待执行，消息中还没有该阶段的事件表。

下列命令在 RoboShift 库根运行。只需 Python 3.10 以上版本的标准库，默认读取 Open-RMF 公开的[状态样例](upstream/rmf_api_msgs/samples/task_state/multi_dropoff_delivery.json)和[对应日志](upstream/rmf_api_msgs/samples/task_log/multi_dropoff_delivery.json)。

```sh
python integrations/rmf/handoff.py
python integrations/rmf/handoff.py --full
python integrations/rmf/handoff.py --example
python integrations/rmf/handoff.py --example --require-serial
python integrations/rmf/handoff.py --roboshift results/operators/desk-a/shift-03.json
python integrations/rmf/test_handoff.py
```

| 输入 | 逐行判断 | 可新增登记 |
| --- | --- | --- |
| 上游公开快照 | 203 进行中、521 待执行 | 0 |
| `--example` 合成续例，203 卸货完成并补充收货记录 | 203 可登记、521 待执行 | 1 |
| 同一续例，要求核验原件序号 | 203 缺序号、521 待执行 | 0 |
| 上述 RoboShift 物理仿真导出 | 两单都已登记 | 0 |

命令只读离线文件，不写台账。没有连接 ROS 或实际车队，没有核验真人签收，也没有第三方背书。

## 复现错误关联

[事件定义](upstream/rmf_api_msgs/schemas/task_state.json)把事件号限定在阶段内。正确关联键为 `(booking.id, phase.id, event.id)`，日志的 `task_id` 必须与任务号一致。样例共有 24 个事件、22 个依赖引用、31 条事件级日志。依赖关系不能推出完整的时间顺序。

输出中的 `counterexample` 故意按阶段编号升序，只保留每个事件号最先出现的一条。24 个事件缩为 15 个，8 个状态读错。阶段 1 的 2 号是已完成的取货，有 4 条日志。阶段 2 的 2 号是等待中的卸货，当前日志里没有对应记录。错误导入会把厨房取货的状态和消息都挂到卸货上。此反例模拟下游错误，不参与实际判断。

## 检查自己的记录

```sh
python integrations/rmf/handoff.py --state state.json --log log.json
python integrations/rmf/handoff.py --state state.json --evidence evidence.json
```

入口支持样例采用的 `Multi-Delivery`、`Pick Up`、`Drop Off` 结构，并寻找从阶段末事件可达且清单相同的唯一 `Unload items` 事件。这些名称来自样例。缺失项保留为 null 或列入 `missing`。遇到不支持的结构、跨任务日志、非法依赖或重复键时退出码为 2。正常生成报告返回 0，包括可登记数为零的情况。该接口仅检查所需字段和关联关系，完整 JSON Schema 校验须另行完成。

[补充证据文件](synthetic-evidence.json)采用本例约定的格式。每个业务行提供任务号、阶段号、从零开始的物品下标和事件号，一个请求只对应一种物品。补齐当前工单版本、台账状态、目的地与收件工位的映射、请求及结果，以及独立观察的收货记录。核对工单、版本、物品、数量、目的地和请求号。收件工位结果 0 表示收到请求，1 表示成功，2 表示失败。工位成功仍须核对收货记录。若工单指定原件序号或启用序号检查，还须逐件核对实收序号。工位收货记录不能证明某位真人已取得实物。

RoboShift v2 入口接受完整的终局导出，以导出摘要标识班次，核对发件、回执可见时间、工单版本、补推前诊断、补推后复查及仿真收件状态。货架扫码单列，保留原有回执号，未提供的工位请求号留空。不依赖导出内的分数，不重跑物理过程，也无法认证外部证据的真伪。

[handoff.py](handoff.py) 中的 `snapshot(state, log=None, evidence=None)` 和 `simulation(export)` 共用 `check(records)`。只有 `ready` 的 `may_register` 为真。已登记且证据完整返回 `recorded`，已登记但缺证据返回 `unverified_posting`，矛盾返回 `conflict`。未关联的发件记录单独复核。每项判断仅适用于一份快照中的一行，跨多次提交的去重仍由接收端台账负责。
