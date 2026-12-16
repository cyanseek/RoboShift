# Courier · Indoor delivery in MuJoCo

[简体中文](README.zh-CN.md)

Send a two-wheel courier from `dock` to `East`. It detects an unexpected barrier, brakes, turns back and reaches the station through the middle aisle. Replay the actual range measurements and odometry offline.

## Run

Use Python 3.10 or later from the directory **containing** `mobile/`. The simulator and the overview run on the CPU without a display or an API key.

```sh
python -m pip install -r mobile/requirements.txt
python -m mobile.demo --output detour
python -m mobile.demo --output baseline --no-replan
python -m mobile.demo --output clear --layout 0
python -m mobile.verify --output checks
```

Open `detour/replay.html` directly. Select an event to inspect the route, enable the 36 range beams, or change playback speed. The same directory contains `trajectory.json` and still frames. Each command writes to its output directory. Use fresh directories to preserve earlier runs.

To record a round trip, run `python -m mobile.demo --goals East West dock --output trip --video`. Video requires FFmpeg with libx264, optionally specified with `--ffmpeg PATH`. The silent MP4 samples the latest recorded pose at 10 fps with a one-second final hold. Simulation time is independent of wall time.

## Connect a controller

```python
from mobile.courier import Courier

car = Courier(layout=1)
before = car.observe()
result = car.drive("East")
if result["ok"] and result["station"] == "East":
    print("At East", result["segment_time_s"])
    car.drive("dock")
rgb = car.image()
replay = car.save("roundtrip")
score = car.truth()  # offline evaluation only
```

- `drive(goal, on_frame=None, *, replan=True)` runs one synchronous leg to `dock`, `East` or `West`. It returns the observation plus `ok`, `reason` and incremental `segment_steps`, `segment_time_s`, `segment_distance_m`, `segment_collisions` and `segment_reroutes`. Station names are case sensitive. Loading, unloading, delivery confirmation and order state belong to the caller.
- `observe()` returns JSON-ready odometry `pose=[x_m,y_m,yaw_rad]`, wheel angles, 36 clipped ranges, an estimated station or null in transit, goal, phase, fault, route, detected blocked edges, cumulative physics steps, seconds, metres, fixed-obstacle contact episodes and a reroute log. Angle zero points east. Positive angles and range indices progress counterclockwise, starting at the vehicle's front. A value of 2.2 m includes out-of-range readings.
- `on_frame(car)` runs every 0.1 simulated seconds and at transitions. Call `car.image()` for a 960 × 540 RGB uint8 overview. Use `car.stop()` to request braking. After the call returns, a new goal can be submitted. Do not call `drive` recursively. Callbacks can share timestamps. `car.trajectory` keeps the last state per timestamp, while `car.events` retains all transitions.
- Failed legs report `route_blocked`, `no_route`, `stopped`, `collision`, `timeout` or `outside_station`. Each instance remembers blocked edges across legs, including when `replan=False` stops the current leg. Compare policies using separate fresh instances.
- `truth()` exposes simulator pose, station errors, endpoint speed, physical path length and hidden barriers for scoring. The observer image, replay, layout and truth contain information outside the local scan. Keep them out of the navigation policy.

## What moves the robot

A free rigid body carries two driven wheels and two low-friction support spheres. MuJoCo integrates at 200 Hz. A 50 Hz controller commands torque-limited wheel velocity actuators. The controller integrates ideal local velocity and orientation sensors from a known starting pose. It plans shortest paths on a known aisle graph with a 0.05 m cost per edge touching the central junction. It discovers temporary barriers from the simulated front scan, brakes, excludes that edge, then physically returns to the preceding junction. No move assigns body position or velocity. The controller accepts stations within 9 cm. The verification suite requires endpoint error below 3 cm.

| Layout | Physical barrier |
| --- | --- |
| 0 | None |
| 1 | East side of the dock |
| 2 | West side of the dock |
| 3 | Both sides |
| 4 | Both sides and the central aisle |

## Checked example

| Fresh trip from dock to East | Outcome | Simulated time | Travel | Contacts |
| --- | --- | ---: | ---: | ---: |
| Clear | Arrived | 10.90 s | 8.115 m | 0 |
| East barrier, replanning disabled | Stopped short | 2.50 s | 1.933 m | 0 |
| East barrier, replanning enabled | Arrived | 20.42 s | 11.972 m | 0 |

Both blocked runs first detected the barrier at 1.70 s and braked to the same point within 1 mm. The continuous cycle `dock → East → West → dock → West → East → dock` visited every directed station pair on layouts 0 and 1. All 12 legs arrived, with 2.08 cm maximum endpoint error rounded up and no obstacle contacts. A separate reverse trip first approached the gate from East.

The 28 checks include intentional stops, two zero-distance requests, a changed destination and a fully blocked layout. This deterministic fixture uses protocol seed 20261216 with no random draws. Tested with Python 3.10.19, MuJoCo 3.8.1, NumPy 2.2.6 and Pillow 12.0.0. The CPU overview projects the recorded pose onto an illustrated warehouse and rounds the display heading to 5°. Physics and scoring use continuous poses. The fixture assumes a known map, static barriers and ideal sensors. It does not evaluate real hardware, learned navigation, camera perception or payload dynamics.
