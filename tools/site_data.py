"""Build local, no-fetch camera comparisons and extract the recorded UI decisions."""
from pathlib import Path
import csv, json, shutil, hashlib

BASE = Path(__file__).resolve().parents[1]
SRC = BASE / "results"
DST = BASE / "docs" / "data"


def read(path):
    return json.loads(path.read_bytes())


def copy(a,b):
    b.parent.mkdir(exist_ok=True,parents=True)
    shutil.copyfile(a,b)


def build():
    DST.mkdir(exist_ok=True, parents=True)
    sides = {}
    for k, group in enumerate(("north", "south")):
        folder = SRC / "operators" / group
        data = read(folder / "shift.json")
        facts = data["facts"]
        side = []
        for r in facts["receipts"]:
            ref = r["ref"]
            obs = [v for v in facts["inspection"] if v["ref"] == ref]
            for v in obs:
                name = f'frame-{v["at_step"]:02}.png'
                copy(folder / name, DST / group / name)
            side.append(dict(kit=r["kit"], station=r["site"], refs=[v["at_step"] for v in obs],
                views=[v["observation"] for v in obs],
                actions=[v["action"] for v in data["transcript"] if v["action"].endswith(" "+ref)]))
        sides[group] = side
    h = SRC/"handoff"
    models = ("rule","Qwen2.5-VL-7B-Instruct","Qwen2.5-VL-3B-Instruct","Qwen3-VL-2B-Instruct")
    bank = read(h/"belt.json")
    positions = {}
    for d in bank:
        index = str(d["surface"])+str(int(d["dropped"]))
        frames = []
        for i,state in enumerate(d["states"]):
            name = "belt-"+index+"-"+str(i)+".png"
            copy(h/"images"/(state["image"]+".png"), DST/name)
            frames.append([name,state["truth"]["status"]])
        positions[index] = frames
    scores = list(csv.DictReader((h/"summary.csv").open(encoding="utf8")))
    runs = {}
    for item in csv.DictReader((h/"rollouts.csv").open(encoding="utf8")):
        key = str(models.index(item["model"]))+"-"+item["policy"]
        runs.setdefault(item["case"],{})[key]=[item["commands"].split("|"),item["passed"]=="True",
                                        item["errors"].split("|") if item["errors"] else [],item["witnessed"]=="True"]
    data = dict(twins=sides, frames=positions, runs=runs, models=models, scores=scores)
    (DST/"replay.js").write_text("window.RECORDS="+json.dumps(data, separators=(",", ":"))+";\n",encoding="utf8")
    print(len(runs),"handoff worlds,",len(scores),"conditions,",len(sides),"camera sessions")
    for name in ("vision.csv","budget.json"):
        copy(SRC/name,DST/name)
    for part in ("work","transfer","independent","station","common"):
        copy(SRC/part/"runs.csv", DST/(part+".csv"))
    copy(h/"inspection.json", DST/"inspection.json")
    for name in ("summary.csv", "runs.csv"):
        copy(SRC/"crew"/name,DST/("crew-"+name))
    for x in ("summary","rollouts"):
        copy(h/(x+".csv"), DST/("handoff-"+x+".csv"))
    copy(SRC/"traces.jsonl.gz",DST/"traces.jsonl.gz")
    copy(BASE/"integrations"/"rmf"/"reports"/"published.json",DST/"rmf.json")
    for path in (BASE/"docs"/"media").glob("*.srt"):
        lines = path.read_text(encoding="utf-8-sig").splitlines()
        text = "\n".join(x.replace(",",".") if "-->" in x else x for x in lines)
        path.with_suffix(".vtt").write_text("WEBVTT\n\n"+text.strip()+"\n",encoding="utf8")
    # Published text is LF on every platform, including fresh Windows builds.
    for item in DST.rglob("*"):
        if item.is_file() and item.suffix in {".csv", ".js", ".json"}:
            b = item.read_bytes()
            if b"\r\n" in b:
                item.write_bytes(b.replace(b"\r\n", b"\n"))
    digest = {p.relative_to(DST).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
              for p in DST.rglob("*") if p.is_file() and p.name != "checksums.json"}
    (DST/"checksums.json").write_bytes((json.dumps(digest,sort_keys=True,indent=2)+"\n").encode("utf8"))


if __name__ == "__main__":
    build()
