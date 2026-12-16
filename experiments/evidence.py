"""Test whether changing an observation changes the first eligible business choice."""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from dataclasses import replace
import hashlib
from io import StringIO
import json
import math
from pathlib import Path

from roboshift.takeover import ACTIONS, Handoff, ROOT, cases, read_bank
from .masks import branches, choose, inference, prompt, query_id, request_id

DATA = ROOT.parent / "paired"
SPLITS = ("original", "recolor", "new")
MODELS = ("Qwen3-VL-2B-Instruct", "Qwen2.5-VL-3B-Instruct", "Qwen2.5-VL-7B-Instruct")
RULES = ("always-advance", "office-only", "position-only", "both-sources")
FACTORS = ("location", "office", "workflow")


def read_extra(folder, split):
    records = json.loads((folder / (split + ".json")).read_bytes())
    bank = {(r["surface"], r["dropped"]):r["states"] for r in records}
    size = 32 if split == "border" else 8
    if len(records) != size*2 or set(bank) != {(i,d) for i in range(size) for d in (False,True)}:
        raise ValueError("Motion design changed")
    return bank


def motion(folder):
    banks = {k:read_bank(folder.parent/"handoff") if k=="original" else read_extra(folder,k)
             for k in SPLITS}
    for k,bank in banks.items():
        home = folder.parent/"handoff" if k=="original" else folder
        for states in bank.values():
            for state in states:
                f = home/"images"/(state["image"]+".png")
                if hashlib.sha256(f.read_bytes()).hexdigest() != state["image"]:
                    raise ValueError(f)
    for key,original in banks["original"].items():
        for old,new in zip(original,banks["recolor"][key]):
            if old["truth"] != new["truth"] or old["view"] != new["view"]:
                raise ValueError("Physical outcome changed under recoloring")
            # An overshot item may already have left the camera entirely.
            if old["view"] != "unknown" and old["image"] == new["image"]:
                raise ValueError("Color check requires a visible change")
    return banks


def required(order, office, zone):
    if zone == "LANE":
        return "hold_lane" if order=="loan" and office=="HOLD" else "advance"
    if zone != "BAY":
        raise ValueError("Choice has no legal answer")
    return "close" if office=="CLEAR" else "hold_bay"


def reference(name, state):
    if name == "always-advance":
        return "advance"
    if name == "office-only":
        return "advance" if state["office"]=="CLEAR" else "hold_bay"
    if name == "position-only":
        return "advance" if state["zone"]=="LANE" else "close"
    if name != "both-sources":
        raise ValueError(name)
    return required(state["workflow"], state["office"], state["zone"])


def probes(bank, view):
    """Independent questions at each reachable prefix. Histories omit earlier read values."""
    for world in cases():
        with Handoff(world,bank,view) as task, Handoff(world,bank) as gauge:
            for pulse in range(3):
                for read in ("desk", "look"):
                    obs = task.step(read)
                    sensor = gauge.step(read)
                truth = bank[world.surface,world.dropped][pulse]["truth"]["status"]
                if {"pending":"LANE", "received":"BAY"}[truth] != sensor["zone"]:
                    raise ValueError("Incomplete calibration")
                answer = reference("both-sources",sensor)
                yield world, pulse, obs, sensor, answer
                if answer != "advance":
                    break
                task.step("advance")
                gauge.step("advance")
            if answer == "advance":
                raise ValueError("Reference does not terminate")


