"""Enumerate layout observations and continue three full routes without state resets."""
from pathlib import Path
from statistics import median
import json
import numpy as np

if __package__:
    from .arm_engine import Station, UNKNOWN
    from .verify_arm import route
else:
    from arm_engine import Station, UNKNOWN
    from verify_arm import route


def run():
    out = Path("evidence")
    out.mkdir(exist_ok=True)
    layouts = set()
    for i in range(24):
        with Station(i, handoff=True) as s:
            rgb = s.image()
            assert s.observe(rgb) == s.truth()
            assert set(s.observe(np.full_like(rgb, 255)).values()) == {UNKNOWN}
            layouts.add(s.layout)
    assert len(layouts) == 24
    with Station(23, handoff=True) as s:
        home = s.observe()
        steps = list(route())
        for k in range(3):
            for src, dst in steps:
                result = s.move(src, dst)
                if not (result["ok"] and result["after"] == s.truth() and result["bilateral_samples"]):
                    s.save(out / "long_failure.npz")
                    raise AssertionError((len(s.history), result))
            assert home == s.observe()
            print(f"{len(s.history)} continuous transfers", flush=True)
        report = dict(layouts=len(layouts), moves=len(s.history), last_inventory=s.observe(),
                      sim_s=round(s.time - .2, 4), median_wall_s=median(
                          x["wall_seconds"] for x in s.history))
        print(report)
        s.save(out / "long.npz")
        (out / "long.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    run()
