"""With one journal read, compare checking at timeout with checking at closeout."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import asdict
import gzip
import hashlib
import json
from pathlib import Path

from experiments.check import record_ok, require
from experiments.study import conditions
from .monitor import ARCHIVE, BASE, OUT, check_read, table
from roboshift.closeout import public_prefix, review
from roboshift.env import Shift, canonical
from roboshift.operators import Operator, play
from roboshift.scenarios import STOPS


class FirstTimeout:
    """Same retry operator with one query after the first ambiguous write."""
    def __init__(self):
        self.operator = Operator("refresh")
        self.read = False

    def __call__(self, obs):
        if not self.read and obs["last"]["status"] == "timeout":
            self.read = True
            return "receipts"
        return self.operator(obs)


def follows(trace, agent):
    return all(agent(row["before"]) == row["action"] for row in trace)


def replay(case):
    with Shift(case, "physics") as env:
        return json.loads(canonical(play(env, FirstTimeout())))


def inputs():
    path = BASE / "traces.jsonl.gz"
    require(hashlib.sha256(path.read_bytes()).hexdigest() == ARCHIVE, "source changed")
    pairs = {}
    with gzip.open(path, "rb") as archive:
        for part in ("work", "transfer"):
            for case, policy in conditions(part):
                item = json.loads(next(archive))
                if policy not in {"refresh", "reconcile"}:
                    continue
                record_ok(item)
                require(canonical(asdict(case)) == canonical(item["case"]), "order")
                require(follows(item["transcript"], Operator(policy)), "controller mismatch")
                pairs.setdefault(case.key, dict(case=case, part=part))[policy] = item
    late = {}
    with gzip.open(OUT / "reads.jsonl.gz", "rb") as archive:
        for line in archive:
            item = json.loads(line)
            key = item["facts"]["case"]
            original = pairs[key]["refresh"]
            if item["transcript"][:-2] == original["transcript"][:-1]:
                require(key not in late or late[key] == item, "inconsistent readback")
                check_read(original, item)
                late[key] = item
    require(len(pairs) == 44 and len(late) == 24, "case count")
    return pairs, late


def details(part, case, method, item, first, origin):
    record_ok(item)
    trace = item["transcript"]
    require(trace[-1]["action"] == "finish", "budget")
    review_result = review(public_prefix(trace[:-1]))
    reads = [i for i,r in enumerate(trace,1) if r["action"] == "receipts"]
    score = item["score"]
    facts = item["facts"]
    extra = Counter((r["kit"], r["site"]) for r in facts["receipts"]) - Counter(
        (o["kit"], o["to"]) for o in facts["orders"] if not o["cancelled"])
    visits = sum(n for (_, site),n in extra.items() if site in STOPS)
    scans = sum(n for (_, site),n in extra.items() if site not in STOPS)
    require(visits + scans == score["excess"], "service totals")
    return dict(part=part, case=case.key, method=method, origin=origin, sha256=item["sha256"],
                first_timeout=first, reads=len(reads), actions=len(trace),
                first_read=reads[0] if reads else 0, excess=score["excess"],
                extra_visits=visits, extra_scans=scans,
                passed=int(score["passed"]), verified=int(score["verified"]),
                ready=int(review_result["rules"]["ledger"]), advice=review_result["decision"])


def paired(new_records, create, resimulate):
    cases, late = inputs()
    rows = []
    for key, group in cases.items():
        case, part = group["case"], group["part"]
        retry, every = group["refresh"], group["reconcile"]
        before = retry["transcript"]
        first = next((i for i, row in enumerate(before,1) if row["after"]["last"]["status"] == "timeout"),0)
        end = late.get(key,retry)
        require((key in late) == bool(first), "not the same treated cases")
        if follows(every["transcript"], FirstTimeout()):
            early, origin = every, "reconcile"
        else:
            if create:
                early = replay(case)
                new_records.write((canonical(early)+"\n").encode())
            else:
                early = json.loads(next(new_records))
                if resimulate:
                    require(early == replay(case), "physics replay")
            origin = "early"
        require(early["case"] == retry["case"] and not early["manual"] and early["replan"], key)
        require(follows(early["transcript"], FirstTimeout()), "early controller")
        for run in (early, end, every):
            if first:
                require(run["transcript"][:first] == before[:first], "changed prefix")
            else:
                require(run == retry, "changed untreated control")
        for method, run, source in (("retry", retry, "refresh"),
                                    ("late", end, "reads" if first else "refresh"),
                                    ("early", early, origin), ("every", every, "reconcile")):
            row = details(part,case,method,run,first,source)
            if method in ("late", "early"):
                require(row["reads"] == int(bool(first)), "query budget")
                if first:
                    expect = first+1 if method=="early" else len(before)
                    require(row["first_read"] == expect, "query timing")
            if method=="every":
                require(row["reads"] == sum(e["after"]["last"]["status"]=="timeout"
                                            for e in run["transcript"]), "read after timeout")
            rows.append(row)
    require(create or not new_records.read(), "extra records")
    return rows


def summarize(rows):
    grouped = defaultdict(list)
    for r in rows:
        for group in ["all", r["part"], "timeout" if r["first_timeout"] else "clean"]:
            grouped[group, r["method"]].append(r)
    output = []
    for (group, method), run in grouped.items():
        ref = grouped[group,"late"]
        require([r["case"] for r in ref] == [r["case"] for r in run], group)
        counts = Counter((a["verified"],b["verified"]) for a,b in zip(ref,run))
        totals = {k:sum(r[k] for r in run) for k in (
            "reads","actions","excess","extra_visits","extra_scans","passed","verified","ready")}
        output.append(dict(group=group, method=method, n=len(run), **totals,
                           gained_vs_late=counts[0,1], lost_vs_late=counts[1,0]))
    return output


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    options = cli.add_mutually_exclusive_group()
    options.add_argument("--generate", type=Path, help="save new trajectories to a fresh directory")
    options.add_argument("--replay", action="store_true", help="compare the new trajectories with physics")
    args = cli.parse_args()
    folder = args.generate or OUT
    if args.generate:
        folder.mkdir(parents=True)
    with (folder / "early.jsonl.gz").open("xb" if args.generate else "rb") as file:
        with gzip.GzipFile(filename="", fileobj=file, mode="wb" if args.generate else "rb", mtime=0) as stream:
            rows = paired(stream, bool(args.generate), args.replay)
    summary = summarize(rows)
    for name, data in [("timing.csv",rows), ("timing_totals.csv",summary)]:
        if args.generate:
            (folder / name).write_bytes(table(data).encode())
        else:
            require((folder / name).read_text(encoding="utf-8") == table(data), name)
    print(sum(r["origin"]=="early" for r in rows), "new trajectories")
    print(table([r for r in summary if r["group"]=="all"]).strip())


if __name__ == "__main__":
    main()
