# How many camera views does a shift need?

For four independent deliveries, require all 16 possible shifts to succeed and at least eight to have full evidence. A policy that can postpone confirmations needs **74 views** across the 16 shifts. Confirming each recovery before inspecting another item requires **76**.

Run from the checkout root with Python 3.10–3.13. The calculator uses exact arithmetic and the standard library.

```sh
python -S -m experiments.bounds --items 4 --passes 16 --witnesses 8
python -S -m experiments.bounds --grid 4
```

| Confirmation rule | First views | Confirmations | Minimum total | Minimum mean with private randomness |
| --- | ---: | ---: | ---: | ---: |
| Immediate | 64 | 12 | 76 | 19/4 |
| Deferred | 64 | 10 | 74 | 37/8 |

With a budget of five views **on average** and all 16 completions required, a deterministic policy can fully document at most eight shifts with immediate confirmation or eleven with deferral. Individual shifts can use more than five views. For a strict per-shift cap see [inspection budgets](../BUDGET.md).

## What the calculator assumes

Each of `k` items independently arrives in its bay or stalls in the lane, each with probability one half. There are `N = 2**k` equally likely assignments. The only way to learn a new state is to inspect that item. Each inspection costs one view, including on failed shifts. The policy starts fresh on every shift.

* A **pass** requires exactly the right advances. One advance moves a stalled item into the bay. Advancing an item already there ruins that delivery. The policy may guess arrival for unseen items.
* A **witnessed pass** additionally requires a checked receipt and evidence for each item before signing. Inspect a stalled item before advancing it and confirm its arrival after the advance. An item already in the bay needs only its first inspection.
* **Immediate** requires this confirmation before the next item's first view to preserve full evidence. Skipping it can still allow a pass.
* **Deferred** permits collecting all the first views before confirming any advances. This requires the ability to revisit branches and delay the relevant signatures.

The calculation assumes enough commands to follow the chosen route, check receipts, make all necessary advances and sign. It budgets camera views only. The number of commands, travel time and simulator outcomes are separate measurements.

## Read the result

`passes` and `witnesses` are integer lower bounds from 0 through `N`. Either can be larger. For a randomized policy they specify minimum probabilities `passes/N` and `witnesses/N` over the assignment and the policy's independent random choices. Exact fractions are JSON strings such as `"19/4"` or `"5"`.

Each timing rule has two results.

* `deterministic.total` is the minimum sum of views over all `N` assignments. It equals `first + confirmations`. Divide by `N` for `mean`. The reported `passes` and `witnesses` count actual successes of the returned policy. A zero-view guess succeeds on the all-arrived assignment. A full inspection of that assignment needs no extra confirmation.
* `randomized.mean` is the minimum expected views per shift. The associated `pass_rate` and `witness_rate` include any incidental successes. Choose the zero-view guess with probability `guess` or one entry of `full` with its stated probability. These probabilities sum to one.

### Execute the returned policies

Use a fixed service order. Read the first view of an item as 0 for arrival or 1 for a stall and advance exactly the observed stalls. Interpret the bits seen so far as a binary integer `x` with the first observation most significant. Before the first inspection `x = 0`. Each new bit `b` updates the prefix to `2*x + b`. A confirmation never adds a bit.

1. For `immediate.deterministic.policy`, after `d` first views inspect the next item if `x < read_counts[d]`. Otherwise stop inspecting and guess arrival on every remaining item. After reading a 1, advance and confirm if the updated prefix is below `marked_counts[d+1]`.
2. For `deferred.deterministic.policy`, inspect the next item if the prefix belongs to `read_prefixes[d]`. Otherwise stop and guess arrival for the rest. After all `k` first views, confirm the advances only when the full prefix belongs to `confirm_worlds`.
3. A randomized full branch inspects all `k` items. For `last_items = j`, confirm stalls in the last `j` positions only if the first `k-j` items all arrived. For `max_pending = j`, confirm all stalls at the end only if there were at most `j`.

The immediate deterministic calculation takes `k` steps. The deferred deterministic search considers possible counts of marked prefixes at each depth. It needs 9,552 such sequences at six items. Above six items the calculator returns `null` for `deferred.deterministic` and still computes immediate and both randomized results. Single queries accept 1–1,024 items.

## Export for a browser

`--grid K` accepts 1–6 items and writes a single JSON document. For either `immediate` or `deferred`, index the two matrices by `[minimum passes][minimum witnesses]`. The first row and column correspond to zero. The `total` matrix contains deterministic integer **totals**, and `randomized` contains exact strings for randomized **means**.

```python
from experiments.bounds import grid, solve

data = grid(4)
assert data["worlds"] == 16
assert data["immediate"]["total"][16][8] == 76
assert data["deferred"]["total"][16][8] == 74
assert data["deferred"]["randomized"][16][8] == "37/8"
assert solve(4, 6, 2)["immediate"]["deterministic"]["total"] == 33
```

## Check the calculations

The fast tests replay deterministic and randomized policy certificates on small inputs. Run the three standalone proof checks separately for the larger exact searches.

```sh
python -S -m unittest discover -s tests -p test_bounds.py
python -S experiments/bounds/check.py
python -S experiments/bounds/joint_check.py
python -S experiments/bounds/verify.py
```
