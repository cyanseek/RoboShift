"""Choose a clock on development scenes only, before evaluating either transfer set."""
from __future__ import annotations
import argparse
from hashlib import sha256
import json
from pathlib import Path

if __package__:
    from .selector import NAMES, choose
else:
    from selector import NAMES, choose

HERE = Path(__file__).resolve().parent


def require(ok, info):
    if not ok:
        raise ValueError(info)


def fingerprint(names):
    return {name:sha256((HERE/name).read_bytes().replace(b"\r\n",b"\n")).hexdigest() for name in names}


def observe(case, engine):
    """Roll forward with the carriage parked. Only the evaluator can see body IDs."""
    m, data = engine.model(), engine.initial(case)
    point = engine.click(case, data)
    history = []
    for t in range(case.receipt_id + 1):
        if t == case.shown_id:
            require(engine.owner(data, point) == case.target, case.case_id)
            require(engine.dist2(point, engine.centers(data)[case.target]) <= engine.RADIUS**2,
                    case.case_id)
        if t == case.receipt_id or t % (case.preview_ms//50) == 0:
            history.append((t, engine.detect(data)))
        if t < case.receipt_id:
            engine.mj.mj_step(m, data, nstep=engine.STEPS)
    ids = tuple(engine.owner(data,xy) for xy in history[-1][1])
    require(sorted(ids)==[0,1,2] and not data.warning.number.any(), case.case_id)
    return tuple(history), point, ids


def votes(history, shown, event, pointer):
    return {name:choose(name, history, shown, event, pointer) for name in NAMES}


def ground(case, engine):
    history, pointer, owners = observe(case, engine)
    picks = votes(history, case.shown_id, case.event_id, pointer)
    right = {k:owners[idx]==case.target for k,idx in picks.items()}
    return dict(case=case.case_id, shown=case.shown_id, event=case.event_id, pointer=pointer,
                history=history, owners=owners, picks=picks, target=case.target, right=right)


def best(scores, keep=NAMES):
    top = max(scores[k] for k in keep)
    return [k for k in keep if scores[k] == top]


def train(engine):
    original = [c for c in engine.cases() if c.display_ms==0]
    require(len(original)==504 and max(c.layout for c in original)==3, "ordinary selection")
    rows = [ground(c,engine) for c in original]
    totals = {k:sum(r["right"][k] for r in rows) for k in NAMES}
    tied = best(totals)
    neutral = [r for c,r in zip(original,rows,strict=True) if c.motion=="convoy" and
               c.speed==.12 and c.delay_ms==150 and c.preview_ms==50 and c.layout==0 and c.target<2]
    require(len(neutral)==2,"budget control")
    extra = {k:sum(r["right"][k] for r in neutral) for k in NAMES}
    pairs = []
    for left,right in engine.matched_pairs():
        a,b = ground(left,engine),ground(right,engine)
        require(all(a[key]==b[key] for key in ("event","pointer","history","owners")),a["case"])
        require(a["target"]!=b["target"] and a["shown"]!=b["shown"],a["case"])
        both = {k:a["right"][k] and b["right"][k] for k in NAMES}
        pairs.append(dict(cases=[a["case"],b["case"]],both=both))
        if len(pairs)==1:
            require((left.layout,left.speed,left.pair_gap_ms,left.delay_ms)==(0,.24,250,150),"pair")
            first = [a,b]
    require(len(pairs)==72,"development pairs")
    matched = best(pairs[0]["both"],tied)
    placebo = best(extra,tied)
    sensitivity = {k:sum(r["both"][k] for r in pairs) for k in NAMES}
    return dict(selection_files=fingerprint(["selector.py","engine.py","select_clock.py","PROTOCOL.md"]),
                physics=dict(mujoco=engine.mj.__version__,numpy=engine.np.__version__,seed=engine.SEED),
                ordinary=dict(n=len(rows),correct=totals,tied=tied,choice=tied[0]),
                extra=dict(n=2,cases=[r["case"] for r in neutral],correct=extra,tied=placebo,choice=placebo[0]),
                paired=dict(n=2,probe=first,both=pairs[0]["both"],tied=matched,choice=matched[0]),
                sensitivity=dict(n=72,both=sensitivity,
                                 retained=[best(row["both"],tied) for row in pairs]))


def load_lock(path=HERE/"selected.json"):
    frozen = json.loads(path.read_bytes())
    require(frozen["selection_files"] == fingerprint(frozen["selection_files"]),"selection files differ")
    for r in frozen["paired"]["probe"]:
        require(r["picks"]==votes(r["history"],r["shown"],r["event"],r["pointer"]), "selection changed")
    return frozen


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    mode = args.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write",type=Path)
    mode.add_argument("--check",action="store_true")
    mode.add_argument("--replay",action="store_true")
    opt = args.parse_args()
    if opt.check:
        lock = load_lock()
    else:
        if __package__:
            from . import engine
        else:
            import engine
        lock = train(engine)
        body = json.dumps(lock,indent=2,ensure_ascii=False,allow_nan=False)+"\n"
        if opt.write:
            with opt.write.open("x",encoding="utf8",newline="\n") as dst:
                dst.write(body)
        else:
            require(load_lock()==json.loads(body),"training differs")
    for label in ("ordinary","extra","paired"):
        print(label,lock[label].get("correct", lock[label].get("both")),lock[label]["choice"])
    print("All development pairs",lock["sensitivity"]["both"])
