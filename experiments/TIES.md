# How many minimum-cost takeover policies are there?

All **12** deterministic optima pass the original 128 cases in 516 commands. Each has 92 witnessed completions. On the second-change grid eight pass 236 cases and four pass 252, at the same cost. The counts describe trees under the convention below. They give no probability of choosing a particular tree.

```sh
python -m experiments.ties --original-only
python -m experiments.ties --check
python -m unittest discover -s tests -p test_ties.py
```

Use a full checkout and Python 3.10 or later. [The saved results](../results/handoff/ties.json) contain every tree, both replays, and the exact failed cases as pairs of original case key and second-change flag. Add `--out new.json` to either experiment command to save its output.

## What counts as a distinct tree?

Start each case with fresh memory. A tree sees the workflow and its own public gauge history. Two trees are equivalent if they issue identical command sequences in every original world. This ignores unreachable branches and counts different orders of observable requests separately. The tests verify that every complete public history under transfer already occurs on the original grid for the same tree. No default action on an unseen branch affects these results.

[The search](ties.py) probes the original evaluator on the 128 equally weighted cases from the 16 archived motion paths. Each node pays one command per remaining case. It considers every common successful final entry, advance and unread source. A read partitions cases by its response. Each child must pass all its cases, so an optimum uses independently optimal children. We take their Cartesian product and retain every tie over actions. Repeating a read before moving changes neither the response nor evidence and costs strictly more. Two reads per phase, two advances and one entry fit the nine-command cap. The search uses no witness target, saved policy or second-change case. The original-only run prints the same ordered list digest as the full run.

## Independent count

| Workflow | Cases with 0 / 1 / 2 moves | Minimum commands per such case | Total | Witnessed |
| --- | --- | --- | ---: | ---: |
| Loan | 48 / 12 / 4 | 3 / 6 / 7 | 244 | 60 |
| Return | 32 / 16 / 16 | 3 / 5 / 6 | 272 | 32 |

**Loan.** Initially and after one advance, all four permission and zone pairs are possible. Each pair demands a distinct next business action. Both reads are necessary in either order at each of these two histories. A second advance guarantees delivery and leaves permission clear. The tree closes immediately. There are four independent order combinations.

**Return.** An initial look determines whether to move. An early desk query on a pending return cannot resolve permission after the first advance. Attaining the per-case minima therefore forces look first, followed by desk on arrival or advance on a pending return. After the first advance the tree must distinguish arrival from a second required move. It needs just one permission query, since the second advance preserves permission. This leaves three orders on two-move returns.

| Order after first advance on a two-move return | Tree numbers in output | Transfer P | Transfer W | Commands |
| --- | --- | ---: | ---: | ---: |
| desk, look, advance | 1, 4, 7, 10 | 236 | 184 | 1,032 |
| look, desk, advance | 3, 6, 9, 12 | 236 | 184 | 1,032 |
| look, advance, desk | 2, 5, 8, 11 | 252 | 184 | 1,032 |

These pointwise bounds are jointly attainable. Equality in the total requires equality in every case. Hence there are exactly four times three trees. Ignoring read order within a phase leaves two timing classes.

## What changes on transfer?

An independent permission reversal after the second advance produces four wrong loan entries for every optimum. Checking return permission before that move adds sixteen wrong return entries. All errors are wrong dispositions. P counts correct completions. W requires both current readings before each advance and entry in a correct completion.

| Hand-written control | Original P / W / commands | Transfer P / W / commands |
| --- | ---: | ---: |
| Delay return approval until the final location is known | 128 / 92 / 516 | 252 / 184 / 1,032 |
| Also recheck approval after the second loan move | 128 / 92 / 520 | 256 / 184 / 1,040 |
| Refresh both sources at every decision | 128 / 128 / 588 | 256 / 256 / 1,176 |

The extra loan check applies to all eight two-move loans. It corrects four decisions. The final gauge reading is still absent, so W is unchanged. These are deterministic replays on the same archived motion paths. The expanded grid reuses all original cases and adds a permission flag.
