"""Test 1. Score all frozen selectors on DAVIS validation annotations."""
import argparse
import csv
import hashlib
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

NAMES = ("latest", "gesture-nearest", "gesture-velocity",
         "displayed-nearest", "displayed-velocity")
LAGS = (6, 0)  # display to gesture; receipt stays fixed
DELAY = 18
SUBSETS = ("all", "visible", "multi")
EXCLUDE = {"drift-turn", "drift-chicane", "motocross-bumps", "motocross-jump", "shooting"}
HASHES = {
    "trajectories.jsonl": "fc447aab23c688282c5e0d6c06fbf8d7ab00b932655f2cce450d5307727c9846",
    "queries.jsonl": "2a38efe048d9a82563cd7d5bb1cf988829243a6ee6b811d0790402252f35bda0",
}

EXPECTED = dict(sha256=HASHES, replay_fps=24, videos=90, masks=6208, lag_frames=[6, 12, 24, 36],
                mask_digest="59646c4f14c82695857d12d6ac48437f22057b384f1d8a35ddf72a942be12582")


def read_inputs(root):
    manifest = json.loads((root / "manifest.json").read_bytes())
    if manifest != EXPECTED:
        raise ValueError("Unexpected extraction manifest")

    def holdout(name):
        data = (root / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != EXPECTED["sha256"][name]:
            raise ValueError(f"Digest mismatch: {name}")
        for line in data.splitlines():
            row = json.loads(line)
            if row["split"] == "holdout":
                yield row

    clips = list(holdout("trajectories.jsonl"))
    ids = {t["video_id"] for t in clips}
    if len(clips) != 30 or len(ids) != 30 or len(ids - EXCLUDE) != 27:
        raise ValueError("Unexpected holdout split")
    queries = defaultdict(list)
    for q in holdout("queries.jsonl"):
        if q["video_id"] not in ids:
            raise ValueError("Query outside holdout")
        queries[q["video_id"]].append(q)
    return [(t, queries[t["video_id"]]) for t in clips]


def grid(value, size, offset=0):
    # Undo normalization on the exact pixel lattice before measuring ties.
    v = value * size - offset
    i = round(v)
    if not 0 <= i <= size or abs(v - i) > 1e-7 or (offset and i == size):
        raise ValueError("Off-grid pixel coordinate")
    return i + offset


def prepare(t):
    """Keep the endpoint identity lookup separate from immutable geometry."""
    if t["fps"] != 24 or t["split"] != "holdout":
        raise ValueError("Expected holdout at 24 fps")
    w, h = t["width"], t["height"]
    frames, labels = [], []
    for i, frame in enumerate(t["frames"]):
        if frame["frame"] != i:
            raise ValueError("Missing or reordered frame")
        entries = []
        for obj in frame["objects"]:
            if obj["visible"]:
                box = tuple(grid(v, size) for v, size in zip(obj["xyxy"], (w, h, w, h)))
                l, top, r, b = box
                if l >= r or top >= b:
                    raise ValueError("Empty visible box")
                entries.append((((l+r)/2, (top+b)/2), box, obj["track_id"]))
        # Equal centres use bounds, then stable source order only in the key to grading.
        entries.sort(key=lambda item: item[:2])
        frames.append((i, tuple(e[0] for e in entries)))
        labels.append(tuple(e[2] for e in entries))
    return tuple(frames), labels


def pointer_tie(xy, pointer):
    x, y = pointer
    distances = [(a-x)**2 + (b-y)**2 for a, b in xy]
    return len(distances) > 1 and distances.count(min(distances)) > 1


def predict(choose, history, shown, gesture, pointer):
    result = tuple(choose(name, history, shown, gesture, pointer) for name in NAMES)
    for k in result:
        if k is not None and (type(k) is not int or not 0 <= k < len(history[-1][1])):
            raise ValueError("Selector returned an invalid receipt index")
    return result


def score_clip(t, queries, choose):
    frames, labels = prepare(t)
    tied = [len(set(xy)) < len(xy) for _, xy in frames]
    pending = {(i, target) for i in range(len(frames)-DELAY) for target in labels[i]}
    # One histogram of joint outcomes per cell. No per-click log.
    cells = {(lag, subset): (Counter(), Counter()) for lag in LAGS for subset in SUBSETS}
    for q in queries:
        shown, target = q["frame"], q["track_id"]
        end = shown + DELAY
        if q["video_id"] != t["video_id"] or q["split"] != "holdout":
            raise ValueError("Mismatched query")
        if end >= len(frames):
            continue
        if (shown, target) not in pending:
            raise ValueError("Duplicate or invalid start")
        pending.remove((shown, target))
        x, y = q["point"]
        pointer = (grid(x, t["width"], .5), grid(y, t["height"], .5))
        history = frames[shown:end+1]
        for lag in LAGS:
            picks = predict(choose, history, shown, shown+lag, pointer)
            final = labels[end]
            visible = target in final
            outcomes = tuple(None if k is None else final[k] == target for k in picks)
            diagnostics = dict(n=1, invisible=int(not visible),
                               tied_history=int(any(tied[shown:end+1])),
                               tied_receipt=int(tied[end]),
                               tied_shown_nearest=int(pointer_tie(history[0][1], pointer)),
                               tied_gesture_nearest=int(pointer_tie(history[lag][1], pointer)),
                               tied_latest_nearest=int(pointer_tie(history[-1][1], pointer)))
            for subset in SUBSETS:
                if subset != "all" and not visible:
                    continue
                if subset == "multi" and len(final) < 2:
                    continue
                counts, joint = cells[lag, subset]
                counts.update(diagnostics)
                joint[outcomes] += 1
    if pending:
        raise ValueError("Missing eligible starts")
    return cells, {"frames": len(frames), "tied_frames": sum(tied)}


DIAGNOSTICS = ("n", "invisible", "tied_history", "tied_receipt",
               "tied_shown_nearest", "tied_gesture_nearest", "tied_latest_nearest")


def clip_rows(video_id, cells):
    scores, pairs = [], []
    for (lag, subset), (counts, joint) in cells.items():
        key = dict(video_id=video_id, lag_frames=lag, subset=subset)
        n = counts["n"]
        for i, name in enumerate(NAMES):
            correct = sum(v for z, v in joint.items() if z[i])
            abstain = sum(v for z, v in joint.items() if z[i] is None)
            scores.append(dict(**key, controller=name, **{k: counts[k] for k in DIAGNOSTICS},
                               correct=correct, wrong=n-correct-abstain, abstain=abstain))
            for j, other in enumerate(NAMES):
                both = sum(v for z, v in joint.items() if z[i] and z[j])
                gains = sum(v for z, v in joint.items() if not z[i] and z[j])
                losses = correct - both
                pairs.append(dict(**key, baseline=name, candidate=other, n=n, gains=gains,
                                  losses=losses, both_correct=both, both_failed=n-both-gains-losses))
    return scores, pairs


def summarize(rows, paired):
    dims = ("lag_frames", "subset") + (("baseline", "candidate") if paired else ("controller",))
    fields = (("n", "gains", "losses", "both_correct", "both_failed") if paired
              else DIAGNOSTICS + ("correct", "wrong", "abstain"))
    groups = defaultdict(list)
    for row in rows:
        groups[tuple(row[k] for k in dims)].append(row)
    for cohort in ("holdout", "sensitivity"):
        for key, group in groups.items():
            valid = [r for r in group if r["n"] and
                     (cohort == "holdout" or r["video_id"] not in EXCLUDE)]
            total = {k: sum(r[k] for r in valid) for k in fields}
            out = dict(cohort=cohort, **dict(zip(dims, key)), clips=len(valid), **total)
            if paired:
                deltas = [(r["gains"] - r["losses"])/r["n"] for r in valid]
                out.update(macro_delta=math.fsum(deltas)/len(valid) if valid else None,
                           micro_delta=(total["gains"]-total["losses"])/total["n"] if valid else None)
            else:
                out.update(macro=math.fsum(r["correct"]/r["n"] for r in valid)/len(valid)
                           if valid else None,
                           micro=total["correct"]/total["n"] if valid else None)
            yield out


def evaluate(inputs, choose, out):
    scores, pairs, info = [], [], {}
    for t, queries in inputs:
        vid = t["video_id"]
        cells, info[vid] = score_clip(t, queries, choose)
        a, b = clip_rows(vid, cells)
        scores.extend(a)
        pairs.extend(b)
    out.mkdir(parents=True, exist_ok=False)
    for filename, rows in (("by_video.csv", scores), ("pairs_by_video.csv", pairs),
                           ("summary.csv", list(summarize(scores, False))),
                           ("pairs.csv", list(summarize(pairs, True)))):
        with (out / filename).open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    metadata = dict(fps=24, receipt_frames=DELAY, lag_frames=LAGS, controllers=NAMES,
                    excluded=sorted(EXCLUDE.intersection(info)), videos=info)
    (out / "metadata.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Output directory must be new")
    if __package__:
        from . import selector
    else:
        import selector
    if selector.NAMES != NAMES:
        raise ValueError("Controller list changed")
    evaluate(read_inputs(args.input), selector.choose, args.out)


if __name__ == "__main__":
    main()
