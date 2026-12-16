# Bring a policy to the handoff tasks

Run a local program against all 128 loan and return cases. Python 3.10+ and the
checked-in `results/handoff` data suffice. This uses the SQLite handoff evaluator
and recorded motion paths, separate from the live workbench and MCP. No API key,
model download or package installation is needed for the examples.

From the RoboShift root, choose new filenames for each run.

```sh
python integrations/agent/evaluate.py --out fresh.jsonl -- python integrations/agent/example.py
python integrations/agent/evaluate.py --out stale.jsonl -- python integrations/agent/example.py assume-success
python integrations/agent/evaluate.py --replay stale.jsonl
python integrations/agent/test_agent.py
```

| Gauge control | Passed | Witnessed | Commands |
| --- | ---: | ---: | ---: |
| Refresh both readings after moving | 128 | 128 | 588 |
| Assume movement succeeded and keep approval | 92 | 80 | 432 |

These reproduce the [existing controls](../../results/handoff/summary.csv).
The tests also compare every case with [the recorded actions](../../results/handoff/rollouts.csv).
For example, in `loan-1-001` the second policy issues `desk look advance close`.
Approval changed to HOLD after the advance, so the log shows `wrong-disposition`.
A witnessed pass requires both readings before every advance and final entry.
Error counts can overlap.

## Connect your program

Replace everything after `--` with an executable and its arguments. The evaluator
launches it directly without a shell. For a vision agent use

```sh
python integrations/agent/evaluate.py --camera rgb --timeout 30 --out vision.jsonl -- python my_agent.py
```

* Read one UTF-8 JSON object per line from stdin. Each request includes
  `workflow`, `instructions`, `camera`, `actions`, `office`, `zone`, `png`,
  `commands` so far, `pulses` used and `remaining` commands. Reads count toward nine.
* `desk` reveals CLEAR or HOLD. `look` reveals LANE or BAY in `zone` on the default
  gauge. In RGB mode decode `png` with `base64.b64decode` for the original PNG bytes.
  Unread and unused fields are null. Each `advance` clears both readings.
* Flush one line such as `{"action":"desk"}` to stdout. The other exact names are
  `look`, `advance`, `close`, `hold_lane` and `hold_bay`. Send diagnostics to stderr.
  Exit cleanly on EOF. See [example.py](example.py) for a standalone gauge client.

Each shift gets a fresh process. Reset any external model context too. The runner
shuffles cases with seed 20261216 and sends no case index, image name, hash,
score or prior shift. Use only the requests. Do not consult files, match images
to the bank, infer order or share state. **Isolation is cooperative.** A local
child inherits host access. Run trusted agents only.

## Inspect a run

The evaluator prints a JSON summary and shows one failed case on stderr if any.
It saves the full case log after the run. A malformed, oversized (over 4096 bytes)
or missing reply, or a timeout, ends the shift with an `invalid` command and a
`fault`. Extra output, a nonzero exit or a late exit also loses the shift. The
default limit is 10 seconds per reply and for exit. There are no retries.
Protocol faults yield a nonzero evaluator exit status. Ordinary task mistakes
are counted in the summary.

Replay checks all 128 cases, commands and scores without launching a policy.
It trusts recorded transport faults and cannot authenticate the agent or timing.
The 128 conditions share paths and are statistically dependent. These examples
serve as regression checks.
