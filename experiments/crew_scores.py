"""Replay public model choices against complete shift records; simulate missing paths once."""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
import csv
from dataclasses import asdict
import gzip
import io
from itertools import product
import json
import math
from pathlib import Path

from .crew import Menu, worlds, CAPS, SPLITS, OUTPUT, CHECKPOINTS, canonical, digest, rollout
from .pilot import Pilot
from .check import require, record_ok, matches_csv


class Responses:
    def __init__(self, path):
        items = list(map(json.loads, path.read_bytes().splitlines()))
        self.data = {r["key"]: r for r in items}
        require(len(items) == len(self.data) and len({r["config_sha256"] for r in items}) == 1, path)
        self.used = set()

    def __call__(self, key, prompt, menu):
        r = self.data[key]
        self.used.add(key)
        require(r["question"] == prompt and r["menu"] == list(menu), key)
        require(set(menu) == set(r["scores"]) == set(r["tokens"]), key)
        require(len(set(r["tokens"].values())) == len(menu), key)
        require(all(map(math.isfinite, r["scores"].values())), key)
        return r["scores"]


def plans(folder):
    for name in (*CHECKPOINTS, "synthesized-program"):
        replies = None if name == "synthesized-program" else Responses(folder / (name+"-crew.jsonl"))
        for split, cap in product(SPLITS, CAPS):
            for case in worlds(split):
                def actor():
                    return Menu(cap, replies) if replies else Pilot(cap)
                pilot = actor()
                data = rollout(case, pilot)
                commands = [x["action"] for x in data["transcript"]]
                key = digest([asdict(case), commands])
                yield name, split, cap, case, key, commands, getattr(pilot, "keys", []), actor
        if replies:
            require(replies.used == set(replies.data), name)


def identify(item):
    return digest([item["case"], [t["action"] for t in item["transcript"]]])


def catalogue(folder):
    saved = {}
    with gzip.open(folder.parent / "traces.jsonl.gz", "rt", encoding="utf-8") as source:
        for line in source:
            if '"name":"independent-' not in line:
                continue
            row = json.loads(line)
            record_ok(row)
            saved[identify(row)] = row
    require(len(saved)>0, "independent archive")
    return saved


def simulate(folder, store, chunk, parts):
    used = set(catalogue(folder))
    store.mkdir(exist_ok=True, parents=True)
    total = new = done = 0
    for *_, case, key, commands, queries, actor in plans(folder):
        total += 1
        if key in used or int(key, 16) % parts != chunk:
            continue
        used.add(key)
        new += 1
        path = store / (key+".json.gz")
        if path.is_file():
            continue
        row = rollout(case, actor(), "physics")
        require(key == identify(row), "New observations require new inference")
        with gzip.open(path, "wt", encoding="utf8", newline="\n") as stream:
            stream.write(canonical(row)+"\n")
        done += 1
        print(done, case.key, len(commands), row["score"]["passed"], flush=True)
    print(total, "planned", new, "unique new paths in this part", done, "created")


def one(record, case, make_actor, queries, commands):
    record_ok(record)
    require(canonical(record["case"]) == canonical(asdict(case)), case.key)
    agent = make_actor()
    for row in record["transcript"]:
        require(agent(row["before"]) == row["action"], case.key)
    require(getattr(agent, "keys", []) == queries, case.key)
    require([r["action"] for r in record["transcript"]] == commands, case.key)
    f, s = record["facts"], record["score"]
    return dict(passed=s["passed"], witnessed=s["verified"], desk=s["checks"]["desk"],
                reads=len(f["inspection"]), moves=len(f["recovery"]),
                short=sum(v["pending"] for v in f["receiver"].values()),
                overshot=sum(v["overrun"] for v in f["receiver"].values()),
                missing=s["missing"], duplicates=s["excess"], actions=s["actions"],
                model_turns=sum(k is not None for k in queries))


def tabulate(folder, store=None):
    saved = catalogue(folder)
    fresh = {}
    archive = folder / "additional.jsonl.gz"
    if not store:
        with gzip.open(archive, "rt", encoding="utf8") as source:
            for line in source:
                v = json.loads(line)
                key = identify(v)
                require(key not in fresh and key not in saved, "duplicate physical trace")
                fresh[key] = v
    used = set()
    rows = []
    groups = defaultdict(Counter)
    for name, split, cap, case, key, commands, queries, actor in plans(folder):
        if key not in saved:
            used.add(key)
            if key not in fresh and store:
                with gzip.open(store/(key+".json.gz"), "rb") as inp:
                    fresh[key] = json.load(inp)
        trace = saved.get(key) or fresh[key]
        summary = one(trace, case, actor, queries, commands)
        require(summary["reads"] <= cap and identify(trace) == key, key)
        groups[name, split, cap].update(summary)
        rows.append(dict(model=name, split=split, cap=cap, case=case.key, **summary,
                         source="original" if key in saved else "additional",
                         sha256=trace["sha256"], commands="|".join(commands),
                         query_ids="|".join(x or "-" for x in queries)))
    require(used == set(fresh), "unused trace")
    if store:
        with archive.open("xb") as outfile, gzip.GzipFile(filename="", fileobj=outfile, mode="wb", mtime=0) as f:
            for key in sorted(fresh):
                f.write((canonical(fresh[key])+"\n").encode("utf-8"))
    summary_rows = []
    for (model, split, cap), counts in groups.items():
        row = dict(model=model, split=split, cap=cap, n=16, **counts)
        summary_rows.append(row)
        print(model, split, cap, *(counts[k] for k in
              ("passed", "witnessed", "reads", "short", "overshot", "missing", "duplicates", "actions")))
    for file, table in (("summary.csv", summary_rows), ("runs.csv", rows)):
        if store:
            with (folder/file).open("x", encoding="utf-8", newline="") as fp:
                writer = csv.DictWriter(fp, fieldnames=table[0], lineterminator="\n")
                writer.writeheader()
                writer.writerows(table)
        matches_csv(folder / file, table)
    print(len(rows), "policy and case pairs,", len(fresh), "additional physical records")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    action = cli.add_mutually_exclusive_group()
    action.add_argument("--simulate", type=Path, help="Write missing physical traces to this directory")
    action.add_argument("--pack", type=Path, help="Pack a completed trace directory into a fresh output folder")
    cli.add_argument("--chunk", type=int, default=0)
    cli.add_argument("--parts", type=int, default=1)
    cli.add_argument("--folder", type=Path, default=OUTPUT)
    args = cli.parse_args()
    if args.simulate:
        if not 0 <= args.chunk < args.parts:
            cli.error("Expected 0 <= chunk < parts")
        simulate(args.folder, args.simulate, args.chunk, args.parts)
    else:
        tabulate(args.folder, args.pack)
