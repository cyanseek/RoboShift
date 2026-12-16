"""Resolve the five selectors on identical public observations and simulate the chosen actions."""
from __future__ import annotations

import argparse
from collections import defaultdict
import csv
from decimal import Decimal, ROUND_CEILING
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

if __package__:
    from .select_clock import require, load_lock, fingerprint, votes, observe
    from .selector import NAMES
else:
    from select_clock import require, load_lock, fingerprint, votes, observe
    from selector import NAMES

HERE = Path(__file__).resolve().parent
TIMES = ("partial","final")


def token(value):
    return sha256(json.dumps(value,sort_keys=True,allow_nan=False,separators=(",",":")).encode()).hexdigest()


def conditions():
    with (HERE/"delays.csv").open(encoding="utf8") as f:
        rows = list(csv.DictReader(f))
    require([int(r["id"]) for r in rows] == [1,2,4,5,6,8,9,11,12], "nine cues")
    table = defaultdict(list)
    for row, phase, lag in product(rows, TIMES, (0,250,500)):
        wait = (Decimal(row[phase+"_after_cue_ms"])/50).to_integral_value(rounding=ROUND_CEILING)
        table[int(wait)+lag//50].append([int(row["id"]),phase,lag])
    return table


def scenarios():
    # Velocity, integration interval and callback offsets are integer mm/s, ms and ticks.
    for family in ("still","convoy","pass","impact"):
        for speed in ((0,) if family=="still" else (30,75)):
            for layout,step in product(range(8,12),(50,250)):
                for end,labels in sorted(conditions().items()):
                    yield [family,layout,speed,step,end], labels


def choices(observation,labels):
    for target, pointer in enumerate(observation["pointers"]):
        for cue, phase, lag in labels:
            picked = votes(observation["history"], 0, lag//50, pointer)
            require(all(k in (0,1,2) for k in picked.values()), "unexpected abstention")
            yield target,cue,phase,lag,picked


def initial(scene, eng):
    family,layout,speed,preview,end = scene
    return eng.Case(family,layout,speed/1000,0,0,end*50,preview)


def run(scene, labels, eng):
    from dataclasses import replace
    case = initial(scene,eng)
    history, _, owners = observe(case,eng)
    pointers = []
    for target in range(3):
        q = replace(case,target=target)
        start = eng.initial(q)
        pt = eng.click(q,start)
        require(eng.owner(start,pt)==target and eng.dist2(pt,eng.centers(start)[target]) <= eng.RADIUS**2,
                (scene,"pointer"))
        pointers.append(pt)
    obs = dict(scene=scene,pointers=pointers,history=history,owners=owners)
    # A target does not enter the dynamics. Replay once per selected current index
    # after grouping by identical physical start state and measurement history.
    desired = set()
    for *_,picked in choices(obs,labels):
        desired.update(picked.values())
    paths = {}
    for idx in sorted(desired):
        def fixed(measurements, shown, point):
            observed = tuple((r["frame_id"],r["xy"]) for r in measurements)
            require(history==observed and shown==0, "replay observation")
            return idx
        result = eng.run_case(case,fixed,trace=True)
        trace = result["trace"]
        require(owners[idx]==result["chosen_body"], "replay identity")
        frames = trace["frames"]
        tail = [[row["qpos"],row["ctrl"],row["impulse"]] for row in frames[case.receipt_id:]]
        paths[str(idx)] = dict(samples=tail,undriven=trace["idle_end"],full_sha256=token(frames))
    return dict(**obs, paths=paths)


def collect(work):
    if __package__:
        from . import engine
    else:
        import engine
    lock = load_lock()
    require(lock["physics"]==dict(mujoco=engine.mj.__version__,numpy=engine.np.__version__,
                                   seed=engine.SEED), "use pinned simulation environment")
    work.mkdir(parents=True, exist_ok=True)
    design = dict(files=fingerprint(["measure.py","selected.json","delays.csv"]),
                  settings=list(scenarios()))
    plan = work/"design.json"
    if not plan.exists():
        with plan.open("x", encoding="utf8") as fh:
            json.dump(design, fh)
    require(json.loads(plan.read_bytes())==json.loads(json.dumps(design)), "mixed collection settings")
    npaths = 0
    for i, (scene,labels) in enumerate(scenarios(),1):
        dest = work/f"{i:05}.json"
        if dest.exists():
            line = json.loads(dest.read_bytes())
        else:
            line = run(scene,labels,engine)
            staging = dest.with_suffix(".tmp")
            staging.write_text(json.dumps(line,separators=(",",":"),allow_nan=False),encoding="utf8")
            staging.replace(dest)
        require(line["scene"]==scene, "scene order")
        npaths += len(line["paths"])
        if i%100==0:
            print(i,"measurement histories",npaths,"rollouts",flush=True)
    print(i,"completed",npaths,"physical rollouts")


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--simulate",type=Path,required=True)
    collect(parser.parse_args().simulate)
