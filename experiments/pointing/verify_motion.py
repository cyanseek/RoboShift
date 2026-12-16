"""Recount the recorded RoboShift pointing trials with Python 3.10+."""

import argparse
import csv
import gzip
import json
import math
from collections import defaultdict
from hashlib import sha256
from itertools import product
from pathlib import Path
from typing import NamedTuple

DELAYS_PATH = Path(__file__).resolve().with_name("delays.csv")
DEFAULT_FOLDER = Path(__file__).resolve().parents[2] / "results" / "pointing"
CONTROLS = {"straight", "left35", "right35", "delay100", "short65", "away35", "clearance"}
ORDINARY = "gesture-velocity"
PAIRED = "displayed-velocity"


class Score(NamedTuple):
    correct: bool
    touched: bool
    wrong_contact: bool
    pushed: bool
    disturbed: bool
    strict: bool


def grade(sample, twin, target, owner):
    qpos, _, impulse = sample
    others = set(range(3)) - {target}
    touched = impulse[target] >= 0.0005
    wrong = any(impulse[i] >= 0.0005 for i in others)
    advance = qpos[2 * target + 1] - twin[target][1]
    pushed = touched and not wrong and advance >= 0.025
    disturbed = any(math.dist(qpos[2*i:2*i+2], twin[i]) >= 0.025 for i in others)
    return Score(owner == target, touched, wrong, pushed, disturbed, pushed and not disturbed)


def nearest(points, x, y):
    def distance(i):
        dx, dy = points[i][0] - x, points[i][1] - y
        return dx * dx + dy * dy

    return min(range(len(points)), key=distance)


def track(history, pointer, start, velocity=True):
    """Yield sorted indices. All frames in the physical grid have three detections."""
    when, frame = history[start]
    index = nearest(frame, *pointer)
    yield index
    x, y = frame[index]
    vx = vy = 0.0
    for k in range(start + 1, len(history)):
        tick, frame = history[k]
        dt = tick - when
        index = nearest(frame, x + vx * dt, y + vy * dt)
        yield index
        a, b = frame[index]
        if velocity:
            weight = 1.0 if k == start + 1 else 0.8
            vx = weight * (a - x) / dt + (1 - weight) * vx
            vy = weight * (b - y) / dt + (1 - weight) * vy
        x, y, when = a, b, tick


def schedule(rows):
    by_receipt = defaultdict(list)
    for row in rows:
        for callback in ("partial", "final"):
            ticks = math.ceil(float(row[callback + "_after_cue_ms"]) / 50)
            for lag in (0, 5, 10):
                by_receipt[ticks + lag].append((callback, row["id"], lag))
    return by_receipt


def grid(receipts):
    speeds = {"still": [0], "convoy": [30, 75], "impact": [30, 75], "pass": [30, 75]}
    return {(family, layout, speed, interval, tick)
            for family, values in speeds.items()
            for layout, speed, interval, tick in product(range(8, 12), values, (50, 250), receipts)}


def contrast(before, after):
    return (not before and after, before and not after, before and after, not before and not after)


class Table:
    def __init__(self, keys, fields):
        self.keys = keys.split()
        self.fields = fields.split()
        self.counts = defaultdict(lambda: [0] * len(self.fields))

    def add(self, key, values):
        totals = self.counts[key]
        if len(values) != len(totals):
            raise ValueError(f'wrong metric count for {key}')
        for i, value in enumerate(values):
            totals[i] += value

    def check(self, stream, name):
        rows = csv.reader(stream)
        if next(rows, None) != self.keys + self.fields:
            raise ValueError(f"{name} header mismatch")
        seen = set()
        for row in rows:
            key = tuple(row[:len(self.keys)])
            if key in seen or key not in self.counts:
                raise ValueError(f"{name} duplicate or unexpected key {key}")
            seen.add(key)
            for field, value, total in zip(self.fields, row[len(key):], self.counts[key], strict=True):
                if value != str(total):
                    raise ValueError(f"{name} {key} {field} contains {value}, expected {total}")
        if missing := self.counts.keys() - seen:
            raise ValueError(f"{name} missing {min(missing)}")
        print(f"{name} matched {len(seen)} rows")


