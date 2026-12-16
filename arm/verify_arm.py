"""Deterministic continuous checkout and return checks, with no task resets."""
from collections import deque
from itertools import permutations
from pathlib import Path
import json
from statistics import median

import numpy as np
from PIL import Image

if __package__:
    from .arm_engine import Station, SLOTS, COLORS, UNKNOWN
else:
    from arm_engine import Station, SLOTS, COLORS, UNKNOWN


def route():
    """Exercise each directed edge with different origins, then restore all colours."""
    edges = list(permutations(SLOTS, 2))
    home = tuple(COLORS) + (None, None)
    state = home
    pending = set(edges)
    while state != home or pending:
        queue = deque([(state, [])])
        visited = {state}
        found = False
        while queue and not found:
            head, steps = queue.popleft()
            for a, b in edges:
                i, j = SLOTS.index(a), SLOTS.index(b)
                if head[i] is None or head[j] is not None:
                    continue
                new = list(head)
                new[i], new[j] = new[j], new[i]
                new = tuple(new)
                moves = steps + [(a, b)]
                if (a, b) in pending or (not pending and new == home):
                    yield from moves
                    pending.difference_update(moves)
                    state = new
                    found = True
                    break
                if new not in visited:
                    visited.add(new)
                    queue.append((new, moves))
        if not found:
            raise RuntimeError("Could not complete route")


class Jammed(Station):
    """Physical fault test. The gripper receives only fully-open commands."""
    def _command(self, phase, robot_angles, jaw):
        super()._command(phase, robot_angles, 255.)


def evaluate(directory="evidence"):
    output = Path(directory)
    output.mkdir(exist_ok=True)
    rows = []
    with Station() as s:
        assert s.observe() == s.truth()
        home = s.observe()
        assert all(s.slot_at(*pt) == key for key, pt in s.slot_points().items())
        assert s.slot_at(.02, .02) is None
        for fill in (0, 255):
            assert set(s.observe(np.full_like(s.image(), fill)).values()) == {UNKNOWN}
        for src, dst, cause in [("S1", "S2", "occupied"), ("A", "B", "empty_source"),
                                ("A", "A", "invalid_slot")]:
            now = s.time
            assert s.move(src, dst)["reason"] == cause and s.time == now
        Image.fromarray(s.image()).save(output / "initial.png")
        for src, dst in route():
            r = s.move(src, dst)
            actual = s.truth()
            ticks = s._trace[r["start_tick"] + 1:r["end_tick"]+1]
            pick = s.layout.index(r["before"][src])
            heights = np.array([t[3][11 + 7 * pick] for t in ticks])
            contacts = np.array([t[4] for t in ticks])
            other = np.delete(contacts, pick, axis=1)
            bilateral = ((contacts[:, pick] & 3) == 3)
            ok = bool(r["ok"] and actual == r["after"] and
                      np.any(bilateral & (heights > .10)) and not np.any(other))
            rows.append(dict(src=src, dst=dst, matched=actual == r["after"], valid=ok,
                             height_m=float(heights.max()), bilateral_samples=int(bilateral.sum()),
                             other_contacts=int(np.count_nonzero(other))))
            print(len(rows), src, dst, r["reason"], rows[-1], flush=True)
            if not ok:
                s.save(output / "failure.npz")
                Image.fromarray(s.image()).save(output / "failure.png")
                raise AssertionError((r, actual))
        assert s.observe() == home == s.truth()
        assert len({(r["src"], r["dst"]) for r in rows}) == 30
        s.save(output / "routes.npz")
        successful = [r for r in s.history if r["ok"]]
        report = dict(complete=len(rows), directions=30, episodes=1, no_reset=True,
                      simulated_s=sum(r["sim_seconds"] for r in successful),
                      wall_s=sum(r["wall_seconds"] for r in successful),
                      median_wall_s=median(r["wall_seconds"] for r in successful),
                      min_peak_height_m=min(r["height_m"] for r in rows))
    with Jammed(layout=7) as s:
        result = s.move("S2", "B")
        assert result["reason"] == "verification_failed"
        assert result["bilateral_samples"] == 0 and result["before"] == s.truth()
        s.save(output / "jammed.npz")
        report["fault"] = result
    (output / "audit.json").write_text(json.dumps({"summary": report, "moves": rows}, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    evaluate()
