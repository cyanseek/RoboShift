"""Controlled paired evaluation. No training or random action sampling."""
from __future__ import annotations
from pathlib import Path
import argparse
import csv
import gzip
import hashlib
import json
import platform
from collections import Counter, defaultdict

from roboshift.scenarios import suite
from roboshift.operators import play, POLICIES
from roboshift.challenge import family, limited
from roboshift.env import Shift, canonical, digest

PROFILES = tuple("look-" + str(i) for i in range(5)) + ("station-memory", "global-memory", "reconcile")
ROOT = Path(__file__).resolve().parents[1]


def conditions(part):
    if part in ("work", "transfer"):
        layout = 0 if part == "work" else 19
        for case in suite(layout).values():
            for policy in POLICIES:
                yield case, policy
    elif part in ("independent", "station", "common"):
        for case in family(12, part):
            for policy in PROFILES:
                yield case, policy
    else:
        raise ValueError(part)


def fingerprint():
    names = ["roboshift/" + x + ".py" for x in
             ("audit", "env", "plant", "desk", "operators", "challenge", "scenarios")]
    names += ["arm/arm_engine.py", "arm/panda_station.py", "mobile/courier.py",
              "receiver/model.py", "receiver/station.py", "receiver/vision.py", "experiments/study.py"]
    return {p: hashlib.sha256((ROOT/p).read_bytes().replace(b"\r\n", b"\n")).hexdigest() for p in names}


def one(case, policy, mode):
    with Shift(case, mode) as shift:
        record = play(shift, limited(policy))
    facts, score = record["facts"], record["score"]
    checks = score["checks"]
    actions = [t["action"] for t in record["transcript"]]
    count = Counter(a.split(" ")[0] for a in actions)
    row = dict(case=case.key, policy=policy, mode=mode, **{key: score[key] for key in (
        "passed", "verified", "actions", "requested", "fulfilled", "witnessed", "excess", "missing")},
        **checks, errors="|".join(score["failed"]), overrun=sum(
            item["status"] == "overrun" for item in facts["receiver"].values()),
        look=count["inspect"], recover=count["recover"], query=count["receipts"],
        distance_m=facts["travel"]["distance_m"], reroutes=len(facts["travel"]["reroutes"])
        if isinstance(facts["travel"]["reroutes"], list) else 0,
        log_sha256=record["sha256"], commands="|".join(actions))
    return row, record


def aggregate(rows):
    groups = defaultdict(list)
    for r in rows:
        groups[r["policy"]].append(r)
    report = {}
    for name, group in groups.items():
        totals = {key: sum(row[key] for row in group) for key in (
            "passed", "verified", "desk", "service", "received", "requested", "fulfilled",
            "witnessed", "overrun", "actions", "excess", "missing", "look", "recover", "query")}
        totals["desk_only"] = sum(r["desk"] and not r["passed"] for r in group)
        report[name] = dict(n=len(group), **totals)
    return report


def run(out, part, mode):
    import mujoco, numpy, PIL
    out.mkdir(exist_ok=True, parents=True)
    path = out / part
    path.mkdir(exist_ok=True)
    plan = list(conditions(part))
    settings = dict(protocol=2, mode=mode, part=part, files=fingerprint(),
                    python=platform.python_version(), mujoco=mujoco.__version__,
                    numpy=numpy.__version__, pillow=PIL.__version__,
                    plan=[(c.key, p) for c, p in plan])
    lock = path / "plan.json"
    if lock.exists() and canonical(settings) != canonical(json.loads(lock.read_bytes())):
        raise ValueError("Use a new output directory for changed code or settings")
    lock.write_text(canonical(settings)+"\n", encoding="utf8")
    rows = []
    logs = path / "traces"
    logs.mkdir(exist_ok=True)
    for number, (case, policy) in enumerate(plan, 1):
        slug = f"{case.key}-{policy}"
        file = logs / (slug + ".json.gz")
        if file.is_file():
            with gzip.open(file, "rt", encoding="utf-8") as src:
                row, record = json.load(src)
            check = {k:v for k,v in record.items() if k != "sha256"}
            if digest(check) != row["log_sha256"] or (row["case"], row["policy"]) != (case.key, policy):
                raise ValueError(slug)
        else:
            row, record = one(case, policy, mode)
            tmp = file.with_suffix(".part")
            tmp.write_bytes(gzip.compress(canonical([row, record]).encode("utf-8"), mtime=0))
            tmp.replace(file)
        rows.append(row)
        if number % 8 == 0 or number == len(plan):
            print(part, number, len(plan), slug, flush=True)
    with (path/"runs.csv").open("w", encoding="utf-8", newline="") as file:
        w = csv.DictWriter(file, fieldnames=rows[0])
        w.writeheader()
        w.writerows(rows)
    result = aggregate(rows)
    (path/"summary.json").write_text(json.dumps(result, indent=2)+"\n", encoding="utf-8")
    print(part, {k:d["passed"] for k,d in result.items()}, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--mode", choices=["physics","logic"], default="physics")
    p.add_argument("--part", nargs="+", default=["work", "transfer", "independent", "station", "common"])
    a = p.parse_args()
    for part in a.part:
        run(a.out, part, a.mode)
