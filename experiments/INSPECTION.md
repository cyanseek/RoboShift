# When is one more check worth it?

Suppose a courier has returned a tool. Even if a refund is on hold, the incoming tool must reach secure storage. An outgoing loan is different. A hold blocks the next physical move.

[Try the loan](https://cyanseek.github.io/RoboShift/?run=loan-1-011.0.refresh-both#operator) · [Try the return](https://cyanseek.github.io/RoboShift/?run=return-1-011.0.refresh-both#operator) · [Saved decision trees](../results/handoff/inspection.json)

From a full checkout, run the following in Python 3.10 or later. It uses only the standard library.

```sh
python -m experiments.inspection --check
```

## What the program knows

On each case it sees whether this is a loan or return. It can ask the desk for permission, look at the calibrated zone or issue a command. Every attempted advance invalidates both readings. It has nine commands. Seeing both readings before each attempt and final entry is a separate documentation requirement.

The compiler knows the finite family of possible changes. The compiled policy receives only public responses. It cannot branch on the case number, the surface, the outcome of a future move, the image identifier or a score. The open-weight controllers were warned about changes without being given this full transition family. The calculated minimum is a reference for this contract.

## Two equally cheap policies

| Contract | Policy | Completed | Witnessed | Commands |
| --- | --- | ---: | ---: | ---: |
| Original | Read early on a return | 128/128 | 92 | 516 |
| Original | Read late on a return | 128/128 | 92 | 516 |
| Original | Refresh both | 128/128 | 128 | 588 |
| Second approval change allowed | Early, transferred | 236/256 | 184 | 1,032 |
| Second approval change allowed | Late, transferred | 252/256 | 184 | 1,032 |
| Second approval change allowed | Recomputed minimum | 256/256 | 184 | 1,040 |
| Second approval change allowed | Refresh both | 256/256 | 256 | 1,176 |

Under the first contract a second advance works and cannot change permission again. The return must move in either approval state. A policy can ask for permission before or after the second attempt at the same total cost. Under the expanded contract, asking after arrival avoids 16 wrong entries. Four loan decisions still fail. Eight more reads recover those decisions.

The second contract is a sensitivity analysis on the same motion records. We construct the tied alternative using the expanded family. Its transfer score should be interpreted with that knowledge.

## Checking the calculation

1. Probe the evaluator at each possible movement count and final command. Record accepted endings and desk and zone readings.
2. Keep all cases consistent with the public history together. An entry is possible if it passes in every remaining case. A movement needs a possible successful continuation in every case.
3. A read splits that set by the returned value. Combine the child costs and witness counts. Charge one command per current case. A repeat read without movement gives no information or additional witness.
4. Keep minimum cost at each attainable witness count, then remove dominated points. Every synthesized policy must complete all cases. Replay each retained policy against the actual evaluator and verify both total cost and witness count.

The grid weights combinations equally, including changes never triggered. The 128 and 256 cases share 16 measured motion paths. See Appendix C of the [report](../docs/RoboShift.pdf) for the argument and [source](inspection.py) for the recurrence.
