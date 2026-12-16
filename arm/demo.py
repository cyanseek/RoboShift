"""Two dispatches and two returns, with a single uninterrupted simulated station."""
from pathlib import Path
import argparse
import json
from PIL import Image

if __package__:
    from .arm_engine import Station
else:
    from arm_engine import Station


def demo(out, detail=False):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    with Station(detail=detail) as s:
        result = []
        start = s.observe()
        Image.fromarray(s.image()).save(out / "step0.png")
        for i, (src, dst) in enumerate([("S1", "A"), ("S4", "B"), ("B", "S4"), ("A", "S1")], 1):
            record = s.move(src, dst)
            rgb = s.image()
            Image.fromarray(rgb).save(out / f"step{i}.png")
            result.append(record)
            if not (record["ok"] and s.observe(rgb) == s.truth() and record["bilateral_samples"]):
                s.save(out / "interrupted.npz")
                raise RuntimeError(record)
        if s.observe() != start:
            raise RuntimeError("Final inventory mismatch")
        s.save(out / "demo.npz")
        (out / "steps.json").write_text(json.dumps(result, indent=2), encoding="utf-8")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=Path("example"))
    p.add_argument("--detail", action="store_true")
    demo(**vars(p.parse_args()))
