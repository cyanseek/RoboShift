"""Recount every servo endpoint and each alternative gesture time. No simulator needed."""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import gzip
import io
import json
import math
from pathlib import Path

if __package__:
    from .motion import CONTROLS, token
    from .scores import DATA, choices, fingerprint, load_lock, outcome, read, require, validate
    from .selector import choose, nearest
else:
    from motion import CONTROLS, token
    from scores import DATA, choices, fingerprint, load_lock, outcome, read, require, validate
    from selector import choose, nearest

DESIGN = ["clearance.py","motion.py","followup.md","engine.py","selector.py","selected.json"]
ARCHIVE = "controllers.jsonl.gz"
RECEIPT = (850,1050)


def pack(folder, directory):
    files = json.loads((directory/"design.json").read_bytes())
    require(files==fingerprint(DESIGN),"simulation files")
    file = folder/ARCHIVE
    with file.open("xb") as sink, gzip.GzipFile(filename="",mode="wb",fileobj=sink,mtime=0) as archive:
        for i,row,_ in read(folder):
            item = json.loads((directory/f"{i:05}.json").read_bytes())
            require(item["source"]==token(row) and item["scene"]==row["scene"],i)
            # Store repeated paths once within this scene. Always retain the 22-sample digest.
            lookup = {}
            refs = []
            for key in CONTROLS:
                require(len(item["actions"][key])==3,i)
                refs.append([lookup.setdefault(json.dumps(v,separators=(",",":"),allow_nan=False),len(lookup))
                             for v in item["actions"][key]])
            data = dict(source=item["source"],coast=item["coast"],refs=refs,paths=list(map(json.loads,lookup)))
            archive.write(json.dumps(data,separators=(",",":"),allow_nan=False).encode()+b"\n")
    manifest = dict(files=files,histories=i,sha256=sha256(file.read_bytes()).hexdigest(),order=CONTROLS)
    with (folder/"controllers.json").open("xb") as sink:
        sink.write((json.dumps(manifest,indent=2)+"\n").encode())


def paired(folder):
    meta = json.loads((folder/"controllers.json").read_bytes())
    file = folder/ARCHIVE
    require(meta["files"]==fingerprint(DESIGN) and tuple(meta["order"])==CONTROLS,"motion files")
    require(sha256(file.read_bytes()).hexdigest()==meta["sha256"],"motion archive")
    with gzip.open(file,"rb") as stream:
        for (i,row,labels),line in zip(read(folder),stream,strict=True):
            validate(row)
            item = json.loads(line)
            require(item["source"]==token(row),i)
            require(len(item["coast"])==3 and all(len(t)==2 and all(map(math.isfinite,t))
                                                 for t in item["coast"]),i)
            paths = item["paths"]
            require(all(len(group)==3 for group in item["refs"]),i)
            require({k for group in item["refs"] for k in group}==set(range(len(paths))),i)
            mapping = {name:[paths[k] for k in group]
                       for name,group in zip(CONTROLS,item["refs"],strict=True)}
            for j,v in enumerate(mapping["straight"]):
                require(v["t850"]==row["paths"][str(j)]["samples"][-1],(i,j))
            for path in paths:
                require(len(bytes.fromhex(path["steps"]))==32,i)
                prev = [0.0]*3
                for t in RECEIPT:
                    q,ctrl,imp = path[f"t{t}"]
                    require((len(q),len(ctrl),len(imp))==(9,3,3) and all(map(math.isfinite,q+ctrl+imp)),i)
                    require(all(a<=b for a,b in zip(prev,imp)),i)
                    prev = imp
                require(path["t850"][1]==path["t1050"][1],i)
            twins = {850:row["paths"]["0"]["undriven"],1050:item["coast"]}
            yield i,row,labels,twins,mapping
        require(meta["histories"]==i==1568,"history count")


def grade(row,index,target,twin,sample):
    path = dict(samples=[sample],undriven=twin)
    return outcome(dict(owners=row["owners"],paths={str(index):path}),index,target)


