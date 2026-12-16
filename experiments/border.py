"""Replay the same 512 border cases under three rules for an UNKNOWN gauge."""
from __future__ import annotations

import argparse
import csv
from hashlib import sha256
from io import StringIO
from itertools import product
from pathlib import Path

from roboshift.takeover import Handoff, PROCESS, World
from .evidence import DATA, read_extra, required

RULES = ("as-bay", "as-lane", "refer")
MOTION_SHA256 = "c717b72dc409503d343330876e1ac2502dec4b11d1825fea7814b8e95f6c29c4"


def load_bank(folder=DATA):
    payload = (folder / "border.json").read_text(encoding="utf8").encode("utf8")
    if sha256(payload).hexdigest() != MOTION_SHA256:
        raise ValueError("Border motion record changed")
    bank = read_extra(folder, "border")
    for key in {state["image"] for states in bank.values() for state in states}:
        if sha256((folder / "images" / (key + ".png")).read_bytes()).hexdigest() != key:
            raise ValueError(f"Frame mismatch {key}")
    return bank


def cases():
    bits = (False, True)
    for row in product(PROCESS, range(32), bits, bits, bits):
        yield World(*row)


def reachable(world, bank):
    """Evaluator only. Try every possible motion prefix followed by each entry.

    Reads cannot change the job. Put both before each action. The longest
    sequence still fits the nine commands, so this also checks witnessability.
    """
    successes = 0
    for advances, entry in product(range(3), ("close", "hold_bay", "hold_lane")):
        with Handoff(world, bank) as task:
            for action in ("advance",) * advances + (entry,):
                task.step("desk")
                task.step("look")
                task.step(action)
            successes += int(task.result()["witnessed"])
    return successes > 0


def decide(rule, workflow, office, zone, pulses):
    """Only the task's public fields are available to the controller."""
    if rule not in RULES:
        raise ValueError(rule)
    if zone == "UNKNOWN":
        if rule == "refer":
            return "refer-unknown"
        zone = "BAY" if rule == "as-bay" else "LANE"
    action = required(workflow, office, zone)
    if action == "advance" and pulses >= 2:
        return "refer-limit"
    return action


def perform(rule, step):
    """Stop before a third push. A referral leaves the item and job as they are."""
    views = []
    while True:
        step("desk")
        obs = step("look")
        views.append(obs["office"] + "/" + obs["zone"])
        action = decide(rule, obs["workflow"], obs["office"], obs["zone"], obs["pulses"])
        if action.startswith("refer-"):
            return action, views
        if step(action)["done"]:
            return "", views


def score(rule, world, bank):
    """Adjudicate only after the controller has finished, even after an error."""
    with Handoff(world, bank) as task:
        referral, views = perform(rule, task.step)
        if task.done:
            result = task.result()
            passed, witnessed, entry = result["passed"], result["witnessed"], result["entry"]
        else:
            passed, witnessed, entry = False, False, ""
        states = bank[world.surface, world.dropped]
        start = states[0]["truth"]["status"]
        final = states[task.pulses]["truth"]["status"]
        errors = task.error
        if bool(referral) == task.done or not (passed or referral or errors):
            raise ValueError(f"Unclassified outcome {world.key}")
        return dict(
            policy=rule, case=world.key, start=start, final=final, entry=entry,
            referral=referral, observations="|".join(views), commands="|".join(task.commands),
            errors="|".join(errors), passed=int(passed), witnessed=int(witnessed),
            failed=int(bool(errors)), deferred=int(bool(referral) and not errors),
            referred_after_error=int(bool(referral and errors)),
            wrong_entry=int("wrong-location" in errors),
            false_close=int(entry == "close" and "wrong-location" in errors),
            outside=int("advanced-outside-lane" in errors),
            outside_pulses=errors.count("advanced-outside-lane"),
            new_overrun=int(start != "overrun" and final == "overrun"),
            end_overrun=int(final == "overrun"), pulses=task.pulses,
            actions=len(task.commands),
            actions_plus_referral=len(task.commands) + int(bool(referral)),
        )


def tables(bank):
    feasible = {world: int(reachable(world, bank)) for world in cases()}
    runs, summary = [], []
    for rule in RULES:
        rows = [dict(**score(rule, w, bank), reachable=possible)
                for w, possible in feasible.items()]
        if any(r["passed"] > r["reachable"] for r in rows):
            raise ValueError("A pass exceeds the reachability bound")
        runs.extend(rows)
        totals = {k: sum(row[k] for row in rows)
                  for k, v in rows[0].items() if isinstance(v, int)}
        summary.append(dict(policy=rule, n=len(rows), **totals))
    return dict(runs=runs, summary=summary)


def tabulate(out=DATA, write=False):
    for key, rows in tables(load_bank()).items():
        stream = StringIO()
        writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        file = out / f"border_{key}.csv"
        if write:
            out.mkdir(parents=True, exist_ok=True)
            with file.open("x", encoding="utf8", newline="\n") as dst:
                dst.write(stream.getvalue())
        if file.read_text(encoding="utf8") != stream.getvalue():
            raise ValueError(f"Reconstruction differs from {file.name}")
        print(file.name, len(rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DATA, help="location of the two CSV files")
    options = parser.add_mutually_exclusive_group(required=True)
    options.add_argument("--check", action="store_true")
    options.add_argument("--write", action="store_true")
    args = parser.parse_args()
    tabulate(args.out, args.write)
