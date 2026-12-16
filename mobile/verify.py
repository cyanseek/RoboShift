"""Deterministic physics checks. Run from the package parent with python -m mobile.verify."""
import argparse
import csv
import json
import math
from pathlib import Path
import platform
import tempfile

import mujoco
import numpy as np
import PIL

if __package__:
    from .courier import Courier, DT
else:
    from courier import Courier, DT


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def accuracy(c, destination):
    t = c.truth()
    return t["station_error_m"][destination]


def check_path(c):
    frames = c.trajectory
    require(all(len(f["ranges_m"]) == 36 and all(0 <= d <= 2.2 for d in f["ranges_m"])
                for f in frames), "invalid range observation")
    for a, b in zip(frames, frames[1:]):
        delta = b["time_s"] - a["time_s"]
        require(0 < delta <= .10001, (a, b))
        require(math.dist(a["pose"][:2], b["pose"][:2]) <= 1.4*delta + .0001, "odometry discontinuity")
    require(not c.collisions, "obstacle contact")
    require(c.time_s == round(c.steps*DT, 6), "inconsistent clock")
    require(c.truth()["odometry_error_m"] < .001, "odometry drift above 1 mm")
    require(c.truth()["speed_mps"] < .003, "still moving")
    require(abs(c.truth()["distance_m"]-c.distance_m) < .003, "estimated and scored distance differ")
    json.dumps([c.observe(), c.truth(), c.events, frames, c.legs], allow_nan=False)


def evaluate():
    rows = []
    def leg(c, layout, scenario, goal, expected="arrived", **options):
        origin = c.observe()["station"] or "aisle"
        out = c.drive(goal, **options)
        truth = c.truth()
        require(out["reason"] == expected, (scenario, goal, out["reason"], expected))
        require(out["ok"] == (expected == "arrived"), "inconsistent result")
        require(out["station"] == truth["station"], "false station report")
        if out["ok"]:
            require(truth["station"] == goal and accuracy(c, goal) < .03, (scenario, goal, truth))
        else:
            require(truth["station"] != goal, "failed trip marked as delivered")
        check_path(c)
        row = dict(scenario=scenario, layout=layout, origin=origin, goal=goal, result=out["reason"],
                   steps=out["segment_steps"], time_s=out["segment_time_s"],
                   distance_m=out["segment_distance_m"], collisions=out["segment_collisions"],
                   reroutes=out["segment_reroutes"], actual_goal_error_m=round(accuracy(c, goal), 6),
                   final_speed_mps=round(truth["speed_mps"], 7),
                   actual_station=truth["station"])
        rows.append(row)
        print(f'{scenario:15} {layout} {origin:5} -> {goal:5} {row["result"]:13} '
              f'{row["time_s"]:6.2f} s   {row["distance_m"]:7.3f} m   {row["reroutes"]} reroutes')
        return out

    for layout in (0, 1):
        c = Courier(layout)
        # Euler cycle includes each directed pair in the same physical run.
        for goal in ("East", "West", "dock", "West", "East", "dock"):
            leg(c, layout, "all_pairs", goal)
        require(len(c.reroutes) == layout, "unexpected obstacle history")
        leg(c, layout, "same_station", "dock")
        require(c.legs[-1]["segment_steps"] == 0 and c.legs[-1]["segment_distance_m"] == 0,
                "same-station motion")

    c = Courier(1)
    for goal in ("West", "East", "dock"):
        leg(c, 1, "cold_reverse", goal)
    require(c.reroutes[-1]["blocked_edge"] == ["east_aisle", "dock"], "reverse gate not sensed")

    require(Courier(0).observe() == Courier(1).observe(), "layout leaked before detection")
    c = Courier(1)
    leg(c, 1, "no_replan", "East", "route_blocked", replan=False)
    require(not c.reroutes and c.station is None, "baseline failed to stop")
    baseline = c.truth()["pose"][:2]
    baseline_events = c.events
    leg(c, 1, "resume", "East")

    c = Courier(1)
    samples = []
    ground = []
    def capture(bot):
        obs = bot.observe()
        samples.append(obs["steps"])
        ground.append(bot.truth()["pose"][:2])
        if len(samples) == 1 or bot.phase == "arrived":
            image = bot.image()
            require(image.dtype == np.uint8 and image.shape == (540,960,3), "RGB output")
    out = leg(c, 1, "replan", "East", on_frame=capture)
    require(out["segment_reroutes"] == 1, "no reroute")
    require(samples == sorted(samples) and samples[-1] == c.steps, "callback clock")
    for a, b, x, y in zip(samples, samples[1:], ground, ground[1:]):
        require(math.dist(x, y) <= 1.4*DT*(b-a) + .0001, "ground-truth discontinuity")
    require(c.events[1] == baseline_events[1], "detection changed across policies")
    stop_frame = next(f for f in c.trajectory if f["steps"] == c.reroutes[0]["steps"])
    require(math.dist(stop_frame["pose"][:2], baseline) < .001, "braking mismatch")
    with tempfile.TemporaryDirectory() as temp:
        html = Path(c.save(temp))
        payload = json.loads((html.parent/"trajectory.json").read_text(encoding="utf-8"))
        require(payload["frames"] == c.trajectory, "trajectory round-trip")
        content = html.read_text(encoding="utf-8")
        require("/*COURIER_DATA*/null" not in content and content.count("data:image/png;base64,") == 2,
                "standalone replay assets missing")

    c = Courier(0)
    def interrupt(bot):
        if bot.time_s >= .8:
            bot.stop()
    leg(c, 0, "interrupt", "East", "stopped", on_frame=interrupt)
    require(c.station is None, "stop should be mid-aisle")
    leg(c, 0, "change_goal", "West")

    c = Courier(2)
    leg(c, 2, "mirror", "West")
    require(len(c.reroutes) == 1, "mirror gate not sensed")
    c = Courier(3)
    for goal in ("East", "West", "dock", "East"):
        leg(c, 3, "two_gates", goal)
    require(len(c.reroutes) == 2, "both gates not sensed")
    c = Courier(4)
    leg(c, 4, "isolated", "East", "no_route")
    require(len(c.observe()["blocked_edges"]) == 3, "all exits must be explored")
    try:
        c.drive("Suite 999")
    except ValueError:
        pass
    else:
        raise AssertionError("invalid destination accepted")
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    rows = evaluate()
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
        report = dict(protocol_seed=20261216, random_draws=0, dt_s=DT, python=platform.python_version(),
                      mujoco=mujoco.__version__, numpy=np.__version__, pillow=PIL.__version__, cases=rows)
        (args.output/"checks.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        with (args.output/"checks.csv").open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)
    print(f"{len(rows)} physical legs checked, including expected stops.")


if __name__ == "__main__":
    main()
