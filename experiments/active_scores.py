"""Build or verify public records of the three cooperative camera sessions."""
from __future__ import annotations
from collections import Counter
from dataclasses import asdict
from io import BytesIO
import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path

from .active import CAPS, schedule
from .check import matches_csv, record_ok, require
from roboshift.env import canonical

OUT = Path(__file__).resolve().parents[1]/"results"/"operators"/"series"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def shots(d):
    for event in d["transcript"]:
        if event["after"]["last"]["status"] == "inspection":
            yield event["after"]["step"]


def pack(directories,folder):
    if len(directories)!=len(CAPS):
        raise ValueError("Supply one series for each cap in order")
    pics = folder/"images"
    pics.mkdir(parents=True,exist_ok=False)
    with (folder/"sessions.jsonl.gz").open("xb") as sink, gzip.GzipFile(
            filename="",mode="wb",fileobj=sink,mtime=0) as f:
        for root,cap in zip(directories,CAPS):
            for index in range(1,17):
                path = root/f"run-{index:02}"
                d = json.loads((path/"evidence.json").read_bytes())
                files = {int(p.stem[6:]):p for p in path.glob("frame-*.png")}
                require(sorted(files)==list(shots(d)),path.name)
                frames = {}
                for n,p in sorted(files.items()):
                    data = p.read_bytes()
                    key = sha(data)
                    frames[str(n)] = key
                    file = pics/(key+".png")
                    if not file.exists():
                        file.write_bytes(data)
                refused = path/"refused.txt"
                row = dict(cap=cap,index=index,record=d,images=frames,
                           refused=int(refused.read_text()) if refused.exists() else 0)
                f.write((canonical(row)+"\n").encode("utf8"))


def replay(d, images):
    from PIL import Image
    from roboshift.env import Shift
    case, = [c for c in schedule() if c.key==d["facts"]["case"]]
    with Shift(case,"physics") as s:
        for n,event in enumerate(d["transcript"],1):
            result = s.step(event["action"],expected=event["expected"])
            require(result==event["after"],(case.key,n,"observation"))
            if n in images:
                target = BytesIO()
                Image.fromarray(s._chutes[result["last"]["ref"]].image()).save(target,format="PNG")
                require(sha(target.getvalue())==images[n],(case.key,n,"receiver image"))
        require(s.evidence()["sha256"]==d["sha256"],(case.key,"record"))


def check(folder,write=False,physical=False,only=None):
    pictures = set()
    sessions = []
    summary = []
    with gzip.open(folder/"sessions.jsonl.gz","rt",encoding="utf8") as f:
        for cap in CAPS:
            counts = Counter()
            for index,case in enumerate(schedule(),1):
                row = json.loads(next(f))
                d = row["record"]
                record_ok(d)
                require((row["cap"],row["index"])==(cap,index),case.key)
                require(canonical(d["case"])==canonical(asdict(case)),case.key)
                images = {int(k):v for k,v in row["images"].items()}
                require(sorted(images)==list(shots(d)),case.key)
                for key in images.values():
                    require(len(key)==64 and all(ch in "0123456789abcdef" for ch in key),case.key)
                    b = (folder/"images"/(key+".png")).read_bytes()
                    require(sha(b)==key,case.key)
                    pictures.add(key)
                actions = [event["action"] for event in d["transcript"]]
                views = sum(a.startswith("inspect ") for a in actions)
                require(len(images)<=views<=cap,case.key)
                if physical and (only is None or only==cap):
                    replay(d,images)
                    print("Matched",cap,index,flush=True)
                score, facts = d["score"],d["facts"]
                counts.update(n=1,signed=score["checks"]["desk"],fulfilled=score["fulfilled"],
                              passed=score["passed"],witnessed=score["verified"],requests=views,
                              views=len(images),excess=score["excess"],rejected=row["refused"],
                              moves=len(facts["recovery"]),actions=len(actions))
                sessions.append(dict(cap=cap,sequence=index,case=case.key,signed=score["checks"]["desk"],
                                     passed=score["passed"],witnessed=score["verified"],
                                     fulfilled=score["fulfilled"],requests=views,views=len(images),
                                     rejected=row["refused"],moves=len(facts["recovery"]),
                                     actions=len(actions),commands="|".join(actions),
                                     frames="|".join(f"{k}={v}" for k,v in sorted(images.items())),
                                     sha256=d["sha256"]))
            summary.append(dict(cap=cap,**counts))
            print(summary[-1],flush=True)
        require(not f.read(),"Extra sessions")
    require(pictures=={p.stem for p in (folder/"images").glob("*.png")},"Unlinked frame")
    for name,rows in (("runs",sessions),("summary",summary)):
        file = folder/(name+".csv")
        if write:
            with file.open("x",encoding="utf8",newline="") as f:
                w = csv.DictWriter(f,fieldnames=rows[0],lineterminator="\n")
                w.writeheader()
                w.writerows(rows)
        matches_csv(file,rows)
    print(len(sessions),"shifts,",len(pictures),"distinct PNGs")


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--folder",type=Path,default=OUT)
    p.add_argument("--pack",type=Path,nargs=3)
    p.add_argument("--replay",action="store_true")
    p.add_argument("--cap",type=int,choices=CAPS)
    args = p.parse_args()
    if args.cap and not args.replay:
        p.error("Use --cap only to restrict a physical replay")
    if args.pack:
        pack(args.pack,args.folder)
    check(args.folder,bool(args.pack),args.replay,args.cap)
