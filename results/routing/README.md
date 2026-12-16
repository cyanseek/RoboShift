# How many times must the courier go back?

A courier has four orders, two destinations and an allowance of five receiver views on average. With no extra trips, **10 of the 16 shifts** can finish with a complete camera record. To document an eleventh shift, it matters in which order the courier leaves the dock.

| Orders on the desk | Dispatch decision | Fully documented | Extra round trips | Views | Commands | Distance (m) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| East, West, East, West | Settle on the last ordinary visit | 10 | 0 | 79 | 671 | 1,099.50 |
| | Return when needed | 11 | 6 | 80 | 684 | 1,196.77 |
| | Alternate sites (same order here) | 11 | 6 | 80 | 684 | 1,196.77 |
| West, West, East, East | Settle on the last ordinary visit | 10 | 0 | 80 | 672 | 1,099.20 |
| | Return when needed | 11 | 12 | 80 | 696 | 1,293.74 |
| | Dispatch West, East, West, East | 11 | 6 | 80 | 684 | 1,196.96 |

Each row totals 16 deterministic MuJoCo shifts. Each shift finished all four deliveries, restored the kits, parked at the dock and had zero collisions. The longest run used 45 of 64 commands. Some shifts used up to seven views. The camera allowance is **80 in total**. The distance uses the cart trajectory. [Totals](summary.csv) include odometry and simulated drive time separately.

For the grouped queue, alternating before dispatch saves **six round trips and 96.78 m** at equal documentation. This changes service order based only on public addresses and preserves relative order at each site. See [every command](runs.csv), [the choices at every trip limit](certificates.json) or the [two simpler schedules](../revisit/).

## Why return even when the last parcel is short?

Suppose the cart visits East, West, East, West. Two of the first three parcels stalled, including one at East. Should the cart sign at East before leaving? If the fourth parcel arrives, we need proof of all recoveries to reach the target. If it stalls, spending another view on an earlier parcel wastes a view we need elsewhere. The last parcel is still unknown. Keeping a signature open leaves both options, but requires a return to East even when the controller eventually decides to skip the camera.

## Counting the trips

We compare fixed delivery sequences, chosen before any inspections. The cart carries one kit per trip, reads each receiver on delivery, immediately advances each stalled item once, and signs at the destination. It may leave recovered orders open. The receiver retains its state. A separate round trip from the dock is required to close an order after a site's final delivery. Only the camera and extra trips are budgeted here. Every assignment must be delivered. The status observations use the calibrated gauge.

1. The four first views cost 64 across 16 equally likely assignments. Eleven full records require the all-arrived case, four single stalls and six double stalls. These use all 16 remaining confirmations.
2. Take the last ordinary visit to the earlier finishing site A. If it comes after `d` deliveries, there are `F = 2^(4-d)` possible continuations. At this point the cart has seen `a` stalls at A and `b` stalls at B.
3. To document `l` positive continuations at minimum cost, choose those with fewest further stalls. Confirming at B costs `b*l` plus the total additional stalls on those continuations. If the cart closes A now, it needs `a*F` confirmations there. Deferring an open A signature costs `a*l` confirmations and `F` extra trips. Checking only some A parcels early cannot improve either cost. For zero selected continuations it can sign without extra views or trips. The all-arrived case always counts.
4. [The planner](../../experiments/routing.py) combines these choices across prefixes. It maximizes documented shifts, then minimizes extra trips, then views. For alternating stops the three prefixes with two stalls require two trips each across their continuations. For grouped stops the three nonzero prefixes require four each. [A separate test](../../tests/test_routing.py) enumerates all 65,536 selections of documented shifts for each of the three site patterns up to relabeling, and checks every combination of 0–32 extra views and 0–16 trips.

These are minimum trip counts within this contract. The calculation leaves out adaptive changes of destination, shortcuts between sites, remote signing, noisy readings and unreliable recovery. It does not optimize distance. The schedules were designed after examining the [immediate and deferred baselines](../revisit/).

## Verify or collect the traces

From the full repository root, use Python 3.10–3.13. These two checks need only the standard library.

```sh
python -S -m experiments.routing --check
python -S -m unittest discover -s tests -p test_routing.py
```

The 96 assignments use 66 distinct case and command sequences. Thirty are exact matches from existing archives and [36 additional runs](additional.jsonl.gz) supply the rest. The verifier runs each policy on the recorded observations and checks its commands, station at signature, final grade and motion statistics. It recomputes the plans and compares the CSVs and certificates. This verifies the archive without launching MuJoCo.

To generate the missing motion traces locally with the [simulation dependencies](../../requirements.txt) and a working renderer, choose fresh output directories.

```sh
python -m experiments.routing --simulate runs/route-work
python -S -m experiments.routing --pack runs/route-work --folder runs/route-data
python -S -m experiments.routing --check --folder runs/route-data
```

Simulation details can differ across platforms. [Compute joint inspection costs](../../experiments/bounds/) for other targets without a route constraint.
