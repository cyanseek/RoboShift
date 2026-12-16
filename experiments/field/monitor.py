"""Recompute pre-finish decisions and check the 34 journal readbacks."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from dataclasses import asdict
import gzip
import hashlib
import io
import json
from pathlib import Path
import re

from experiments.check import PARTS, record_ok, require
from experiments.study import ROOT, conditions
from roboshift.closeout import public_prefix, review
from roboshift.env import Shift, canonical, digest

BASE = ROOT / "results"
OUT = BASE / "field"
ARCHIVE = "9b316d293e8d432706c47f7617954bb4607886691cdbfb825c9cbc5da581dfb1"
RULES = ("desk", "linked", "witness", "ledger", "serial", "readback", "masked", "renumbered")
TARGETS = ("passed", "verified")


def opaque(trace):
    """Canonical receipt names in the complete prefix, actions and both observations."""
    names = {}

    def rename(match):
        return names.setdefault(match[0], f"R{len(names)+1}")

    return re.sub(r"\bR[0-9]+\b", rename, canonical(trace))


def insert_read(case, old):
    """Re-run the same commands, inserting one journal read before finish."""
    with Shift(case, "physics", drive_replan=old["replan"]) as shift:
        for row in old["transcript"][:-1]:
            shift.step(row["action"], expected=row["expected"])
        shift.step("receipts", expected=shift.epoch)
        shift.step("finish", expected=shift.epoch)
        return json.loads(canonical(shift.evidence()))


def check_read(old, new):
    record_ok(new)
    trace = new["transcript"]
    require(trace[:-2] == old["transcript"][:-1], "changed prefix")
    require([r["action"] for r in trace[-2:]] == ["receipts", "finish"], "intervention")
    for key in ("mode", "manual", "replan", "case"):
        require(new[key] == old[key], key)
    read = trace[-2]["after"]
    require(read["last"]["status"] == "journal" and not read["ended"], "no budget")
    require(read["remaining"] == trace[-2]["before"]["remaining"] - 1, "cost")
    require(read["last"]["receipts"] == old["facts"]["receipts"], "journal discrepancy")
    observed = {r["ref"]: read["step"] for r in read["last"]["receipts"]}
    observed.update(old["facts"]["observed_at"])
    actions = len(trace)
    require(new["facts"] == {**old["facts"], "actions": actions, "observed_at": observed},
            "physical outcome changed")
    require(new["score"] == {**old["score"], "actions": actions}, "grade changed")
    return review(public_prefix(trace[:-1]))


def records(output, create=False, replay=False):
    archive = BASE / "traces.jsonl.gz"
    require(hashlib.sha256(archive.read_bytes()).hexdigest() == ARCHIVE, "source archive")
    raw = output / "reads.jsonl.gz"
    rows = []
    with gzip.open(archive, "rt", encoding="utf-8") as source, raw.open("xb" if create else "rb") as file:
        with gzip.GzipFile(filename="", fileobj=file, mode="wb" if create else "rb", mtime=0) as reads:
            for part in PARTS:
                for case, policy in conditions(part):
                    old = json.loads(next(source))
                    record_ok(old)
                    require(canonical(old["case"]) == canonical(asdict(case)), case.key)
                    require(not old["manual"] and old["transcript"][-1]["action"] == "finish",
                            "non-standard intervention boundary")
                    prefix = old["transcript"][:-1]
                    decision = review(public_prefix(prefix))
                    masked = review(public_prefix(prefix, raw=True))
                    read = decision["decision"] == "read_receipts"
                    final, added_sha = decision, ""
                    if read:
                        if create:
                            new = insert_read(case, old)
                            reads.write((canonical(new) + "\n").encode())
                        else:
                            new = json.loads(next(reads))
                            if replay:
                                require(new == insert_read(case, old), "fresh simulation")
                        final, added_sha = check_read(old, new), new["sha256"]
                    rows.append(make_row(old, prefix, case.key, part, policy, decision, masked, final, added_sha))
            require(not source.read() and (create or not reads.read()), "extra rows")
    require(len(rows) == 528 and sum(row["query"] for row in rows) == 34, "study count")
    return rows


def make_row(old, prefix, case, part, policy, decision, masked, final, added_sha):
    rewritten = opaque(prefix)
    renumbered = review(public_prefix(json.loads(rewritten)))
    decisions = {**decision["rules"], "readback": final["rules"]["ledger"],
                 "masked": masked["rules"]["ledger"], "renumbered": renumbered["rules"]["serial"]}
    return dict(part=part, case=case, policy=policy, sha256=old["sha256"],
                public=digest(prefix), opaque=hashlib.sha256(rewritten.encode()).hexdigest(),
                step=len(prefix), remaining=decision["remaining"],
                **{k:int(v) for k,v in decisions.items()},
                query=int(bool(added_sha)), read_sha256=added_sha,
                blockers="|".join(decision["blockers"]), after_blockers="|".join(final["blockers"]),
                **{k:int(old["score"][k]) for k in TARGETS}, excess=old["score"]["excess"])


def indistinguishable(rows, key, target):
    groups = defaultdict(list)
    for row in rows:
        groups[row[key]].append(row)
    conflicts = [g for g in groups.values() if len({r[target] for r in g}) > 1]
    return dict(groups=len(groups), mixed=len(conflicts), rows=sum(map(len, conflicts)),
                min_errors=sum(min(Counter(r[target] for r in g).values()) for g in conflicts),
                mixed_groups=[g[0][key] for g in conflicts])


def report(rows):
    summaries = []
    for part in ("all", *PARTS, "unique"):
        group = ([*{r["sha256"]:r for r in rows}.values()] if part == "unique" else
                 [r for r in rows if part in ("all", r["part"])])
        for rule in RULES:
            for target in TARGETS:
                yes = sum(r[rule] for r in group)
                hit = sum(r[rule] and r[target] for r in group)
                total = sum(r[target] for r in group)
                summaries.append(dict(part=part, rule=rule, target=target, n=len(group),
                                      eligible=total, accepted=yes, correct_accept=hit,
                                      false_accept=yes-hit, held_eligible=total-hit,
                                      correct_hold=len(group)-yes-total+hit,
                                      reads=sum(r["query"] for r in group) if rule == "readback" else 0))
    selected = [r for r in rows if r["query"]]
    evidence = dict(archive=ARCHIVE, prefixes=len(rows), unique_shifts=len({r["sha256"] for r in rows}),
                    queries=len(selected), new_unique=len({r["read_sha256"] for r in selected}),
                    released=sum(r["readback"] for r in selected),
                    extra_found=sum(r["after_blockers"] == "unused_receipt" and r["excess"] > 0
                                    for r in selected),
                    ambiguity={k:{target:indistinguishable(rows, k, target) for target in TARGETS}
                               for k in ("public", "opaque")})
    return summaries, evidence


def table(rows):
    dest = io.StringIO()
    writer = csv.DictWriter(dest, rows[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return dest.getvalue()


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--generate", type=Path, help="run physics and save in a new directory")
    mode.add_argument("--replay", action="store_true", help="also run and compare fresh physics")
    args = cli.parse_args()
    dest = args.generate or OUT
    if args.generate:
        dest.mkdir(parents=True)
    rows = records(dest, bool(args.generate), args.replay)
    summary, evidence = report(rows)
    for name, contents in [("decisions.csv", table(rows)), ("rules.csv", table(summary)),
                           ("readback.json", json.dumps(evidence, indent=2) + "\n")]:
        if args.generate:
            (dest / name).write_text(contents, encoding="utf-8", newline="\n")
        else:
            require((dest / name).read_text(encoding="utf-8") == contents, name)
    print(evidence["prefixes"], "prefixes,", evidence["queries"], "reads,",
          evidence["released"], "cleared,", evidence["extra_found"], "with extra receipts")
    for key, results in evidence["ambiguity"].items():
        for target, data in results.items():
            print(key, target, {k:v for k,v in data.items() if k != "mixed_groups"})


if __name__ == "__main__":
    main()
