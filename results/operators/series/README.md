# Which deliveries did the assistant actually check?

[Inspect the original frames in your browser](https://cyanseek.github.io/RoboShift/camera/) · [中文](https://cyanseek.github.io/RoboShift/zh/camera/) · [All 48 runs](runs.csv)

On shift 1, order 4 was signed in all three sessions. The first operator never saw the parcel and left it in the lane. The second saw it, advanced it and signed without looking again. The third checked again and saw it arrive.

| Maximum views per shift | Signed shifts | All four delivered | All four documented | Parcels delivered | Views used | Commands |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2 | 16 | 4 | 0 | 48/64 | 32 | 640 |
| 4 | 16 | 16 | 1 | 64/64 | 64 | 688 |
| 8 | 16 | 16 | 16 | 64/64 | 96 | 720 |

## What was recorded?

Three new GPT-6.3 Astra product conversations operated the same 16 simulated shifts in the same shuffled order (seed 20261216). One conversation per cap, in the order 4, 2 and 8. The operator had the [shared instructions](../../../experiments/active.py), public work orders and telemetry. It could issue a batch of literal commands with the [relay](../../../examples/relay.py). Every camera check stopped the batch and returned an unlabeled receiver PNG. After viewing it the assistant had to choose its next commands. The desk required a current revision and counted each simulator command separately. Exceeding the cap would return a refusal without a view. There were no refusals or excess releases. Each shift had a 64-command limit.

A delivery requires more than a receipt. The sample must be in its receiving bay. A fully documented shift also needs a checked release, evidence of a stalled item before a recovery, and an image confirming arrival after the last motion and before signing. The labels on the website and in the evaluator record are retrospective. Raw images, in chronological order, are indexed by step and SHA-256 in [runs.csv](runs.csv). The [archive](sessions.jsonl.gz) includes the evaluation records. Identical pixels share one of [12 image files](images/).

Each conversation used one attempt per shift. It received no case ID or terminal score. The simulator reset at shift boundaries. The conversation continued, so the operator could adapt. The public tasks and local cooperative setup do not establish isolation. A product name identifies the session label, without a pinned backend, independent random samples or an estimate of population accuracy. These records cannot separate camera allowance from session variation.

## Verify

Run at the root of a full checkout. The first command uses only Python 3.10–3.13. The second needs the original renderer stack and pinned dependencies. It repeats simulator commands and checks every response and PNG byte against the archive. It makes no model calls.

```sh
python -S -m experiments.active_scores
python -m experiments.active_scores --replay
```

## Try a new session

Install the project dependencies in a virtual environment. In a new private directory such as `runs/client` put copies of [interact.py](../../../interact.py) and [relay.py](../../../examples/relay.py). Keep the operator separate from the evaluator and its output. In a first terminal at the project root run

```sh
python -m experiments.active --cap 4 --out runs/session --access runs/client/access.json
```

In a second terminal inside the client directory run `python relay.py brief`. Read the instructions and the current order, then send commands, for example `python relay.py "move S2 A" "load A"` **only if** those commands fit the current state. Use `python relay.py state` to inspect the latest public reply and `python relay.py next` after each completed shift. View the PNG when requested. Use fresh directories to run at cap 2 or 8. The access file is local to this session. Keep it private and out of research artifacts. For a process-based calibrated adapter see [full-shift evaluation](../../../integrations/shifts/).
