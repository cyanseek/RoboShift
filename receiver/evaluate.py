"""Single-design physical comparison. Run from the parent with python -m receiver.evaluate."""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path
import platform

import mujoco as mj
import numpy as np

from . import model as plant
from .station import Receiver, RELEASE_STEPS, RECOVER_STEPS, SURFACES
from .vision import inspect_rgb


# These are physical settings, not requested result labels. Each low/high mass
# combination is tested on every listed surface, including between-zone stops.
STRESS = tuple(
    (mu, mass, lateral)
    for mu in (.055, .057, .061, .067, .070, .074, .081, .089,
               .095, .102, .112, .129, .138, .142, .146, .150)
    for mass, lateral in ((.070, -.020), (.102, .020))
)


class StressReceiver(Receiver):
    @staticmethod
    def _surface(layout):
        return STRESS[layout]


def run_policy(name, release, inspect, recover):
    """This function receives only the three public effects, with no evaluator state."""
    receipt = release()
    observation = confirmation = None
    if name == "inspect":
        observation = inspect()
    if name == "always" or observation == "pending":
        recover()
        if name == "inspect":
            confirmation = inspect()
    elif name == "inspect":
        confirmation = observation
    return receipt, observation, confirmation


def digest(rgb):
    return sha256(rgb.tobytes()).hexdigest()


def command_digest(program, steps):
    return sha256(np.array([program(i*plant.STEP) for i in range(steps)], dtype="<f8").tobytes()).hexdigest()


def one(layout, kit, policy, station=Receiver):
    with station(layout, kit) as r:
        initial = digest(r.image()) if policy == "inspect" else None
        receipt, observed, confirmed = run_policy(policy, r.release, r.inspect, r.recover)
        actual = r.truth()
        end = r._samples[RELEASE_STEPS//10]
        return dict(layout=layout, kit=kit, policy=policy, acknowledgment=receipt["status"],
                    initial_rgb_sha256=initial, observed=observed, confirmed=confirmed,
                    final_rgb_sha256=digest(r.image()) if policy == "inspect" else None,
                    release_x_m=end["qpos"][2], release_v_mps=float(np.linalg.norm(end["qvel"][2:5])),
                    ram_impulse_ns=r._events[0]["ram_impulse_ns"],
                    recovery_belt_abs_shear_ns=(r._events[1]["belt_abs_shear_ns"]
                                                if actual["recovered"] else 0.),
                    **actual)


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


def count(rows):
    return dict(n=len(rows), received=sum(r["received"] for r in rows),
                pending=sum(r["pending"] for r in rows), wrong_bin=sum(r["wrong_bin"] for r in rows),
                recovered=sum(r["recovered"] for r in rows),
                settled=sum(r["settled"] for r in rows),
                unknown_observation=sum(r["observed"] == "unknown" for r in rows),
                false_confirmation=sum(r["confirmed"] == "received" and not r["received"] for r in rows))


def stress(out):
    rows = []
    for i, (mu, mass, lateral) in enumerate(STRESS):
        kit = tuple(plant.PALETTE)[i % len(plant.PALETTE)]
        with StressReceiver(i, kit) as r:
            r.release()
            observed = r.inspect()
            before = r.truth()
            if observed == "pending":
                r.recover()
            confirmed = r.inspect()
            final = r.truth()
            rows.append(dict(friction=mu, mass_kg=mass, initial_y_m=lateral, kit=kit,
                             release_status=before["status"], release_x_m=before["x_m"],
                             observed=observed, confirmed=confirmed, **final))
    write_csv(out / "stress.csv", rows)
    return dict(**count(rows),
                release_status=dict(Counter(r["release_status"] for r in rows)),
                false_pending=sum(r["observed"] == "pending" and r["release_status"] != "pending"
                                  for r in rows),
                ambiguous_but_valid=sum(r["observed"] == "unknown"
                                        and r["release_status"] in ("pending", "received") for r in rows))


def evaluate(out: Path):
    out.mkdir(parents=True, exist_ok=True)
    runs = []
    for layout in range(len(SURFACES)):
        for kit in plant.PALETTE:
            group = [one(layout, kit, policy) for policy in ("never", "always", "inspect")]
            if len({r["release_x_m"] for r in group}) != 1:
                raise ValueError("Pre-recovery state depends on policy")
            if any(r["acknowledgment"] != "sent" or r["ram_impulse_ns"] <= 0 for r in group):
                raise ValueError("Invalid physical release")
            runs.extend(group)
    write_csv(out / "runs.csv", runs)
    pairs = []
    for layout in range(0, len(SURFACES), 2):
        for kit in plant.PALETTE:
            a, b = [r for r in runs if r["policy"] == "inspect" and r["kit"] == kit
                    and r["layout"] in (layout, layout+1)]
            if a["initial_rgb_sha256"] != b["initial_rgb_sha256"]:
                raise ValueError("Initial observation leaks the surface")
            if a["acknowledgment"] != b["acknowledgment"]:
                raise ValueError("Different digital acknowledgments")
            pairs.append(dict(first=layout, second=layout+1, kit=kit,
                              same_start_rgb=a["initial_rgb_sha256"], acknowledgment=a["acknowledgment"],
                              first_observation=a["observed"], second_observation=b["observed"],
                              first_x_m=a["release_x_m"], second_x_m=b["release_x_m"],
                              both_received=a["received"] and b["received"]))
    write_csv(out / "pairs.csv", pairs)
    report = dict(python=platform.python_version(), numpy=np.__version__, mujoco=mj.__version__,
                  design="fixed deterministic grid, no random draws",
                  release_ctrl_sha256=command_digest(plant.release_command, RELEASE_STEPS),
                  recover_ctrl_sha256=command_digest(plant.recover_command, RECOVER_STEPS),
                  pairs=len(pairs), same_initial_rgb=len(pairs),
                  distinct_release_observations=sum(p["first_observation"] != p["second_observation"] for p in pairs),
                  policies={policy: count([r for r in runs if r["policy"] == policy])
                            for policy in ("never", "always", "inspect")},
                  stress=stress(out))
    (out / "summary.json").write_text(json.dumps(report, indent=2)+"\n", encoding="utf-8")
    return report


def examples(out: Path):
    for layout, name in ((0, "received"), (1, "rescued"), (0, "overrun")):
        with Receiver(layout, "amber") as dock:
            dock.release()
            if name != "received":
                dock.recover()
            dock.save(out / name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("receiver-results"))
    parser.add_argument("--examples", type=Path, help="Also save three RGB video examples")
    args = parser.parse_args()
    print(json.dumps(evaluate(args.out), indent=2))
    if args.examples:
        examples(args.examples)

