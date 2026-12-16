"""Recheck saved metrics, native RGB frames and paired controls."""
from __future__ import annotations

from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from PIL import Image

from .vision import inspect_rgb


HERE = Path(__file__).resolve().parent


def read_csv(filename):
    with filename.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def check(value, reason):
    if not value:
        raise ValueError(reason)


def audit(root: Path):
    summary = json.loads((root / "results/summary.json").read_text(encoding="utf-8"))
    runs = read_csv(root / "results/runs.csv")
    pairs = read_csv(root / "results/pairs.csv")
    stress = read_csv(root / "results/stress.csv")
    by_id = {(int(row["layout"]), row["kit"], row["policy"]): row for row in runs}
    check(len(runs) == len(by_id) == 144 and len(pairs) == 24 and len(stress) == 32, "Coverage")
    check({r["acknowledgment"] for r in runs} == {"sent"}, "Acknowledgment changed")
    for row in runs + stress:
        # All archived crates are axis-aligned and settled. Independently recompute
        # the full x-footprint test, separately from the RGB decision threshold.
        x = float(row["x_m"])
        check(row["settled"] == "True" and float(row["speed_mps"]) < .005, "Motion at scoring")
        check((row["received"] == "True") == (abs(x-.2)+.023 <= .078), "Receipt footprint")
        check((row["pending"] == "True") == (abs(x)+.023 <= .078), "Middle footprint")
        check((row["overrun"] == "True") == (x+.023 > .278), "Overrun footprint")
        if row.get("observed"):
            check((row["recovered"] == "True") == (row["observed"] == "pending"), "Blind intervention")
            check(row["confirmed"] != "received" or row["received"] == "True", "False confirmation")
        expected = .2 if row["recovered"] == "True" else 0.
        check(abs(x-float(row["release_x_m"])-expected) < 1e-6, "Belt displacement")
    for r in runs:
        check(float(r["ram_impulse_ns"]) > .05, "Missing release contact")
        check((float(r["recovery_belt_abs_shear_ns"]) > .02) == (r["recovered"] == "True"),
              "Missing belt shear")
    for p in pairs:
        a, b = [by_id[int(p[k]), p["kit"], "inspect"] for k in ("first", "second")]
        check(a["initial_rgb_sha256"] == b["initial_rgb_sha256"] == p["same_start_rgb"],
              "Unequal initial RGBs")
        check({a["observed"], b["observed"]} == {"pending", "received"}, "Pair collapsed")
        for label, row in (("first", a), ("second", b)):
            check(p[label+"_observation"] == row["observed"], "Unexpected pair observation")
            layout = int(row["layout"])
            never, always = [by_id[layout, p["kit"], policy] for policy in ("never", "always")]
            check(row["release_x_m"] == never["release_x_m"] == always["release_x_m"],
                  "Policy changed release")
            check(row["observed"] == never["status"], "Observation disagrees with passive twin")
            check(never["received"] != always["received"], "Blind policies unexpectedly agree")
            check(row["received"] == "True", "Nominal verified policy failed")
    for name, group in ([(p, [r for r in runs if r["policy"] == p]) for p in summary["policies"]]
                        + [("stress", stress)]):
        reference = summary["stress"] if name == "stress" else summary["policies"][name]
        for field in ("received", "pending", "wrong_bin", "recovered", "settled"):
            check(sum(r[field] == "True" for r in group) == reference[field], f"{name} / {field}")
    checked_frames = 0
    for name in ("received", "rescued", "overrun"):
        directory = root / "examples" / name
        trace = json.loads((directory / "trace.json").read_text(encoding="utf-8"))
        check((directory / trace["video"]).stat().st_size > 0, "No replay video")
        for frame, values in trace["captures"].items():
            with Image.open(directory / f"{frame}.png") as image:
                rgb = np.asarray(image)
            check(inspect_rgb(rgb) == values["observation"], "PNG inspection mismatch")
            if frame == "loaded":
                expected = by_id[trace["layout"], trace["kit"], "inspect"]["initial_rgb_sha256"]
                check(sha256(rgb.tobytes()).hexdigest() == expected, "Initial frame differs")
            checked_frames += 1
        check(len(trace["samples"]) == trace["checked_samples"]+1, "Replay sampling")
        check(trace["samples"][-1]["qpos"][2] == trace["truth"]["x_m"], "Final coordinate mismatch")
    return dict(nominal_rows=len(runs), matched_pairs=len(pairs), stress_rows=len(stress),
                verified_snapshots=checked_frames, stress_status=dict(Counter(r["status"] for r in stress)))


if __name__ == "__main__":
    print(json.dumps(audit(HERE), indent=2))

