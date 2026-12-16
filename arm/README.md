# Franka parcel station

A continuous six-cell MuJoCo simulator for dispatch, inspection and returns. Four free packages are moved by the Panda gripper. A fixed overhead RGB camera provides the occupancy map and the pick position. Two optional servo-driven lifts hold outgoing parcels below the work surface while a separate delivery simulator handles the route.

这是仿真工作站。机械臂通过双指接触和摩擦搬运四件包裹，俯视 RGB 相机负责识别和复核。分单、路线、授权与派送结果由调用方管理。交接时由升降托盘在台下实际保管原件，不代表小车完成了真实装卸。

## Quick start

Use Python 3.10 and the versions in [requirements.txt](requirements.txt). Rendering requires a working MuJoCo OpenGL context. All physics is local. No API key is used. Install dependencies in the environment of your choice, then run the commands from the directory containing `arm/`.

```sh
python -m pip install -r arm/requirements.txt
python -m unittest -v arm.test_station
python -m arm.demo --out example
python -m arm.replay example/demo.npz --poses example/poses.json
python -m arm.audit_contacts example/demo.npz
```

```python
from arm.arm_engine import Station

with Station(layout=0, handoff=True) as station:
    image = station.image()
    stock = station.observe(image)
    x, y = station.slot_points()["S1"]
    source = station.slot_at(x, y)
    sent = station.move(source, "A")
    if sent["ok"]:
        ticket = station.checkout("A")
        # The caller owns the route and decides when this item is returned.
        station.checkin("A", ticket)
        returned = station.move("A", "S1")
        print(returned["after"])
    station.save("shift.npz")
```

- `layout` accepts 0 through 23 in permutation order of red, blue, green, yellow, or a tuple containing each colour exactly once. S1 and S2 occupy the far left and middle cells, S3 and S4 the near ones. A and B are the far and near outbound cells.
- `image()` returns a 576 × 768 × 3 uint8 RGB array. Cell labels use the calibrated camera and fixed workstation geometry. Pass `labels=False` for the raw view. `image("wide")` is the spectator camera.
- `observe(rgb=None)` returns a six-entry dictionary. Empty cells have value `None`. Weak evidence yields `"unknown"`. The last `confidence` mapping contains heuristic scores from 0 to 1, not calibrated probabilities. Fixed colour thresholds and camera geometry assume the provided lighting, package dimensions and orientation. No depth, segmentation IDs, object poses or scoring function feed the action planner.
- `slot_points()` returns normalized (x, y) pairs. `slot_at(x, y)` maps a click to a cell or `None`. Origin is top left, x points right, y down. Remove letterboxing before normalizing.
- `move(src, dst)` performs one full transfer and returns `ok, reason, before, after, src, dst, sim_seconds, wall_seconds, bilateral_samples, start_tick, end_tick`. Uncertain observations, invalid slots, empty origins and occupied destinations cause no motion. Failed RGB verification leaves the actual physical state intact. A successful RGB check means the visible inventory matches the intended move. Use independent contact auditing when reporting grasp success.
- `truth()` is for scoring only. It compares package centres with cell boundaries and work-surface height. Do not expose it, layout, internal model data or saved state to an agent. The intended agent interface consists of the RGB view, public click calibration and action responses.
- `checkout("A")` lowers a loaded platform by 13 cm and slides a cover over its opening. The cover accepts another package. The returned ticket is a one-use, station-local reference. Each dock holds one outgoing item. `checkin("A", ticket)` requires the original dock to be empty and raises the original tray. Wrong, used or busy-dock requests raise `ValueError`. These references are not a security mechanism. With handoff disabled, use an application-level reservation on A or B throughout delivery.
- Use `close()` or a context manager to release the renderer. Use one station per sequential episode. Start a new instance for an independent layout. No per-move reset is performed.

## Physical evidence and replay

The only joint set during initialization is the robot configuration, including its fingers. Package free joints evolve through the physics engine. The controller solves inverse kinematics in a separate data buffer and drives joint servos with smooth Cartesian setpoints. The only equality constraint is the original finger coupling. The gripper does not attach items. The optional elevator and cover are actuated slide joints. Tray motion and gripper transport are scored separately.

The compressed NPZ stores controls, joint states and package poses every 20 ms, contact bits, phases, layout, model options, times and action boundaries. The first 7 qpos entries are arm angles, the next 2 are finger displacements, followed by 4 groups of xyz and quaternion wxyz for packages in initial slot order. Optional tray coordinates follow. Contact bits 1, 2 and 4 mean left finger, right finger and another robot link. Each control sample records the last physics contact evaluation within the interval. The independent auditor checks every 2 ms step, including brief contacts. For each accepted transfer it requires both fingers to exert more than 0.05 N each on the intended package while its centre is above 10 cm and checks for contact with other packages.

Replay re-integrates the control stream and compares every recorded physical sample. The JSON export uses metres, wxyz rotations, actual body transforms and a fixed camera-independent coordinate system. The array columns, body order and sampling frequency are in the JSON header. A tick is 20 ms. Default export stride 2 produces 25 Hz. Use `--stride 1` for all 50 Hz samples. Reproduction is verified on the specified runtime. Different MuJoCo builds or platforms may diverge.

```sh
python -m arm.verify_arm
python -m arm.verify_docks
python -m arm.soak
python -m arm.audit_contacts evidence/routes.npz evidence/jammed.npz evidence/docks/cycle.npz evidence/long.npz
```

The exhaustive direction test covers 30 directed cell pairs in one 32-transfer episode and restores the initial arrangement. The jam test keeps the actual jaw command open and expects verification failure. The dock test exercises two loaded lifts, a temporary item on a closed cover and rejected returns. The longer engineering test checks the 24 initial colour permutations and runs a single 96-transfer sequence. These are deterministic scenario checks, not independent robot trials or estimates of task success in the field.

## Optional high-detail recording

The compact runtime draws collision geometry. Downloading the optional 55 original visual meshes uses 34,094,110 bytes. See [third-party attribution and terms](THIRD_PARTY.md) before fetching. Video export requires a separate FFmpeg executable with an H.264 encoder. Supply `--ffmpeg` if it is outside PATH.

```sh
python -m arm.fetch_detail
python -m arm.verify_docks --detail
python -m arm.replay evidence/docks/cycle.npz --movie evidence/docks/cycle.mp4 --poses evidence/docks/poses.json
```

Keep the [Panda license](panda/LICENSE), [attribution](THIRD_PARTY.md), [original documentation](panda/README.md) and [source manifest](panda/manifest.json) with the bundled model. The runtime package contains no separate Python runtime or encoder.
