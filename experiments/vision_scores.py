"""Score held receipts, raw pixels and counterbalanced interface decisions offline."""
import argparse
from pathlib import Path
from collections import Counter, defaultdict
from statistics import mean, median
import csv
import json

EXPECTED = {"pending": "A", "received": "B", "overrun": "C", "unknown": "C"}
KEYS = "ABC"


def pick(xs):
    best = max(xs)
    return KEYS[xs.index(best)] if xs.count(best) == 1 else "?"


def score(labels, answer, split):
    rows = [e for e in labels if e["split"] == split]
    counts = Counter()
    for r in rows:
        a = answer[r["id"]]
        if a not in tuple(KEYS):
            a = "?"
        counts[a] += 1
        counts["correct"] += int(a == EXPECTED[r["position"]])
        counts["false_arrival"] += int(a == "B" and not r["unassisted"])
        counts["accepted_arrival"] += int((a == "A" and r["advanced"]) or (a == "B" and r["unassisted"]))
        counts["overpush"] += int(a == "A" and r["unassisted"] and r["overrun"])
    return dict(split=split, n=len(rows), correct=counts["correct"], false_arrival=counts["false_arrival"],
                advance=counts["A"], arrived=counts["B"], uncertain=counts["C"], invalid=counts["?"],
                accepted_arrival=counts["accepted_arrival"], overpush=counts["overpush"])


def evaluate(folder):
    labels = json.loads((folder / "labels.json").read_bytes())
    ids = {e["id"] for e in labels}
    assert len(labels) == len(ids) == 80
    result = []

    def add(model, protocol, view, mapping, answers, votes=None, mass=None):
        assert set(answers) == ids
        for split in ("paired", "stress"):
            idx = [e["id"] for e in labels if e["split"] == split]
            stable = sum(len(set(votes[k])) == 1 and votes[k][0] != "?" for k in idx) if votes else ""
            prob = round(median([a for k in idx for a in mass[k]]), 6) if mass else ""
            result.append(dict(model=model, protocol=protocol, view=view, mapping=mapping,
                               **score(labels, answers, split), stable=stable, median_abc_mass=prob))

    add("color threshold", "calibrated", "raw", "none", {e["id"]: EXPECTED[e["fixed"]] for e in labels})
    for path in sorted(folder.glob("Qwen*-Instruct.jsonl")):
        model = path.stem
        def load(file):
            return [json.loads(x) for x in file.read_text(encoding="utf8").splitlines() if x]
        gen = load(path)
        generated = {row["id"]: row["reply"].strip() for row in gen}
        assert len(gen) == len(generated) == len(ids)+4
        add(model, "generate", "ack", "ABC", {k: generated["ack"] for k in ids})
        add(model, "generate", "camera", "ABC", {k: generated[k] for k in ids})
        add(model, "generate", "calibrated text", "ABC", {e["id"]: generated[e["fixed"]] for e in labels})
        grid = load(path.with_name(model+"-grid.jsonl"))
        assert len(grid) == 80*4*3
        for view in ("raw", "labels", "lines", "combined"):
            votes, mass = defaultdict(list), defaultdict(list)
            logits = defaultdict(list)
            for key in ("ABC", "BCA", "CAB"):
                answers = {}
                for r in grid:
                    if r["view"] != view or r["mapping"] != key:
                        continue
                    k = r["id"]
                    assert k not in answers
                    aligned = [r["scores"][KEYS.index(c)] for c in key]
                    answers[k] = pick(aligned)
                    votes[k].append(answers[k])
                    mass[k].append(r["mass"])
                    logits[k].append(aligned)
                add(model, "forced", view, key, answers)
            ensemble = {k: pick(list(map(mean, zip(*l)))) for k, l in logits.items()}
            add(model, "forced", view, "pooled", ensemble, votes, mass)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--out", required=True, type=Path)
    a = p.parse_args()
    rows = evaluate(a.folder)
    a.out.parent.mkdir(exist_ok=True, parents=True)
    with a.out.open("w", newline="", encoding="utf8") as f:
        w = csv.DictWriter(f, fieldnames=rows[0])
        w.writeheader()
        w.writerows(rows)
    for r in rows:
        if r["mapping"] in ("pooled", "none") or r["view"] == "camera":
            print(r["model"], r["protocol"], r["view"], r["split"], r["correct"], r["stable"])
