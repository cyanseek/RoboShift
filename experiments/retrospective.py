"""Retain the first score and recheck observed action sequences on a fresh plant."""
from pathlib import Path
from argparse import ArgumentParser
import json

from roboshift.env import Shift, digest, canonical
from roboshift.trials import jobs


def check(src, out):
    out.mkdir(parents=True, exist_ok=True)
    table = []
    for i, case in enumerate(jobs(), 1):
        path = src / f"run-{i:02d}" / "evidence.json"
        raw = json.loads(path.read_text(encoding="utf-8"))
        recorded = raw.pop("sha256")
        if digest(raw) != recorded or raw["mode"] != "physics" or raw["manual"]:
            raise ValueError("Unrecognized session")
        if raw["facts"]["case"] != case.key:
            raise ValueError("Wrong trial")
        with Shift(case, "physics") as s:
            for step in raw["transcript"]:
                s.step(step["action"], expected=step["expected"])
            new = s.evidence()
            assert digest(new["transcript"]) == digest(raw["transcript"]), case.key
            for key, value in raw["score"].items():
                if new["score"][key] != value:
                    raise ValueError(f"{case.key}: revised {key}")
            s.save(out / f"shift-{i:02d}.json")
        r = dict(trial=case.key, original_sha256=recorded, replay_sha256=new["sha256"],
                 trace_sha256=digest(new["transcript"]), **new["score"])
        print(case.key, r["passed"], r["verified"], r["actions"], flush=True)
        table.append(r)
    (out / "summary.json").write_text(canonical(table) + "\n", encoding="utf8")


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("src", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    check(a.src, a.out)