def cache_for(folder, name, path=None):
    orig = folder.parent/"handoff"
    meta, *rows = map(json.loads,(orig/(name+"-mask.jsonl")).read_bytes().splitlines())
    rows.extend(map(json.loads,(orig/(name+"-limit.jsonl")).read_bytes().splitlines()))
    base = {r["key"]:r["scores"] for r in rows}
    if len(base) != len(rows):
        raise ValueError("Duplicate prefix")
    tokens = meta["tokens"]
    tree = branches(tokens)
    file = folder / (name+"-evidence.jsonl")
    extra = {}
    needed = set()
    program = None
    if path is None:
        lines = file.read_bytes().splitlines()
        extra = {r["key"]:r["scores"] for r in map(json.loads,lines)}
        if len(lines) != len(extra) or base.keys() & extra.keys():
            raise ValueError("Duplicate observation key")
    elif file.exists():
        raise FileExistsError(file)
    elif hashlib.sha256((path/"config.json").read_bytes()).hexdigest() != meta["config_sha256"]:
        raise ValueError("Checkpoint mismatch")

    def decide(obs, view, source):
        question = prompt(obs, "manual-"+view)
        key = query_id(question, obs["image"])

        def values(prefix):
            nonlocal program
            k = request_id(key,prefix)
            if k in base:
                return base[k]
            if k not in extra:
                if path is None:
                    raise ValueError("Missing logits for "+k)
                if program is None:
                    import torch
                    from .vlm import prepare
                    torch.manual_seed(20261216)
                    program = prepare(path)
                    if any(program[0].tokenizer.encode(a,add_special_tokens=False)!=tokens[a] for a in tokens):
                        raise ValueError("Tokenizer mismatch")
                extra[k] = inference(source, program, question, obs["image"], prefix, tree[prefix])
            scores = extra[k]
            if set(scores)!=set(map(str,tree[prefix])) or not all(map(math.isfinite,scores.values())):
                raise ValueError("Bad model scores")
            needed.add(k)
            return scores

        return choose(ACTIONS[2:],tokens,values), key

    def finish():
        if set(extra) != needed:
            raise ValueError("Unused queries")
        if path:
            with file.open("x",encoding="utf8",newline="\n") as f:
                for key,value in extra.items():
                    f.write(json.dumps({"key":key,"scores":value},allow_nan=False)+"\n")
        print(name,len(needed),"additional prefixes")
    return decide, finish


def pair(world,pulse,factor):
    if factor=="workflow":
        return replace(world,workflow="return" if world.workflow=="loan" else "loan")
    if factor=="office":
        return replace(world,flip=not world.flip) if pulse else replace(world,hold=not world.hold)
    if pulse==2:
        return None   # every successful two-attempt prefix ends in the bay
    if pulse:
        return replace(world,dropped=not world.dropped)
    return replace(world,surface=world.surface ^ 1)


def compare(values,pulse,factor,other=None):
    """A pair contributes once, only if both states have the same permissible prefix."""
    counts = Counter()
    unique = set()
    target = values if other is None else other
    for (world,stage),a in values.items():
        if stage!=pulse:
            continue
        twin = world if other is not None else pair(world,stage,factor)
        if twin is None or (twin,stage) not in target:
            continue
        if other is None and world.key >= twin.key:
            continue
        b = target[twin,stage]
        diffs = {x for x in FACTORS if a[x]!=b[x]}
        if diffs != (set() if other is not None else {factor}):
            raise ValueError((world,stage,factor,diffs))
        require_switch = a["expected"]!=b["expected"]
        switched = a["choice"]!=b["choice"]
        exact = a["correct"] and b["correct"]
        prefix = "change" if require_switch else "same"
        counts[prefix]+=1
        counts[prefix+"_both_correct"]+=int(exact)
        counts[prefix+"_switched"]+=int(switched)
        unique.add((require_switch,tuple(sorted((a["input"],b["input"]))),exact,switched))
    for change,_,exact,switched in unique:
        key = "distinct_change" if change else "distinct_same"
        counts[key]+=1
        counts[key+"_both_correct"]+=int(exact)
        counts[key+"_switched"]+=int(switched)
    return {k+s:counts[k+s] for k in ("change","same","distinct_change","distinct_same")
            for s in ("","_both_correct","_switched")}


