"""Recount two public robot datasets, with no network access or trajectory downloads.

The default command checks the public histograms with standard Python. Supplying a
source directory also verifies the upstream files and reconstructs each histogram.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import hashlib
from html.parser import HTMLParser
import io
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "results" / "field"
REVISION = "92ce78c1e34068547a8a7759736671081373316b"
CHECKSUMS = {
    "franka": "f8a6ebb0798a4137eabb730997a3ec04d6ca502f6f186c8f09efccca326e3b81",
    "bimanual-yam": "1ae484f39f13813c103cf6ccf56d7bba1536f27695832a5be69b00ac61eedc57",
    "so101": "24bccfa5fb45f449111bdd7f423f04e063d4c99666613560234f9229dd26d307",
}
STATIONERY = "https://openai.robocurve.org/stationerybench/"
STATIONERY_SHA = "3706482671ef0abc2e77de89c536038e12a626490aa7b47e52bb01244a02496d"
# Anchor the chosen trial IDs and histogram digests independently of the
# files under results/. The source mode additionally rebuilds every cell.
SNAPSHOT = "0b03844ba062f8170dcf089279fb33f26b275dcb1866291d5bf8524c05306a27"
MODEL = "GPT-6 Astra"
POLICY = "MolmoAct2"
TASKS = ("Uncap the marker", "Pour paper clips into a lifted bowl",
         "Hand a ruler between arms, cup to cup", "Pull the middle sticky note from a stack",
         "Open the box, take out an eraser, close the lid")
CLIPS = (("T1", 6), ("T1", 8), ("T1", 10), ("T2", 1))
HIST = ("robot", "verdict", "first", "other", "count")
STOPS = ("task", "model", "termination", "progress", "count")
GAPS = (0, 25, 50, 75, 90, 100)
FIELDS = ("comparison_id", "episode_index", "opponent_episode_index", "run_id",
          "opponent_run_id", "side", "instruction", "scene", "site", "evaluator_id",
          "policy", "success", "partial_success", "result", "preference")


def require(condition, description):
    if not condition:
        raise ValueError(description)


def digest(content):
    return hashlib.sha256(content).hexdigest()


def pinned(path, expected):
    content = path.read_bytes()
    require(digest(content) == expected, f"Wrong source version for {path.name}")
    return content


def scores(rows):
    """Collapse matched rows only after validating explicit success against progress."""
    groups = defaultdict(list)
    episodes, runs = set(), set()
    for row in rows:
        require(all(row[k] is not None for k in FIELDS if not k.startswith("opponent_")),
                "Missing required field")
        key = row["episode_index"]
        require(key not in episodes and row["run_id"] not in runs, "Duplicate attempt")
        episodes.add(key)
        runs.add(row["run_id"])
        require(row["side"] in ("A", "B") and row["preference"] in ("A", "B", "tie"),
                "Unknown side or preference")
        result = ("tie" if row["preference"] == "tie" else
                  "win" if row["preference"] == row["side"] else "loss")
        require(result == row["result"], "Row verdict contradicts preference")
        p = row["partial_success"] * 100
        require(0 <= p <= 100 and abs(p - round(p)) < 1e-6, "Noninteger progress")
        require(row["success"] in (True, False) and row["success"] == (round(p) == 100),
                "Full label differs from progress of 100")
        groups[row["comparison_id"]].append((row, round(p)))
    output = Counter()
    for pair in groups.values():
        if len(pair) == 1:
            (a, p), = pair
            require(a["opponent_episode_index"] is None and a["opponent_run_id"] not in runs,
                    "An unmatched record points to an available opponent")
            output["single-" + a["result"], p, None] += 1
            continue
        require(len(pair) == 2, "Invalid comparison size")
        (a, p), (b, q) = sorted(pair, key=lambda item: item[0]["side"])
        require((a["side"], b["side"]) == ("A", "B"), "Duplicate side")
        for x, y in ((a, b), (b, a)):
            require(x["opponent_episode_index"] == y["episode_index"] and
                    x["opponent_run_id"] == y["run_id"], "Nonreciprocal pair")
        require(all(a[k] == b[k] for k in ("preference", "instruction", "scene", "site", "evaluator_id")),
                "Pair has inconsistent metadata")
        require(a["policy"] != b["policy"], "One policy on both sides")
        if a["result"] == "tie":
            output["tie", p, q] += 1
        else:
            w, l = (p, q) if a["result"] == "win" else (q, p)
            output["decided", w, l] += 1
    return output


def histogram(source):
    import duckdb
    db = duckdb.connect(":memory:")
    result = Counter()
    try:
        for name, sha in CHECKSUMS.items():
            path = source / (name + ".parquet")
            pinned(path, sha)
            table = db.read_parquet(str(path)).project(",".join(FIELDS))
            counts = scores(dict(zip(FIELDS, row)) for row in table.fetchall())
            result.update({(name, *key): n for key, n in counts.items()})
    finally:
        db.close()
    return result


class Runs(HTMLParser):
    def __init__(self):
        super().__init__()
        self.cells = None
        self.reading = False
        self.counts = Counter()
        self.links = {}
        self.seen = set()

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.cells, self.urls = [], set()
        elif tag == "td" and self.cells is not None:
            self.reading = True
            self.cells.append("")
        elif tag == "a" and self.reading:
            self.urls.add(dict(attrs).get("href", ""))

    def handle_data(self, data):
        if self.reading:
            self.cells[-1] += data

    def handle_endtag(self, tag):
        if tag == "td":
            self.reading = False
        elif tag == "tr" and self.cells is not None:
            if len(self.cells) == 9 and self.cells[1] in (MODEL, POLICY):
                task, model, trial, points, stop = self.cells[:5]
                task = "T" + str(TASKS.index(task) + 1)
                key = (task, model, int(trial))
                require(key not in self.seen and 1 <= key[2] <= 20, "Invalid stationery trial")
                self.seen.add(key)
                self.counts[task, model, stop, int(points)] += 1
                if model == MODEL and (task, key[2]) in CLIPS:
                    (clip,) = [url for url in self.urls if url.startswith("runs/videos/")]
                    require(re.fullmatch(r"runs/videos/rig-\d+_[0-9a-f]+\.mp4", clip), "Unexpected URL")
                    name = clip.rsplit("/", 1)[1][:-4]
                    require(f"runs/transcripts/{name}.html" in self.urls, "Missing transcript")
                    self.links[task, key[2]] = dict(task=task, trial=key[2], points=int(points),
                                                    termination=stop, run=name)
            self.cells = None


def stationery(source):
    raw = pinned(source / "stationery.html", STATIONERY_SHA)
    parser = Runs()
    parser.feed(raw.decode("utf-8"))
    parser.close()
    require(len(parser.seen) == 200, "Incomplete stationery trial grid")
    return parser.counts, [parser.links[key] for key in CLIPS]


def to_csv(fields, counts):
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(fields)
    for key, n in sorted(counts.items()):
        writer.writerow((*key, n))
    return buf.getvalue()


def read_csv(path, fields):
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        require(tuple(next(reader)) == fields, "Incorrect columns")
        counts = Counter()
        for a, b, c, d, count in reader:
            key = (a, b, int(c), int(d) if d else None) if fields == HIST else (a, b, c, int(d))
            require(key not in counts and int(count) > 0, "Invalid histogram bin")
            counts[key] = int(count)
        return counts


def open_summary(data, robot):
    # First row is the winner for decided pairs, side A for ties.
    cells = {key: 0 for key in ("both", "winner_only", "loser_only", "neither")}
    solo = {name: [0, 0] for name in ("win", "loss", "tie")}  # partial, full
    ties = [0, 0, 0]
    gaps = {g: [0, 0] for g in GAPS}
    smaller = equal = 0
    for (name, verdict, p, q), n in data.items():
        require(name in CHECKSUMS, "Unknown embodiment")
        if robot != "all" and robot != name:
            continue
        require(0 <= p <= 100, "Invalid progress")
        if verdict in ("single-win", "single-loss", "single-tie"):
            require(q is None, "Unobserved score on singleton")
            solo[verdict[7:]][int(p == 100)] += n
            continue
        require(q is not None and 0 <= q <= 100, "Missing or invalid second progress")
        if verdict == "tie":
            ties[int(p == 100) + int(q == 100)] += n
            continue
        require(verdict == "decided", "Unknown preference label")
        cells[("both" if q == 100 else "winner_only") if p == 100 else
              ("loser_only" if q == 100 else "neither")] += n
        smaller += n * (p < q)
        equal += n * (p == q)
        for cutoff in GAPS:
            if p - q >= cutoff:
                gaps[cutoff][int(p == 100)] += n
    total = sum(cells.values())
    pairs = total + sum(ties)
    singleton = sum(map(sum, solo.values()))
    won = cells["winner_only"] + cells["both"]
    # Each unpaired loss implies one unknown winner, each unpaired win a known one.
    known_full, unknown = won + solo["win"][1], sum(solo["loss"])
    return dict(robot=robot, rows=pairs * 2 + singleton, pairs=pairs, decided=total,
                any_full=total - cells["neither"], winner_full=won, cells=cells, ties=ties,
                unpaired=singleton, single_by_verdict=solo,
                with_missing=dict(min_full=known_full, max_full=known_full + unknown,
                                  decided=total + sum(solo["win"]) + unknown),
                lower_progress=smaller, equal_progress=equal, gaps=[
                    dict(min_gap=g, decided=a+b, winner_full=b) for g, (a, b) in gaps.items()])


def station_summary(counts):
    rows = []
    for model in (MODEL, POLICY):
        for task in ["all"] + [f"T{i}" for i in range(1, 6)]:
            stops = Counter()
            full = done_full = 0
            for (name, system, termination, score), n in counts.items():
                if model != system or task not in (name, "all"):
                    continue
                require(score in (0, 25, 50, 75, 100), "Unexpected stationery score")
                stops[termination] += n
                full += n * (score == 100)
                done_full += n * (termination == "done" and score == 100)
            size = sum(stops.values())
            require(size == (100 if task == "all" else 20), "Invalid trial count")
            rows.append(dict(model=model, task=task, n=size, full=full, done=stops["done"],
                             done_full=done_full, other_full=full-done_full,
                             terminations=dict(sorted(stops.items()))))
    require(sum(counts.values()) == 200, "Extra stationery records")
    return rows


def build(hist, stops, examples):
    tracks = [open_summary(hist, name) for name in ("all", *CHECKSUMS)]
    require([(r["task"], r["trial"]) for r in examples] == list(CLIPS), "Wrong case study")
    for r in examples:
        require(re.fullmatch(r"rig-\d+_[0-9a-f]+", r["run"]) and
                stops[r["task"], MODEL, r["termination"], r["points"]] > 0, "Invalid clip")
    return {
        "revision": REVISION,
        "source_sha256": {**CHECKSUMS, "stationery.html": STATIONERY_SHA},
        "open_track": tracks,
        "stationery": station_summary(stops),
        "examples": examples,
    }


def bundle(hist, stops, examples):
    report = build(hist, stops, examples)
    files = {
        "pairs.csv": to_csv(HIST, hist),
        "stops.csv": to_csv(STOPS, stops),
    }
    report["histogram_sha256"] = {k: digest(v.encode()) for k, v in files.items()}
    files["summary.json"] = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    return files


def check(source=None):
    if source is not None:
        files = bundle(histogram(source), *stationery(source))
    else:
        examples = json.loads((RESULTS / "summary.json").read_bytes())["examples"]
        files = bundle(read_csv(RESULTS / "pairs.csv", HIST),
                       read_csv(RESULTS / "stops.csv", STOPS), examples)
    require(digest(files["summary.json"].encode()) == SNAPSHOT,
            "Rebuilt summary differs from the published snapshot")
    for filename, data in files.items():
        require((RESULTS / filename).read_text(encoding="utf-8") == data, f"{filename} differs")
    return json.loads(files["summary.json"])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, help="Folder with the three Parquet files and stationery.html")
    p.add_argument("--export", type=Path, help="Write a fresh copy to a new directory")
    options = p.parse_args()
    if options.export:
        if not options.source:
            p.error("--export requires --source")
        files = bundle(histogram(options.source), *stationery(options.source))
        options.export.mkdir(parents=True, exist_ok=False)
        for name, content in files.items():
            (options.export / name).write_bytes(content.encode("utf-8"))
        print("Exported", len(files), "files")
        return
    report = check(options.source)
    for r in report["open_track"]:
        print(r["robot"], r["rows"], "rows,", r["unpaired"], "unpaired,",
              r["winner_full"], "full winners in", r["any_full"], "with a full outcome,",
              r["decided"], "decided pairs")
    for r in report["stationery"]:
        if r["task"] == "all":
            print(r["model"], r["done"], "done,", r["done_full"], "done with full progress,",
                  r["full"], "full in", r["n"])
    print("Source files and histograms agree." if options.source else "Histogram check passed.")


if __name__ == "__main__":
    main()
