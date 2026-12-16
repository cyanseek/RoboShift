# Two signed orders, three parcels

[12-second replay](https://cyanseek.github.io/RoboShift/field/) · [Tables](../../results/field/) · [Reviewer](../../roboshift/closeout.py) · [Handover kit](KIT.md) · [中文](README.zh-CN.md)

A robot sends a parcel. The station times out. Retrying produces a receipt, the camera confirms the retry arrived, and the desk shows every signature. **Was there a second release?**

## Run the two examples

Use Python 3.10–3.13 at the repository root. The first command uses two local MCP processes and needs only the standard library.

```sh
python -m examples.closeout
python -m pip install -r requirements.txt
python -m examples.closeout --physics
```

Both examples deliberately repeat a request after a timeout. A lost request leaves two receipts for two orders. A lost reply leaves an extra receipt R1. The example stops at the recommendation. In a fresh shift, check the journal **before** retrying. A later check can flag a duplicate but cannot undo one.

| Local use | What the reviewer sees |
| --- | --- |
| `python -m roboshift desk --open` | The workbench shows a summary when the desk is signed. You can read the log and still make your own decision. |
| `python -m roboshift mcp --review` | `shift_review` checks the public command responses and current desk revision without advancing the shift. The default MCP tool list is unchanged. |
| `python -m roboshift mcp --review --raw` | The reviewer sees the token `image` and cannot certify arrival from pixels. The assistant still gets the original camera frames. |

Call `shift_review` after a timeout before retrying, and before `finish`. A result of `ready` means the available records agree. For `read_receipts`, send `{"command":"receipts","revision":19}` to `shift_act`, replacing 19 with the revision in the response. Then call `shift_review` again. For `hold`, inspect `blockers`, `unused` and `unconfirmed`. If the desk changes, refresh before acting. A stale command spends one step.

For another client, call `roboshift.closeout.review(observations)` on the full list of structured responses after steps 1 through the current action. Omit the initial state and stop before termination. An incomplete or inconsistent log invalidates this check. This helper assumes a single trusted, ordered source of action results. An untrusted observation stream or a system with delayed writes needs its own reconciliation protocol.

## Reproduce the simulator comparison

```sh
python -B -S -m experiments.check
python -B -S -m experiments.field.monitor
python -B -E -S -m unittest discover -s tests -p "test_field*.py"
```

The [source archive](../../results/traces.jsonl.gz) contains 528 policy–case entries, including repeats. These cover two layouts and three controlled receiver conditions. They use structured inspection labels. No camera-only GPT or other operator transcripts enter this comparison. The monitor gets only public observations through the action before `finish`. We separately check the archive digest, replay contract and terminal audit. The exercise was designed after seeing the original results. It tests a rule on a fixed archive, with no independent test split.

| Acceptance rule | Cleared | Failed outcome cleared | Completed without evidence cleared | Eligible with evidence held |
| --- | ---: | ---: | ---: | ---: |
| Current codes and revisions signed | 464 | 160 | 89 | 0 |
| Also match distinct, previously visible receipts in time | 464 | 160 | 89 | 0 |
| Also check arrival and recovery evidence at signing | 237 | 22 | 0 | 0 |
| Check the entire shift and hold unresolved timeouts | 203 | 0 | 0 | 12 |
| Read the log once when that is the only issue | 215 | 0 | 0 | 0 |
| Assume gap-free commit IDs instead of querying | 215 | 0 | 0 | 0 |
| Apply the ID shortcut after renaming visible IDs | 237 | 22 | 0 | 0 |

The terminal audit grades **304** completed shifts (`passed`). **215** of these additionally have evidence at signing (`verified`). This distinction matters. The readback rule holds all 89 that passed without full evidence. It changes no physical outcome. “Eligible” in the last column uses the stricter target.

A delivery needs a received observation after the last movement and before signing. A recovery needs an earlier pending observation. The whole-shift rule also checks for unused receipts, inventory, an empty parked cart and collisions. A journal read resolves all previous timeouts only under the simulator’s synchronous write model. Reserve one step for the read and one for finishing. Reads do not replace prior evidence at signing.

With the pinned physics stack, compare fresh trajectories to all 34 archived interventions, or export to a new folder.

```sh
python -B -m experiments.field.monitor --replay
python -B -m experiments.field.monitor --generate runs/new-readbacks
```

The original experiment used Python 3.10.19 on Windows. Exact trajectory comparison can differ across platforms. The [readback archive](../../results/field/reads.jsonl.gz) preserves every earlier step and every physical outcome. Among the 34 new reads, 12 resolve the uncertainty and 22 expose unused receipts. Deduplicating entire archived records leaves 402, with 24 reads, eight cleared and 16 held. Under masked inspection labels the conservative rule clears 40 of the original 528. That check simply hides labels. It does not measure vision performance.

## When to spend one read

Take all 44 shifts of the revision-aware retry operator, 22 tasks in two related layouts. Twenty shifts never time out. For the other 24, the late and early policies each spend **one** extra read. The command sequence and every observation through the first timeout agree within each pair. After the read, the same controller may change its actions.

| Journal policy | Reads | Total actions | Extra branch releases | Extra scans | Completed with evidence | Ready before finish |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Retry | 0 | 752 | 16 | 2 | 28 | 20 |
| Once before closing | 24 | 776 | 16 | 2 | 28 | 28 |
| Once at the first timeout | 24 | 772 | 2 | 0 | 42 | 40 |
| At every timeout | 28 | 778 | 0 | 0 | 44 | 44 |

An earlier read restores 14 shifts and loses none on the stricter terminal criterion. The same seven templates improve in both layouts. The equal budget concerns log reads only. Inspections rise from 66 to 72 and recoveries from two to eight. The two remaining excess releases follow a second timeout on `two-stops`. On `mixed` the second request failed before committing. Both `mixed` shifts pass, but without another read the conservative reviewer cannot clear them. The 20 unaffected shifts were identical in all four conditions.

```sh
python -B -S -m experiments.field.timing
python -B -m experiments.field.timing --replay
```

The first check reconstructs [all four columns of decisions](../../results/field/timing.csv) from 44 original pairs, earlier readbacks and [four new physics records](../../results/field/early.jsonl.gz). The second repeats those four trajectories on the pinned stack. The first-timeout policy reproduces the archived all-timeout commands on the other 40 records, as checked step by step using only each current observation. This is an exploratory comparison on known scenarios, without 44 independent draws.

## What is unknowable?

Group the rows by **all** public commands and observations, including timing and revisions, before finishing. Within each group, a deterministic binary classifier must give the same answer. Its smallest possible number of errors is the smaller class count. Sum these counts, weighting rows as stored.

* For `passed`, 27 of 270 histories have conflicting labels across 148 rows. At least 45 rows must be wrong. No such conflict occurs for `verified` with native IDs.
* Replace receipt names consistently by order of first appearance in each history. This preserves equality and erases the numbering guarantee. Now four of 266 groups have conflicting `verified` labels over 20 rows. At least eight binary errors are unavoidable. The 34 reads were chosen by a simple rule, without a claim of optimality.

The ID shortcut requires every original commit in the shift to use consecutive IDs from R1 in commit order. There must be a journal read or a later known commit covering the last timeout. Even a complete-looking log can be wrong if an earlier write is still pending and commits after the read. With external systems, require a reliable finalization signal or keep the decision open. The reviewer cannot detect an unissued future order change or a sensor that reports the wrong state.

## Two independent checks on public hardware data

These examples motivate distinct acceptance criteria. Neither dataset ran the reviewer. The datasets are counted separately.

* [RoboColosseum-25K, Open Track](https://huggingface.co/datasets/RoboColosseum/RoboColosseum-25K/tree/92ce78c1e34068547a8a7759736671081373316b/open-track). Across three embodiments, 23,996 rows yield 11,378 complete pairs. We check reciprocal opponent IDs, opposite sides, distinct policies and equality of instruction, scene, site, evaluator and preference. The metadata cannot verify identical physical resets. The archive has 2,300 ties and 1,240 unpaired rows. Of 9,078 decisive matched pairs, 1,469 have only the winner complete, one only the other robot complete, 28 both complete and 7,580 neither complete. Thus **1,497/9,078** winners earn full credit. Selecting pairs with at least one completion changes the denominator to **1,498**, with the same numerator. If exactly one robot finishes, the winner finished in **1,469/1,470**. The same evaluation supplies preference and outcome. This calculation offers no independent validation of a detector.
* The released data and the [source paper](https://arxiv.org/abs/2611.02497) have different scopes. We use the pinned data. If each unpaired non-tie represents a different comparison, the unmatched losses leave 481 winner labels unknown, yielding bounds of 1,610 to 2,091 full winners among 10,034 decisive comparisons. Tied and unpaired cells remain in the CSV. The grader’s progress equals 100 exactly when the released success flag is true. Binning on progress is descriptive.
* [Robocurve’s StationeryBench](https://openai.robocurve.org/stationerybench/) has 200 scored trials across five tasks and two policies. For GPT-6 Astra with Inspect Robots, 15 of 100 have the `done` label. Six of these got 100. [Marker trial 8](https://openai.robocurve.org/stationerybench/runs/transcripts/rig-4_51f90935.html) was labeled `give_up` with 100. A label alone does not establish the cause of stopping. MolmoAct2 has 99 `max_steps` and one `operator_end`. The systems differ in interface, limits and sometimes hardware. Human graders knew their identity, and the prompt omits parts of some rubrics. The four linked videos are selected examples.

### Recount

Run the first line offline. To rebuild from the source, save the following four original files under the indicated names in `runs/source`. Keep the decoded HTML bytes unchanged. The optional source check reads only these files with DuckDB and verifies the digests in [recount.py](recount.py).

[franka.parquet](https://huggingface.co/datasets/RoboColosseum/RoboColosseum-25K/resolve/92ce78c1e34068547a8a7759736671081373316b/open-track/franka/meta/robocolosseum/episodes.parquet) · [bimanual-yam.parquet](https://huggingface.co/datasets/RoboColosseum/RoboColosseum-25K/resolve/92ce78c1e34068547a8a7759736671081373316b/open-track/bimanual-yam/meta/robocolosseum/episodes.parquet) · [so101.parquet](https://huggingface.co/datasets/RoboColosseum/RoboColosseum-25K/resolve/92ce78c1e34068547a8a7759736671081373316b/open-track/so101/meta/robocolosseum/episodes.parquet) · [stationery.html](https://openai.robocurve.org/stationerybench/)

```sh
python -B -S -m experiments.field.recount
python -m pip install duckdb
python -B -m experiments.field.recount --source runs/source
```

For a separate prospective test, see the [20 handover cards](lab/cards.en.md) and [rehearsal protocol](lab/protocol.en.md). No hardware trials have been run with these cards.
