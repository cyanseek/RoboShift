# What can a limited number of inspections establish?

Run `python -m experiments.budget` for the mathematical calculation. Use `python -m experiments.budget --runs results` to check the study as well. The checker supports the bundled traces and unpacked per-run checkpoints. Python 3.10 or later suffices. The program uses only the standard library and writes JSON to stdout.

## What if every delivery must succeed?

A row optimized only for evidence can sacrifice deliveries. At a mean allowance of five, the separate maxima below are 16 delivered and 12 documented shifts. **A single deterministic policy that delivers all 16 can document only eight with immediate confirmation or eleven with deferred confirmation.** Noisy measurements, missing evidence after an advance and a failed advance are different events. The calculation assumes reliable advances and optional confirmations.

The [joint calculator](bounds/) returns an executable inspection plan for both targets, including exact means with independent policy randomness. For four items, `python -S -m experiments.bounds --items 4 --passes 16 --witnesses 8` gives 76 total views if checks must be immediate and 74 if confirmation can wait. Compare the [two implemented policies](../results/revisit/) and [minimum extra trips](../results/routing/) when signatures must be posted on site.

## Scope and results

Each shift has four services. Each service independently needs either zero or one conveyor advance. All 16 assignments carry equal weight. One `inspect` observes only the local state. A blind advance cannot tell the controller whether it succeeded. An unnecessary advance overshoots irreversibly. Receipts, actions and other public fields reveal no extra hidden bits. Each run starts fresh, with no case ID, plan position, wall clock or history from other runs. Every `inspect` counts, including confirmation after recovery.

The table gives the maximum number of successful shifts out of 16, optimizing each row separately. A hard cap applies on every shift. A mean cap limits the sum over all worlds to 16 times the displayed integer. Early failures earn zero and their inspections count.

| Deterministic policy | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Hard cap, passed | 1 | 2 | 4 | 8 | 16 | 16 | 16 | 16 | 16 |
| Mean cap, passed | 1 | 2 | 6 | 10 | 16 | 16 | 16 | 16 | 16 |
| Hard cap, verified | 0 | 0 | 0 | 0 | 1 | 5 | 11 | 15 | 16 |
| Mean cap, verified | 0 | 0 | 2 | 6 | 8 | 12 | 16 | 16 | 16 |

A depth-`b` binary decision tree can cover at most `min(16, 2^b)` distinct recovery vectors. Verification requires a received observation before signing each service and a pending diagnosis before each advance. A world with `j` advances therefore needs `4+j` inspections. The hard verification limit sums `choose(4,j)` over `j ≤ b−4`. These are finite-task bounds.

## Cost recurrence

Let `C(r,j,w)` be minimum inspection cost to win on at least `w` of the `2^r` completions with `r` unread bits and `j` observed pending bits. For an upper bound on performance, allow all confirmations to wait until the bits are known. An early confirmation of a known bit provides no new information. Reading after a blind advance can expose at most that one bit and can already have made success impossible.

Zero wins cost zero. For outcome alone, one win also costs zero by guessing the remaining vector. At `r=0` a single verified win costs `j` confirmations. Otherwise split `w=w0+w1` with each child requesting between 0 and `2^(r−1)` wins. Let `L=C(r−1,j,w0)` and `R=C(r−1,j+1,w1)`. Minimize over splits.

- Hard cost is `1 + max(L,R)`.
- Total cost is `2^r + L + R`.

Every split reduces `r`. At `(4,0)` take the largest `w` affordable under the chosen budget.

## Evidence check

The second calculation reads 128 recorded shifts, checks their digests, derives the four bits from final bins and advances, and checks the archived public prefixes. It builds feasible decision trees from `look-0` through `look-4` and `reconcile`. At a node, stop with the matching quota policy for outcome, or stop before a mandatory inspection and forfeit verification. Continuing spends one inspection per remaining world. The forward calculation passes the same residual hard cap to each child or splits the remaining total across children. It ends at completed records. These feasible trees meet the relaxed bound at every integer cap in the table. For intermediate totals the two verification costs can differ. No additional simulation or claim of optimality at every fractional mean is implied.

For example, inspect the first service. Inspect the second only if the first is pending. Inspect the final two only if both earlier services are pending. Assume arrival on all unseen services. Matching archived trajectories use 32 inspections and pass 6 times. A hard cap of two permits only 4 wins.

If a mean also averages over independent policy randomness, mixing zero-cost and full-information policies achieves `min(16, 1+15b/4)` expected passes or `min(16, 16b/6)` expected verifications. The program checks that every deterministic optimum lies below the corresponding line. A randomized hard cap still applies to every realization.
