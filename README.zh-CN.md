<div align="center">

# RoboShift

**机器人说已经发货了。货呢？**

开源机器人配送仿真与具身智能体评测。让同一个助手在一班内处理电脑工单、操作机械臂、调度移动机器人配送。看它签字的时候，收货台上到底有没有货。

[**直接看回放**](https://cyanseek.github.io/RoboShift/zh/) · [工作台 ZIP](https://cyanseek.github.io/RoboShift/downloads/RoboShift-lab.zip) · [128 种交接](https://cyanseek.github.io/RoboShift/zh/#operator) · [技术报告](https://cyanseek.github.io/RoboShift/RoboShift.pdf) · [English](README.md)

[![途中改派，发件超时，补推后复查](docs/media/roboshift-zh.gif)](https://cyanseek.github.io/RoboShift/zh/watch/shift/)

[签了两单，发了三件](https://cyanseek.github.io/RoboShift/zh/field/) · [22 秒看完一单](https://cyanseek.github.io/RoboShift/zh/watch/shift/) · [同一张回执，两次不同操作](https://cyanseek.github.io/RoboShift/zh/watch/camera/) · [Windows 点选和语音](https://cyanseek.github.io/RoboShift/zh/watch/voice/)

[GPT 的 48 班记录](https://cyanseek.github.io/RoboShift/zh/camera/) · [Qwen 的配对选择](https://cyanseek.github.io/RoboShift/zh/pairs/) · [签收证据与回访](https://cyanseek.github.io/RoboShift/zh/budget/) · [再看 0.2 秒](https://cyanseek.github.io/RoboShift/zh/pointing/) · [接入自己的助手](integrations/shifts/README.zh-CN.md)

</div>

**工具调用超时，智能体该重试吗？** 如果站点已经发货，只是回信丢了，再点一次就可能发出两件。查台账能知道发出了几件，打开收货台相机才能看清有没有送到。

在 [22 个仿真班次](results/work/runs.csv)里，只查软件的程序签完了所有订单，实际办完 **17 班**。检查收货台、只给没到位的物品补推，能办完 **22 班**。这组对照用的是规则程序。视频按实际动作记录在 MuJoCo 中回放。

## 先试一次

Windows 用户下载[工作台 ZIP](https://cyanseek.github.io/RoboShift/downloads/RoboShift-lab.zip)，解压后双击 **RoboShift.cmd**。需要 Python 3.10–3.13，安装依赖前会询问。也可以在项目目录的虚拟环境中执行以下命令。

```sh
python -m pip install -r requirements.txt
python -m roboshift desk --open --lang zh
```

点 **执行一步** 或 **自动执行**，在配送车途中修改工单。你可以随时接手，查回执、看相机、补推或签收。无需 API 密钥、模型权重或实体机器人。

**试一句“把这个送到西站”。** Windows 装有中文桌面语音包时，用 `python -m roboshift desk --windows-voice --open --lang zh` 启动。先点绿色套件，再点蓝色套件，分别播放同一句合成普通话。绿色本来就去西站，蓝色会打开第 1 单的改派核对。识别只填草稿。此模式复用 [OpenSkydive Windows](https://github.com/cyanseek/OpenSkydive-Windows) 的本地识别代码。普通浏览器语音可能使用在线服务。[语音操作详解](integrations/windows_voice/README.zh-CN.md)

## 签了两单，为什么发出三件？

[12 秒看两次超时](https://cyanseek.github.io/RoboShift/zh/field/) · [什么时候查账](https://cyanseek.github.io/RoboShift/zh/field/#timing) · [复算方法](experiments/field/README.zh-CN.md)

站点超时，可能是请求没到，也可能只是回信丢了。22 种任务各跑两种布局，规则程序等到交班前查账，**44 班里完成且留证 28 班**。换成第一次超时就查，结果变成 **42 班**。两组各查 24 次。早查改变了后续动作，重复发货从 16 次降到 2 次。两种布局改善的是同 7 个任务。

第一条命令只需标准 Python，会启动两个本机 MCP 会话。两班都签完了两单。看输出里一班是 `ready`，另一班是 `hold`，还多出一张回执。

测试自己的助手时，用第二条命令启动带 `shift_review` 工具的 MCP 服务。每次超时后重试前、结束班次前，都调一次。若返回 `read_receipts`，向 `shift_act` 传入 `command="receipts"` 和刚收到的版本号，再查一次。原始相机模式下，核对工具不能从像素确认收货。[接入大语言模型（LLM）](integrations/shifts/)

```sh
python -m examples.closeout
python -m roboshift mcp --review --mode logic
```

[四段真机原片](https://cyanseek.github.io/RoboShift/zh/field/#clips)和 [RoboColosseum 对决记录](https://cyanseek.github.io/RoboShift/zh/field/#pairs)分别来自外部评测，展示终止标签、胜负和满分的差异。另有 [20 张接管任务卡](experiments/field/KIT.zh-CN.md)，尚未用它们做实机试验。

## 同一张回执，为什么一个补推，另一个直接签收？

两个独立的 GPT‑6.3 Astra 会话，前五步公开信息相同。下面是第六步各自拿到的原始相机图。

| A · 已经进入绿色收货区 | B · 还停在沙色等待区 |
| --- | --- |
| [![已经到货](results/operators/north/frame-06.png)](results/operators/north/frame-06.png) | [![还差一格](results/operators/south/frame-06.png)](results/operators/south/frame-06.png) |
| [补推第 2、3 件](results/operators/north/shift.json) | [补推第 1、4 件](results/operators/south/shift.json) |

两边各用 43 个动作完成 4 单。只有主动检查收货台时才返回原图，其他传感器提供结构化读数。两次合作式测试供查看过程，无法据此推算模型总体成功率。

**要看多少次，签字才有依据？** 三次新的 GPT‑6.3 Astra 会话各连续操作了 16 班，每班 4 单。限看 4 次的会话送齐了 64 单，只有 1 班证据齐全。上限放宽到 8 次的会话平均每班看 6 次，16 班都有完整证据。每种上限只有一次会话，不能排除会话差异。[查看 48 班原图和动作](https://cyanseek.github.io/RoboShift/zh/camera/) · [实验记录](results/operators/series/)

## 怎样少跑六趟？

每班四单、两站，平均可以看五次相机。16 班全部送到，配送车不用额外跑一趟也能给 **10 班留下完整证据**。要再多一班，按站分批送需要额外回访 12 次，改成交替送只要 6 次。这里规定必须在站点签收，所有里程来自仿真。

[切换五种方案](https://cyanseek.github.io/RoboShift/zh/budget/) · [计算相机用量](https://cyanseek.github.io/RoboShift/zh/budget/#calculator) · [查原始指令和里程](results/routing/)

## 工单全签了，为什么没送成？

在[一个四单班次](https://cyanseek.github.io/RoboShift/zh/#evidence)中，第一件发货时显示超时。Qwen2.5-VL-7B 又发了一次。第二单也发生了同样的事。它把四张工单都签了，现场有六件货。

在同一套 16 种情形下，每班允许看相机四次。模型通过菜单一步一步选操作，签完 16 班，完整交付 0 班。另一位助手根据公开说明一次写成的程序办完了 16 班，只有 1 班拿到了全部凭证。这是两种使用方式的对照，模型输入为文字和标定读数。[查看每一步](results/crew/runs.csv) · [核对数据](experiments/README.md)

强制超时查账后，重复发件从 32 次降到 0 次，但只完成了 1 班。[整班对照](results/isolated/)

## 只把货换个位置，会怎么选？

在单独的交接实验里，Qwen2.5-VL-7B 看相机原图，128 次初始决策答对了 64 次。它的所有首次选择都能用一条只查审批的规则复现。只改变物品位置时，64 对场景都该换动作，模型一次也没换。去掉重复输入后仍有 16 对。[对比原图和选择](https://cyanseek.github.io/RoboShift/zh/pairs/) · [核对 5,880 项选择](experiments/EVIDENCE.md) · [物品压线时怎么办](experiments/BORDER.md)

## 早看 0.2 秒，判定能差多少？

[**13 秒看两种推法**](https://cyanseek.github.io/RoboShift/zh/pointing/) · [对比七种策略](https://cyanseek.github.io/RoboShift/zh/pointing/#clock) · [代码与记录](experiments/pointing/README.zh-CN.md)

另一项 MuJoCo 实验要求只推黄盘，白盘偏移达到 25 毫米就算失败。晚 100 毫秒出手，在第 850 毫秒能通过 3,024 条条件中的 2,890 条。再看 200 毫秒，其中 **470 条变成失败**。若改成首次接触目标后各看 200 毫秒，晚出手比直推少通过 32 条。不同指令时序复用了相同的物理起点。

[30 段 DAVIS 视频标注](https://cyanseek.github.io/RoboShift/zh/pointing/#video)中，把速度跟踪的起点从手势时刻换成屏幕上实际显示的画面，改对 143 次、改错 31 次。指点由程序生成。换到仿真主测试，两种跟踪器都选对了所有目标。

## 让自己的助手来接班

这套机器人使用智能体评测把电脑操作和配送仿真串起来。助手处理工单，调度机械臂与移动机器人，再检查实际到货情况。

| 用途 | 入口 |
| --- | --- |
| MCP 控制整班 | 用 `python -m roboshift mcp --raw` 启动 stdio，先调用 `shift_observe`，再带当前版本号调用 `shift_act`。[示例](examples/mcp_operator.py) |
| 控制 16 班 | [完整班次接入](integrations/shifts/README.zh-CN.md)，程序决定每条指令，可以用逻辑或物理仿真验证 |
| 让智能体找到接口 | [RoboShift 技能说明](skills/roboshift/SKILL.md)，包括运行、检查和报告要求 |
| 测自己的策略 | [JSON Lines 接入](integrations/agent/README.md)，可选匿名 PNG 或标定读数，覆盖 128 种借出和退货交接条件 |
| 核对车队记录 | [Open-RMF 公开样例](integrations/rmf/README.zh-CN.md)，区分已取货与已送达 |
| 一班操作重放 | `python -m roboshift run --task second-shift --out runs/check.json`，然后 `python -m roboshift replay runs/check.json` |
| 无依赖运行 | `python -m roboshift handoff --case 11 --auto`，使用存档的物理轨迹和 SQLite 工单 |

## 仓储机器人仿真能测到哪一步？

同一个助手在电脑上处理工单，操作机械臂，调度移动机器人配送，最后核验签收。机械臂和底盘分别仿真，软件负责交接，不能用来测同一台移动机械臂一路运货时的滑落。[指点测试](experiments/pointing/)另查一件事，屏幕有延迟时，指着运动物体说“这个”，助手会选中哪一个？

## 三个分数各自说明什么

* **签完**需要签单数量和版本正确。
* **办完**还要检验送达、重发、库存、改派和车辆归位。
* **证据齐全**要在规定的时点取得回执和相机证据，无法据此还原模型内部推理。

四件物品可以分别停在两种位置。每班最多看两次，16 种组合里最多办完 **4 种**。若改成平均每班看两次，确定性策略最多办完 **6 种**。[查看推导](experiments/BUDGET.md)或运行 `python -m experiments.check` 核对公开记录。

[机械臂](arm/README.md)、[配送车](mobile/README.zh-CN.md)和[收货台](receiver/README.zh-CN.md)分别在 MuJoCo 中仿真，通过软件交接。车借走套件，在分站发出一件样品，再归还套件。这是一套独立的电脑操作与机器人操作智能体（RUA）评测，未连接真机或官方 Skydive 服务。

[MIT 许可](LICENSE) · [第三方许可](THIRD_PARTY.md) · [引用](CITATION.cff)
