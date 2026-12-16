"""Enumerate every minimum-cost gauge tree on the original takeover grid.

Run with --original-only to stop before constructing the second-change grid.
See TIES.md for the equivalence relation and a counting proof.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from functools import cache, partial
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

from experiments.inspection import FINAL, READS, Revision, Tree, catalogue, family
from roboshift.takeover import BUDGET, Handoff, Policy, cases, read_bank


RESULT = Path(__file__).resolve().parents[1] / "results" / "handoff" / "ties.json"


def combine(children):
    """Every observed symbol needs a minimum-cost continuation, independently."""
    keys = sorted(children)
    cost = sum(children[k][0] for k in keys)
    programs = [dict(zip(keys, row)) for row in product(*(children[k][1] for k in keys))]
    return cost, programs


def compile_original(bank):
    """Optimize only universal completion cost. Witnesses do not break ties."""
    if BUDGET < 9:
        raise ValueError("The reduced tree may use nine commands")
    profiles = []
    roots = defaultdict(list)
    for world in cases():
        roots[world.workflow].append(len(profiles))
        profiles.append(catalogue((Handoff, world), bank))

    @cache
    def plan(group, moves, seen):
        phases = [profiles[i][moves] for i in group]
        # A dead end returns no trees. One infeasible branch invalidates a read.
        choices = [(0, action) for action in FINAL
                   if all(action in p.endings for p in phases)]
        if moves < 2:
            cost, trees = plan(group, moves + 1, 0)
            choices.extend((cost, ["advance", child]) for child in trees)
        for bit, (action, attr) in enumerate(zip(READS, ("office", "zone"))):
            flag = 1 << bit
            if seen & flag:
                continue
            groups = defaultdict(list)
            for i, phase in zip(group, phases):
                groups[getattr(phase, attr)].append(i)
            cost, trees = combine({value: plan(tuple(indices), moves, seen | flag)
                                   for value, indices in groups.items()})
            choices.extend((cost, [action, child]) for child in trees)
        if not choices:
            return 0, []
        best = min(cost for cost, _ in choices)
        return len(group) + best, [tree for cost, tree in choices if cost == best]

    return combine({k: plan(tuple(indices), 0, 0) for k, indices in roots.items()})


def delayed(obs, refresh_loan=False):
    """A hand-written rule. Defer return approval until the last move."""
    loan = obs["workflow"] == "loan"
    if obs["pulses"] < 2:
        if loan and obs["office"] is None:
            return "desk"
        if obs["zone"] is None:
            return "look"
        if obs["zone"] == "LANE":
            return "hold_lane" if loan and obs["office"] == "HOLD" else "advance"
    elif loan and not refresh_loan:
        return "close"
    if obs["office"] is None:
        return "desk"
    return "hold_bay" if obs["office"] == "HOLD" else "close"


def evaluate(specs, bank, make_actor):
    """Run the task engine. Only public observations enter the policy."""
    totals = Counter(passed=0, witnessed=0, actions=0)
    errors = Counter()
    failures = defaultdict(list)
    traces = []
    for engine, world in specs:
        actor = make_actor()
        with engine(world, bank) as task:
            obs = task.observe()
            while not obs["done"]:
                obs = task.step(actor(obs))
            row = task.result()
        commands = row["commands"]
        traces.append(tuple(commands))
        totals["passed"] += row["passed"]
        totals["witnessed"] += row["witnessed"]
        totals["actions"] += len(commands)
        totals.update(commands)
        errors.update(row["errors"])
        if not row["passed"]:
            # Revision reuses the original key. Preserve the second flip bit.
            failures[world.workflow].append([world.key, engine is Revision])
    score = dict(n=len(specs), **totals, errors=dict(errors), failures=dict(failures))
    return score, tuple(traces)


def original_study(bank):
    cost, programs = compile_original(bank)
    specs = [(Handoff, world) for world in cases()]
    rows = []
    histories = set()
    for program in programs:
        score, traces = evaluate(specs, bank, partial(Tree, program))
        if score["passed"] != len(specs) or score["actions"] != cost:
            raise ValueError("Original replay does not attain the computed minimum")
        if traces in histories:
            raise ValueError("Duplicate policy on reachable original histories")
        histories.add(traces)
        rows.append(dict(program=program, original=score))
    if not rows:
        raise ValueError("No universally successful policy")
    encoded = json.dumps(programs, sort_keys=True, separators=(",", ":")).encode()
    return dict(minimum=cost, program_sha256=sha256(encoded).hexdigest(), trees=rows)


def study(bank, original_only=False):
    result = original_study(bank)
    if original_only:
        return result
    # Freeze the original list and its order before any sensitivity testing.
    expanded = family(extended=True)
    for row in result["trees"]:
        row["transfer"], _ = evaluate(expanded, bank, partial(Tree, row["program"]))
    controls = {
        "delayed": lambda: delayed,
        "delayed_and_refresh_final_loan": lambda: partial(delayed, refresh_loan=True),
        "refresh_both": partial(Policy, "refresh-both"),
    }
    result["controls"] = {
        name: dict(original=evaluate(family(), bank, factory)[0],
                   transfer=evaluate(expanded, bank, factory)[0])
        for name, factory in controls.items()
    }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--original-only", action="store_true")
    parser.add_argument("--out", type=Path, help="Write a new JSON file")
    parser.add_argument("--check", action="store_true", help="Compare with the saved results")
    args = parser.parse_args()
    if args.check and args.original_only:
        parser.error("--check compares both grids, omit --original-only")
    results = study(read_bank(), args.original_only)
    if args.check and results != json.loads(RESULT.read_bytes()):
        raise SystemExit("Tied programs or replay results differ")
    if args.out:
        with args.out.open("x", encoding="utf-8", newline="\n") as fp:
            json.dump(results, fp, indent=2)
            fp.write("\n")
    print("Original programs SHA256", results["program_sha256"])
    print("Tree   grid          P     W  cost")
    for i, row in enumerate(results["trees"], 1):
        for grid in ("original", "transfer"):
            if grid in row:
                s = row[grid]
                print(f"{i:>4}   {grid:<9} {s['passed']:>5} {s['witnessed']:>5} {s['actions']:>5}")
    for name, row in results.get("controls", {}).items():
        print(name, *(f"{key} P={s['passed']} W={s['witnessed']} cost={s['actions']}"
                      for key, s in row.items()))


if __name__ == "__main__":
    main()
