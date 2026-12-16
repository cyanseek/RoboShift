"""A third-move ablation and fixed-reading diagnostic. Reuse prefix scores."""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
from pathlib import Path

from roboshift.takeover import ACTIONS, Handoff, Policy, cases, read_bank, ROOT
from .masks import available, branches, choose, inference, prompt, query_id, request_id


def run_control(folder, name, model=None):
    file = folder / (name + "-mask.jsonl")
    meta, *entries = map(json.loads, file.read_bytes().splitlines())
    original = {row["key"]:row["scores"] for row in entries}
    extra = folder / (name + "-limit.jsonl")
    new = {}
    if model is not None:
        if hashlib.sha256((model/"config.json").read_bytes()).hexdigest() != meta["config_sha256"]:
            raise ValueError("Model changed")
        if extra.exists():
            raise FileExistsError(extra)
    else:
        new = {row["key"]:row["scores"] for row in map(json.loads, extra.read_bytes().splitlines())}
    tokens = meta["tokens"]
    tree = branches(tokens)
    bank = read_bank(folder)
    used = set()
    program = None

    def select(obs, view, names):
        question = prompt(obs, "manual-"+view)
        image = obs["image"]
        key = query_id(question, image)

        def evaluate(prefix):
            nonlocal program
            k = request_id(key, prefix)
            if k in original:
                return original[k]
            if k not in new and model is not None:
                if program is None:
                    import torch
                    from .vlm import prepare
                    torch.manual_seed(20261216)
                    program = prepare(model)
                    if any(program[0].tokenizer.encode(a, add_special_tokens=False) != t
                           for a,t in tokens.items()):
                        raise ValueError("Tokenizer changed")
                new[k] = inference(folder, program, question, image, prefix, tree[prefix])
            row = new[k]
            if set(row) != set(map(str, tree[prefix])) or not all(map(math.isfinite,row.values())):
                raise ValueError("Bad prefix")
            used.add(k)
            return row
        return choose(names, tokens, evaluate)

    results = []
    for view in ("rgb", "gauge"):
        for world in cases():
            # At a known fixed pair of reads, ask only for the next business command.
            with Handoff(world, bank, view) as task, Handoff(world, bank, "gauge") as control:
                for read in ("desk", "look"):
                    task.step(read)
                    control.step(read)
                act = select(task.observe(), view, ACTIONS[2:])
                expected = Policy("refresh-both")(control.observe())
                results.append((name, "decision", view, world.key, act, expected, act==expected, "", ""))
            for mode in ("grammar", "once", "both"):
                with Handoff(world, bank, view) as task:
                    obs = task.observe()
                    while not obs["done"]:
                        names = tuple(x for x in available(obs, mode)
                                      if x != "advance" or obs["pulses"] < 2)
                        obs = task.step(select(obs, view, names))
                    row = task.result()
                    results.append((name, mode, view, world.key, "|".join(row["commands"]), "",
                                    row["passed"], row["witnessed"], "|".join(row["errors"])))
    if set(new) != used:
        raise ValueError("Unused prefix scores")
    if model is not None:
        with extra.open("x", encoding="utf-8", newline="\n") as fp:
            for key,scores in new.items():
                fp.write(json.dumps(dict(key=key,scores=scores),allow_nan=False)+"\n")
    print(name, len(new), "new prefix queries", flush=True)
    return results


def controls(check):
    csvout = ROOT / "limited.csv"
    s = io.StringIO()
    out = csv.writer(s, lineterminator="\n")
    out.writerow("model mode view case commands expected correct witnessed errors".split())
    for path in sorted(ROOT.glob("*-mask.jsonl")):
        rows = run_control(ROOT, path.name.removesuffix("-mask.jsonl"))
        out.writerows(rows)
    if check:
        if csvout.read_text(encoding="utf8") != s.getvalue():
            raise ValueError(csvout)
    else:
        with csvout.open("x", encoding="utf8", newline="\n") as fp:
            fp.write(s.getvalue())


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--folder", type=Path, default=ROOT)
    p.add_argument("--model", type=Path)
    p.add_argument("--check", action="store_true")
    a = p.parse_args()
    if a.model:
        run_control(a.folder, a.model.name.split("--")[-1], a.model)
    else:
        controls(a.check)
