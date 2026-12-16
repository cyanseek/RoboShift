# Courier · MuJoCo 室内配送车

[English](README.md)

从 `dock` 发车去 `East`。车辆在前方发现临时路障，刹停、掉头，经中央通道抵达终点。离线回放可以逐次查看仿真测距值和里程计轨迹。

## 快速运行

使用 Python 3.10 或更高版本，在**包含** `mobile/` 的上级目录中运行。仿真和俯视画面均使用 CPU，无需显示器或 API 密钥。

```sh
python -m pip install -r mobile/requirements.txt
python -m mobile.demo --output detour
python -m mobile.demo --output baseline --no-replan
python -m mobile.demo --output clear --layout 0
python -m mobile.verify --output checks
```

直接打开 `detour/replay.html`，点击事件查看路线变化，勾选显示 36 束测距，或调整播放速度。同一目录保存 `trajectory.json` 和关键帧图片。每次运行都会写入指定目录，保留旧结果时请使用新目录。

运行 `python -m mobile.demo --goals East West dock --output trip --video` 录制往返视频。生成视频需要支持 libx264 的 FFmpeg，可用 `--ffmpeg PATH` 指定位置。无声 MP4 每秒使用 10 帧已记录的最近位姿，片尾保留约一秒到站画面。所有用时均为仿真时间。

## 接入上层平台

```python
from mobile.courier import Courier

car = Courier(layout=1)
before = car.observe()
result = car.drive("East")
if result["ok"] and result["station"] == "East":
    print("已到 East", result["segment_time_s"])
    car.drive("dock")
rgb = car.image()
replay = car.save("roundtrip")
score = car.truth()  # 仅用于离线评分
```

- `drive(goal, on_frame=None, *, replan=True)` 同步行驶一段，目标为 `dock`、`East` 或 `West`，区分大小写。返回观测字段、`ok`、`reason`，以及本段的 `segment_steps`、`segment_time_s`、`segment_distance_m`、`segment_collisions`、`segment_reroutes`。装卸、签收和订单状态由上层处理。
- `observe()` 返回可直接写入 JSON 的数据，包含里程计 `pose=[x_m,y_m,yaw_rad]`、轮角、36 束限程测距、估计站点、目标、阶段、故障、路线、已发现的受阻边、累计物理步数、秒数、米数、固定物体碰撞次数和改道日志。在途站点为 null。朝东为零角，逆时针为正，测距从车头起按逆时针排列。2.2 米读数包含超出量程的情形。
- `on_frame(car)` 每 0.1 仿真秒及状态变化时调用。用 `car.image()` 获取 960 × 540 的 RGB uint8 俯视图。调用 `car.stop()` 请求制动，当前行驶函数返回后再指定新目标。禁止在回调中递归调用 `drive`。同一时间可能有多次回调，`car.trajectory` 保存每个时间点的最后状态，`car.events` 保留所有事件。
- 未完成的行程会报告 `route_blocked`、`no_route`、`stopped`、`collision`、`timeout` 或 `outside_station`。同一实例会记住已发现的受阻边，关闭本次改道也会保留这条记录。进行策略对照时请各自新建实例。
- `truth()` 提供仿真器位姿、站点误差、末速度、物理路程和隐藏路障，仅供离线评分。俯视图、回放、布局编号和真值会暴露局部传感器看不到的场景信息，导航决策应排除这些输入。

## 车辆如何移动

自由刚体底盘由两个驱动轮和两枚低摩擦支撑球承载。MuJoCo 以 200 Hz 积分，控制器以 50 Hz 下发限力矩的车轮目标转速。控制器从已知初始位姿出发，用理想化的车体速度和朝向传感器积分定位。路线规划在已知通道图上求最短路径，与中央路口相连的每条边附加 0.05 米代价。当模拟前向测距发现临时路障，车辆先制动，排除该边，再实际驶回上一个路口。移动过程中不直接设置车体位置或速度。站点判定半径为 9 厘米，验证脚本要求最终误差小于 3 厘米。

| 布局 | 路障 |
| --- | --- |
| 0 | 全部畅通 |
| 1 | 出货口东侧 |
| 2 | 出货口西侧 |
| 3 | 出货口两侧 |
| 4 | 出货口两侧及中央通道 |

## 已验证的示例

| 新建车辆从 dock 去 East | 结果 | 仿真时间 | 行驶距离 | 碰撞 |
| --- | --- | ---: | ---: | ---: |
| 道路畅通 | 到达 | 10.90 秒 | 8.115 米 | 0 |
| 东侧受阻，关闭改道 | 提前刹停 | 2.50 秒 | 1.933 米 | 0 |
| 东侧受阻，开启改道 | 到达 | 20.42 秒 | 11.972 米 | 0 |

两次受阻试验均在 1.70 秒首次发现路障，刹停位置相差小于 1 毫米。在布局 0 和 1 下均连续行驶 `dock → East → West → dock → West → East → dock`，覆盖三个站点之间的全部双向路线。12 段全部到站，最大停靠误差按上界取整为 2.08 厘米，零碰撞。另一次从 East 返回的试验在反方向首次遇到路障。

28 次行程检查包括主动刹停、两次原地请求、改换目标和所有出口受阻。此确定性场景使用协议种子 20261216，无随机采样。实测环境为 Python 3.10.19、MuJoCo 3.8.1、NumPy 2.2.6 和 Pillow 12.0.0。CPU 俯视渲染将已记录的位姿投影到示意仓库，显示方向按 5° 取整，物理计算与评分使用连续位姿。场景假设地图已知、障碍静止、传感器理想，未验证真实硬件、学习式导航、相机感知或货物动力学。
