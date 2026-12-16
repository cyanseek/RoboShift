"""Extend the recorded scene 200 ms past the action window, with fixed control alternatives."""
from __future__ import annotations
import argparse
from pathlib import Path
import json

if __package__:
    from .measure import initial, token, fingerprint
    from .select_clock import load_lock, require
    from .scores import DATA, read, validate
else:
    from measure import initial, token, fingerprint
    from select_clock import load_lock, require
    from scores import DATA, read, validate

CONTROLS = ("straight","left35","right35","delay100","short65","away35","clearance")


def simulate(record,name,index,full=False):
    if __package__:
        from . import engine as e, clearance as c
    else:
        import engine as e, clearance as c
    require(CONTROLS[1:-1]==c.RULES and name in CONTROLS, "controller list")
    case = initial(record["scene"],e)
    m = e.model()
    mj = e.mj
    data = e.initial(case)
    mj.mj_step(m,data,nstep=e.STEPS*case.receipt_id)
    before = record["paths"][str(index)]
    require(data.qpos.tolist()==before["samples"][0][0],"dispatch pose changed")
    visible = tuple({"frame_id":t,"xy":tuple(map(tuple,xy))} for t,xy in record["history"])
    if name=="straight":
        actuator = e.Servo(visible,index)
    elif name=="clearance":
        actuator = c.AvoidingServo(visible,index)
    else:
        actuator = c.SimpleServo(visible,index,rule=name)
    tip = m.geom("tip").id
    ids = {m.geom(f"disc{i}").id:i for i in range(3)}
    force = e.np.zeros(6)
    impulse = [0.]*3
    samples = []
    frames = []
    for age in range(22):
        if age < 17:
            data.ctrl[:] = actuator.command(age,dict(frame_id=case.receipt_id+age,xy=e.detect(data)))
        samples.append([data.qpos.tolist(),data.ctrl.tolist(),impulse.copy()])
        if age == 21:
            break
        for step in range(e.STEPS):
            if full:
                frames.append([data.qpos.tolist(),data.ctrl.tolist(),impulse.copy()])
            mj.mj_step(m,data)
            for j in range(data.ncon):
                contact = data.contact[j]
                a,b = contact.geom1, contact.geom2
                if tip not in (a,b):
                    continue
                actor = ids[a if a!=tip else b]
                mj.mj_contactForce(m,data,j,force)
                impulse[actor] += e.STEP*max(0.,float(force[0]))
    require(not data.warning.number.any() and e.np.isfinite(data.qpos).all(), "solver warning")
    if name=="straight":
        require(samples[:18]==before["samples"], "straight trajectory differs")
    if full:
        frames.append(samples[-1])
        return frames
    return dict(t850=samples[17],t1050=samples[21],steps=token(samples))


def check_twin(record):
    if __package__:
        from . import engine as e
    else:
        import engine as e
    case = initial(record["scene"],e)
    twin = e.initial(case)
    m = e.model()
    e.mj.mj_step(m,twin,nstep=(case.receipt_id+17)*e.STEPS)
    require(e.centers(twin).tolist()==record["paths"]["0"]["undriven"],"unforced endpoint")
    e.mj.mj_step(m,twin,nstep=4*e.STEPS)
    return e.centers(twin).tolist()


def collect(source,work):
    load_lock()
    work.mkdir(parents=True,exist_ok=True)
    plan = work/"design.json"
    files = fingerprint(["clearance.py","motion.py","followup.md","engine.py","selector.py","selected.json"])
    if not plan.exists():
        with plan.open("x") as out:
            json.dump(files,out)
    require(json.loads(plan.read_bytes())==files,"mixed versions")
    for i,row,_ in read(source):
        validate(row)
        dest = work/f"{i:05}.json"
        if not dest.exists():
            paths = {k:[simulate(row,k,j) for j in range(3)] for k in CONTROLS}
            item = dict(scene=row["scene"],source=token(row),coast=check_twin(row),actions=paths)
            tmp = dest.with_suffix(".partial")
            tmp.write_text(json.dumps(item,separators=(",",":"),allow_nan=False),encoding="utf8")
            tmp.replace(dest)
        if i%100==0:
            print(i,"histories",i*21,"extensions",flush=True)
    print(i,"histories",i*21,"extensions",flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path,default=DATA)
    p.add_argument("--simulate",type=Path,required=True)
    args=p.parse_args()
    collect(args.source,args.simulate)
