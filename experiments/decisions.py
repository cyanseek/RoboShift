"""Post hoc diagnostics for archived actions, display order and first-token scores."""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path

from .check import require
from .evidence import MODELS, SPLITS, cases, pair
from .masks import request_id

ROOT = Path(__file__).resolve().parents[1] / "results"
MODEL = MODELS[-1]


def rows(name):
    with (ROOT / name).open(encoding="utf8", newline="") as stream:
        yield from csv.DictReader(stream)


def records(name):
    with (ROOT / name).open(encoding="utf8") as stream:
        yield from map(json.loads, stream)


def reverse():
    cache = {}
    for name in ("crew/"+MODEL+"-crew.jsonl", "isolated/"+MODEL+"-additional.jsonl"):
        for r in records(name):
            require(r["key"] not in cache, r["key"])
            cache[r["key"]] = r
    tied = Counter()
    summary = {}
    for row in rows("isolated/runs.csv"):
        if row["model"] != MODEL or row["protocol"] != "reverse":
            continue
        commands = row["commands"].split("|")
        for command, key in zip(commands, row["query_ids"].split("|"), strict=True):
            if key == "-":
                continue
            x = cache[key]
            require(x["menu"] == sorted(x["scores"], reverse=True), key)
            best = max(x["scores"].values())
            maxima = [k for k in x["menu"] if x["scores"][k] == best]
            action = command.split()[0]
            require(action == min(maxima), (key, action, maxima))
            if len(maxima) > 1:
                tied[key] += 1
                summary[key] = dict(layout=row["split"], tied=maxima, selected=action)
    require((len(tied), sum(tied.values())) == (5, 64), tied)
    return {key:dict(**summary[key], uses=tied[key]) for key in sorted(tied)}


def behavior():
    rules = [dict(CLEAR="advance", HOLD="hold_bay"),
             dict(CLEAR="close", HOLD="hold_bay"),
             dict(CLEAR="close", HOLD="close")]
    cells = Counter()
    first = {}
    for r in rows("paired/choices.csv"):
        if r["model"] != MODEL or r["view"] != "rgb":
            continue
        n = int(r["pulse"])
        require(rules[n][r["office"]] == r["choice"], r)
        cells[r["split"], n] += 1
        if n == 0 and r["split"] == "original":
            first[r["case"]] = r
    for split in SPLITS:
        require([cells[split,n] for n in range(3)] == [128,48,20], split)

    # Separate actual decision counts from those on reference histories.
    visits = Counter()
    for r in rows("paired/executions.csv"):
        if r["model"] != MODEL or r["view"] != "rgb":
            continue
        commands = r["commands"].split("|")
        require(len(commands)%3 == 0, r)
        for n in range(len(commands)//3):
            visits[r["split"], n] += 1
    require([visits["original",n] for n in range(3)] == [128,32,0], visits)

    sources = records("handoff/"+MODEL+"-mask.jsonl")
    tokens = next(sources)["tokens"]
    require(tokens["hold_bay"][0] == tokens["hold_lane"][0], tokens)
    score = {}
    for stream in (sources, records("handoff/"+MODEL+"-limit.jsonl"),
                   records("paired/"+MODEL+"-evidence.jsonl")):
        for item in stream:
            require(item["key"] not in score, item["key"])
            score[item["key"]] = item["scores"]

    def margins(key):
        vec = score[request_id(key, ())]
        advance, close, hold = [vec[str(tokens[a][0])] for a in ("advance","close","hold_bay")]
        return [advance-close, advance-hold]

    pairs = {}
    for world in cases():
        a = first[world.key]
        b = first[pair(world, 0, "location").key]
        require(a["location"] != b["location"] and a["choice"] == b["choice"], a["case"])
        bay, lane = sorted([a,b], key=lambda r:r["location"])
        x, y = bay["input"], lane["input"]
        pairs[x,y] = dict(bay=x, lane=y, bay_gaps=margins(x), lane_gaps=margins(y), choice=a["choice"])
    changed = sum(r["bay_gaps"] != r["lane_gaps"] for r in pairs.values())
    require((len(pairs), changed) == (16,15), changed)
    return dict(rule=rules, reference={s:[cells[s,n] for n in range(3)] for s in SPLITS},
                own={s:[visits[s,n] for n in range(3)] for s in SPLITS},
                changed_gaps=changed, original_rgb_pairs=[pairs[k] for k in sorted(pairs)])


def checks():
    sample = [r for r in rows("work/runs.csv") if r["policy"] == "software"]
    delivery = [r for r in sample if "visit" in r["commands"].split("|")]
    counts = [len(delivery), sum(r["passed"]=="True" for r in delivery),
              sum(r["verified"]=="True" for r in delivery)]
    require(counts == [19,14,0], counts)
    raw, = [r for r in rows("vision.csv") if r["model"] == MODEL and r["view"]=="raw"
            and r["split"]=="paired" and r["mapping"]=="BCA"]
    require((int(raw["invalid"]),int(raw["n"])) == (32,48),raw)
    return dict(model=MODEL, receipt_only=dict(n=counts[0],passed=counts[1],verified=counts[2]),
                raw_bca=dict(n=48, invalid=32), reverse=reverse(), fixed_reads=behavior())


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check",action="store_true")
    result = checks()
    if ap.parse_args().check:
        require(result == json.loads((ROOT/"paired"/"diagnostics.json").read_bytes()),"diagnostics changed")
        print("5 tied reverse prompts, 588 fixed-read decisions, 16 distinct RGB pairs")
    else:
        print(json.dumps(result,sort_keys=True,indent=2))
