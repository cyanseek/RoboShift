# Receiving a physical item after a digital acknowledgment

[中文说明](README.zh-CN.md) · [Measurements](results/summary.json) · [Matched pairs](results/pairs.csv) · [Stress cases](results/stress.csv) · [Reproduction checks](results/verification.json)

One service request launches one colored box in MuJoCo. Every release returns `{"status": "sent"}`. The package may reach the acceptance pocket or stop in the middle. A recovery command advances the same belt one pitch. Blindly advancing a package that already arrived moves it beyond acceptance.

[Direct arrival](examples/received/replay.mp4) · [Observed stall and recovery](examples/rescued/replay.mp4) · [Blind recovery and overrun](examples/overrun/replay.mp4)

| Policy | Delivered | Still pending | Overrun | Belt advances |
| --- | ---: | ---: | ---: | ---: |
| Never advance | 24/48 | 24 | 0 | 0 |
| Always advance | 24/48 | 0 | 24 | 48 |
| Inspect RGB, advance only on `pending`, check again | 48/48 | 0 | 0 | 24 |

Each policy was run separately from reset for eight layouts and six colors. The 24 matched pairs have pixel-identical initial images and the same release program. Within a pair, only sliding friction differs. The measured outcomes diverge after contact. The fixture is deterministic, and repeated colors reuse the same dynamics.

## Use as a module

Run commands from the directory containing the `receiver/` package. The reference run used Python 3.10.19, MuJoCo 3.8.1, NumPy 2.2.6 and Pillow 12.0.0. Rendering requires a working MuJoCo OpenGL context. No external meshes, trained weights or services are used.

~~~sh
python -m pip install -r receiver/requirements.txt
python -m unittest -v receiver.test_receiver
python -m receiver.audit
python -m receiver.verify
~~~

The package exposes a single-item service. The host constructs one receiver per request. An agent can call the release, inspection and belt actions. The host should gate inspection by physical access and keep the layout, Python object, evaluator, logs and raw simulator state private.

~~~python
from receiver import Receiver

def handle(release, inspect, recover):
    receipt = release()
    observed = inspect()
    if observed == "pending":
        recover()
        observed = inspect()
    return receipt, observed

with Receiver(layout=1, kit="amber") as dock:
    receipt, observed = handle(dock.release, dock.inspect, dock.recover)
    print(receipt, observed)
    # Evaluation and recording only, outside the agent interface.
    print(dock.truth())
    dock.save("receiver-replay")
~~~

- `release()` executes one fixed 2.0 s ram program. A second release raises `RuntimeError`.
- `inspect()` calls `inspect_rgb(image())` and returns `received`, `pending` or `unknown`. An unknown observation requires further evidence. The example policy stops without recovery.
- `recover()` is available once after release, regardless of the current position. It executes a 2.6 s belt program. Both actuations return the same fixed receipt.
- `image()` returns an unannotated 640 × 256 RGB `uint8` array. The inspection decision uses a calibrated overhead camera and chroma, area, shape and position tests. It has no kit, layout, body IDs, depth image, segmentation buffer, coordinates or contact inputs. Calling the observation function on a substituted RGB image follows the substituted image.
- `truth()` is for the evaluator. It checks the actual box footprint, belt support and settled velocities. `wrong_bin` flags travel beyond the acceptance edge. `overrun` is an evaluator state and appears as `unknown` to the pixel classifier.
- `save(directory, video=True)` replays the exact actuator programs from reset, verifies positions and velocities every 20 ms, then writes `trace.json`, raw PNGs and an H.264 MP4 if FFmpeg with libx264 is available. A GIF is used otherwise. Set `video=False` for snapshots and a trajectory only. Use a context manager or call `close()` to release the camera.

The service boundary is an API contract. If a separate agent process is used, pass only serialized action replies. The Python object and stored traces contain evaluator-only information.

## Physical assumptions

The 85 g box has a six-degree-of-freedom joint, dimensions 46 × 42 × 34 mm, gravity 9.81 m/s² and a 2 ms solver step. It starts 255 mm before the middle pocket. A force-limited horizontal ram contacts the box, moves 78 mm and retracts. Surface friction determines how far the box slides. Recovery translates the belt 200 mm over two seconds with a smooth quintic position command, then holds for 600 ms. Contact friction moves the box. No pose or velocity is assigned during an episode.

The middle and acceptance regions are centered at 0 and 200 mm with half-width 78 mm. Evaluation checks the full oriented footprint and support height, translational speed below 5 mm/s and angular speed below 0.05 rad/s. An axis-aligned box must therefore stop within 55 mm of a pocket center. The pixel classifier uses a 53 mm tolerance to allow for quantization. The camera sees a single controlled-color item and unobstructed rails. A second candidate, a missing item or sufficient occlusion yields `unknown`.

Nominal layouts cycle modulo eight. Adjacent pairs share lateral position, color and mass. Selection of a layout is host-only. Kit names `red`, `green`, `blue`, `amber`, `purple` and `teal` map to six colors. Other nonempty names deterministically choose a color.

The [32 additional physical conditions](results/stress.csv) vary friction from 0.055 to 0.150 and mass between 70 and 102 g. Eight packages arrived directly and eleven were recovered. The other thirteen observations were unknown, including eleven between valid regions and two beyond the acceptance edge. **19/32 reached the goal** and none of the thirteen invalid arrivals was falsely confirmed. This fixture tests simulated execution and indirect visual evidence. The numbers do not establish performance with real cameras, diverse packaging or hardware.

## Evidence and reproduction

- [model.py](model.py) defines the MJCF and fixed actuator commands. [station.py](station.py) runs the dynamics and evaluator. [vision.py](vision.py) accepts RGB alone.
- [evaluate.py](evaluate.py) separates the action policy from scoring. [runs.csv](results/runs.csv) records the 144 nominal rollouts. [test_receiver.py](test_receiver.py) covers causal controls, occlusion, false retries, replay and image substitution.
- [record.py](record.py) renders physical playback. [audit.py](audit.py) checks the CSVs and archived camera frames. [verify.py](verify.py) repeats the entire comparison and checks exact CSV, PNG and trajectory agreement on the reference environment. Different renderers or versions may produce minor pixel differences.
- To produce a separate local copy, run `python -m receiver.evaluate --out run/results --examples run/examples` from the package parent.

