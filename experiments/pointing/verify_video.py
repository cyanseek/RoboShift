"""Independently reconstruct Test 1 and check all five output files, read only."""
import argparse
import csv
import hashlib
import json
import math
from collections import Counter, defaultdict
from fractions import Fraction
from itertools import product
from pathlib import Path

POLICIES = ["latest", "gesture-nearest", "gesture-velocity",
            "displayed-nearest", "displayed-velocity"]
OMIT = {"drift-chicane", "drift-turn", "motocross-jump", "motocross-bumps", "shooting"}

SOURCES = (
    ("queries.jsonl", "2a38efe048d9a82563cd7d5bb1cf988829243a6ee6b811d0790402252f35bda0"),
    ("trajectories.jsonl", "fc447aab23c688282c5e0d6c06fbf8d7ab00b932655f2cce450d5307727c9846"),
)


def load(root):
    manifest = json.loads((root / "manifest.json").read_bytes())
    records = []
    for filename, digest in SOURCES:
        with (root / filename).open("rb") as f:
            if hashlib.sha256(f.read()).hexdigest() != digest or manifest["sha256"][filename] != digest:
                raise ValueError("Unexpected source hash")
            f.seek(0)
            records.append([row for line in f if (row := json.loads(line))["split"] == "holdout"])
    clicks, videos = records
    if len({v["video_id"] for v in videos}) != 30 or len(videos) != 30:
        raise ValueError("Expected 30 clips")
    return videos, clicks


def nearest(points, p):
    # Coordinates in half-pixels. Report whether several minima are attained.
    ranks = sorted(((x-p[0])**2 + (y-p[1])**2, i) for i, (x, y) in enumerate(points))
    if not ranks:
        return None, False
    return ranks[0][1], len(ranks) > 1 and ranks[0][0] == ranks[1][0]


def replay(sequence, click, first, velocity):
    """Reference recurrence over nonempty observations in a 19-frame window."""
    pos = click
    rate = None
    previous = first
    if not sequence[first] or not sequence[18]:
        return None
    for at in range(first, 19):
        if not sequence[at]:
            continue
        gap = at - previous
        proposal = pos if rate is None else tuple(u + gap*v for u, v in zip(pos, rate))
        pick, _ = nearest(sequence[at], proposal)
        new = sequence[at][pick]
        if velocity and gap:
            step = tuple((u-v)/gap for u, v in zip(new, pos))
            if rate is None:
                rate = step
            else:
                # Match binary64 subtraction in the frozen 1 - gain expression.
                rate = tuple(.8*d + (1-.8)*v for d, v in zip(step, rate))
        previous, pos = at, new
    return pick


def reconstruct(video, clicks):
    w, h = video["width"], video["height"]
    xy, truth, duplicate = [], [], set()
    for at, f in enumerate(video["frames"]):
        objects = []
        for obj in f["objects"]:
            if obj["xyxy"] is None:
                continue
            l, t, r, b = obj["xyxy"]
            bounds = (round(l*w), round(t*h), round(r*w), round(b*h))
            centre = (bounds[0]+bounds[2], bounds[1]+bounds[3])
            objects.append((centre, bounds, obj["track_id"]))
        ordered = sorted(objects, key=lambda obj: (obj[0], obj[1]))
        xy.append([obj[0] for obj in ordered])
        truth.append([obj[2] for obj in ordered])
        if max(Counter(xy[-1]).values(), default=0) > 1:
            duplicate.add(at)

    # Enumerate by visible boxes, not query eligibility or arrival annotations.
    groups = {(lag, sub): defaultdict(set) for lag, sub in product((0, 6), ("all", "visible", "multi"))}
    for end in range(18, len(xy)):
        start = end-18
        window = xy[start:end+1]
        for target in truth[start]:
            event = (start, target)
            x, y = clicks.pop(event)
            p = (round(2*w*x), round(2*h*y))
            visible = target in truth[end]
            correct_index = truth[end].index(target) if visible else -1
            filters = ["all"]
            if visible:
                filters.append("visible")
                if len(xy[end]) > 1:
                    filters.append("multi")
            for lag in (0, 6):
                chosen = [replay(window, p, a, v) for a, v in
                          [(18, False), (lag, False), (lag, True), (0, False), (0, True)]]
                flags = {"n": True, "invisible": not visible, "tied_receipt": end in duplicate,
                         "tied_history": not duplicate.isdisjoint(range(start, end+1)),
                         "tied_shown_nearest": nearest(window[0], p)[1],
                         "tied_gesture_nearest": nearest(window[lag], p)[1],
                         "tied_latest_nearest": nearest(window[18], p)[1]}
                for sub in filters:
                    data = groups[lag, sub]
                    for key, value in flags.items():
                        if value:
                            data[key].add(event)
                    for name, idx in zip(POLICIES, chosen):
                        result = "abstain" if idx is None else "correct" if idx == correct_index else "wrong"
                        data[name, result].add(event)
    if any(t + 18 < len(xy) for t, _ in clicks):
        raise ValueError("Unexpected eligible query")
    return groups, dict(frames=len(xy), tied_frames=len(duplicate))


