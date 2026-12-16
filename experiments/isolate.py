"""Isolate duplicate prevention and dock decisions using unchanged public commands."""
from __future__ import annotations
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path

from .crew import Menu, CHECKPOINTS, SPLITS, canonical, digest, inference, new_model, rollout, worlds

DATA = Path(__file__).resolve().parents[1]/"results"/"isolated"
MODES = ("journal", "station", "reverse", "letters")
CAP = 4


class Assisted:
    def __init__(self, mode, fetch):
        if mode not in MODES:
            raise ValueError("Unexpected protocol")
        self.mode = mode
        self.fetch = fetch
        self.policy = Menu(CAP,self.decide)
        self.keys = []
        self.counts = Counter()

    def __call__(self, obs):
        self.request = []
        act = self.policy(obs)
        self.keys.append("+".join(self.request) or None)
        return act

    def decide(self,key,question,menu):
        def auto(action):
            self.counts["auto"] += 1
            return {op:int(op==action) for op in menu}

        def ask(text, choices):
            signature = digest([text,choices])
            self.request.append(signature)
            return self.fetch(signature,text,choices)

        if "receipts" in menu:
            self.counts["journal"] += 1
            return auto("receipts")
        if self.mode!="journal" and "sign" not in menu:
            primary, = [op for op in menu if op!="finish"]
            return auto(primary)
        if "sign" in menu:
            self.counts["station"] += 1
        if self.mode in ("journal","station"):
            return ask(question,menu)
        before,_,options = question.partition("Offered commands (name in parentheses):\n")
        lines = options.splitlines()
        if len(lines)!=len(menu)+1:
            raise ValueError("Unexpected question")
        if self.mode=="reverse":
            text = before+"Offered commands (name in parentheses):\n"+"\n".join(lines[-2::-1]+[lines[-1]])
            return ask(text,menu[::-1])
        labels = tuple("ABCD"[:len(menu)])
        if len(labels)!=len(menu):
            raise ValueError("Menu too large")
        before = before.replace("offered command names","offered letters")
        total = Counter()
        for offset in range(len(menu)):
            order = list(range(offset,len(menu)))+list(range(offset))
            choices = [f"({label}) "+lines[i].split(") ",1)[1] for label,i in zip(labels,order)]
            text = before+"Offered commands (letter in parentheses):\n"+"\n".join(
                choices+["Output only the letter, without parentheses."])
            scores = ask(text,labels)
            for label,i in zip(labels,order):
                total[menu[i]] += scores[label]
        return {key:total[key]/len(menu) for key in menu}


class Scores:
    def __init__(self,folder,name,path=None):
        self.model = None
        self.path = path
        self.used = set()
        self.file = folder/(name+"-additional.jsonl")
        rows = list(map(json.loads,(folder.parent/"crew"/(name+"-crew.jsonl")).read_bytes().splitlines()))
        self.base = {r["key"]:r for r in rows}
        self.cfg, = {r["config_sha256"] for r in rows}
        self.extra = {}
        if path is None:
            more = list(map(json.loads,self.file.read_bytes().splitlines()))
            self.extra = {r["key"]:r for r in more}
            if len(self.extra)!=len(more) or self.base.keys() & self.extra.keys():
                raise ValueError("Duplicated request")
        elif hashlib.sha256((path/"config.json").read_bytes()).hexdigest()!=self.cfg:
            raise ValueError("Checkpoint changed")
        elif self.file.exists():
            raise FileExistsError(self.file)

    def __call__(self,key,text,choices):
        item = self.base.get(key)
        if not item:
            self.used.add(key)
            if key not in self.extra:
                if self.path is None:
                    raise ValueError("Unseen model request")
                if not self.model:
                    import torch
                    torch.manual_seed(20261216)
                    self.model = new_model(self.path)
                self.extra[key] = dict(key=key,question=text,menu=list(choices),config_sha256=self.cfg,
                                       **inference(*self.model,text,choices))
            item = self.extra[key]
        if item["config_sha256"]!=self.cfg or item["question"]!=text or list(choices)!=item["menu"]:
            raise ValueError("A cached request differs")
        if set(item["tokens"])!=set(choices) or len(set(item["tokens"].values()))!=len(choices):
            raise ValueError("Command tokens changed")
        if set(item["scores"])!=set(choices) or not all(map(math.isfinite,item["scores"].values())):
            raise ValueError("Bad scores")
        return item["scores"]

    def finish(self):
        if self.used!=set(self.extra):
            raise ValueError("Unused model requests")
        if self.path is not None:
            with self.file.open("x",encoding="utf8",newline="\n") as f:
                for row in self.extra.values():
                    f.write(canonical(row)+"\n")
        print(self.file.name,len(self.extra),"additional requests",flush=True)


def policies(folder,model=None):
    for name in CHECKPOINTS:
        if model is not None and name!=model.name.split("--")[-1]:
            continue
        scores = Scores(folder,name,model)
        for split in SPLITS:
            for mode in MODES:
                for case in worlds(split):
                    def actor():
                        return Assisted(mode,scores)
                    pilot = actor()
                    record = rollout(case,pilot)
                    commands = [r["action"] for r in record["transcript"]]
                    yield name,split,mode,case,commands,pilot,actor
                if model is not None:
                    print(split,mode,len(scores.used),"distinct new requests",flush=True)
        scores.finish()


if __name__=="__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--folder",type=Path,default=DATA)
    ap.add_argument("--model",type=Path,required=True)
    args = ap.parse_args()
    if args.model.name.split("--")[-1] not in CHECKPOINTS:
        ap.error("Unexpected model")
    args.folder.mkdir(exist_ok=True,parents=True)
    for _ in policies(args.folder,args.model):
        pass
