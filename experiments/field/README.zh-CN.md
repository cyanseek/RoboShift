# 签了两单，发了三件

[看 12 秒回放](https://cyanseek.github.io/RoboShift/zh/field/) · [结果表](../../results/field/) · [核对代码](../../roboshift/closeout.py) · [接管试验工具](KIT.zh-CN.md) · [English](README.md)

机器人请求发货，站点超时。再发一次，回执到了，相机也看到了重发的那件。两张工单都签了。**第一次有没有发出去？**

## 跑一遍两种情况

在项目根目录用 Python 3.10–3.13 运行。第一条命令通过本机 MCP 分别启动两个班次，只需标准库。

```sh
python -m examples.closeout
python -m pip install -r requirements.txt
python -m examples.closeout --physics
```

示例刻意重现旧策略的错误。丢了请求，两单有两条回执。丢了回信，台账里多出一条 R1。两个班次均停在给出建议时。新班次遇到超时，应当**先查账再考虑是否重发**。事后查账能发现多发，无法收回已经发出的货。

| 本机入口 | 核对方式 |
| --- | --- |
| `python -m roboshift desk --open` | 签单齐全后，工作台会主动提示。你可以查账，自行决定是否结束。 |
| `python -m roboshift mcp --review` | 多一个 `shift_review` 工具。读取公开操作回报和当前工单版本，不占动作步数。未加此参数时工具列表不变。 |
| `python -m roboshift mcp --review --raw` | 助手照常拿到原始相机画面。核对工具只知道返回了图像，无法据此确认到货。 |

在超时后重试前和 `finish` 前调用 `shift_review`。结果 `ready` 表示当前记录齐全。返回 `read_receipts` 时向 `shift_act` 提交 `{"command":"receipts","revision":19}`，把 19 换成刚收到的版本号，再调用一次 `shift_review`。返回 `hold` 时检查 `blockers`、`unused` 和 `unconfirmed`。工单变化后先刷新，过时的指令也消耗一步。

接入其他客户端时，可调用 `roboshift.closeout.review(observations)`。传入从第 1 步开始的全部结构化操作回报，不含初始状态，截止到结束之前。记录不全或相互矛盾就无法核实。工具假设来自同一个可信的有序记录源。可能延迟入账或消息不可信的系统需另设对账规则。

## 复算仿真结果

```sh
python -B -S -m experiments.check
python -B -S -m experiments.field.monitor
python -B -E -S -m unittest discover -s tests -p "test_field*.py"
```

[旧档案](../../results/traces.jsonl.gz)含 528 条策略与任务组合，有重复轨迹，覆盖两种布局及三种受控的收货条件。这些程序看得到结构化收货标签。仅看图像的 GPT 等助手记录不在其中。核对器只接收 `finish` 前的公开回报。文件摘要、轨迹连贯性和终态验收另行核算。我们在看过原实验结果后设计了这组规则，用同一份档案验证，没有独立测试集。

| 放行条件 | 放行 | 未完成却放行 | 完成但证据不足仍放行 | 有证据且完成却暂缓 |
| --- | ---: | ---: | ---: | ---: |
| 现行工单和版本都已签单 | 464 | 160 | 89 | 0 |
| 再要求签单前见过唯一匹配回执 | 464 | 160 | 89 | 0 |
| 再核实逐单收货和补推时序 | 237 | 22 | 0 | 0 |
| 核对整班，超时未查账就暂缓 | 203 | 0 | 0 | 12 |
| 只差查账时再读一次 | 215 | 0 | 0 | 0 |
| 假定提交编号连续，用序号替代查询 | 215 | 0 | 0 | 0 |
| 重新编号后仍然判断缺号 | 237 | 22 | 0 | 0 |

终态验收通过（`passed`）共 **304** 班，其中签单时证据也齐全（`verified`）共 **215** 班。查账方案暂缓了另外 89 个完成但证据不足的班次，没有改变任何物理结果。末列以较严格的条件统计。

签单前、最后一次动作后，要看见样品已经到位。补推前还要先看到样品卡住。核对整班时还检查有没有闲置回执、套件位置、空车停靠及碰撞。模拟器同步写入，所以查账能解决此前所有超时。若要查一次再结束，至少留两步。事后查账不能补签单时缺失的证据。

使用指定版本的仿真环境，可重跑 34 个班次精确比对，也可另存到新目录。

```sh
python -B -m experiments.field.monitor --replay
python -B -m experiments.field.monitor --generate runs/new-readbacks
```

原始环境是 Windows 和 Python 3.10.19。跨平台可能无法逐项精确匹配。[重放档案](../../results/field/reads.jsonl.gz)中的每一步前序记录及最终物理结果都与原先一致。34 次查询中，12 班可放行，22 班有多余回执。按完整班次记录去重后，402 条中需查 24 次，8 班放行，16 班暂缓。遮去相机标签，保守核对只放行原来 528 班中的 40 班。该对照没有调用视觉模型。

## 一次查账，用在什么时候

取会刷新工单、超时后会重试的控制器。在两种相关布局上各做 22 项任务，共 44 班。20 班没有超时。另 24 班中，早查和晚查逐班都只多读一次。每对首次超时之前及当步的全部命令和观察完全相同，查完后交回同一个控制器。

| 查账方式 | 查询 | 总动作 | 重复发货 | 重复扫码 | 完成且签单时有证据 | 结束前可放行 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 直接重试 | 0 | 752 | 16 | 2 | 28 | 20 |
| 仅在交班前查 | 24 | 776 | 16 | 2 | 28 | 28 |
| 仅在第一次超时后查 | 24 | 772 | 2 | 0 | 42 | 40 |
| 每次超时都查 | 28 | 778 | 0 | 0 | 44 | 44 |

按较严格的终态要求，早查多完成 14 班，没丢掉原先通过的班次。两种布局改善的是同 7 个模板。控制的是查账次数，检查从 66 次增至 72 次，补推从 2 次增至 8 次。`two-stops` 的第二次超时造成剩余两次多发。`mixed` 第二次请求在提交前失败，两个布局都完成了任务，但不再查账时，保守核对无法确认。没有超时的 20 班在四种条件下全程一致。

```sh
python -B -S -m experiments.field.timing
python -B -m experiments.field.timing --replay
```

第一条命令用 44 对原始记录、此前的关单前查询及[新增四条物理仿真记录](../../results/field/early.jsonl.gz)重建[四组决策](../../results/field/timing.csv)。第二条在指定仿真环境下重跑新增的四条。其余 40 条早查记录逐步使用当时的公开观察重算，指令全部与每次超时都查的旧记录相同。这是已知场景内的探索性对照，44 班不能视作独立抽样。

## 哪些事仅凭记录无法判断

把结束前的完整指令和公开观察按内容分组，时间和版本也算。相同输入下，确定性二分类器只能给出同一答案。取每组中较少一类的行数再求和，就得到在这批记录上必须判错的最少行数。

* 判断 `passed` 时，270 组中有 27 组内部标签相反，涉及 148 行，至少判错 45 行。原始编号下，判断 `verified` 没有这种冲突。
* 按各自记录中回执首次出现的顺序重新编号，仍然能识别是否引用同一回执。此时 266 组中有 4 组、20 行的 `verified` 出现冲突，至少判错 8 行。34 次查询来自一条简单规则，未证明次数最少。

查缺号要求每班从 R1 起按提交顺序连续编号，最后一次超时之后还要有一次查账或已知提交。如果旧写入在查询结束后才提交，一份看似齐全的账也可能漏项。外部系统需要可靠的提交完结信号，否则应保留待核实状态。尚未发出的工单变更、传感器误报等也超出了这条规则能判断的范围。

## 两组独立的公开真机数据

两组数据各自说明验收条件为什么重要。它们没有运行本项目的核对工具，分母也不混算。

* [RoboColosseum-25K 开放赛道](https://huggingface.co/datasets/RoboColosseum/RoboColosseum-25K/tree/92ce78c1e34068547a8a7759736671081373316b/open-track) 三种机器人共 23,996 条记录，组成 11,378 个完整对局。两份记录须互认对手编号、左右侧互补、策略不同，且指令、场景、站点、评分人和偏好一致。仅凭元数据无法核实物理复位完全相同。共有 2,300 对平局和 1,240 条缺对手的记录。9,078 对有明确胜负，1,469 对仅胜方完成，1 对仅负方完成，28 对双方完成，7,580 对双方都没完成。所有分出胜负的对决里，胜方有 **1,497/9,078** 获满分。事后只看至少一方完成的对决，分子不变，分母成了 **1,498**。仅一方完成时，满分方赢了 **1,469/1,470**。偏好和进度来自同一次评测，无法据此独立验证一个完成检测器。
* [原论文](https://arxiv.org/abs/2611.02497)与后续公开数据范围不同，本次以锁定的数据为准。如果每条缺对手的非平局记录都代表另一场独立对决，尚有 481 个胜方完成状态未知。将这些对决计入后，10,034 对中满分胜方数为 1,610 至 2,091。平局和缺对手的记录都保留在 CSV 中。公开的成功标记恰好等于进度达到 100，按进度差分组只能作描述。
* [Robocurve 的 StationeryBench](https://openai.robocurve.org/stationerybench/)含 5 题、两套系统、200 次真机评分。GPT-6 Astra 搭配 Inspect Robots 的 100 次中，15 次终止标签为 `done`，其中 6 次满分。另有[拔笔帽第 8 次](https://openai.robocurve.org/stationerybench/runs/transcripts/rig-4_51f90935.html)标为 `give_up` 且获满分。单看标签无法断言终止原因。MolmoAct2 有 99 次 `max_steps` 和一次 `operator_end`。两套系统的接口和限制不同，部分设备也有区别。评分人知道系统身份，提示中未列出所有评分条件。页面四段原片为选例。

### 重数原始数据

第一条命令可离线运行。如要从头复核，请把以下四个源文件按链接名放进 `runs/source`，保留解码后的 HTML 原始字节。可选的源文件检查使用 DuckDB，只读本地文件并核对 [recount.py](recount.py) 中的摘要。

[franka.parquet](https://huggingface.co/datasets/RoboColosseum/RoboColosseum-25K/resolve/92ce78c1e34068547a8a7759736671081373316b/open-track/franka/meta/robocolosseum/episodes.parquet) · [bimanual-yam.parquet](https://huggingface.co/datasets/RoboColosseum/RoboColosseum-25K/resolve/92ce78c1e34068547a8a7759736671081373316b/open-track/bimanual-yam/meta/robocolosseum/episodes.parquet) · [so101.parquet](https://huggingface.co/datasets/RoboColosseum/RoboColosseum-25K/resolve/92ce78c1e34068547a8a7759736671081373316b/open-track/so101/meta/robocolosseum/episodes.parquet) · [stationery.html](https://openai.robocurve.org/stationerybench/)

```sh
python -B -S -m experiments.field.recount
python -m pip install duckdb
python -B -m experiments.field.recount --source runs/source
```

另有[20 张交班任务卡](lab/cards.zh.md)与[实施方案](lab/protocol.zh.md)，尚未使用这些卡片做实机试验。
