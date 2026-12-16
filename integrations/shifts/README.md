# Run a local policy for a full shift

[中文](README.zh-CN.md) · [Public brief](../../results/crew/brief.txt) · [Example](example.py)

Your program chooses every command and its arguments, from picking the first kit
to parking and signing off. Each run covers all 16 pending/received combinations
for four orders. One inspection budget covers all four.

Run from a full RoboShift checkout with Python 3.10–3.13. Use new filenames.

```sh
python integrations/shifts/evaluate.py --out four.jsonl -- python integrations/shifts/example.py
python integrations/shifts/evaluate.py --replay four.jsonl
python integrations/shifts/evaluate.py --split permuted --cap 8 --out eight.jsonl -- python integrations/shifts/example.py
python integrations/shifts/test_shifts.py
```

The default `--mode logic` uses the standard library, an in-memory SQLite desk
and symbolic motion. It tests the protocol. For live **simulation**, install
`python -m pip install -r requirements.txt` in your environment and add
`--mode physics` before `--out`. This needs a working MuJoCo renderer and runs
the arm, cart and receiver. Both modes return calibrated inspection labels.
Replay uses the recorded mode and checks exact results on the same stack.

| Example in logic mode, per 16 shifts | Completed | Fully witnessed | Camera reads |
| --- | ---: | ---: | ---: |
| `--cap 2` | 4 | 0 | 32 |
| `--cap 4` (default) | 16 | 1 | 64 |
| `--cap 8` | 16 | 16 | 96 |

The [published Pilot](../../experiments/pilot.py) gives these counts on both
`original` (default) and `permuted`. The second rearranges the shelf layout,
service order, branches, receiver settings and lost acknowledgements. These are
paired conditions. Tests compare every command with the [archived runs](../../results/crew/runs.csv).

## Connect a policy

Replace everything after `--` with an executable and separate arguments.
Each shift gets a fresh process. Read one UTF-8 JSON line from stdin, write
one line such as `{"action":"move S2 A"}` to stdout and flush. Exit with code
zero on EOF. For example, to load your own `Pilot(cap)`, change the import
in a copy of [example.py](example.py).

* Each request contains `instructions`, `cap`, `checks_left` and `obs`.
  Use `obs.orders`, `signed`, `initial`, `slots`, `loaded`, `cart.station`,
  `step`, `remaining` and `last` as described in the public brief.
* After a visit timeout, use `receipts` and check `obs.last.receipts` before
  retrying. Release does not prove arrival. `inspect R1` at the branch returns
  `obs.last.view`. Recovering an already received item overshoots.
* Finish explicitly within 64 commands. Every `inspect` attempt costs a check,
  including rejected ones. The first excess command appears in `blocked`
  with fault `inspection-limit` and never reaches the simulator.
* Limit each reply to 4,096 bytes including the newline and each command to
  80 printable ASCII characters. Stderr is discarded. `--timeout 10` gives
  each reply and exit ten seconds. Invalid replies, missing or extra output,
  timeouts and abnormal exits fail that shift. There are no retries.

## Read the result

The summary separates matching signatures (`desk`), complete shifts (`passed`)
and complete shifts with evidence at signing (`witnessed`). Each log row
records actions and responses in `events`, any `fault`, and the terminal
audit in `score` (null on interruption). A bad exit voids even a successful
audit. Exit codes are 0 for a valid run including task failures, 1 for logged
protocol faults and 2 for input or verification errors.

Replay launches no policy and leaves the log untouched. It recomputes all
16 shifts and checks commands, budgets, scores and hashes. It trusts recorded
transport faults and cannot authenticate the policy or timing.

**Run trusted programs only.** The process inherits local access. The driver
shuffles with seed 20261216 and sends no case key, index, score or hidden
condition. Use only requests, reset external memory between shifts and keep
logs away from the policy. Local isolation is cooperative.
