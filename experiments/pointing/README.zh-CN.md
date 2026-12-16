# 多看 0.2 秒，470 次成功变成失败

[看两组仿真](https://cyanseek.github.io/RoboShift/zh/pointing/) · [换个时刻计分](https://cyanseek.github.io/RoboShift/zh/pointing/#clock) · [记录与字段](../../results/pointing/) · [English](README.md)

同一批 3,024 个测试条件，晚 100 毫秒出手，在第 850 毫秒比直推多通过 342 条。若两边都从推杆首次接触目标开始，再观察 200 毫秒，晚出手反而少通过 32 条。动作晚，留给碰撞发生的时间也短。等待还会改变碰撞时的位置。

在配送工作台，签单和送达可能发生在不同时刻。这一独立场景进一步拆开两件事。助手看到“推这个”时选的是哪一个物体？推杆离开时拍下的照片能证明动作已经成功吗？

## 先选规则，再做测试

用户指向屏幕上的运动物体。助手可拿到屏幕当时显示的帧号、发生手势的时刻、指点坐标和截至收到指令时的匿名检测中心。开发阶段两种时刻重合，以下两种速度跟踪在 504 例中都选对 484 例。另加两例常规题仍然打平。

- 按固定顺序打破平局，选择从手势时刻开始跟踪。
- 给同一个指点配两幅不同的显示画面。指点坐标、手势时刻、观测历史与收到指令的时刻完全相同。只有从显示画面开始跟踪才能两次都选对。另 71 对开发题也选出同一种速度跟踪方法。

[预先公开的协议和选择](https://github.com/cyanseek/RoboShift/tree/c469b68e265ab90456c280cd8906536adc2f1ed9/experiments/pointing)列出了已有探索、候选方法、并列处理及两项主测试。后面新增的推法对照与计时分析单列。

## 测试一 · 30 段带标注的视频

按每秒 24 帧重放 DAVIS 2017 验证集。脚本在目标掩膜内取离框中心最近的像素。显示后第 6 帧发生手势，第 18 帧收到指令。跟踪器只能拿到匿名可见框中心。2,858 个起点中有 48 个目标到终点已不可见，仍计入分母。下表逐片计算正确率，再等权平均。

| 规则 | 选对 | 片均 |
| --- | ---: | ---: |
| 收到时就近选 | 2,277 | 82.42% |
| 手势时刻起，逐帧就近 | 2,558 | 91.02% |
| 手势时刻起，速度预测 | 2,551 | 90.90% |
| 显示画面起，逐帧就近 | **2,672** | **95.04%** |
| 显示画面起，速度预测 | 2,663 | 94.58% |

两种事先选定的方法相比，改对 143 次、改错 31 次，片均增加 3.67 个百分点。若原本在两个并列赢家中等概率选择，增幅减半。全部五种方法中，更简单的逐帧就近法取得最高分。显示延迟改成零，两种速度跟踪逐例相同。

30 段中有 12 段改善、1 段下降、17 段持平。每次去掉一段，增幅为 3.04 至 3.82 个百分点。统一剔除两段与开发集共享原视频的片段及一段影视素材，27 段片均增加 3.29 个百分点。指点由程序生成，框来自已有标注。本项不测真人意图、原图识别能力或机器人动作质量。

## 测试二 · 选对之后，能推对吗？

从[一组 Windows 合成普通话识别记录](speech/README.zh-CN.md)提取延迟。12 句话里有 9 句包含指代，最终回调相对相应提示词的中位延迟为 1,739 毫秒。只使用时间差，方向和目标由程序指定。识别错误保留在公开记录中。

每种规则共计 9,072 条，四种连续跟踪规则都选对了全部目标。主测试只看显示延迟为 250 或 500 毫秒且使用最终回调的 3,024 条。两种速度跟踪都选对 3,024 次，接上相同直推动作后都只通过 2,548 次。收到时直接就近选则选对 2,036 次，通过 1,560 次。事后枚举所有已观测的手势时刻，较长延迟才出现分歧。

## 探索分析 · 同一个目标，换一种推法

看到主测试持平，才增加[七种推法的对照](followup.md)。推杆对目标的累计冲量至少 0.0005 N·s，对另外两块圆盘各低于此值。与同一起点不推的对照相比，目标应多向前移动至少 25 毫米，另外两块各自偏移均须小于 25 毫米。动作执行 850 毫秒后保持最后一个位置指令。

| 推法 | 收到后 850 毫秒 | 收到后 1,050 毫秒 | 接触后 200 毫秒 |
| --- | ---: | ---: | ---: |
| 直推 | 2,548 | 2,404 | 2,560 |
| 往左 35° | 2,545 | 2,448 | 2,564 |
| 往右 35° | 2,556 | 2,466 | 2,565 |
| 等 100 毫秒再推 | 2,890 | 2,420 | 2,528 |
| 缩短行程 | 2,814 | 2,456 | 2,749 |
| 背离最近邻 | 2,642 | 2,588 | 2,650 |
| 预测避让 | 3,024 | 3,018 | 3,016 |

每列分母均为 3,024。避让法综合估算 54 组角度、行程与起动时刻的运动间距。1,050 毫秒时有 6 条从成功变为失败，实际涉及两种物理初态、四条观测历史。[逐条回放](https://cyanseek.github.io/RoboShift/zh/pointing/#replay)包含所有晚失败。短片有意各放了一次两种方法领先的例子。

[第二组探索](clock_test.md)从目标冲量首次达到门槛的 2 毫秒仿真步起算。接触后 200 毫秒，晚推比直推改好 24 条、改坏 56 条。如果同一观测历史和目标只算一次，方向仍然相同，分别是 1,552 和 1,564，分母都是 1,848。接触后 400 毫秒，按指令数晚推少通过 4 条，按观测历史与目标却多通过 2 条。仿真最长观察到 1,450 毫秒，不能据此断言物体最终会稳定在哪里。

## 本地复算

从完整仓库根目录运行，支持 Python 3.10 到 3.13。轻量工作台 ZIP 未打入这批研究数据。先用标准库核验已有记录。

~~~sh
python -B -S -m experiments.pointing.select_clock --check
python -B -S -m experiments.pointing.check_tables
python -B -S experiments/pointing/speech/verify.py experiments/pointing/speech/sample
python -B -S -m experiments.pointing.scores --check
python -B -S -m experiments.pointing.compare_motion --check
python -B -S -m experiments.pointing.verify_motion
python -B -S -m experiments.pointing.clocks --check
python -B -S -m experiments.pointing.replay
python -B -S -m unittest experiments.pointing.test_video experiments.pointing.test_verify_motion
~~~

在新虚拟环境中重放物理实验。新结果写入单独目录。使用固定种子 20261216，跨平台的物理轨迹可能有浮点差异。

~~~sh
python -m pip install -r requirements.txt
python -B -m experiments.pointing.select_clock --replay
python -B -m experiments.pointing.replay --replay
python -B -m experiments.pointing.measure --simulate runs/pointing-physics
python -B -S -m experiments.pointing.scores --pack runs/pointing-physics --folder runs/pointing-results
python -B -m experiments.pointing.motion --source runs/pointing-results --simulate runs/pointing-controls
python -B -S -m experiments.pointing.compare_motion --folder runs/pointing-results --pack runs/pointing-controls
python -B -m experiments.pointing.clocks --folder runs/pointing-results --simulate runs/pointing-clocks
python -B -S -m experiments.pointing.clocks --folder runs/pointing-results --pack runs/pointing-clocks
python -B -S -m experiments.pointing.verify_motion --folder runs/pointing-results
~~~

查看 [DAVIS 资料来源及使用条件](../../results/pointing/README.md#annotation-sources)后，可从原标注重新生成输入。已有本地文件可把 `--fetch --cache runs/davis-cache` 换成 `--root DAVIS目录` 或 `--archive 官方ZIP路径`。在线模式只请求两段带哈希校验的数据，共 21,707,331 字节，跳过 JPEG 图像区。最后一条从已提取的标注独立重算发布的各行。原始掩膜、逐次指点和坐标文件请留在本地。

~~~sh
python -m pip install numpy==2.2.6 Pillow==12.0.0
python -B -m experiments.pointing.extract --fetch --cache runs/davis-cache --out runs/tracks
python -B -S -m experiments.pointing.video --input runs/tracks --out runs/davis-results
python -B -S -m experiments.pointing.verify_video --input runs/tracks --out runs/davis-results
python -B -S -m experiments.pointing.verify_video --input runs/tracks --out results/pointing/video
~~~
