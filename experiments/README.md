# Reproduce the results

Use the [full repository](https://github.com/cyanseek/RoboShift) with Python 3.10–3.13. The small workbench ZIP is intended for running a shift. The archive checks below read recorded observations and commands. No weights, GPU, service or pip install required for these checks.

For a delayed screen, speech and moving objects, see [which object gets pushed and when the push counts](pointing/). The archived results include two transfer tests and two exploratory checks.

For proof of delivery under a camera budget, start with the [exact calculator](bounds/), [two signing rules](../results/revisit/) and [three dispatch rules](../results/routing/).

```sh
python -m roboshift handoff --case 11 --auto
python -m experiments.check
python -m experiments.budget --runs results
python -m experiments.bounds --items 4 --passes 16 --witnesses 8
python -m experiments.revisit --check
python -m experiments.routing --check
python -m experiments.crew_scores
python -m experiments.handoff_scores --check
python -m experiments.last_move --check
python -m experiments.inspection --check
python -m experiments.ties --check
python -m experiments.active_scores
python -m experiments.evidence --check
python -m experiments.decisions --check
python -m experiments.isolate_scores --check
python -m experiments.border --check
```

| Test | Expected result |
| --- | --- |
| [Shift and camera records](check.py) | 528 original records, 12 assistant shifts and 80 camera inputs. Check code fingerprints, order of events, independent audit and tables. |
| [Inspection caps](BUDGET.md) | Of 16 possible assignments, a deterministic policy with two views can complete at most 4 under a hard cap and 6 under a mean cap. |
| [Four orders per shift](crew_scores.py) | Recompute every step in 288 controller assignments, including 187 additional physical traces. |
| [Takeovers](handoff_scores.py) | Recreate 39 rows of scores from policies and saved model responses. One policy can pass 92 times under stale assumptions, another 128 times with two fresh readings. |
| [Decision controls](last_move.py) | Check 3,072 rows. The first-choice diagnostic and the third-movement restriction have different endpoints. |
| [Observation trees](INSPECTION.md) | The cheapest complete policy on the first contract spends 516 commands. Requiring every witness costs 588. |

## Before you retry

[Two signed orders, three parcels](field/) covers pre-finish reviews, first versus last log reads and two separate reanalyses of public real-robot records. Run `python -m examples.closeout` for an offline demo. The [hardware protocol](field/KIT.md) includes task cards and a dual-review worksheet. No hardware results are claimed for this protocol.

## Additional controls

- [All minimum-cost trees](TIES.md) includes the original-only search and transfer to a second approval change.
- [Camera allowance](../results/operators/series/) checks 48 shifts and 192 requested images. Use `python -m experiments.active_scores --replay` to repeat every command on the original simulator stack.
- [Matched decisions](EVIDENCE.md) reconstructs the 5,880 model and rule choices, including the post-motion decisions.
- [Menu interventions](../results/isolated/) checks 256 assignments with forced receipt reconciliation, automation of the fixed route and alternative action menus.
- [Boundary cases](BORDER.md) checks 1,536 traces including unresolved referrals.

## Simulate again

In a virtual environment install `requirements.txt`. Use the same checkout and a fresh, writable output directory. Run these commands at the repository root.

```sh
python -m pip install -r requirements.txt
python -m roboshift run --task second-shift --out runs/example.json
python -m roboshift replay runs/example.json
python -m experiments.check --replay
```

The last command replays the twelve recorded assistant shifts and checks camera pixels on the original stack. It does not invoke the assistants again. Different renderer or math libraries can give different bytes. The normal replay of a newly created shift checks the same machine.

To regenerate the original five sets of simulated shifts, run `python -m experiments.study --out runs/study`. Choose `--part work` for just the 22 work scenarios and eight policies. The session plan locks code hashes, versions and order. To repeat the supplemental trajectories with the archived controller decisions, use `python -m experiments.crew_scores --simulate runs/additional`. This reuses exact matches in the primary archive. To evaluate a program on 16 four-order shifts, use the [full-shift adapter](../integrations/shifts/). For the 128-case interface see [bring a policy](../integrations/agent/README.md).

## Model inputs and controls

The full shift uses [a text menu](crew.py), a [public programming brief](../results/crew/brief.txt) and the [resulting program](pilot.py). The program was generated once and runs locally without inference. Neither menu model received receiver pixels in this experiment. First-token scores over offered command names, including finish, are saved in each `*-crew.jsonl` file. For every physical transcript the checker regenerates each menu, matches the public prompt and selects the action again.

For the separate takeover experiment [free generation](handoff_agent.py), [constrained command decoding](masks.py) and [the action-limit check](last_move.py) share a task but make different decisions available. An RGB read supplies a PNG from the [motion records](../results/handoff/belt.json). A gauge read supplies the location estimated from that view. The [single-image prompt](vlm.py) and [label-order experiment](interface.py) do not control a shift.

The recorded open-weight runs used an RTX 5090, PyTorch 2.8.0 with CUDA 12.8, Transformers 4.57.1, bfloat16 and seed 20261216. To collect a new set of scores from locally obtained checkpoints, install an appropriate GPU stack separately. For example, with a checkpoint directory named `Qwen2.5-VL-7B-Instruct` and an empty `runs` directory, run

```sh
python -m experiments.crew --model weights/Qwen2.5-VL-7B-Instruct --out runs/crew.jsonl
python -m experiments.handoff_agent --model weights/Qwen2.5-VL-7B-Instruct --out runs/handoff.jsonl
python -m experiments.masks --model weights/Qwen2.5-VL-7B-Instruct --out runs/mask.jsonl
```

The saved configuration fingerprints identify the model configuration. They do not hash every weight shard. Greedy decoding can vary with software and kernels. Archive verification tests the scores, not the provenance of a model provider or the behavior of every future checkpoint.

[Results index](../results/README.md) · [Technical report](../docs/RoboShift.pdf) · [Figure sources](../paper/README.md)
