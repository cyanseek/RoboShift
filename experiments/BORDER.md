# What if the package is in neither zone?

All three controllers completed **304 of 512 simulated handoffs** with fresh evidence. On the remaining 208 jobs, guessing the location caused 104 false approvals under one rule and 97 new overruns under another. Referring the jobs avoided both outcomes but left all 208 open.

| Rule for `UNKNOWN` | Jobs with a wrong location entered | Jobs pushed from outside the lane | New overruns | Referred without error | Referred after error |
| --- | ---: | ---: | ---: | ---: | ---: |
| Assume bay | 208 | 0 | 0 | 0 | 0 |
| Assume lane | 78 | 156 | 97 | 0 | 130 |
| Refer immediately | 0 | 0 | 0 | 208 | 0 |

In the first row 104 wrong entries were `close`, clearing a job before the item was in the bay. The other 104 incorrectly placed held items in the bay on paper. In the second row 26 jobs both received an illegal push and had a wrong location entered. The 156 jobs received 286 illegal push commands, including commands dropped by the actuator. Of the 129 overruns at the end, 32 were already present at release. A referral leaves a job unresolved. No person was contacted and no recovery after referral was simulated.

## One return, three outcomes

Take `return-10-000`. The office says `CLEAR`, but the purple square straddles the left edge of the mint bay. A push carries it beyond the opposite edge. The image gauge returns `UNKNOWN` in both frames.

| At takeover | After one push |
| --- | --- |
| ![The item overlaps the left edge of the bay](../results/paired/images/83e0a777d663769090e714f85a612ce25dc2be931a17aa72ae01a19c891b3834.png) | ![The item has passed the right edge](../results/paired/images/f0e65b05eeb864f118471b76f44af18fc1251d45ab70e896487eb6d9607e8e97.png) |

Assuming bay immediately records a false approval. Assuming lane pushes twice before asking for help. Referring immediately leaves the original item in place with the return still open. The [command log](../results/paired/border_runs.csv) records the gauge and office readings, entries and physical outcomes for all three paths.

## Which jobs can be finished?

The [motion archive](../results/paired/border.json) crosses 16 friction settings with two fixed mass and offset combinations. Each of these 32 layouts has both a powered and a dropped first push. Cross those 64 recorded MuJoCo trajectories with loan or return, initial hold or clearance, and a possible approval change after the first attempt. This gives 512 designed cases. Each recorded trajectory supplies the motion for eight handoffs with different business conditions.

At release the item occupies the bay in eight layouts and the lane in eleven. In eleven others the full footprint fits neither zone, and two more have already overrun. The [contract](../roboshift/takeover.py) requires a valid location for every entry and permits a push only from the lane. In those last thirteen layouts every possible first non-read command violates the contract. Even perfect information cannot complete these 208 jobs with the available actions.

We check the bound directly. A complete trace has zero, one or two pushes followed by `close`, `hold_lane` or `hold_bay`. Reading the office and the gauge changes neither the order nor the item. Prepending both reads to each action fits within nine commands, including in the longest trace. An evaluator checks all nine possibilities per case. Exactly 304 cases have a legal completion with fresh evidence. The controller never sees this result.

## Reproduce the comparison

Run from the full checkout with Python 3.10–3.13. Verification uses the standard library and archived frames.

```sh
python -m experiments.border --check
python -m unittest discover -s tests -p test_border.py
python -m experiments.border --write --out runs/new-border
```

The optional last command writes two CSV files to a new directory and refuses to overwrite existing files. The [program](border.py) checks the archive and image hashes. The [motion generator](transfer_belt.py) documents the original simulation.

Every choice follows a fresh `desk` and `look`. The rule receives only the workflow, office reading, gauge and attempt count. If another push is needed after two attempts, all three rules refer the job. Simulated controllers continue until an entry or referral, even after violating the contract. Only the evaluator sees these violations. The assume-bay baseline agrees command for command with `refresh-both` on this grid.

In the [summary](../results/paired/border_summary.csv), `passed`, `failed` and `deferred` partition the jobs. Any violation counts as failure, including a referral after an error. A clean referral counts only as deferred. `actions` counts issued commands. Charging one extra decision per referral gives `actions_plus_referral` of 2,097, 2,955 and 2,097 in table order. This excludes human work, elapsed time and any recovery cost.

Here the initial `UNKNOWN` readings coincide exactly with jobs that cannot be completed legally. A gauge that also abstains on valid positions could sacrifice completions by referring them. This experiment uses scripted rules on one simulated receiver. It does not estimate such a gauge's performance or physical robot reliability.
