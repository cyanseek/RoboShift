"""Audit RoboShift's released video counts without images or model inference.

Usage: python check_tables.py [--folder results/pointing/video] [--json]
This checks internal consistency. Per-click outcomes cannot be recovered from counts.
"""

import argparse
import csv
import json
import math
from itertools import product
from pathlib import Path

CONTROLLERS = ("latest", "gesture-nearest", "gesture-velocity",
               "displayed-nearest", "displayed-velocity")
LAGS = ("6", "0")
SUBSETS = ("all", "visible", "multi")
EXCLUDED = {"drift-chicane", "motocross-jump", "shooting"}
# Frame counts transcribed from the release manifest. No outcome totals are pinned.
FRAMES = {
    "bike-packing": 69, "blackswan": 50, "bmx-trees": 80, "breakdance": 84,
    "camel": 90, "car-roundabout": 75, "car-shadow": 40, "cows": 104,
    "dance-twirl": 90, "dog": 60, "dogs-jump": 66, "drift-chicane": 52,
    "drift-straight": 50, "goat": 90, "gold-fish": 78, "horsejump-high": 50,
    "india": 81, "judo": 34, "kite-surf": 50, "lab-coat": 47, "libby": 49,
    "loading": 50, "mbike-trick": 79, "motocross-jump": 40,
    "paragliding-launch": 80, "parkour": 100, "pigs": 79, "scooter-black": 43,
    "shooting": 40, "soapbox": 99,
}
COHORTS = {"holdout": FRAMES, "sensitivity": sorted(FRAMES.keys() - EXCLUDED)}
COMMON = ("n", "invisible", "tied_history", "tied_receipt", "tied_shown_nearest",
          "tied_gesture_nearest", "tied_latest_nearest")
SCORES = COMMON + ("correct", "wrong", "abstain")
PAIRS = ("n", "gains", "losses", "both_correct", "both_failed")
FOCUS = ("gesture-velocity", "displayed-velocity")


def require(ok, where, issue):
    if not ok:
        raise ValueError(f"{where}: {issue}")


def unique_object(items):
    obj = dict(items)
    require(len(obj) == len(items), "metadata.json", "duplicate key")
    return obj


def check_metadata(folder):
    data = json.loads((folder / "metadata.json").read_text(encoding="utf-8-sig"),
                      object_pairs_hook=unique_object)
    expected = {
        "fps": 24, "receipt_frames": 18, "lag_frames": [6, 0],
        "controllers": list(CONTROLLERS), "excluded": sorted(EXCLUDED),
        "videos": {v: {"frames": n, "tied_frames": 0} for v, n in FRAMES.items()},
    }
    require(isinstance(data, dict), "metadata.json", "expected an object")
    require(data.keys() == expected.keys(), "metadata.json", "invalid fields")
    for name, value in expected.items():
        require(json.dumps(data.get(name), sort_keys=True) == json.dumps(value, sort_keys=True),
                "metadata.json", f"unexpected {name}")


def read_table(path, fields, dimensions, counts, rates=()):
    """Use the full Cartesian product, including zero-size cells and self-pairs."""
    remaining = set(product(*dimensions))
    rows = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        header = fields + counts + rates
        require(sorted(reader.fieldnames or []) == sorted(header), path.name, "invalid header")
        for row in reader:
            where = f"{path.name}:{reader.line_num}"
            require(None not in row and None not in row.values(), where, "invalid row width")
            key = tuple(row[k] for k in fields)
            require(key in remaining, where, "duplicate or unexpected key")
            remaining.remove(key)
            for k in counts:
                require(row[k].isascii() and row[k].isdecimal(), where, f"invalid count {k}")
            rows[key] = {k: int(row[k]) for k in counts}
            for k in rates:
                try:
                    rows[key][k] = float(row[k])
                except ValueError:
                    raise ValueError(f"{where}: invalid rate {k}") from None
    if remaining:
        raise ValueError(f"{path.name}: missing {min(remaining)}")
    return rows


