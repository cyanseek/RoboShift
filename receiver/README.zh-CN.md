# 收到“已发送”后，去收货台看一眼

[英文说明与接口](README.md) · [实测汇总](results/summary.json) · [逐条记录](results/runs.csv) · [配对证据](results/pairs.csv) · [复跑校验](results/verification.json)

这是自行构造的 MuJoCo 单件收货实验。数字服务始终回复 `{"status":"sent"}`。相同推杆指令下，物件可能滑入验收格，也可能滞留中间格。补送会让传送带固定前移 200 毫米，已经到货的物件也会被送出验收格。

| 策略 | 到货 | 滞留 | 越界 | 补送次数 |
| --- | ---: | ---: | ---: | ---: |
| 不补送 | 24/48 | 24 | 0 | 0 |
| 一律补送 | 24/48 | 0 | 24 | 48 |
| 看 RGB，仅对滞留件补送，再看一次 | 48/48 | 0 | 0 | 24 |

三种策略各自从重置状态启动。8 个布局各测 6 种颜色，24 对初始 RGB 逐像素相同，发件动作和数字回执也一致。每对只改变接触面的滑动摩擦。颜色复用了相同物理条件，这些次数对应固定实验设计。

- [直接到货录像](examples/received/replay.mp4) 中物件停在 205.88 毫米处。
- [滞留后补送录像](examples/rescued/replay.mp4) 中物件先停在 −1.93 毫米，补送后停在 198.07 毫米。
- [盲目补送录像](examples/overrun/replay.mp4) 中已经到货的物件被推至 405.88 毫米，超过验收格。可复核[完整轨迹与接触](examples/overrun/trace.json)。

## 运行

从包含 `receiver/` 的上级目录执行。实测使用 Python 3.10.19、MuJoCo 3.8.1、NumPy 2.2.6 和 Pillow 12.0.0。原生相机需要可用的 OpenGL 渲染环境。

~~~sh
python -m pip install -r receiver/requirements.txt
python -m unittest -v receiver.test_receiver
python -m receiver.audit
python -m receiver.verify
python -m receiver.evaluate --out run/results --examples run/examples
~~~

~~~python
from receiver import Receiver

with Receiver(1, "amber") as dock:
    receipt = dock.release()
    status = dock.inspect()
    if status == "pending":
        dock.recover()
        status = dock.inspect()
    # 以下只供评测端使用
    print(receipt, status, dock.truth())
    dock.save("receiver-replay")
~~~

每次服务创建一个实例，发件和补送各至多一次。上层系统负责控制能否到站观察，只把动作回执和获准读取的观测交给策略。布局编号、Python 对象、`truth()` 及轨迹文件保留在评测端。`inspect()` 只调用 `inspect_rgb(image())`，返回 `received`、`pending` 或 `unknown`。观测不明确时停止，不能算到货。`save` 另跑同一组执行器指令，核对每 20 毫秒的位姿与速度，保存原始 PNG、轨迹和 25 帧/秒录像。优先用支持 libx264 的 FFmpeg 写 MP4，缺少时用 GIF。

## 物理与观测边界

85 克的自由刚体置于带重力的水平传送带上，仿真步长 2 毫秒。伺服推杆伸出 78 毫米后缩回，物件靠接触受力和惯性滑行。发件共 2 秒，补送共 2.6 秒。程序仅控制推杆和传送带，物件位置和速度完全由求解器更新。

验收格中心为 200 毫米，中间格为 0 毫米，两格半宽均为 78 毫米。评价端检查整个物件占地、支撑高度、平动与转动速度。相机为固定俯视的 640 × 256 RGB。识别算法只读像素，按颜色饱和度、面积、形状和相机标定推断位置。遮盖、两个候选、未入格等情况可能返回未知。11 项测试包括不驱动推杆、不启动传送带、替换输入画面、真实几何遮挡和独立轨迹复算。

[另外 32 个难例](results/stress.csv) 使用 0.055 至 0.150 的摩擦系数、70 或 102 克质量。8 件直接到货，11 件补送到货，13 件无法确认，其中 11 件停在有效位置之外，2 件在初次发件时就已越界。实际到货 **19/32**，没有把未到货错报为到货。结果限于固定光照和背景下的仿真，尚未验证真实收货设备、相机噪声或多件混放。

