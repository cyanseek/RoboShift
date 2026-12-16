"""Reproduce the five published histories. Only --replay needs MuJoCo."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import math

if __package__:
    from .compare_motion import DATA, choices, grade, paired, require, token
    from .measure import initial
    from .motion import simulate
else:
    from compare_motion import DATA, choices, grade, paired, require, token
    from measure import initial
    from motion import simulate

NAMES = ("straight","delay100","clearance")
EXAMPLES = {697:2,752:2,780:2,1372:0,1400:0}
TIMES = tuple(range(0,1051,10))


def geometry(twin,pose,target):
    q,ctrl,impulse = pose
    bodies = [q[2*j:2*j+2] for j in range(3)]
    shift = [math.dist(p,twin[j]) for j,p in enumerate(bodies)]
    others = [j for j in range(3) if j!=target]
    return dict(advance_mm=round(1000*(bodies[target][1]-twin[target][1]),4),
                neighbor_mm=round(1000*max(shift[j] for j in others),4),
                other_impulse=max(impulse[j] for j in others),target_impulse=impulse[target])


def examples(folder):
    for i,row,labels,twins,mapping in paired(folder):
        if i>max(EXAMPLES):
            return
        if i not in EXAMPLES:
            continue
        target = EXAMPLES[i]
        calls = [[cue,lag,picks["displayed-velocity"]] for t,cue,phase,lag,picks in choices(row,labels)
                 if phase=="final" and lag and t==target]
        index = calls[0][2]
        require(all(v==index for _,_,v in calls) and row["owners"][index]==target,i)
        public = dict(history=i,scene=row["scene"],target=target,index=index,
                      cues=[c[:2] for c in calls],results={})
        for name in NAMES:
            p = mapping[name][index]
            v = dict(steps=p["steps"])
            for ms,twin in twins.items():
                frame = p["t"+str(ms)]
                v[str(ms)] = {**geometry(twin,frame,target),**grade(row,index,target,twin,frame)}
            public["results"][name] = v
        yield public,row


def frames(row,index):
    """Return all 526 frames including the matching undriven twin."""
    if __package__:
        from . import engine as e
    else:
        import engine as e
    case = initial(row["scene"],e)
    data = e.initial(case)
    m = e.model()
    e.mj.mj_step(m,data,nstep=e.STEPS*case.receipt_id)
    idle = []
    for tick in range(526):
        idle.append(e.centers(data).tolist())
        if tick<525:
            e.mj.mj_step(m,data)
    return idle,{name:simulate(row,name,index,full=True) for name in NAMES}


def replay(public,row):
    idle,full = frames(row,public["index"])
    target = public["target"]
    for name,records in full.items():
        score = public["results"][name]
        require(token(records[::25])==score["steps"],"action replay")
        for ms in (850,1050):
            sample = geometry(idle[ms//2],records[ms//2],target)
            require(all(score[str(ms)][k]==v for k,v in sample.items()),"twin replay")
    def mm(pose):
        return [round(a*1000,4) for a in pose]
    return dict(**public,
                idle=[mm(sum(idle[t//2],[])) for t in TIMES],
                poses={k:[mm(v[t//2][0]) for t in TIMES] for k,v in full.items()})


def check(folder=DATA,output=None,regenerate=False):
    if output is None:
        output = folder/"replays.json"
    src = None if not output.exists() else json.loads(output.read_bytes())
    result = dict(ms=list(TIMES),examples=[])
    if not regenerate:
        require(src is not None and src["ms"]==list(TIMES),"sampling clock")
    failed = 0
    for n,(pub,row) in enumerate(examples(folder)):
        if regenerate:
            item = replay(pub,row)
        else:
            item = src["examples"][n]
            require(pub=={k:item[k] for k in pub},"summary differs")
        require(tuple(item["poses"])==NAMES,"controllers")
        require(len(item["idle"])==len(TIMES) and all(len(p)==6 for p in item["idle"]),"twin")
        for name,poses in item["poses"].items():
            require(len(poses)==len(TIMES) and all(len(p)==9 and all(map(math.isfinite,p)) for p in poses),
                    "sample shape")
            require(poses[0]==item["poses"]["straight"][0],"unmatched start")
            for ms in (850,1050):
                j = TIMES.index(ms)
                q = [v/1000 for v in poses[j]]
                twin = [v/1000 for v in item["idle"][j]]
                stats = geometry([twin[c:c+2] for c in (0,2,4)],(q,None,[0]*3),pub["target"])
                for key in ("neighbor_mm","advance_mm"):
                    require(abs(pub["results"][name][str(ms)][key]-stats[key])<.0003,"geometry")
        if not pub["results"]["clearance"]["1050"]["strict"]:
            failed += len(pub["cues"])
        result["examples"].append(item)
    require(failed==6 and len(result["examples"])==len(EXAMPLES),"case selection")
    if src is not None:
        require(result==src,"unequal replay")
    else:
        require(regenerate and output!=DATA/"replays.json","supply a new --output")
        with output.open("xb") as dest:
            dest.write((json.dumps(result,separators=(",",":"),allow_nan=False)+"\n").encode())
    print(len(EXAMPLES),"matched replays,",failed,"late clearance losses counted with cue weights")


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--folder",type=Path,default=DATA)
    p.add_argument("--output",type=Path)
    p.add_argument("--replay",action="store_true")
    opt = p.parse_args()
    check(opt.folder,opt.output,opt.replay)