def check_clips(scores, pairs):
    for (v, lag, subset, controller), row in scores.items():
        key = v, lag, subset
        n = row["n"]
        require(n == row["correct"] + row["wrong"] + row["abstain"], (*key, controller),
                "incorrect outcome partition")
        ref = scores[(*key, "latest")]
        require(all(row[k] == ref[k] for k in COMMON), key, "inconsistent inputs")
        require(not any(row[k] for k in COMMON[2:]), key, "unexpected ties in this release")
        if lag == "0":
            twin = controller.replace("gesture-", "displayed-")
            require(row == scores[v, "6", subset, twin], (*key, controller), "zero-lag control")
        if subset == "all":
            visible = scores[v, lag, "visible", controller]
            multi = scores[v, lag, "multi", controller]
            require(n > 0 and n - row["invisible"] == visible["n"]
                    and row["correct"] == visible["correct"], key, "invisible endpoints")
            require(all(row[k] >= visible[k] >= multi[k] for k in SCORES),
                    key, "non-nested counts")
            require(visible["wrong"] == multi["wrong"], key, "wrong sole visible choice")
        else:
            require(row["invisible"] == 0, key, "invisible target in visible subset")

    for (v, lag, subset, a, b), row in pairs.items():
        key = v, lag, subset, a, b
        left, right = scores[v, lag, subset, a], scores[v, lag, subset, b]
        gain, loss, both, failed = (row[k] for k in PAIRS[1:])
        require(row["n"] == left["n"] == gain + loss + both + failed
                and both + loss == left["correct"] and both + gain == right["correct"],
                key, "pair totals or marginals")
        reverse = pairs[v, lag, subset, b, a]
        require(reverse["gains"] == loss and reverse["losses"] == gain, key, "reverse pair")
        if a == b:
            require(gain == loss == 0, key, "self-pair changed")
        if subset == "all":
            visible = pairs[v, lag, "visible", a, b]
            multi = pairs[v, lag, "multi", a, b]
            require(failed - visible["both_failed"] == left["invisible"]
                    and all(row[k] >= visible[k] >= multi[k] for k in PAIRS),
                    key, "non-nested pair counts")
        if lag == "0":
            # With no display lag each gesture controller has its displayed twin.
            x, y = (name.replace("gesture-", "displayed-") for name in (a, b))
            require(row == pairs[v, "6", subset, x, y], key, "zero-lag control")
        # A failure on a and success on b must cross this boundary via any third controller.
        for mid in CONTROLLERS:
            require(gain <= pairs[v, lag, subset, a, mid]["gains"]
                    + pairs[v, lag, subset, mid, b]["gains"], key, f"inconsistent with {mid}")


def aggregate(rows, counts):
    eligible = [r for r in rows if r["n"]]
    require(eligible, "aggregate", "no eligible clips")
    totals = {k: sum(r[k] for r in eligible) for k in counts}
    paired = "gains" in counts

    def numerator(r):
        return r["gains"] - r["losses"] if paired else r["correct"]

    suffix = "_delta" if paired else ""
    totals["clips"] = len(eligible)
    totals["macro" + suffix] = math.fsum(numerator(r) / r["n"] for r in eligible) / len(eligible)
    totals["micro" + suffix] = numerator(totals) / totals["n"]
    return totals


def check_totals(folder, file, source, fields, dimensions, counts, rates):
    totals = read_table(folder / file, ("cohort",) + fields, (COHORTS,) + dimensions,
                        ("clips",) + counts, rates)
    for (cohort, *cell), actual in totals.items():
        rows = [source[(v, *cell)] for v in COHORTS[cohort]]
        for name, value in aggregate(rows, counts).items():
            ok = (math.isclose(actual[name], value, rel_tol=0, abs_tol=1e-12)
                  if name in rates else actual[name] == value)
            require(ok, (file, cohort, *cell), f"{name} expected {value}, got {actual[name]}")
    return len(totals)