def execute(bank, decisions):
    """Cut the trace at the first irreversible error. Include the command causing it."""
    for world in cases():
        with Handoff(world,bank) as task:
            problem = None
            while not task.done:
                task.step("desk")
                task.step("look")
                row = decisions[world,task.pulses]
                task.step(row["choice"])
                if task.error:
                    problem = "|".join(dict.fromkeys(task.error))
                    break
            ok = task.done and not problem
            if ok and not task.result()["witnessed"]:
                raise ValueError("Lost evidence")
            yield dict(case=world.key,passed=ok,witnessed=ok,cost=len(task.commands),
                       commands="|".join(task.commands),error=problem or "")

def tables(folder, path=None):
    banks = motion(folder)
    decisions, pairs, histories, summaries = [], [], [], []
    with (folder.parent/"handoff"/"limited.csv").open(encoding="utf8") as f:
        old = {(r["model"],r["view"],r["case"]):(r["commands"],r["expected"])
               for r in csv.DictReader(f) if r["mode"]=="decision"}
    for name in MODELS+RULES:
        model = name in MODELS
        if path is not None and path.name.split("--")[-1]!=name:
            continue
        if model:
            decide, finish = cache_for(folder,name,path)
        for view in (("rgb","gauge") if model else ("gauge",)):
            results = {}
            for split,bank in banks.items():
                condition = dict(model=name,view=view,split=split)
                values = {}
                for world,pulse,obs,sensor,answer in probes(bank,view):
                    if model:
                        op,key = decide(obs,view,folder if split!="original" else folder.parent/"handoff")
                        if not pulse and split=="original" and old[name,view,world.key]!=(op,answer):
                            raise ValueError("Original experiment changed")
                    else:
                        op = reference(name,sensor)
                        key = query_id(prompt(obs,"manual-"+view),obs["image"])
                    row = dict(**condition,case=world.key,pulse=pulse,office=sensor["office"],
                               location=sensor["zone"],workflow=world.workflow,input=key,
                               choice=op,expected=answer,correct=op==answer)
                    values[world,pulse] = row
                    decisions.append(row)
                results[split] = values
                for stage in range(3):
                    for factor in FACTORS:
                        pairs.append(dict(**condition,pulse=stage,factor=factor,**compare(values,stage,factor)))
                    if split=="recolor":
                        pairs.append(dict(**condition,pulse=stage,factor="color",
                                          **compare(results["original"],stage,"color",values)))
                actual = list(execute(bank,values))
                histories.extend({**condition,**record} for record in actual)
                summaries.append(dict(**condition, n=len(actual),
                    **{f"correct_{i}":sum(v["correct"] for (_,s),v in values.items() if s==i)
                       for i in range(3)},
                    **{f"n_{i}":sum(s==i for _,s in values) for i in range(3)},
                    passed=sum(v["passed"] for v in actual),commands=sum(v["cost"] for v in actual),
                    outside=sum("advanced-outside-lane" in v["error"] for v in actual),
                    held=sum("moved-during-hold" in v["error"] for v in actual)))
        if model:
            finish()
    return dict(choices=decisions,pairs=pairs,executions=histories,summary=summaries)


def tabulate(folder=DATA,write=False):
    for name,table in tables(folder).items():
        out = StringIO()
        w = csv.DictWriter(out,fieldnames=table[0],lineterminator="\n")
        w.writeheader()
        w.writerows(table)
        file = folder/(name+".csv")
        if write:
            with file.open("x",encoding="utf-8",newline="\n") as f:
                f.write(out.getvalue())
        if file.read_text(encoding="utf8")!=out.getvalue():
            raise ValueError("Reconstruction differs: "+file.name)
        print(name,len(table))


if __name__=="__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--folder",type=Path,default=DATA)
    options = ap.add_mutually_exclusive_group(required=True)
    options.add_argument("--model",type=Path)
    options.add_argument("--write",action="store_true")
    options.add_argument("--check",action="store_true")
    args = ap.parse_args()
    if args.model:
        if args.model.name.split("--")[-1] not in MODELS:
            ap.error("Unknown model")
        tables(args.folder,args.model)
    else:
        tabulate(args.folder,args.write)
