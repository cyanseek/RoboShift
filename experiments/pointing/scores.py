"""Score the archived delayed-pointing simulation with the Python standard library."""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
import csv
import gzip
import hashlib
import io
import json
import math
from pathlib import Path

if __package__:
    from .measure import HERE, NAMES, choices, fingerprint, load_lock, require, scenarios
else:
    from measure import HERE, NAMES, choices, fingerprint, load_lock, require, scenarios

DATA = HERE.parents[1]/"results"/"pointing"
METRICS = ("correct","wrong_contact","strict")


def pack(source, output):
    expected = dict(files=fingerprint(["measure.py","selected.json","delays.csv"]),settings=list(scenarios()))
    observed = json.loads((source/"design.json").read_bytes())
    require(observed==json.loads(json.dumps(expected)),"collection plan")
    output.mkdir(parents=True,exist_ok=False)
    file = output/"dynamics.jsonl.gz"
    with file.open("xb") as sink, gzip.GzipFile(filename="",mode="wb",fileobj=sink,mtime=0) as archive:
        for i, (scene,_) in enumerate(scenarios(),1):
            item = (source/f"{i:05}.json").read_bytes()
            require(json.loads(item)["scene"]==scene,scene)
            archive.write(item+b"\n")
    manifest = dict(files=observed["files"],histories=i,sha256=hashlib.sha256(file.read_bytes()).hexdigest())
    (output/"manifest.json").write_bytes((json.dumps(manifest,indent=2)+"\n").encode())


def read(output):
    meta = json.loads((output/"manifest.json").read_bytes())
    require(fingerprint(["measure.py","selected.json","delays.csv"])==meta["files"],"measurement code")
    file = output/"dynamics.jsonl.gz"
    require(hashlib.sha256(file.read_bytes()).hexdigest()==meta["sha256"],"archive checksum")
    with gzip.open(file,"rb") as stream:
        for i, ((scene, group), line) in enumerate(zip(scenarios(),stream,strict=True),1):
            row = json.loads(line)
            require(row["scene"]==scene,scene)
            yield i,row,group
        require(meta["histories"]==i==1568,"history count")


def validate(row):
    """Check order, quantized observations at receipt, servo samples and impulses."""
    scene, history = row["scene"],row["history"]
    _,_,_,step,end = scene
    times = list(range(0,end,step//50))+[end]
    require([t for t,xy in history]==times and sorted(row["owners"])==[0,1,2],scene)
    for _, xy in history:
        require(len(xy)==3 and xy==sorted(xy) and len({tuple(z) for z in xy})==3,scene)
        require(all(len(z)==2 and all(round(a/.002)*.002==a for a in z) for z in xy),scene)
    first = twin = None
    for path in row["paths"].values():
        samples = path["samples"]
        require(len(samples)==18 and len(path["full_sha256"])==64,scene)
        now = samples[0][0]
        if first is None:
            first = now
            twin = path["undriven"]
        require(first==now and path["undriven"]==twin and len(twin)==3,scene)
        for j, true_id in enumerate(row["owners"]):
            require([round(a/.002)*.002 for a in now[2*true_id:2*true_id+2]]==history[-1][1][j],scene)
        sums = [0.0]*3
        for q,ctrl,impulse in samples:
            require((len(q),len(ctrl),len(impulse))==(9,3,3),scene)
            require(all(map(math.isfinite,q+ctrl+impulse)) and all(a<=b for a,b in zip(sums,impulse)),scene)
            sums = impulse
        require(samples[0][2]==[0,0,0],scene)


def outcome(record, index, target):
    path = record["paths"][str(index)]
    q,_,impulse = path["samples"][-1]
    twin = path["undriven"]
    other = [j for j in range(3) if j!=target]
    wrong = max(impulse[j] for j in other)>=.0005
    advance = q[2*target+1]-twin[target][1]
    disturbed = max(math.dist(q[2*j:2*j+2], twin[j]) for j in other)
    touched = impulse[target]>=.0005
    pushed = touched and not wrong and advance>=.025
    return dict(correct=record["owners"][index]==target, touched=touched, wrong_contact=wrong,
                pushed=pushed, disturbed=disturbed>=.025, strict=pushed and disturbed<.025)


def verify_cues():
    with (HERE/"delays.csv").open(encoding="utf8",newline="") as f:
        table = list(csv.DictReader(f))
    with (HERE/"speech/sample/cues.csv").open(encoding="utf8",newline="") as f:
        raw = list(csv.DictReader(f))
    require(table==[{k:line[k] for k in table[0]} for line in raw],"measured speech times")


def evaluate(output):
    verify_cues()
    lock = load_lock()
    base, proposed = (lock[key]["choice"] for key in ("ordinary","paired"))
    totals = defaultdict(Counter)
    changes = defaultdict(Counter)
    paths = attempts = 0
    for i,row,labels in read(output):
        validate(row)
        family,_,_,cadence,_ = row["scene"]
        needed = set()
        for target,cue,phase,lag,picks in choices(row,labels):
            needed.update(picks.values())
            attempts += 1
            scores = {name:outcome(row,picks[name],target) for name in NAMES}
            focus = "positive" if lag else "zero"
            groups = [(phase,focus,"all","all"),(phase,str(lag),"lag","all"),
                      (phase,focus,"motion",family),(phase,focus,"interval",str(cadence)),
                      (phase,focus,"cue",str(cue))]
            for group in groups:
                for name in NAMES:
                    totals[group+(name,)].update(n=1,**scores[name])
                delta = changes[group]
                delta.update(n=1,different=picks[proposed]!=picks[base])
                for m in METRICS:
                    a,b = scores[base][m],scores[proposed][m]
                    delta[m+"_01"] += int(not a and b)
                    delta[m+"_10"] += int(a and not b)
                    delta[m+"_11"] += int(a and b)
                    delta[m+"_00"] += int(not a and not b)
            if lag==0:
                require(picks[base]==picks[proposed],(i,"zero lag"))
        require({str(k) for k in needed}==set(row["paths"]),i)
        paths += len(needed)
    require(attempts==9072 and paths==4704,"design")
    print(i,"histories,",paths,"paths,",attempts,"assignments per selector")
    def as_rows(items):
        names = ("callback","lag","grouping","level","selector")
        return [dict(**dict(zip(names,k)),**v) for k,v in sorted(items.items())]
    main = ("final","positive","all","all")
    for name in NAMES:
        print(name,totals[main+(name,)]["n"],[totals[main+(name,)][k] for k in METRICS])
    print("Changes from",base,"to",proposed,changes[main])
    return {"actions.csv":as_rows(totals),"changes.csv":as_rows(changes)}


def audit(output,write):
    for name,rows in evaluate(output).items():
        buf = io.StringIO(newline="")
        dest = csv.DictWriter(buf,fieldnames=list(rows[0]),lineterminator="\n")
        dest.writeheader()
        dest.writerows(rows)
        data = buf.getvalue().encode()
        if write:
            with (output/name).open("xb") as sink:
                sink.write(data)
        else:
            require(data==(output/name).read_bytes().replace(b"\r\n",b"\n"),name)


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check",action="store_true")
    mode.add_argument("--pack",type=Path)
    parser.add_argument("--folder",type=Path,default=DATA)
    opt = parser.parse_args()
    if opt.pack:
        if opt.folder==DATA:
            parser.error("Use --folder with a fresh directory for new data")
        pack(opt.pack,opt.folder)
    audit(opt.folder,bool(opt.pack))
