"""Reconstruct every results table without running a simulator or downloading a model."""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path
from collections import Counter

from roboshift.env import canonical, digest, parse
from roboshift.audit import grade
from .study import ROOT, aggregate, conditions, fingerprint
from .vision_scores import evaluate

PARTS = ("work", "transfer", "independent", "station", "common")
DEFAULT = ROOT / "results"


def require(check, name):
    if not check:
        raise ValueError(f"Record mismatch: {name}")


def read(p):
    return json.loads(p.read_bytes())


def compress(local, output):
    """Convert per-run checkpoints into one deterministic JSON lines archive."""
    with gzip.GzipFile(filename="", fileobj=output.open("wb"), mode="wb", mtime=0) as sink:
        for part in PARTS:
            for case, policy in conditions(part):
                item = local / part / "traces" / f"{case.key}-{policy}.json.gz"
                with gzip.open(item) as src:
                    row, record = json.load(src)
                require((case.key, policy) == (row["case"], row["policy"]), item)
                require(row == summarize(policy, record), item)
                sink.write((canonical(record) + "\n").encode("utf-8"))


def record_ok(d):
    context = d["facts"]["case"]
    require(d["version"] == 2 and d["mode"] == "physics", context)
    require(d["sha256"] == digest({k:v for k,v in d.items() if k != "sha256"}), context)
    require(d["score"] == grade(d["facts"]), context)
    require(len(d["transcript"]) == d["facts"]["actions"], context)
    prev = None
    for step, event in enumerate(d["transcript"], 1):
        before, after = event["before"], event["after"]
        require(after["step"] == step and before["step"] == step-1, context)
        require(prev is None or prev == before, context)
        require(event["expected"] == before["revision"], context)
        require(" ".join(parse(event["action"])) == event["action"] and event["action"], context)
        prev = after
    require(prev["ended"], context)


def summarize(policy, d):
    record_ok(d)
    f, s = d["facts"], d["score"]
    actions = [item["action"] for item in d["transcript"]]
    c = Counter(cmd.split()[0] for cmd in actions)
    return dict(case=f["case"], policy=policy, mode=d["mode"],
                **{k:v for k,v in s.items() if k not in ("checks", "failed")},
                **s["checks"], errors="|".join(s["failed"]),
                overrun=sum(x["overrun"] for x in f["receiver"].values()),
                look=c["inspect"], recover=c["recover"], query=c["receipts"],
                distance_m=f["travel"]["distance_m"], reroutes=len(f["travel"]["reroutes"]),
                log_sha256=d["sha256"], commands="|".join(actions))


def matches_csv(path, rows):
    with path.open("r", encoding="utf-8", newline="") as file:
        saved = list(csv.DictReader(file))
    gold = [{k:("" if v is None else str(v)) for k,v in r.items()} for r in rows]
    require(len(saved) == len(gold), path)
    for i,(original, computed) in enumerate(zip(saved, gold), 2):
        require(original == computed, f"{path} line {i}")


def study(folder):
    sources = fingerprint()
    from dataclasses import asdict
    with gzip.open(folder/"traces.jsonl.gz", "rt", encoding="utf8") as src:
        for part in PARTS:
            lock = read(folder/part/"plan.json")
            require(lock["files"] == sources, f"{part} source files")
            plan = list(conditions(part))
            require(lock["plan"] == [[case.key, pol] for case, pol in plan], part)
            rows = []
            for case, policy in plan:
                data = json.loads(next(src))
                require(canonical(data["case"]) == canonical(asdict(case)), case.key)
                require(data["facts"]["case"] == case.key, case.key)
                rows.append(summarize(policy, data))
            matches_csv(folder/part/"runs.csv", rows)
            require(aggregate(rows) == read(folder/part/"summary.json"), part)
            print(part, len(rows), "shifts")
        require(not src.read(), "extra traces")


def operators(folder, replay=False):
    folder = folder/"operators"
    items = sorted(folder.glob("*/shift*.json"))
    require(len(items) == 12, "operator count")
    count = images = 0
    prefixes = []
    for item in items:
        d = read(item)
        record_ok(d)
        count += len(d["transcript"])
        if replay:
            from roboshift.audit import replay as rerun
            require(rerun(d)["matches_file"], item)
        if item.parent.name not in ("north", "south"):
            continue
        prefixes.append(d["transcript"][:5])
        shots = [r["after"] for r in d["transcript"] if r["action"].startswith("inspect ")]
        require(len(shots) == 6, item)
        for shot in shots:
            frame = item.parent / f'frame-{shot["step"]:02}.png'
            require(frame.is_file() and frame.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n", frame)
            images += 1
            if replay:
                from receiver import Receiver
                from PIL import Image
                import numpy as np
                ref = shot["last"]["ref"]
                ticket = next(r for r in d["facts"]["receipts"] if r["ref"] == ref)
                i = ("red","blue","green","yellow").index(ticket["kit"])
                kit = "amber" if ticket["kit"] == "yellow" else ticket["kit"]
                with Receiver(d["case"]["chutes"][i], kit) as camera:
                    camera.release()
                    if any(x["ref"] == ref and x["at_step"] < shot["step"] for x in d["facts"]["recovery"]):
                        camera.recover()
                    with Image.open(frame) as image:
                        require(np.array_equal(camera.image(), np.asarray(image)), frame)
                    require(camera.inspect() == shot["last"]["view"], frame)
    require(len(prefixes) == 2 and prefixes[0] == prefixes[1], "twin prefix")
    print(len(items), "operator traces,", count, "actions,", images, "camera images")


def vision(folder):
    data = folder/"vision"
    labels = read(data/"labels.json")
    require(len(labels) == 80 == len({r["id"] for r in labels}), "labels")
    for row in labels:
        png = data/"images"/(row["id"]+".png")
        require(hashlib.sha256(png.read_bytes()).hexdigest() == row["sha256"], png)
    matches_csv(folder/"vision.csv", evaluate(data))
    print(len(labels), "camera inputs and vision.csv")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--folder", type=Path, default=DEFAULT)
    cli.add_argument("--pack", type=Path, help="pack a local completed study before checking")
    cli.add_argument("--replay", action="store_true", help="also resimulate the twelve operator shifts on the pinned stack")
    args = cli.parse_args()
    if args.pack:
        compress(args.pack, args.folder/"traces.jsonl.gz")
    study(args.folder)
    operators(args.folder, args.replay)
    vision(args.folder)


if __name__ == "__main__":
    main()
