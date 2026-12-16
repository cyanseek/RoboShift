<div align="center">

# RoboShift

**The robot says “sent”. Did the parcel arrive?**

A robot delivery simulator and benchmark for computer use and robot use agents. One assistant handles desktop work orders, a robot arm and a courier in the same shift. Check every signature against the receiving camera.

[**Watch now**](https://cyanseek.github.io/RoboShift/) · [Download the lab](https://cyanseek.github.io/RoboShift/downloads/RoboShift-lab.zip) · [128 takeovers](https://cyanseek.github.io/RoboShift/#operator) · [Paper](https://cyanseek.github.io/RoboShift/RoboShift.pdf) · [中文](README.zh-CN.md)

[![An order changes destination, the station times out and a second camera check confirms delivery](docs/media/roboshift-en.gif)](https://cyanseek.github.io/RoboShift/watch/shift/)

[Two orders, three parcels](https://cyanseek.github.io/RoboShift/field/) · [22-second replay](https://cyanseek.github.io/RoboShift/watch/shift/) · [Two agents, same receipt](https://cyanseek.github.io/RoboShift/watch/camera/) · [Point and speak on Windows](https://cyanseek.github.io/RoboShift/watch/voice/)

[48 shifts with GPT](https://cyanseek.github.io/RoboShift/camera/) · [Qwen on matched pairs](https://cyanseek.github.io/RoboShift/pairs/) · [Proof of delivery](https://cyanseek.github.io/RoboShift/budget/) · [Watch a push fail late](https://cyanseek.github.io/RoboShift/pointing/) · [Bring your own agent](integrations/shifts/)

</div>

**A tool call times out. Should the agent retry?** If the station sent the parcel and lost the reply, a retry can send a second one. The journal shows what left the station. The receiving camera shows whether it arrived.

In [22 simulated shifts](results/work/runs.csv), a controller that checks only the software signs every order and completes **17 of 22** shifts. A controller that checks the receiver and advances only stalled parcels completes **22 of 22**. These are scripted policies on designed cases. The films replay recorded actions in MuJoCo.

## Try one shift

On Windows, download the [workbench ZIP](https://cyanseek.github.io/RoboShift/downloads/RoboShift-lab.zip), extract it and double-click **RoboShift.cmd**. It checks Python 3.10–3.13 and asks before installing packages in a local environment. Or run from the project root in a virtual environment.

```sh
python -m pip install -r requirements.txt
python -m roboshift desk --open --lang en
```

Choose **One step** or start the controller. Change an order while the courier is out. The local workbench lets you take over, inspect a station and review the result. No model weights, API key or hardware required.

**Point and speak.** On Windows with the appropriate desktop language pack, start `python -m roboshift desk --windows-voice --open --lang zh`. Select a kit and try the built-in Mandarin audio. [OpenSkydive for Windows](https://github.com/cyanseek/OpenSkydive-Windows) supplies the local speech code. Speech produces a draft. The [Windows option](integrations/windows_voice/README.md) stays local. Ordinary browser speech may use an online service.

## Two orders, three parcels

[Watch both timeouts in 12 seconds](https://cyanseek.github.io/RoboShift/field/) · [Compare query timing](https://cyanseek.github.io/RoboShift/field/#timing) · [Reproduce the results](experiments/field/)

A station can lose a request or just its reply. In 22 tasks across two layouts, a scripted agent finished **28 of 44** shifts with evidence when it checked the log at closeout. Checking at the first timeout brought that to **42 of 44**. Both policies used 24 log reads. The earlier check changed the next actions and cut duplicate releases from 16 to two. The same seven tasks improved in both layouts.

Run both cases with standard Python. The first command starts two local MCP sessions. Both show two signed orders. Look for `ready` in one and `hold` with an extra receipt in the other.

To test your own agent, use the second command to start the MCP server with the `shift_review` tool. Call it after a timeout before you retry and again before you finish. If it returns `read_receipts`, call `shift_act` with `command="receipts"` and the returned revision. Ask for a review again. In raw mode the reviewer cannot confirm arrival from pixels. [Connect an LLM](integrations/shifts/)

```sh
python -m examples.closeout
python -m roboshift mcp --review --mode logic
```

[Four original recordings](https://cyanseek.github.io/RoboShift/field/#clips) and [RoboColosseum pair counts](https://cyanseek.github.io/RoboShift/field/#pairs) from other labs show why a stop label, a preference and a full score can disagree. The [20 handover cards](experiments/field/KIT.md) are ready for a separate hardware study.

## Compare two actual camera calls

Two independent GPT-6.3 Astra sessions received the same first five observations. Here is the sixth response in each session. Tap an image to see the original PNG.

| A · Already in the bay | B · One step short |
| --- | --- |
| [![Item in the mint zone](results/operators/north/frame-06.png)](results/operators/north/frame-06.png) | [![Item in the tan zone](results/operators/south/frame-06.png)](results/operators/south/frame-06.png) |
| [Advance orders 2 and 3](results/operators/north/shift.json) | [Advance orders 1 and 4](results/operators/south/shift.json) |

Each completed four orders in 43 commands. Only a requested receiver inspection returned a raw image. Other sensors were structured. These two cooperative sessions illustrate a test, with no claim about a model's overall success rate.

**How many views does a signature need?** Three new GPT‑6.3 Astra sessions each handled 16 shifts of four orders. The session with four views per shift delivered all 64 parcels but fully documented one shift. The session with a cap of eight used six views on average and documented all 16 shifts. There was one conversation per cap, so session differences could matter. [See all 48 shifts](https://cyanseek.github.io/RoboShift/camera/) · [Protocol](results/operators/series/)

## Can the courier skip the return trip?

Four parcels, two stations, five camera views per shift on average. In 16 simulated shifts, the courier can deliver everything and document **10 shifts without driving back**. For an eleventh it needs six extra trips if the destinations alternate, or twelve if it visits one site twice before the other. Signing requires the courier to be on site.

[Compare all five schedules](https://cyanseek.github.io/RoboShift/budget/) · [Calculate the camera cost](https://cyanseek.github.io/RoboShift/budget/#calculator) · [Commands and distances](results/routing/)

## Four orders, six parcels

In [one shift](https://cyanseek.github.io/RoboShift/#evidence), the first visit timed out. Qwen2.5-VL-7B sent another parcel. It did the same on the second order. It finished with four signatures and six parcels.

With four inspections available per shift, the model signed all 16 shifts and completed **0 of 16**. A program written from the public brief completed **16 of 16**, with full documentation in just **1 of 16**. The model chose commands from a menu with calibrated text readings. The program used structured observations. [See the commands](results/crew/runs.csv) or [check the data](experiments/README.md).

Forcing a journal check on timeout cut duplicates from 32 to zero. The model then completed just **one** shift. [Inspect the controls](results/isolated/).

## Move the parcel. Does the decision change?

In a separate takeover test, Qwen2.5-VL-7B got 64 of 128 initial RGB decisions right. A rule that only reads approval reproduced all 128 choices. In 64 pairs where the location changed and a different action was required, the model never switched. There were 16 distinct input pairs. [See the images side by side](https://cyanseek.github.io/RoboShift/pairs/) · [Audit 5,880 decisions](experiments/EVIDENCE.md) · [What happens at the boundary?](experiments/BORDER.md)

## What if the judge stops watching too soon?

[**Watch both pushes for 13 seconds**](https://cyanseek.github.io/RoboShift/pointing/) · [Compare seven controllers](https://cyanseek.github.io/RoboShift/pointing/#clock) · [Code and records](experiments/pointing/)

In a separate MuJoCo test, the robot must advance one puck without disturbing either neighbor. A controller that waits 100 ms passes 2,890 of 3,024 conditions at 850 ms. Keep watching for 200 ms and **470 of those passes fail**. Count 200 ms from each controller’s first target contact and waiting trails a straight push by 32 cases. The same scenes recur across timing conditions.

On [30 DAVIS sequences](https://cyanseek.github.io/RoboShift/pointing/#video), tracking from the frame a person would see fixes 143 selections and breaks 31 against tracking from gesture time. These are scripted pointers on video annotations. Neither tracker loses a single target on the main simulated grid.

## Connect an agent

Test robot use agents (RUA) on computer use, arm manipulation and mobile robot navigation in MuJoCo. Your agent reads a work order, handles package delivery and checks for proof of delivery before signing.

| Task | Entry point |
| --- | --- |
| Operate a shift through MCP | `python -m roboshift mcp --raw` over stdio. Use `shift_observe`, then `shift_act` with the current revision. [Python example](examples/mcp_operator.py) |
| Control 16 full shifts | [Evaluate a JSON Lines agent](integrations/shifts/). Select every command in logic mode or MuJoCo physics. |
| Guide an agent | [RoboShift skill](skills/roboshift/SKILL.md) for running, checking and reporting a shift. |
| Run the 128 takeover cases | [Bring a JSON Lines policy](integrations/agent/README.md). It receives a calibrated gauge or anonymous PNGs. |
| Inspect a fleet record | [Open-RMF example](integrations/rmf/README.md). Distinguish pickup from delivery in a published task snapshot. |
| Reproduce a shift | `python -m roboshift run --task second-shift --out runs/check.json` then `python -m roboshift replay runs/check.json` |
| Run without dependencies | `python -m roboshift handoff --case 11 --auto` uses measured motion paths and a SQLite office. |

## What runs in the warehouse simulation?

The benchmark links a desktop work queue to an embodied agent task. A single agent handles warehouse work orders, arm manipulation, mobile robot delivery and receiving. Its actions update a SQLite ledger. The same evaluator checks the delivered parcel and the signed order. Agents use structured commands, with camera checks available during the shift. For a mobile manipulation benchmark that needs one continuous body, note that the arm and courier here are separate simulations. The desk passes custody in software.

## What counts as success?

* **Signed** checks the number and current versions of entries on the desk.
* **Completed** also checks deliveries, duplicates, custody, inventory, changes and parking.
* **Witnessed** requires the right evidence before the signature. A complete record cannot establish how a model reasoned.

With four independent deliveries, two camera checks per shift can cover at most **4 of 16** physical assignments. Two checks *on average* can cover **6 of 16** for a deterministic policy. [Read the calculation](experiments/BUDGET.md) or check the public records with `python -m experiments.check`.

The [arm](arm/README.md), [courier](mobile/README.md) and [receiver](receiver/README.md) are separate MuJoCo simulations with software handoffs. The courier borrows a reusable kit, dispenses a sample at the branch and returns the kit. This is an independent computer-use and robot-use agent (RUA) benchmark. No live robot or official Skydive service is connected.

[MIT](LICENSE) · [Third-party licenses](THIRD_PARTY.md) · [Citation](CITATION.cff)
