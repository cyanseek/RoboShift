"""Independent 500 Hz contact audit from a saved actuator stream (no rendering)."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import mujoco as mj
import numpy as np

if __package__:
    from .arm_engine import Station, rig
else:
    from arm_engine import Station, rig


def audit(source):
    with np.load(source, allow_pickle=False) as raw:
        layout = raw["layout"].tolist()
        ctrl, sampled, ts = raw["ctrl"], raw["qpos"], raw["time"]
        history = json.loads(str(raw["history"]))
        detail, handoff = bool(raw["detail"]), bool(raw.get("handoff", False))
        if int(raw["repeat"]) != rig.REPEAT or float(raw["step"]) != rig.DT:
            raise ValueError("Simulation rate mismatch")
    counts = {"grip_verified": 0, "other_contacts": 0, "lift_operations": 0,
              "max_abs_error": 0., "physics_steps": 0, "max_parcel_step_m": 0.}
    results = []
    cursor = 0
    force = np.empty(6)
    with Station(layout, detail=detail, handoff=handoff) as s:
        m, d = s._model, s._data
        if m.neq != 1 or m.eq_type[0] != mj.mjtEq.mjEQ_JOINT:
            raise ValueError("Expected only the original finger coupling")
        for i in range(4):
            joint = m.joint(f"free_{i}")
            if joint.type[0] != mj.mjtJoint.mjJNT_FREE:
                raise ValueError("A parcel is constrained")
        if not np.array_equal(sampled[0], d.qpos):
            raise ValueError("Unexpected initial state")
        positions = d.qpos[9:37].reshape(4, 7)[:, :3]
        prev = positions.copy()
        for action in history:
            if action["start_tick"] != cursor:
                raise ValueError("Non-contiguous action stream")
            end = action["end_tick"]
            if end == cursor:
                continue
            idx = None if action.get("operation") else layout.index(action["before"][action["src"]])
            if idx is None:
                counts["lift_operations"] += 1
            others = pressed = elevated = 0
            peak = max_force = 0.
            for t in range(cursor + 1, end + 1):
                d.ctrl[:] = ctrl[t]
                for _ in range(rig.REPEAT):
                    mj.mj_step(m, d)
                    counts["physics_steps"] += 1
                    step = np.abs(positions - prev).max()
                    counts["max_parcel_step_m"] = max(float(step), counts["max_parcel_step_m"])
                    prev[:] = positions
                    left, right = 0., 0.
                    for c, (a, b) in enumerate(d.contact.geom):
                        if a in s._p:
                            a, b = b, a
                        if b not in s._p or (body := m.geom_bodyid[a]) not in s._robot:
                            continue
                        if s._p[b] != idx:
                            others += 1
                            continue
                        mj.mj_contactForce(m, d, c, force)
                        if s._finger.get(body) == 1:
                            left += force[0]
                        if s._finger.get(body) == 2:
                            right += force[0]
                    if idx is not None:
                        height = positions[idx, 2]
                        peak = max(peak, float(height))
                        clamp = float(min(left, right))
                        max_force = max(max_force, clamp)
                        if clamp > .05:
                            pressed += 1
                            if height > .10:
                                elevated += 1
                error = float(np.abs(d.qpos - sampled[t]).max())
                if not np.isfinite(error) or error > 1e-8 or ts[t] != d.time:
                    raise ValueError(f"Control replay mismatch at tick {t}")
                counts["max_abs_error"] = max(counts["max_abs_error"], error)
            mj.mj_forward(m, d)
            counts["other_contacts"] += others
            if idx is not None and action["ok"]:
                if elevated == 0 or others:
                    raise ValueError("Missing bilateral loaded lift or contact with another item")
                counts["grip_verified"] += 1
            results.append(dict(src=action["src"], dst=action["dst"], ok=action["ok"],
                                other_contacts=others, peak_height_m=peak,
                                bilateral_s=pressed * rig.DT, loaded_above_10cm_s=elevated * rig.DT,
                                peak_weaker_finger_N=max_force))
            cursor = end
        if cursor + 1 != len(ts):
            raise ValueError("Missing actions")
    return dict(summary=counts, actions=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", type=Path, nargs="+")
    for path in parser.parse_args().files:
        report = audit(path)
        print(path, report["summary"], flush=True)
        path.with_suffix(".contacts.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
