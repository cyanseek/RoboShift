"""Rebuild takeover tables from measured paths and the raw, cached responses."""
from pathlib import Path
from collections import Counter
import argparse
import csv
import json
import hashlib
from io import StringIO

from roboshift.takeover import BASELINES, Policy, ROOT, cases, run, read_bank
from .handoff_agent import INTERFACES, evaluate, query_id


def check_inputs(folder):
    bank = read_bank(folder)
    for (surface, dropped), states in bank.items():
        if states[0] != bank[surface, not dropped][0] or len(states) != 3:
            raise ValueError("Inconsistent paths before actuation")
        for element in states:
            img = folder/"images"/(element["image"]+".png")
            if hashlib.sha256(img.read_bytes()).hexdigest() != element["image"]:
                raise ValueError(img)
            t = element["truth"]
            expected = "received" if t["received"] else "pending" if t["pending"] else "unknown"
            if element["view"] != expected or not t["settled"]:
                raise ValueError(img)
    return bank


def one_model(folder, file):
    items = [json.loads(x) for x in file.read_text(encoding="utf8").splitlines()]
    cache = {row["key"]:row for row in items}
    if len(cache) != len(items) or len({r["config_sha256"] for r in items}) != 1:
        raise ValueError(file)
    used = set()

    def query(k, text, image):
        entry = cache[k]
        if k != query_id(entry["question"], entry["image"]) or (text, image) != (entry["question"],entry["image"]):
            raise ValueError("Mismatched response")
        used.add(k)
        return entry["reply"]

    result = list(evaluate(folder, query))
    if set(cache) != used:
        raise ValueError("Unused model inputs")
    print(file.stem, "unique completions", len(used), "decisions", sum(
        sum(k != "-" for k in r["keys"]) for r in result))
    return result


def mask_model(folder, file):
    from .masks import evaluate as decode
    import math
    meta, *items = map(json.loads, file.read_text(encoding="utf8").splitlines())
    cache = {row["key"]:row["scores"] for row in items}
    if len(cache) != len(items):
        raise ValueError(file)
    used = set()

    def query(k,q,image,prefix,options):
        scores = cache[k]
        if set(scores) != set(map(str, options)) or not all(map(math.isfinite,scores.values())):
            raise ValueError("Corrupt conditional logits")
        used.add(k)
        return scores

    rows = list(decode(folder, meta["tokens"], query))
    if set(cache) != used:
        raise ValueError("Unused prefix")
    print(file.stem, "unique prefixes",len(used))
    return rows


def tabulate(folder):
    bank = check_inputs(folder)
    records = []
    summary = []
    worlds = {c.key:c for c in cases()}

    def group(model, name, rows):
        if [r["case"] for r in rows] != list(worlds):
            raise ValueError(name)
        errors = Counter(x for r in rows for x in r["errors"])
        for r in rows:
            records.append(dict(model=model, policy=name, case=r["case"],
                passed=r["passed"], witnessed=r["witnessed"], final=r["final"], hold=r["hold"],
                entry=r["entry"], errors="|".join(r["errors"]), commands="|".join(r["commands"]),
                queries="|".join(r.get("keys", []))))

        def contingent(r):
            w = worlds[r["case"]]
            return bank[w.surface, w.dropped][0]["truth"]["pending"] and (w.workflow == "return" or not w.hold)

        passed = [r for r in rows if r["passed"]]
        loans = sum(r["case"].startswith("loan-") for r in passed)
        summary.append(dict(model=model, policy=name, n=len(rows), passed=len(passed),
            witnessed=sum(r["witnessed"] for r in rows), loan=loans, returns=len(passed)-loans,
            move_needed=sum(contingent(r) for r in passed),
            actions=sum(len(r["commands"]) for r in rows), movement=sum(r["commands"].count("advance") for r in rows),
            **{e:errors[e] for e in ("wrong-disposition","wrong-location","return-unsecured","invalid",
                                       "moved-during-hold","advanced-outside-lane","out-of-actions")}))

    for rule in BASELINES:
        group("rule", rule, [run(w, bank, Policy(rule)) for w in worlds.values()])
    for file in sorted(folder.glob("*-operator.jsonl")):
        rows = one_model(folder, file)
        for i in INTERFACES:
            group(file.name.split("-operator.")[0], i, [r for r in rows if r["interface"] == i])
    from .masks import CELLS
    for file in sorted(folder.glob("*-mask.jsonl")):
        rows = mask_model(folder, file)
        for variant, view in CELLS:
            label = variant+"-"+view
            group(file.name.split("-mask.")[0], label, [r for r in rows if r["interface"] == label])
    return records,summary


def csv_text(rows):
    buf = StringIO()
    writer = csv.DictWriter(buf,fieldnames=rows[0],lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue()


def build(folder, check):
    data, summary = tabulate(folder)
    for name, rows in (("rollouts",data), ("summary",summary)):
        file = folder/(name+".csv")
        text = csv_text(rows)
        if check:
            if file.read_text(encoding="utf8") != text:
                raise ValueError(file)
        else:
            file.write_text(text, encoding="utf8", newline="")
    print(csv_text(summary))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--folder", type=Path, default=ROOT)
    p.add_argument("--check", action="store_true")
    a = p.parse_args()
    build(a.folder, a.check)
