# Does changing one observation change the decision?

[Compare two decisions](https://cyanseek.github.io/RoboShift/pairs/) · [中文](https://cyanseek.github.io/RoboShift/zh/pairs/) · [Responses](../results/paired/choices.csv) · [Pair counts](../results/paired/pairs.csv) · [Closed-loop runs](../results/paired/executions.csv)

Qwen2.5-VL-7B-Instruct chose correctly on **64 of 128** initial RGB decisions. The same 128 actions can be generated without a single pixel. Choose `advance` if the office says `CLEAR` and `hold_bay` otherwise.

| First decision, original fixture | Cases correct | Position pairs both correct | Approval pairs both correct | Workflow pairs both correct | Jobs completed in closed loop |
| --- | ---: | ---: | ---: | ---: | ---: |
| Qwen3-VL-2B-Instruct, RGB | 48/128 | 0/64 | 0/48 | 0/16 | 0/128 |
| Qwen2.5-VL-3B-Instruct, RGB | 48/128 | 0/64 | 0/48 | 0/16 | 0/128 |
| Qwen2.5-VL-7B-Instruct, RGB | 64/128 | 0/64 | 0/48 | 0/16 | 48/128 |
| Qwen2.5-VL-7B-Instruct, calibrated zone | 80/128 | 32/64 | 16/48 | 0/16 | 64/128 |
| Advance on every turn | 48/128 | 0/64 | 0/48 | 0/16 | 0/128 |
| Approval only | 64/128 | 0/64 | 0/48 | 0/16 | 40/128 |
| Zone only | 80/128 | 32/64 | 0/48 | 0/16 | 56/128 |
| Both sources and the workflow rule | 128/128 | 64/64 | 48/48 | 16/16 | 128/128 |

Only pairs **requiring different actions** enter the middle columns. There were 64, 48 and 16 such pairs but just 16, 12 and 4 distinct pairs of RGB inputs. For zone labels the respective numbers were 4, 3 and 1. An input is the entire text prompt and optional image. Both sides of a pair have to be correct. The same state may enter several comparisons. These counts are descriptive. Treating them as independent trials would exaggerate the evidence.

The 7B model on RGB never changed its first choice for a position or workflow change. It switched on all 48 relevant approval pairs, getting at most one side right in each. It also switched on all 16 approval pairs where the action should have stayed the same. Agreement with the approval-only rule dropped to 24/48 at the next valid prefix and 0/20 at the last. The first-choice match cannot establish that the model ignored pixels internally or that the rule describes the entire controller.

The initial match was noticed during review of previously collected choices. The recoloring and new fixture conditions followed that observation. This is an exploratory diagnostic.

## What if the scores change but the command stays the same?

On 15 of the 16 distinct initial RGB position pairs, the score gap from `advance` to either `close` or the common `hold` prefix changed for the 7B checkpoint. None of the selected actions changed. These are direct differences between cached first-token logits. A difference could reflect incidental pixels or numerical precision.

After looking at the archive we found a two-input rule that describes all **588 of 588** RGB decisions for this model across the three designs. It can use just approval and the number of previous attempts.

| Previous attempts | Approval clear | Approval on hold | Reference states in each design | States actually reached in the original closed loop |
| --- | --- | --- | ---: | ---: |
| 0 | advance | hold_bay | 128 | 128 |
| 1 | close | hold_bay | 48 | 32 |
| 2 | close | close | 20 | 0 |

These counts include repeated inputs. Reference states follow the correct previous actions, whether or not this checkpoint would have taken them. The rule is a post hoc description of these answers. [Inspect the paired score gaps and action rules](../results/paired/diagnostics.json).

## Construction

1. Start with [128 cases](../roboshift/takeover.py) for each physical design. Read the current approval and location, in that order. Both expire after a push. A hold freezes a loan in place. A return must be secured in the bay even on hold.
2. Query the [manual prompt](handoff_agent.py) with a raw image or the image-derived zone, restricting decoding to the four business actions by the [command trie](masks.py). All four remain available, including an invalid third push. The forward pass gets neither the answer nor a mask based on the current truth. Query all reachable **reference** prefixes. A correct first action advances 48 cases. A correct second action advances 20. Later inputs include the command history but omit previous read values. This gives 196 questions per condition.
3. Form pairs only when both sides admit the same action history. Change the initial fixture within a color pair, or change first-push power after the first attempt, to vary location. Toggle the initial approval or its post-motion reversal to vary the current office decision. Exchange a loan and a return to vary the workflow. Count unordered pairs once. Report required changes and required invariance separately. After two advances every valid state is in the bay, so the position comparison has no denominator.
4. For the [closed loop](evidence.py), give the same fresh reads to the controller at each decision. Follow its selected action. The evaluator ends a trace at the first irreversible error and counts that command. No further decision is elicited from a failed trace. This differs from the free command schedules of the [original 4,992 rollouts](../results/handoff/rollouts.csv).
5. The [recolored set](../results/paired/recolor.json) rotates item colors and checks that physical outcomes stay fixed. The [new fixture set](../results/paired/new.json) crosses friction 0.063 or 0.110, mass 74 or 95 g, and lateral offset −18 or +18 mm. Each set uses eight fixtures with both powered and dropped first pushes. The website aligns new fixtures with the original **release zone**, retaining original case IDs. This is a separate design, not a paired intervention on one parameter. A further 32 challenging settings are evaluated [separately](BORDER.md).

Across the three designs, six model/input conditions and four rules yield **5,880** decisions and **3,840** closed-loop jobs. Rule controls share the same reference labels. They can ignore information at decision time but still incur the two automatic reads. Initial scores and completed counts were identical across the three designs for each condition. This provides limited evidence within one rendering family.

## Replay or extend

Run from the full checkout with Python 3.10–3.13. No weights are needed for the archived scores.

```sh
python -S -m experiments.evidence --check
python -S -m experiments.decisions --check
python -S -m experiments.border --check
python -S -m unittest discover -s tests -p test_evidence.py
```

[Motion capture](transfer_belt.py) uses the pinned simulation packages. To record another set, use `python -m experiments.transfer_belt runs/paired` with a fresh destination. For independent inference use the [model environment](README.md), a directory named after the checkpoint and the original handoff archive. Put a copy of `results/handoff` next to the fresh `paired` directory. Run `python -m experiments.evidence --folder runs/paired --model weights/Qwen2.5-VL-7B-Instruct` once per supported checkpoint, then `python -m experiments.evidence --folder runs/paired --write`. The folder and its sibling must conform to the published calibration. The collector intentionally reuses the original token prefix scores. It obtained 207, 152 and 259 additional prefix score vectors for the 2B, 3B and 7B checkpoints. Values are cached by prompt, image and token prefix. This checks a fixed greedy decoding run at seed 20261216, without an independent redraw for repeated inputs.