def tables():
    group = "callback lag grouping level"
    body = "n " + " ".join(Score._fields)
    motion = "callback lag family ms"
    changes = " ".join(f"{field}_{bits}" for field in ("correct", "wrong_contact", "strict")
                       for bits in ("01", "10", "11", "00"))
    return {
        "actions": Table(group + " selector", body),
        "changes": Table(group, "n different " + changes),
        "motion": Table(motion + " control", body + " late_gain late_loss new_wrong new_disturbance"),
        "motion_pairs": Table(motion + " baseline candidate", "n gain loss both neither"),
        "timing": Table("gesture_ms family", "n anchor_diff receipt_diff gesture_correct "
                        "displayed_correct gesture_strict displayed_strict strict_gain strict_loss "
                        "correct_gain correct_loss"),
    }


def add_actions(out, callback, cue, lag, bucket, family, interval, choices, scores):
    first, second = choices[ORDINARY], choices[PAIRED]
    a, b = scores[first], scores[second]
    delta = (1, first != second, *contrast(a.correct, b.correct),
             *contrast(a.wrong_contact, b.wrong_contact), *contrast(a.strict, b.strict))
    groups = [(bucket, "all", "all"), (bucket, "cue", cue), (bucket, "motion", family),
              (bucket, "interval", str(interval)), (str(50 * lag), "lag", "all")]
    for group in groups:
        out["changes"].add((callback, *group), delta)
        for name, index in choices.items():
            out["actions"].add((callback, *group, name), (1, *scores[index]))


def add_motion(out, callback, bucket, family, results):
    for level, ms in product(("all", family), (850, 1050)):
        key = callback, bucket, level, str(ms)
        for name, pair in results.items():
            early, current = pair[850], pair[ms]
            out["motion"].add((*key, name), (
                1, *current, *contrast(early.strict, current.strict)[:2],
                current.wrong_contact and not early.wrong_contact,
                current.disturbed and not early.disturbed))
            for base in ("straight", "clearance"):
                if base != name:
                    wins = contrast(results[base][ms].strict, current.strict)
                    out["motion_pairs"].add((*key, base, name), (1, *wins))


def add_timing(table, family, history, pointer, trace, scores):
    shown = scores[trace[-1]]
    for k, (tick, _) in enumerate(history):
        path = list(track(history, pointer, k))
        gesture = scores[path[-1]]
        band = "0-250" if tick <= 5 else "300-500" if tick <= 10 else "550+"
        for group in ("all", family):
            table.add((band, group), (
                1, path[0] != trace[k], path[-1] != trace[-1], gesture.correct, shown.correct,
                gesture.strict, shown.strict, *contrast(gesture.strict, shown.strict)[:2],
                *contrast(gesture.correct, shown.correct)[:2]))


