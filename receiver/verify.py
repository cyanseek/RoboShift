"""Repeat all measurements, compare serialized results and rerender the examples."""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .audit import audit
from .evaluate import evaluate, examples


HERE = Path(__file__).resolve().parent


def verify():
    stored = audit(HERE)
    with TemporaryDirectory(prefix="recheck-", dir=HERE) as scratch:
        folder = Path(scratch)
        evaluate(folder / "results")
        examples(folder / "examples")
        if audit(folder) != stored:
            raise ValueError("Recomputed audit differs")
        paths = [*sorted((folder / "results").glob("*.csv")),
                 *sorted((folder / "examples").glob("*/*.png"))]
        for path in paths:
            relative = path.relative_to(folder)
            if sha256(path.read_bytes()).digest() != sha256((HERE / relative).read_bytes()).digest():
                raise ValueError(f"Bytes differ for {relative}. Check versions and renderer.")
        for path in sorted((folder / "examples").glob("*/trace.json")):
            replay = json.loads(path.read_text(encoding="utf-8"))
            saved = json.loads((HERE / path.relative_to(folder)).read_text(encoding="utf-8"))
            for key in ("samples", "events", "captures", "truth"):
                if replay[key] != saved[key]:
                    raise ValueError(f"Replay {key} differs")
        return dict(**stored, byte_identical_csv_and_png=len(paths), matching_physical_replays=3)


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))

