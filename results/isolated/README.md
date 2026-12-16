# Is preventing duplicate shipments enough?

In the original layout Qwen2.5-VL-7B-Instruct signed all 16 shifts and completed none. Forcing the operator to read the release journal on timeout eliminated all 32 duplicates. Only **one** shift then succeeded. Its four parcels arrived without any help. The model never requested a recovery under this intervention.

| Original layout · 4 views per shift | Qwen2.5-VL-7B-Instruct | Qwen3-4B-Instruct-2507 |
| --- | ---: | ---: |
| Full menu, [original study](../crew/summary.csv) | 0/16 | 0/16 |
| Force journal on timeout | 1/16 | 0/16 |
| Also automate the fixed route | 1/16 | 0/16 |
| Reverse the remaining command menu | 1/16 | 1/16 |
| Rotate single-letter labels and average scores | 1/16 | 1/16 |

The last two rows are separate alternatives to the third row. Reversing the menu increased 7B recovery actions from 0 to 16. With a rearranged layout the same change raised recoveries from 0 to 48. A stable completion count can conceal very different interventions on the parcel. See [both layouts](summary.csv) and [each action and prompt key](runs.csv).

## What is controlled?

[The operator](../../experiments/isolate.py) uses the same public command API, two layouts and calibrated readings as the [menu study](../../experiments/crew.py). Each condition uses 16 four-order shifts at cap four. No receiver pixels are exposed to these controllers. The fixed template fills command arguments. Two models, two layouts and four protocols give 256 assignments.

1. `journal` forces a ledger check whenever the previous response is a timeout with a receipt lookup available. It leaves other menu choices, including early termination, to the model.
2. `station` also executes the fixed route, leaving the model to choose when signing is an option. It can choose among available inspections, recovery, signing and stopping.
3. `reverse` reverses the displayed menu. The [outer controller](../../experiments/crew.py) still chooses the alphabetically first command among tied maxima. Five distinct 7B requests had tied maxima across 64 decisions. For example, `sign` preceded `inspect` on screen, yet the tie went to `inspect` on 16 original-layout decisions. The [diagnostics](../paired/diagnostics.json) list the keys and multiplicities.
4. `letters` instead assigns A–D to the available commands and rotates through all cyclic shifts. Each action occupies each label and slot once. Average its raw next-token logits across these assignments. This costs more queries and changes the prompt. It does not isolate tokenization from every presentation effect.

**Protocol clarification.** The original description said that the tie order was reversed as well. The table and archives have always used alphabetical ties. Run `python -S -m experiments.decisions --check` from the root to check every reversed 7B menu against its selected command.

The [scorer](../../experiments/isolate_scores.py) matches the full case and command sequence to 190 additional physical simulation records or exact matches in the earlier archives. It replays every controller decision against the physical observations and checks the final scores. The two supplemental response caches contain 153 and 175 new questions respectively. The study reuses earlier responses for repeated prompts. Results concern these checkpoints and prompts, not general robot ability.

## Verify

From a full checkout run `python -S -m experiments.isolate_scores --check`. This uses the standard library and the saved scores. To repeat just the missing physical paths, install the simulation dependencies and run `python -m experiments.isolate_scores --simulate runs/isolated-physics` in a fresh directory.

For a new collection of supplemental scores use the [same inference stack](../../experiments/README.md) and a clean results directory with copies of the original `crew` and `traces.jsonl.gz` at their relative paths. Run `python -m experiments.isolate --folder runs/isolated --model weights/Qwen2.5-VL-7B-Instruct` and repeat for `Qwen3-4B-Instruct-2507`. Pass `--folder runs/isolated` to the scorer, first with `--simulate runs/isolated-physics` and then with `--pack runs/isolated-physics`.
