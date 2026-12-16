"""Exercise both physical tray lifts and guarded returns without resetting."""
from pathlib import Path
import argparse
import json
from PIL import Image

if __package__:
    from .arm_engine import Station
    from .replay import checked_replay
else:
    from arm_engine import Station
    from replay import checked_replay


def verify(out=Path("evidence/docks"), detail=False):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    cases = []
    observed = []
    with Station(0, handoff=True, detail=detail) as station:
        initial = station.observe()
        def reject(cause, handler, *args):
            before = station.time
            try:
                handler(*args)
            except ValueError as error:
                assert str(error) == cause
            else:
                raise AssertionError(cause)
            assert station.time == before
            cases.append(cause)

        def inspect():
            rgb = station.image()
            seen = station.observe(rgb)
            truth = station.truth()
            assert seen == truth, (seen, truth)
            Image.fromarray(rgb).save(out / f"step{len(observed):02}.png")
            observed.append(dict(step=len(observed), t=station.time, seen=seen))
            return seen

        def move(a, b):
            result = station.move(a, b)
            assert result["ok"] and result["bilateral_samples"] > 0
            assert inspect() == result["after"]

        inspect()
        reject("empty_source", station.checkout, "A")
        move("S1", "A")
        move("S4", "B")
        a = station.checkout("A")
        assert inspect()["A"] is None
        b = station.checkout("B")
        assert inspect()["B"] is None
        # These independent checks use physical heights only in evaluation.
        assert station._data.body("parcel_0").xpos[2] < -.09
        assert station._data.body("parcel_3").xpos[2] < -.09
        reject("invalid_token", station.checkin, "A", b)
        reject("dock_busy", station.checkout, "B")
        move("S2", "A")
        reject("occupied", station.checkin, "A", a)
        move("A", "S2")
        assert station.checkin("B", b)["ok"]
        assert inspect()["B"] == initial["S4"]
        assert station.checkin("A", a)["ok"]
        assert inspect()["A"] == initial["S1"]
        reject("invalid_token", station.checkin, "B", b)
        move("B", "S4")
        move("A", "S1")
        assert station.observe() == initial
        path = station.save(out / "cycle.npz")
    report = dict(rejected=cases, replay=checked_replay(path), observations=observed)
    (out / "audit.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report["replay"], indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("evidence/docks"))
    parser.add_argument("--detail", action="store_true")
    verify(**vars(parser.parse_args()))
