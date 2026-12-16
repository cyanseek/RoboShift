<div align="center">

# RoboShift

**The robot says “sent”. Did the parcel arrive?**

One AI agent runs a work queue, a robot arm and a courier. Check every signature against the receiving camera.

[**Watch now**](https://cyanseek.github.io/RoboShift/) · [Download the lab](https://cyanseek.github.io/RoboShift/downloads/RoboShift-lab.zip) · [128 takeovers](https://cyanseek.github.io/RoboShift/#operator) · [Paper](https://cyanseek.github.io/RoboShift/RoboShift.pdf) · [中文](README.zh-CN.md)

[![An order changes destination, the station times out and a second camera check confirms delivery](docs/media/roboshift-en.gif)](https://cyanseek.github.io/RoboShift/media/roboshift-en.mp4)

[22-second replay](https://cyanseek.github.io/RoboShift/media/roboshift-en.mp4) · [Two agents, same receipt](https://cyanseek.github.io/RoboShift/media/twins-en.mp4) · [Point and speak on Windows](https://cyanseek.github.io/RoboShift/media/voice-en.mp4)

</div>

A station times out. Retrying can send a second parcel. Reading the journal confirms what left the station. Only the receiving camera can show that the first parcel stopped short.

In [22 simulated shifts](results/work/runs.csv), a controller that checks only the software signs every order and completes **17 of 22** shifts. A controller that checks the receiver and advances only stalled parcels completes **22 of 22**. These are scripted policies on designed cases. The films replay recorded actions in MuJoCo.

## Try one shift

On Windows, download the [workbench ZIP](https://cyanseek.github.io/RoboShift/downloads/RoboShift-lab.zip), extract it and double-click **RoboShift.cmd**. It checks Python 3.10–3.13 and asks before installing packages in a local environment. Or run from the project root in a virtual environment.

```sh
python -m pip install -r requirements.txt
python -m roboshift desk --open --lang en
```

Choose **One step** or start the controller. Change an order while the courier is out. The local workbench lets you take over, inspect a station and review the result. No model weights, API key or hardware required.

**Point and speak.** On Windows with the appropriate desktop language pack, start `python -m roboshift desk --windows-voice --open --lang zh`. Select a kit and try the built-in Mandarin audio. [OpenSkydive for Windows](https://github.com/cyanseek/OpenSkydive-Windows) supplies the local speech code. Speech produces a draft. The [Windows option](integrations/windows_voice/README.md) stays local. Ordinary browser speech may use an online service.

## Compare two actual camera calls

Two independent GPT-6.3 Astra sessions received the same first five observations. Here is the sixth response in each session. Tap an image to see the original PNG.

| A · Already in the bay | B · One step short |
| --- | --- |
| [![Item in the mint zone](results/operators/north/frame-06.png)](results/operators/north/frame-06.png) | [![Item in the tan zone](results/operators/south/frame-06.png)](results/operators/south/frame-06.png) |
| [Advance orders 2 and 3](results/operators/north/shift.json) | [Advance orders 1 and 4](results/operators/south/shift.json) |

Each completed four orders in 43 commands. Only a requested receiver inspection returned a raw image. Other sensors were structured. These two cooperative sessions illustrate a test, with no claim about a model's overall success rate.

## Four orders, six parcels

In [one shift](https://cyanseek.github.io/RoboShift/#evidence), the first visit timed out. Qwen2.5-VL-7B sent another parcel. It did the same on the second order. It finished with four signatures and six parcels.

With four inspections available per shift, the model signed all 16 shifts and completed **0 of 16**. A program written from the public brief completed **16 of 16**, with full documentation in just **1 of 16**. The model chose commands from a menu with calibrated text readings. The program used structured observations. [See the commands](results/crew/runs.csv) or [check the data](experiments/README.md).

## Connect an agent

RoboShift is a robot use agent (RUA) benchmark for computer use and package delivery in simulation. Your agent operates a work order queue, a robot arm and a mobile robot, then checks whether the shipment arrived.

| Task | Entry point |
| --- | --- |
| Operate a shift through MCP | `python -m roboshift mcp --raw` over stdio. Use `shift_observe`, then `shift_act` with the current revision. [Python example](examples/mcp_operator.py) |
| Run the 128 takeover cases | [Bring a JSON Lines policy](integrations/agent/README.md). It receives a calibrated gauge or anonymous PNGs. |
| Inspect a fleet record | [Open-RMF example](integrations/rmf/README.md). Distinguish pickup from delivery in a published task snapshot. |
| Reproduce a shift | `python -m roboshift run --task second-shift --out runs/check.json` then `python -m roboshift replay runs/check.json` |
| Run without dependencies | `python -m roboshift handoff --case 11 --auto` uses measured motion paths and a SQLite office. |

## What counts as success?

* **Signed** checks the number and current versions of entries on the desk.
* **Completed** also checks deliveries, duplicates, custody, inventory, changes and parking.
* **Witnessed** requires the right evidence before the signature. A complete record cannot establish how a model reasoned.

With four independent deliveries, two camera checks per shift can cover at most **4 of 16** physical assignments. Two checks *on average* can cover **6 of 16** for a deterministic policy. [Read the calculation](experiments/BUDGET.md) or check the public records with `python -m experiments.check`.

The [arm](arm/README.md), [courier](mobile/README.md) and [receiver](receiver/README.md) are separate MuJoCo simulations with software handoffs. The courier borrows a reusable kit, dispenses a sample at the branch and returns the kit. This is an independent computer-use and robot-use agent (RUA) benchmark. No live robot or official Skydive service is connected.

[MIT](LICENSE) · [Third-party licenses](THIRD_PARTY.md) · [Citation](CITATION.cff)