def audit(folder):
    check_metadata(folder)
    base = ("lag_frames", "subset")
    dims = (LAGS, SUBSETS)
    single = base + ("controller",)
    paired = base + ("baseline", "candidate")
    one = dims + (CONTROLLERS,)
    two = one + (CONTROLLERS,)
    scores = read_table(folder / "by_video.csv", ("video_id",) + single,
                        (FRAMES,) + one, SCORES)
    pairs = read_table(folder / "pairs_by_video.csv", ("video_id",) + paired,
                       (FRAMES,) + two, PAIRS)
    check_clips(scores, pairs)
    checked = {
        "by_video": len(scores), "pairs_by_video": len(pairs),
        "summary": check_totals(folder, "summary.csv", scores, single, one, SCORES,
                                ("macro", "micro")),
        "pairs": check_totals(folder, "pairs.csv", pairs, paired, two, PAIRS,
                              ("macro_delta", "micro_delta")),
    }
    return checked, pairs


def describe(pairs):
    """All deltas are fractions. Rank clips by their contribution to the macro delta."""
    def rows(videos, lag="6", subset="all"):
        return {v: pairs[(v, lag, subset, *FOCUS)] for v in videos}

    clips = []
    for video, r in rows(FRAMES).items():
        net = r["gains"] - r["losses"]
        clips.append(dict(video_id=video, **r, net=net, delta=net / r["n"]))
    clips.sort(key=lambda r: -r["delta"])
    omitted = {v: aggregate(rows(FRAMES.keys() - {v}).values(), PAIRS) for v in FRAMES}
    ranges = {}
    for k in ("macro_delta", "micro_delta"):
        values = [(r[k], v) for v, r in omitted.items()]
        ranges[k] = {name: {"value": x, "omitted": v}
                     for name, (x, v) in (("min", min(values)), ("max", max(values)))}
    return {
        "baseline": FOCUS[0], "candidate": FOCUS[1], "lag_frames": 6,
        "holdout": aggregate(clips, PAIRS),
        "visible": aggregate(rows(FRAMES, subset="visible").values(), PAIRS),
        "multi": aggregate(rows(FRAMES, subset="multi").values(), PAIRS),
        "sensitivity": aggregate(rows(COHORTS["sensitivity"]).values(), PAIRS),
        "zero_lag": aggregate(rows(FRAMES, lag="0").values(), PAIRS),
        "positive": sum(r["net"] > 0 for r in clips),
        "negative": sum(r["net"] < 0 for r in clips),
        "zero": sum(r["net"] == 0 for r in clips),
        "leave_one_clip_out": ranges,
        "without_top_three_by_delta": {
            "omitted": [r["video_id"] for r in clips[:3]], **aggregate(clips[3:], PAIRS),
        },
        "by_clip": clips,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, help="directory containing the five result files")
    parser.add_argument("--json", action="store_true", help="emit clip details and fractional deltas")
    args = parser.parse_args()
    folder = args.folder or Path(__file__).resolve().parents[2] / "results" / "pointing" / "video"
    try:
        checked, pairs = audit(folder)
        result = describe(pairs)
    except OSError as exc:
        parser.error(f"{Path(exc.filename).name if exc.filename else 'input'}: {exc.strerror}")
    except (ValueError, csv.Error) as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(dict(checked=checked, **result), indent=2, allow_nan=False))
        return
    print("Verified " + ", ".join(f"{n} {k} rows" for k, n in checked.items()))
    print(f"{FOCUS[0]} -> {FOCUS[1]}, all endpoints, 6 frames of display lag")
    r = result["holdout"]
    print(f"{r['gains']} gains, {r['losses']} losses in {r['n']} cases. "
          f"Macro {100 * r['macro_delta']:+.4f} pp, micro {100 * r['micro_delta']:+.4f} pp")
    print(f"Clips: {result['positive']} positive, {result['negative']} negative, "
          f"{result['zero']} zero")
    trimmed = result["without_top_three_by_delta"]
    print(f"Macro after omitting the three largest clip deltas: "
          f"{100 * trimmed['macro_delta']:+.4f} pp")
    for k, bounds in result["leave_one_clip_out"].items():
        print(f"Leave-one-clip-out {k}: " + " to ".join(
            f"{100 * b['value']:+.4f} pp (omit {b['omitted']})" for b in bounds.values()))


if __name__ == "__main__":
    main()