def reference(videos, queries):
    lookup = defaultdict(dict)
    for q in queries:
        table = lookup[q["video_id"]]
        key = (q["frame"], q["track_id"])
        if key in table:
            raise ValueError("Repeated query")
        table[key] = q["point"]
    scores, pairs, info = {}, {}, {}
    for v in videos:
        vid = v["video_id"]
        groups, info[vid] = reconstruct(v, lookup[vid])
        for (lag, subset), data in groups.items():
            prefix = (vid, str(lag), subset)
            all_events = data["n"]
            for a in POLICIES:
                stats = {k: len(data[k]) for k in ("n", "invisible", "tied_history", "tied_receipt",
                                                  "tied_shown_nearest", "tied_gesture_nearest",
                                                  "tied_latest_nearest")}
                stats.update({k: len(data[a, k]) for k in ("correct", "wrong", "abstain")})
                scores[prefix + (a,)] = stats
                for b in POLICIES:
                    left, right = data[a, "correct"], data[b, "correct"]
                    pairs[prefix + (a, b)] = dict(n=len(all_events), gains=len(right-left),
                                                  losses=len(left-right), both_correct=len(left & right),
                                                  both_failed=len(all_events - left - right))
    meta = dict(fps=24, receipt_frames=18, lag_frames=[6, 0], controllers=POLICIES,
                excluded=sorted(set(info) & OMIT), videos=info)
    return scores, pairs, meta


def aggregate(table, paired):
    pooled = defaultdict(list)
    for (vid, *rest), row in table.items():
        for cohort in ("holdout", "sensitivity"):
            group = pooled[(cohort, *rest)]
            if row["n"] and (cohort == "holdout" or vid not in OMIT):
                group.append(row)

    def fraction(row):
        num = row["gains"]-row["losses"] if paired else row["correct"]
        return Fraction(num, row["n"])

    result = {}
    for key, group in pooled.items():
        total = {k: sum(r[k] for r in group) for k in next(iter(table.values()))}
        total["clips"] = len(group)
        suffix = "_delta" if paired else ""
        total["micro"+suffix] = float(fraction(total)) if group else None
        total["macro"+suffix] = float(sum(map(fraction, group))/len(group)) if group else None
        result[key] = total
    return result


def check_csv(file, keys, expected):
    seen = set()
    with file.open(encoding="utf-8", newline="") as stream:
        rows = csv.DictReader(stream)
        fields = keys + list(next(iter(expected.values())))
        if sorted(rows.fieldnames or []) != sorted(fields):
            raise ValueError(f"{file.name}: header mismatch")
        for row in rows:
            key = tuple(row.pop(k) for k in keys)
            if key in seen or key not in expected or None in row:
                raise ValueError(f"{file.name}: invalid or repeated key")
            seen.add(key)
            for field, value in expected[key].items():
                got = row[field]
                if isinstance(value, float):
                    matches = math.isclose(float(got), value, rel_tol=0, abs_tol=1e-14)
                else:
                    matches = got == ("" if value is None else str(value))
                if not matches:
                    raise ValueError(f"{file.name}: {key} {field}: {got!r} != {value!r}")
    if len(seen) != len(expected):
        raise ValueError(f"{file.name}: incomplete table")
    return len(seen)


def verify(videos, queries, out):
    scores, pairs, meta = reference(videos, queries)
    if json.loads((out / "metadata.json").read_bytes()) != meta:
        raise ValueError("metadata mismatch")
    counts = {}
    for paired, data, by_video, summary in [(False, scores, "by_video.csv", "summary.csv"),
                                             (True, pairs, "pairs_by_video.csv", "pairs.csv")]:
        keys = ["lag_frames", "subset"] + (["baseline", "candidate"] if paired else ["controller"])
        counts[by_video] = check_csv(out / by_video, ["video_id"]+keys, data)
        counts[summary] = check_csv(out / summary, ["cohort"]+keys, aggregate(data, paired))
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True, help="Existing results directory")
    args = parser.parse_args()
    print(json.dumps({"verified_rows": verify(*load(args.input), args.out)}))
