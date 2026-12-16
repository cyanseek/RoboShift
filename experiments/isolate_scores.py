"""Validate assisted shift interventions against actual physical observations."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from dataclasses import asdict
import gzip
import json
from pathlib import Path

from .check import record_ok, require, matches_csv
from .crew import rollout, digest, canonical
from .crew_scores import catalogue, identify, one
from .isolate import policies, CAP, DATA


def prior(folder):
    saved = catalogue(folder)
    with gzip.open(folder.parent / "crew"/"additional.jsonl.gz","rt",encoding="utf8") as inp:
        for line in inp:
            row = json.loads(line)
            record_ok(row)
            saved[identify(row)] = row
    return saved


def simulate(folder, store, part, total):
    used = set(prior(folder))
    store.mkdir(parents=True,exist_ok=True)
    count = made = 0
    for _,_,_,case,commands,_,actor in policies(folder):
        key = digest([asdict(case),commands])
        if key in used or int(key,16)%total!=part:
            continue
        used.add(key)
        count+=1
        path = store/(key+".json.gz")
        if path.exists():
            continue
        evidence = rollout(case,actor(),"physics")
        require(identify(evidence)==key,"Diverged on the physical observations")
        staging = path.with_suffix(".partial")
        staging.write_bytes(gzip.compress(canonical(evidence).encode("utf8"),mtime=0))
        staging.replace(path)
        made+=1
        print(made,case.key,len(commands),flush=True)
    print("Part",part,"of",total,"requires",count,"traces,",made,"created")


def verify(folder,store=None):
    saved = prior(folder)
    fresh = {}
    used = set()
    archive = folder/"additional.jsonl.gz"
    if store is None:
        with gzip.open(archive,"rt",encoding="utf8") as src:
            for line in src:
                row = json.loads(line)
                key = identify(row)
                require(key not in fresh and key not in saved,key)
                fresh[key] = row
    runs = []
    groups = defaultdict(Counter)
    for model,split,mode,case,commands,pilot,make in policies(folder):
        key = digest([asdict(case),commands])
        if key not in saved:
            used.add(key)
            if key not in fresh and store is not None:
                with gzip.open(store/(key+".json.gz"),"rb") as src:
                    fresh[key] = json.load(src)
        record = saved.get(key) or fresh[key]
        summary = one(record,case,make,pilot.keys,commands)
        require(key==identify(record) and summary["reads"]<=CAP,key)
        summary.update(journal_forced=pilot.counts["journal"],station_turns=pilot.counts["station"],
                       queries=sum(len(k.split("+")) for k in pilot.keys if k))
        groups[model,split,mode].update(summary)
        runs.append(dict(model=model,split=split,protocol=mode,case=case.key,**summary,
                         source="prior" if key in saved else "additional",sha256=record["sha256"],
                         commands="|".join(commands),query_ids="|".join(k or "-" for k in pilot.keys)))
    require(used==set(fresh),"Unused or missing record")
    require(len(runs)==256 and len(groups)==16,"Unexpected study")
    if store:
        with archive.open("xb") as raw, gzip.GzipFile(fileobj=raw,filename="",mode="wb",mtime=0) as dest:
            for key in sorted(fresh):
                dest.write((canonical(fresh[key])+"\n").encode("utf8"))
    totals = [dict(model=model,split=split,protocol=mode,cap=CAP,n=16,**counts)
              for (model,split,mode),counts in groups.items()]
    for filename,rows in (("summary.csv",totals),("runs.csv",runs)):
        if store:
            with (folder/filename).open("x",encoding="utf8",newline="") as out:
                writer = csv.DictWriter(out,fieldnames=rows[0],lineterminator="\n")
                writer.writeheader()
                writer.writerows(rows)
        matches_csv(folder/filename,rows)
    print(len(runs),"assignments,",len(fresh),"new physical records")


if __name__=="__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    action = ap.add_mutually_exclusive_group(required=True)
    action.add_argument("--check",action="store_true")
    action.add_argument("--simulate",type=Path)
    action.add_argument("--pack",type=Path)
    ap.add_argument("--folder",type=Path,default=DATA)
    ap.add_argument("--part",type=int,default=0)
    ap.add_argument("--parts",type=int,default=1)
    args = ap.parse_args()
    if args.simulate:
        if not 0<=args.part<args.parts:
            ap.error("Expected 0 <= part < parts")
        simulate(args.folder,args.simulate,args.part,args.parts)
    else:
        verify(args.folder,args.pack)
