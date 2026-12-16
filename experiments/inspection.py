"""Compile observation trees that complete every takeover with minimum total cost.

No policy receives a case name, latent state, transition index or answer label.
The compiler knows the finite task family. See experiments/INSPECTION.md.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import cache
import json
from pathlib import Path

from roboshift.takeover import BUDGET, ROOT, Handoff, Policy, cases, read_bank

FINAL = ("close", "hold_lane", "hold_bay")
READS = ("desk", "look")


class Revision(Handoff):
    """Sensitivity test only. A second change can follow the second belt command."""
    def step(self, action):
        before = self.pulses
        observation = super().step(action)
        if self.pulses == 2 and before == 1:
            self._db.execute("UPDATE office SET hold=1-hold")
        return observation  # advance already expired both readings


def family(extended=False):
    return [(Revision if flip else Handoff, case)
            for case in cases() for flip in ((False, True) if extended else (False,))]


@dataclass(frozen=True)
class Phase:
    office: str
    zone: str
    endings: tuple[str, ...]


def catalogue(spec, bank):
    """Probe the original engine. No transition equations are supplied by hand."""
    env_type, case = spec
    phases = []
    for moves in range(3):
        endings = []
        for final in FINAL:
            with env_type(case, bank) as task:
                for _ in range(moves):
                    task.step("advance")
                task.step("desk")
                obs = task.step("look")
                task.step(final)
                if task.result()["passed"]:
                    endings.append(final)
        phases.append(Phase(obs["office"], obs["zone"], tuple(endings)))
    return tuple(phases)


def keep(table, count, cost, tree):
    if count not in table or table[count][0] > cost:
        table[count] = (cost, tree)


def combine(fronts):
    """Sum costs and counts across mutually exclusive public observations."""
    result = {0: (0, {})}
    for key, child in sorted(fronts.items()):  # deterministic tie break in public symbol order
        merged = {}
        for n, (c, branches) in result.items():
            for k, (d, tree) in child.items():
                keep(merged, n+k, c+d, {**branches, key: tree})
        result = merged
    return result


def compile_trees(specs, bank):
    profiles = [catalogue(spec, bank) for spec in specs]

    @cache
    def plan(remaining, moves, seen, valid):
        """Keys count witnessed cases. Every returned tree passes all cases."""
        phases = [profiles[i][moves] for i in remaining]
        size = len(remaining)
        evidence = valid and seen == 3
        options = {}
        for action in FINAL:
            if all(action in p.endings for p in phases):
                keep(options, size if evidence else 0, size, action)
        # Advancing when any possible world has no successful continuation
        # cannot satisfy the all-outcomes requirement.
        if moves < 2 and all(any(p.endings for p in profiles[i][moves+1:]) for i in remaining):
            for n, (cost, tree) in plan(remaining, moves+1, 0, evidence).items():
                keep(options, n, size + cost, ["advance", tree])
        for bit, (read, attr) in enumerate(zip(READS, ("office", "zone"))):
            mask = 1 << bit
            if seen & mask:
                continue  # the same command has already returned this value
            groups = defaultdict(list)
            for i, p in zip(remaining, phases):
                groups[getattr(p, attr)].append(i)
            children = {k: plan(tuple(group), moves, seen | mask, valid)
                        for k, group in groups.items()}
            for n, (cost, tree) in combine(children).items():
                keep(options, n, size + cost, [read, tree])
        return options

    by_job = defaultdict(list)
    for i, (_, case) in enumerate(specs):
        by_job[case.workflow].append(i)
    candidates = combine({k: plan(tuple(group), 0, 0, True) for k, group in by_job.items()})
    # Dominance concerns only aggregate action cost and witnessed count.
    best = float("inf")
    frontier = {}
    for witnessed in sorted(candidates, reverse=True):
        cost, tree = candidates[witnessed]
        if cost < best:
            frontier[witnessed] = cost, tree
            best = cost
    return dict(sorted(frontier.items()))


class Tree:
    def __init__(self, program):
        self.program = program
        self.last = None

    def __call__(self, obs):
        if not self.last:
            self.program = self.program[obs["workflow"]]
        elif self.last == "desk":
            self.program = self.program[obs["office"]]
        elif self.last == "look":
            self.program = self.program[obs["zone"]]
        if isinstance(self.program, str):
            return self.program
        self.last, self.program = self.program
        return self.last


def replay(specs, bank, program=None):
    counts = Counter(dict(passed=0, witnessed=0, actions=0))
    errors = Counter()
    for env_type, world in specs:
        actor = Tree(program) if program else Policy("refresh-both")
        with env_type(world, bank) as task:
            obs = task.observe()
            while not obs["done"]:
                obs = task.step(actor(obs))
            result = task.result()
        counts["passed"] += result["passed"]
        counts["witnessed"] += result["witnessed"]
        counts["actions"] += len(result["commands"])
        counts.update(result["commands"])
        errors.update(result["errors"])
    return dict(n=len(specs), **counts, errors=dict(errors))


def study(bank):
    if BUDGET < 9:
        raise ValueError("Two reads at each of three stages plus three decisions must fit")
    rows = {}
    for key, extended in (("original", False), ("second_change", True)):
        specs = family(extended)
        programs = compile_trees(specs, bank)
        frontier = []
        for expected, (cost, program) in programs.items():
            score = replay(specs, bank, program)
            if (score["passed"], score["witnessed"], score["actions"]) != (len(specs), expected, cost):
                raise ValueError("Unreachable program")
            frontier.append(dict(**score, program=program))
        rows[key] = dict(refresh=replay(specs, bank), frontier=frontier)
    base = rows["original"]["frontier"][0]["program"]
    # Same commands and witnesses on the original grid. Only *when* the
    # return policy asks for approval differs. Keep both tied solutions.
    later = {"loan": base["loan"], "return": rows["second_change"]["frontier"][0]["program"]["return"]}
    rows["transfer"] = replay(family(True), bank, base)
    rows["delayed_return"] = dict(original=replay(family(), bank, later),
                                  transfer=replay(family(True), bank, later), program=later)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Compare against the distributed trees")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    rows = study(read_bank())
    if args.check and rows != json.loads((ROOT / "inspection.json").read_bytes()):
        raise SystemExit("Inspection frontier differs")
    if args.out:
        with args.out.open("x", encoding="utf-8", newline="\n") as fp:
            json.dump(rows, fp, indent=2)
            fp.write("\n")
    for name in ("original", "second_change"):
        print(name, "witnesses / total actions", [(x["witnessed"], x["actions"])
                                                  for x in rows[name]["frontier"]])
    print("Transfer representative:", rows["transfer"])
    print("Transfer tied alternative:", rows["delayed_return"]["transfer"])


if __name__ == "__main__":
    main()