def timing(sensitivity,row):
    # Each observed time within a distinct history gets one vote per target. No cue weights.
    h = row["history"]
    family = row["scene"][0]
    for target,pointer in enumerate(row["pointers"]):
        ref = choose("displayed-velocity",h,0,0,pointer)
        r = outcome(row,ref,target)
        for j,(t,xy) in enumerate(h):
            prefix = choose("displayed-velocity",h[:j+1],0,t,pointer)
            anchored = nearest(xy,pointer)
            index = choose("gesture-velocity",h,0,t,pointer)
            g = outcome(row,index,target)
            band = "0-250" if t<=5 else "300-500" if t<=10 else "550+"
            for category in ("all",family):
                z = sensitivity[(band,category)]
                z.update(n=1,anchor_diff=prefix!=anchored,receipt_diff=index!=ref,
                         gesture_correct=g["correct"],displayed_correct=r["correct"],
                         gesture_strict=g["strict"],displayed_strict=r["strict"])
                for m in ("strict","correct"):
                    z[m+"_gain"] += int(r[m] and not g[m])
                    z[m+"_loss"] += int(g[m] and not r[m])


def summary(folder):
    lock = load_lock()
    selected = lock["paired"]["choice"]
    require(selected=="displayed-velocity","paired lock")
    sensitivity = defaultdict(Counter)
    totals = defaultdict(Counter)
    matched = defaultdict(Counter)
    trials = 0
    for i,row,labels,twins,mapping in paired(folder):
        timing(sensitivity,row)
        family = row["scene"][0]
        for target,cue,phase,lag,picks in choices(row,labels):
            trials += 1
            index = picks[selected]
            scores = {(k,t):grade(row,index,target,twins[t],items[index][f"t{t}"])
                      for k,items in mapping.items() for t in RECEIPT}
            groups = [(phase,"positive" if lag else "zero",g) for g in ("all",family)]
            for (name,t),s in scores.items():
                early = scores[(name,850)]
                for group in groups:
                    z = totals[group+(t,name)]
                    z.update(n=1,**s,late_gain=s["strict"] and not early["strict"],
                             late_loss=early["strict"] and not s["strict"],
                             new_wrong=s["wrong_contact"] and not early["wrong_contact"],
                             new_disturbance=s["disturbed"] and not early["disturbed"])
                    for base in ("straight","clearance"):
                        if name==base:
                            continue
                        a,b = scores[(base,t)]["strict"],s["strict"]
                        matched[group+(t,base,name)].update(n=1,gain=b and not a,loss=a and not b,
                                                            both=a and b,neither=not a and not b)
    require(trials==9072,"trial count")
    print(i,"histories,",i*3*len(CONTROLS),"rollouts,",trials,"assignments")
    for name in CONTROLS:
        for t in RECEIPT:
            g = ("final","positive","all",t)
            z = totals[g+(name,)]
            require(z["n"]==3024,g)
            if name=="straight" and t==850:
                require(z["strict"]==2548,"original endpoint")
            print(name,t,*[z[k] for k in ("strict","wrong_contact","disturbed","late_gain","late_loss")],
                  *([matched[g+("straight",name)][k] for k in ("gain","loss")] if name!="straight" else []))
    print({k[0]:dict(v) for k,v in sensitivity.items() if k[1]=="all"})
    def rows(items,names):
        return [dict(**dict(zip(names,k,strict=True)),**v) for k,v in sorted(items.items())]
    common = ("callback","lag","family","ms")
    return {"motion.csv":rows(totals,common+("control",)),
            "motion_pairs.csv":rows(matched,common+("baseline","candidate")),
            "timing.csv":rows(sensitivity,("gesture_ms","family"))}


def recount(folder,write):
    for name,items in summary(folder).items():
        stream = io.StringIO(newline="")
        out = csv.DictWriter(stream,fieldnames=list(items[0]),lineterminator="\n")
        out.writeheader()
        out.writerows(items)
        data = stream.getvalue().encode()
        if write:
            with (folder/name).open("xb") as dest:
                dest.write(data)
        else:
            require((folder/name).read_bytes().replace(b"\r\n",b"\n")==data,name)


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--folder",type=Path,default=DATA)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pack",type=Path)
    mode.add_argument("--check",action="store_true")
    opt = p.parse_args()
    if opt.pack:
        if opt.folder==DATA:
            p.error("Use --folder with a new simulation for collection")
        pack(opt.folder,opt.pack)
    recount(opt.folder,bool(opt.pack))
