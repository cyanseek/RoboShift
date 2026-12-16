# When is it worth driving back for a confirmation?

Both controllers delivered every parcel in every shift under a budget of **at most five camera views on average**. Allowing the cart to return for confirmations raised the maximum number of fully documented shifts from **8 to 11 out of 16**. This implementation drove about **17.7% farther**. [Planning which signatures to hold](../routing/) cuts the original layout's 12 extra trips to six at the same documentation level.

| Layout | When to confirm | Delivered | Fully documented | Views | Max views in one shift | Commands | Distance (m) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Original | Before moving on | 16/16 | 8/16 | 76 | 7 | 668 | 1,099.50 |
| Original | After all four readings | 16/16 | 11/16 | 80 | 6 | 696 | 1,294.05 |
| Permuted | Before moving on | 16/16 | 8/16 | 76 | 7 | 668 | 1,099.20 |
| Permuted | After all four readings | 16/16 | 11/16 | 80 | 6 | 696 | 1,293.74 |

[All commands and per-shift measurements](runs.csv) · [Totals](summary.csv) · [Controller and verifier](../../experiments/revisit.py)

Each row covers all 16 assignments of four independent binary receiver states. Both deterministic controllers inspect each parcel on arrival, advance any stalled parcel and sign each order at its station after reading the release receipt. A documented shift also requires a received observation after each recovery and before signing. Skipping a confirmation forfeits documentation but can still deliver all four items. Every shift used at most 45 of its 64 commands, restored all four kits and parked the empty cart at the dock. The cart recorded zero collisions.

## One shift, two decisions

In `independent-1000-12` the first parcel alone is short. At step 6 both controllers read the East receiver and at step 7 both advance it. The immediate controller signs at step 8 and completes the shift without seeing that parcel again. The deferred controller leaves the order open. The cart brings the last kit home, then drives back to East at step 39, confirms the parcel at step 40 and signs at step 41. This shift takes 43 commands instead of 40.

Across the 16 shifts in **each** layout, deferral adds four inspections and 24 drive commands. Twelve shifts require one empty round trip to the other branch. The extra distance is 194.55 m on the original layout and 194.54 m on the permuted one. Cart motion takes an additional 311.52 and 311.76 simulated seconds respectively. Distance uses the simulator's cart trajectory. The tables also include the separate odometry readings. The routes demonstrate feasibility, with no claim of minimum travel.

In service order, deferral gains full evidence on `1000`, `1001`, `1010` and `1100` but loses it on `0111`. A one denotes a stalled parcel. The case IDs use kit order, which differs from service order on the permuted layout.

## Why 8 and 11?

For this comparison all 16 shifts must pass. Each parcel's initial position determines whether an irreversible advance is necessary. No other observation reveals that bit. The 64 first views leave at most 16 confirmations under the mean budget. Neither controller has a hard five-view cap.

* **Immediate.** Confirm recoveries before starting the next parcel. The controller pays for confirmations only when the first parcel was already in its bay. This costs 12 extra views and documents eight shifts. To certify any chosen set of shifts, charge each pending prefix in that set once for every possible suffix. At the time of confirmation those suffixes are indistinguishable. Over all 65,536 subsets the minimum such fees for eight and nine documented shifts are 12 and 20.
* **Deferred.** Hold recovered orders open until the fourth initial inspection. Confirm them all if at most two parcels stalled. This costs 16 extra views and documents the one empty, four single and six double recovery patterns. Documenting a twelfth shift would cost at least three more views.

These are optima for the documented count **subject to complete delivery** by a deterministic policy under the stated timing rules. The [inspection budget table](../../experiments/BUDGET.md) optimizes each objective separately. The extra trip is possible because a receiver keeps its state until acted on and the desk accepts delayed signatures. This uses the calibrated zone response, a fixed four-order queue and guaranteed one-step recovery on this grid. It does not test raw image interpretation, real hardware, expiring orders or arbitrary warehouse routes.

## Reproduce

From the full checkout with Python 3.10–3.13, verify the public commands, physical audits and independent enumeration with the standard library.

```sh
python -S -m experiments.revisit --check
python -S -m unittest discover -s tests -p test_revisit.py
```

There are [64 logic assignments](logic.jsonl.gz) and 64 physical assignments. Four pairs share identical cases and commands, leaving 60 distinct physical traces. The verifier uses 32 exact matches in the [original](../traces.jsonl.gz) and [crew](../crew/additional.jsonl.gz) archives and [28 additional MuJoCo runs](additional.jsonl.gz), 14 per layout. Every assignment is checked by replaying its controller on the physical observations. The case, full command sequence, digest, inspection history, station at signature and terminal grade must agree. The [plan](plan.json) records the simulator and controller fingerprints. No model, training, random sampling or seed sweep is involved.

To collect the additional motion traces with the pinned simulation dependencies and a working renderer, choose two fresh directories. The first command validates the logical schedules before running missing physical paths. The second packs and checks the new records. The last checks the exported data without starting MuJoCo.

```sh
python -m experiments.revisit --simulate runs/revisit-work
python -S -m experiments.revisit --pack runs/revisit-work --folder runs/revisit-data
python -S -m experiments.revisit --check --folder runs/revisit-data
```

Renderer and numeric differences can affect exact physical bytes. The recorded archive check does not claim to have resimulated the physics.
