"""Compare fixed dispatch deadlines and equal time since target contact."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import gzip
from hashlib import sha256
import io
import json
import math
from pathlib import Path

if __package__:
    from .compare_motion import DATA, CONTROLS, choices, fingerprint, grade, paired, require, token
    from .measure import initial
else:
    from compare_motion import DATA, CONTROLS, choices, fingerprint, grade, paired, require, token
    from measure import initial

FIXED = tuple(range(850,1451,50))
RELATIVE = (200,400,600)
DESIGN = ["clock_test.md","clocks.py","motion.py","clearance.py","engine.py","selected.json"]
ARCHIVE = "clocks.jsonl.gz"


def jobs(folder):
    for i,row,labels,twins,paths in paired(folder):
        assigned = defaultdict(list)
        for target,cue,phase,lag,picks in choices(row,labels):
            if phase=="final" and lag:
                assigned[target].append([cue,lag,picks["displayed-velocity"]])
        if not assigned:
            continue
        require(sorted(assigned)==[0,1,2],i)
        for target,items in assigned.items():
            require(len({idx for cue,lag,idx in items})==1,(i,target))
        yield i,row,assigned,twins,paths


def integrate(row,assigned,paths):
    if __package__:
        from . import engine as e, clearance as c
    else:
        import engine as e, clearance as c
    step = round(e.STEP*1000)
    end = FIXED[-1]//step
    require(step==2 and e.STEPS==25 and e.ACT_FRAMES==17,"pinned clock")
    case = initial(row["scene"],e)
    m,mj = e.model(),e.mj
    root = e.initial(case)
    mj.mj_step(m,root,nstep=e.STEPS*case.receipt_id)
    require(root.qpos.tolist()==row["paths"]["0"]["samples"][0][0],"starting pose")
    idle = e.initial(case)
    mj.mj_step(m,idle,nstep=e.STEPS*case.receipt_id)
    twin = [idle.qpos[:6].tolist()]
    for _ in range(end):
        mj.mj_step(m,idle)
        twin.append(idle.qpos[:6].tolist())
    require(not idle.warning.number.any(),"unforced twin")
    visible = tuple({"frame_id":t,"xy":tuple(map(tuple,xy))} for t,xy in row["history"])
    tip = m.geom("tip").id
    ids = {m.geom(f"disc{i}").id:i for i in range(3)}
    force = e.np.zeros(6)

    def run(target,name,index):
        data = e.initial(case)
        mj.mj_step(m,data,nstep=e.STEPS*case.receipt_id)
        if name=="straight":
            servo = e.Servo(visible,index)
        elif name=="clearance":
            servo = c.AvoidingServo(visible,index)
        else:
            servo = c.SimpleServo(visible,index,rule=name)
        others = [j for j in range(3) if j!=target]
        impulse = [0.0]*3
        first = None
        snaps = []
        deadlines = set(FIXED)
        records = {}
        for k in range(end+1):
            ms = step*k
            if k%e.STEPS==0:
                age = k//e.STEPS
                if age<17:
                    frame = dict(frame_id=case.receipt_id+age,xy=e.detect(data))
                    data.ctrl[:] = servo.command(age,frame)
                if age<=21:
                    snaps.append([data.qpos.tolist(),data.ctrl.tolist(),impulse.copy()])
            if first is None and ms<=850 and impulse[target]>=e.IMPULSE_MIN:
                first = ms
                deadlines.update(first+d for d in RELATIVE)
            if ms in deadlines:
                xy = data.qpos[:6].tolist()
                dy = xy[2*target+1]-twin[k][2*target+1]
                shift = max(math.dist(xy[2*j:2*j+2],twin[k][2*j:2*j+2]) for j in others)
                records[ms] = [impulse[target],max(impulse[j] for j in others),dy,shift]
            if k==end:
                break
            mj.mj_step(m,data)
            for j in range(data.ncon):
                contact = data.contact[j]
                a,b = contact.geom1,contact.geom2
                if tip not in (a,b):
                    continue
                obj = ids[a if a!=tip else b]
                mj.mj_contactForce(m,data,j,force)
                impulse[obj] += e.STEP*max(0.,float(force[0]))
        require(not data.warning.number.any() and e.np.isfinite(data.qpos).all(),"solver warning")
        original = paths[name][index]
        require(token(snaps)==original["steps"] and snaps[-1]==original["t1050"],"replay drift")
        require(deadlines==set(records),"missing endpoint")
        return dict(first=first,series=[records[ms] for ms in sorted(records)])

    return [{name:run(t,name,assigned[t][0][-1]) for name in CONTROLS} for t in range(3)]


def simulate(folder,directory):
    directory.mkdir(parents=True,exist_ok=True)
    plan = directory/"design.json"
    files = fingerprint(DESIGN)
    if not plan.exists():
        with plan.open("x") as f:
            json.dump(files,f)
    require(json.loads(plan.read_bytes())==files,"changed design")
    for k,(i,row,assigned,_,paths) in enumerate(jobs(folder),1):
        dest = directory/f"{i:05}.json"
        if not dest.exists():
            obj = dict(i=i,source=token(row),outcomes=integrate(row,assigned,paths))
            tmp = dest.with_suffix(".partial")
            tmp.write_text(json.dumps(obj,separators=(",",":"),allow_nan=False),encoding="utf8")
            tmp.replace(dest)
        if k%100==0:
            print(k,"histories",k*3*len(CONTROLS),"extensions",flush=True)
    print("Completed",k,"histories",k*3*len(CONTROLS),"paths")


def pack(folder,directory):
    files = json.loads((directory/"design.json").read_bytes())
    require(files==fingerprint(DESIGN),"design changed")
    dest = folder/ARCHIVE
    with dest.open("xb") as f, gzip.GzipFile(filename="",mode="wb",fileobj=f,mtime=0) as stream:
        for k,(i,row,*_) in enumerate(jobs(folder),1):
            raw = (directory/f"{i:05}.json").read_bytes()
            require(json.loads(raw)["source"]==token(row),i)
            stream.write(raw+b"\n")
    meta = dict(files=files,histories=k,sha256=sha256(dest.read_bytes()).hexdigest())
    with (folder/"clocks.json").open("xb") as f:
        f.write((json.dumps(meta,indent=2)+"\n").encode())


def strict(records):
    results = {}
    first = records["first"]
    times = set(FIXED)
    if first is not None:
        require(0<first<=850 and first%2==0,"integration clock")
        times.update(first+d for d in RELATIVE)
    previous = (0.,0.)
    for ms,snapshot in zip(sorted(times),records["series"],strict=True):
        target,other,dy,shift = snapshot
        require(all(map(math.isfinite,snapshot)) and shift>=0,"invalid trajectory")
        require(target>=previous[0] and other>=previous[1],"decreasing impulse")
        previous = (target,other)
        results[ms] = target>=.0005 and other<.0005 and dy>=.025 and shift<.025
        if ms==850:
            require((target>=.0005)==(first is not None),"contact time flag")
    return {**{("dispatch",t):results[t] for t in FIXED},
            **{("contact",dt):first is not None and results[first+dt] for dt in RELATIVE}}


def checked(folder):
    meta = json.loads((folder/"clocks.json").read_bytes())
    source = folder/ARCHIVE
    require(meta["files"]==fingerprint(DESIGN) and
            meta["sha256"]==sha256(source.read_bytes()).hexdigest(),"clock files")
    with gzip.open(source,"rb") as stream:
        for k,(job,line) in enumerate(zip(jobs(folder),stream,strict=True),1):
            i,row,assigned,twins,paths = job
            rec = json.loads(line)
            require(rec["i"]==i and rec["source"]==token(row) and len(rec["outcomes"])==3,i)
            for target,items in enumerate(rec["outcomes"]):
                index = assigned[target][0][-1]
                require(tuple(items)==CONTROLS,i)
                results = {name:strict(v) for name,v in items.items()}
                for name,values in results.items():
                    for t,twin in twins.items():
                        sample = paths[name][index][f"t{t}"]
                        require(values[("dispatch",t)]==grade(row,index,target,twin,sample)["strict"],(i,t))
                yield i,target,assigned[target],items,results
        require(k==meta["histories"],"number of histories")


def audit(folder,write):
    tally = defaultdict(Counter)
    events = defaultdict(Counter)
    n = 0
    for i,target,assigned,items,results in checked(folder):
        n += len(assigned)
        for name,scores in results.items():
            passed = scores[("dispatch",850)]
            first_loss = next((t for t in FIXED if not scores[("dispatch",t)]),None)
            first = items[name]["first"]
            for view,w in (("assignment",len(assigned)),("history_target",1)):
                if passed:
                    z = events[(view,name)]
                    z.update(initial=w)
                    for t in FIXED[1:]:
                        z["first_loss_"+str(t)] += w*int(first_loss==t)
                    z["never_failed"] += w*int(first_loss is None)
                    z["final_pass"] += w*int(scores[("dispatch",1450)])
                for clock,ok in scores.items():
                    ref = results["straight"][clock]
                    tally[(view,*clock,name)].update(n=w,on_time=w*int(first is not None),
                        sum_first_ms=w*(first or 0),strict=w*int(ok),gain=w*int(ok and not ref),
                        loss=w*int(not ok and ref),both=w*int(ok and ref),neither=w*int(not ok and not ref))
    require(n==3024,"main design")
    for table,data,columns in (("clocks",tally,("weight","clock","ms","control")),
                               ("first_loss",events,("weight","control"))):
        rows = [dict(**dict(zip(columns,k,strict=True)),**c) for k,c in sorted(data.items())]
        buf = io.StringIO(newline="")
        writer = csv.DictWriter(buf,fieldnames=list(rows[0]),lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        dest = folder/(table+".csv")
        if write:
            with dest.open("xb") as f:
                f.write(buf.getvalue().encode())
        else:
            require(dest.read_bytes().replace(b"\r\n",b"\n")==buf.getvalue().encode(),table)
    for view in ("assignment","history_target"):
        for name in CONTROLS:
            vals = [tally[(view,c,t,name)] for c,t in
                    [("dispatch",d) for d in (850,1050,1450)]+[("contact",d) for d in RELATIVE]]
            print(view,name,vals[0]["n"],[v["strict"] for v in vals])


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--folder",type=Path,default=DATA)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--simulate",type=Path)
    mode.add_argument("--pack",type=Path)
    mode.add_argument("--check",action="store_true")
    args = p.parse_args()
    if args.simulate:
        simulate(args.folder,args.simulate)
    else:
        if args.pack:
            if args.folder==DATA:
                p.error("Use --folder with a fresh simulation for collection")
            pack(args.folder,args.pack)
        audit(args.folder,bool(args.pack))