def validate_record(line, d, c, refs):
    canonical = json.dumps(d, sort_keys=True, separators=(",", ":")).encode()
    if sha256(canonical).hexdigest() != c["source"]:
        raise ValueError(f"line {line} mismatched histories")
    _, _, _, interval, end = d["scene"]
    ticks = [*range(0, end, interval // 50), end]
    if [t for t, _ in d["history"]] != ticks or sorted(d["owners"]) != [0, 1, 2]:
        raise ValueError(f"line {line} invalid ticks or owner map")
    if len(d["pointers"]) != 3 or any(len(f) != 3 or sorted(f) != f for _, f in d["history"]):
        raise ValueError(f"line {line} invalid detections or pointers")
    for indices in refs.values():
        if len(indices) != 3 or any(type(i) is not int or not 0 <= i < len(c["paths"]) for i in indices):
            raise ValueError(f"line {line} invalid path references")
    for i, index in enumerate(refs["straight"]):
        path = d["paths"][str(i)]
        if path["undriven"] != d["paths"]["0"]["undriven"]:
            raise ValueError(f"line {line} inconsistent twins")
        if path["samples"][-1] != c["paths"][index]["t850"]:
            raise ValueError(f"line {line} inconsistent straight stroke")
    if any(p["t850"][1] != p["t1050"][1] for p in c["paths"]):
        raise ValueError(f"line {line} changed hold command")


def recount(out, d, c, refs, assignments, losses):
    family, layout, speed, interval, tick = d["scene"]
    history = d["history"]
    frames = {t: k for k, (t, _) in enumerate(history)}
    twins = {850: d["paths"]["0"]["undriven"], 1050: c["coast"]}
    for target, pointer in enumerate(d["pointers"]):
        scores = [grade(d["paths"][str(i)]["samples"][-1], twins[850], target, owner)
                  for i, owner in enumerate(d["owners"])]
        trace = list(track(history, pointer, 0))
        chosen = trace[-1]
        results = {}
        for name, indices in refs.items():
            path = c["paths"][indices[chosen]]
            results[name] = {ms: grade(path[f"t{ms}"], twin, target, d["owners"][chosen])
                             for ms, twin in twins.items()}
        if "timing" in out:
            add_timing(out["timing"], family, history, pointer, trace, scores)

        choices = {"latest": nearest(history[-1][1], *pointer), PAIRED: chosen,
                   "displayed-nearest": list(track(history, pointer, 0, False))[-1]}
        for callback, cue, lag in assignments:
            bucket = "positive" if lag else "zero"
            choices[ORDINARY] = list(track(history, pointer, frames[lag]))[-1]
            choices["gesture-nearest"] = list(track(history, pointer, frames[lag], False))[-1]
            add_actions(out, callback, cue, lag, bucket, family, interval, choices, scores)
            add_motion(out, callback, bucket, family, results)
            clear = results["clearance"]
            if callback == "final" and lag and clear[850].strict and not clear[1050].strict:
                key = family, layout, speed, tick, target
                # Check agreement of both recorded twins across sensor intervals.
                signature = [d["paths"]["0"]["samples"][0][0], twins]
                losses[key].append((interval, cue, lag * 50, signature))


def verify(folder, delays):
    meta = json.loads((folder / "controllers.json").read_text(encoding="utf-8"))
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    order = meta["order"]
    if len(order) != 7 or set(order) != CONTROLS:
        raise ValueError("unexpected controller list")
    delay_bytes = delays.read_bytes().replace(b"\r\n", b"\n")
    if sha256(delay_bytes).hexdigest() != manifest["files"]["delays.csv"]:
        raise ValueError("cue timing digest mismatch")
    with delays.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    if len(rows) != 9 or len({row["id"] for row in rows}) != 9:
        raise ValueError("expected nine distinct cues")
    assignments = schedule(rows)
    pending = grid(assignments)
    for stem, info in (("controllers", meta), ("dynamics", manifest)):
        digest = sha256((folder / f"{stem}.jsonl.gz").read_bytes()).hexdigest()
        if digest != info["sha256"] or info["histories"] != len(pending):
            raise ValueError(f"{stem} digest or history count mismatch")

    out = tables()
    if not (folder / "timing.csv").exists():
        del out["timing"]
        print("timing.csv absent, skipping optional check")
    losses = defaultdict(list)
    with gzip.open(folder / "dynamics.jsonl.gz") as dynamics, \
            gzip.open(folder / "controllers.jsonl.gz") as controls:
        for line, (a, b) in enumerate(zip(dynamics, controls, strict=True), 1):
            d, c = json.loads(a), json.loads(b)
            scene = tuple(d["scene"])
            if scene not in pending:
                raise ValueError(f"line {line} duplicate or unexpected scene {scene}")
            pending.remove(scene)
            refs = dict(zip(order, c["refs"], strict=True))
            validate_record(line, d, c, refs)
            recount(out, d, c, refs, assignments[scene[-1]], losses)
    if pending:
        raise ValueError(f"missing scene {min(pending)}")
    for stem, table in out.items():
        with (folder / f"{stem}.csv").open(encoding="utf-8", newline="") as stream:
            table.check(stream, stem + ".csv")

    count = sum(map(len, losses.values()))
    print(f"Clearance (final, positive lag) had {count} late losses across {len(losses)} scene-target pairs")
    print("(family, layout, mm/s, receipt tick, target) x count [(interval ms, cue, lag ms)]")
    for key, cases in sorted(losses.items()):
        if any(case[-1] != cases[0][-1] for case in cases):
            raise ValueError(f"inconsistent state or twins for {key}")
        print(f"{key} x{len(cases)}", [(i, cue, lag) for i, cue, lag, _ in cases])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=DEFAULT_FOLDER)
    parser.add_argument("--delays", type=Path, default=DELAYS_PATH)
    args = parser.parse_args()
    try:
        verify(args.folder, args.delays)
    except OSError as exc:
        parser.exit(1, f"Cannot read input {Path(exc.filename).name if exc.filename else ''}\n")
    except (EOFError, KeyError, ValueError, IndexError, TypeError, csv.Error) as exc:
        parser.exit(1, f"Verification failed: {exc}\n")


if __name__ == "__main__":
    main()
