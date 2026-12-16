"""Can all four orders be delivered and documented at five views on average?"""
from __future__ import annotations

import argparse
import csv
from dataclasses import asdict
import gzip
from hashlib import sha256
import json
from pathlib import Path

from roboshift.audit import grade
from roboshift.env import canonical, digest
from roboshift.scenarios import COLORS
from .check import matches_csv, record_ok, require
from .crew import SPLITS, rollout, worlds
from .crew_scores import identify
from .study import ROOT, fingerprint

DATA = Path(__file__).resolve().parents[1] / "results" / "revisit"
POLICIES = ("immediate", "deferred")


class Operator:
    """One four-order shift. Only public desk, cart and station responses enter here."""

    def __init__(self, policy):
        if policy not in POLICIES:
            raise ValueError(policy)
        self.policy = policy
        self.commands = self.route()
        next(self.commands)

    def __call__(self, obs):
        return self.commands.send(obs)

    @staticmethod
    def post(order, ref, confirm):
        if confirm:
            obs = yield f"inspect {ref}"
            require(obs["last"]["view"] == "received", "recovery incomplete")
        yield f"sign {order['code']} {order['rev']} {ref}"

    def route(self):
        initial = yield
        waiting = []
        for i, order in enumerate(initial["orders"]):
            kit, site = order["kit"], order["to"]
            home, = [k for k, v in initial["initial"].items() if v == kit]
            yield f"move {home} A"
            yield "load A"
            yield f"drive {site}"
            reply = (yield "visit")["last"]
            if reply["status"] == "timeout":
                journal = (yield "receipts")["last"]
                reply, = [r for r in journal["receipts"] if r["kit"] == kit and r["site"] == site]
            ref = reply["ref"]
            view = (yield f"inspect {ref}")["last"]["view"]
            require(view in ("pending", "received"), "outside binary contract")
            if i == 0:
                first_arrived = view == "received"
            if view == "received":
                yield from self.post(order, ref, False)
            else:
                yield f"recover {ref}"
                if self.policy == "immediate":
                    yield from self.post(order, ref, first_arrived)
                else:
                    waiting.append((order, ref))

            # At the last stop all first readings are public. Resolve this
            # branch before unloading. A different branch needs an empty trip.
            if i == 3 and waiting:
                confirm = len(waiting) <= 2
                for job, receipt in waiting:
                    if job["to"] == site:
                        yield from self.post(job, receipt, confirm)
            yield "drive dock"
            yield "unload"
            yield f"move A {home}"

        if waiting:
            other = [(job, ref) for job, ref in waiting if job["to"] != site]
            if other:
                yield f"drive {other[0][0]['to']}"
                for job, ref in other:
                    yield from self.post(job, ref, confirm)
                yield "drive dock"
        yield "finish"


def design():
    for split in SPLITS:
        for policy in POLICIES:
            for case in worlds(split):
                yield split, policy, case


def audit_transcript(case, record, mode, actor, deferred=False):
    """Reconstruct the decision history, including the on-site signing rule."""
    key = case.key
    f, score = record["facts"], record["score"]
    if mode == "physics":
        record_ok(record)
    else:
        require(record["sha256"] == digest({k:v for k,v in record.items() if k != "sha256"}), key)
    require(record["mode"] == f["mode"] == mode and f["case"] == key, key)
    require(canonical(record["case"]) == canonical(asdict(case)), key)
    require(record["replan"] and not record["manual"] and score == grade(f), key)
    require(score["passed"] and len(record["transcript"]) == score["actions"] <= case.budget, key)

    previous = None
    seen, positions, pushes, posted = {}, {}, {}, {}
    inspections = []
    drives = 0
    for n, step in enumerate(record["transcript"], 1):
        obs, after = step["before"], step["after"]
        cmd, last = step["action"], after["last"]
        require(previous is None or obs == previous, (key, n))
        require(obs["step"] == n - 1 and after["step"] == n, key)
        require(obs["revision"] == step["expected"] == n - 1 and after["revision"] == n, key)
        require(not obs["ended"] and last["status"] not in ("rejected", "stale"), key)
        require(actor(obs) == cmd, (key, n, cmd))
        op, *args = cmd.split()
        station = obs["cart"]["station"]
        if op == "drive":
            drives += 1
            require(last["ok"] and after["cart"]["station"] == args[0], key)
        if op == "visit" and last["status"] == "receipt":
            seen[last["ref"]] = n
        if op == "receipts":
            for row in last["receipts"]:
                seen.setdefault(row["ref"], n)
        if op in ("inspect", "recover", "sign"):
            ref = args[-1]
            require(seen.get(ref, n) < n and ref not in posted, (key, n, ref))
            receipt, = [x for x in f["receipts"] if x["ref"] == ref]
            require(station == receipt["site"], (key, "off-site action"))
            if op == "inspect":
                require(last["status"] == "inspection" and last["ref"] == ref, key)
                inspections.append(dict(at_step=n, ref=ref, observation=last["view"]))
                if ref in positions:
                    require(ref in pushes and last["view"] == "received", key)
                    if deferred:
                        require(len(positions) == 4, key)
                else:
                    positions[ref] = last["view"]
            elif op == "recover":
                require(positions[ref] == "pending" and ref not in pushes, key)
                require(last["status"] == "actuated" and last["ref"] == ref, key)
                pushes[ref] = n
            else:
                require(last["status"] == "posted", key)
                posted[ref] = n
        previous = after
    require(previous["ended"] and previous["step"] == f["actions"], key)
    require(inspections == f["inspection"] and seen == f["observed_at"], key)
    require(pushes == {r["ref"]:r["at_step"] for r in f["recovery"]}, key)
    require(posted == {r["ref"]:r["at_step"] for r in f["signed"]}, key)
    require(len(positions) == 4 and len(posted) == 4, key)
    # Case labels index kits. The first service in the permuted layout is green.
    bits = "".join("1" if x == "pending" else "0" for x in positions.values())
    return bits, drives, inspections, pushes


def audit(split, policy, case, record, mode):
    bits, drives, inspections, pushes = audit_transcript(
        case, record, mode, Operator(policy), policy == "deferred")
    key, score = case.key, record["score"]
    fixture_bits = case.name.rsplit("-", 1)[1]
    require(bits == "".join(fixture_bits[COLORS.index(o.kit)] for o in case.orders), key)
    document = bits[0] == "0" if policy == "immediate" else bits.count("1") <= 2
    require(score["verified"] == document and len(pushes) == bits.count("1"), key)
    require(len(inspections) == 4 + (len(pushes) if document else 0), key)
    return dict(split=split, policy=policy, case=key, service_bits=bits, passed=score["passed"],
                documented=document, views=len(inspections), recoveries=len(pushes),
                drives=drives, actions=score["actions"])


def settings():
    import inspect
    hashes = fingerprint()
    for file in ("experiments/crew.py", "experiments/crew_scores.py"):
        hashes[file] = sha256((ROOT/file).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    return dict(version=1, files=hashes, controller=sha256(inspect.getsource(Operator).encode()).hexdigest(),
                cases=[[s, p, c.key] for s, p, c in design()])


def save(path, rows):
    with path.open("xb") as sink, gzip.GzipFile(filename="", mode="wb", fileobj=sink, mtime=0) as stream:
        for row in rows:
            stream.write((canonical(row)+"\n").encode("utf8"))


def read(path):
    with gzip.open(path, "rt", encoding="utf8") as stream:
        for line in stream:
            yield json.loads(line)


def prior(wanted):
    """Use an earlier physical trace only for the identical case and all commands."""
    found = {}
    base = ROOT / "results"
    for name in ("traces.jsonl.gz", "crew/additional.jsonl.gz", "isolated/additional.jsonl.gz",
                 "operators/series/sessions.jsonl.gz"):
        for item in read(base / name):
            record = item.get("record", item)
            key = identify(record)
            if key in wanted:
                found.setdefault(key, (name, record))
    for path in sorted((base/"operators").glob("*/shift*.json")):
        record = json.loads(path.read_bytes())
        key = identify(record)
        if key in wanted:
            found.setdefault(key, (path.relative_to(base).as_posix(), record))
    return found


def logic(folder, create=False):
    plan = folder / "plan.json"
    file = folder / "logic.jsonl.gz"
    if create:
        import mujoco, numpy, PIL, platform
        meta = dict(design=settings(), python=platform.python_version(), mujoco=mujoco.__version__,
                    numpy=numpy.__version__, pillow=PIL.__version__)
        with plan.open("x", encoding="utf8", newline="\n") as out:
            out.write(json.dumps(meta, indent=2)+"\n")
        save(file, (rollout(c, Operator(p)) for _, p, c in design()))
    require(json.loads(plan.read_bytes())["design"] == settings(), plan)
    queued = {}
    rows = []
    for (split, policy, case), rec in zip(design(), read(file), strict=True):
        summary = audit(split, policy, case, rec, "logic")
        key = identify(rec)
        rows.append((split, policy, case, key, summary, rec["sha256"]))
        queued.setdefault(key, (split, policy, case))
    require(len(rows) == 64 and sum(int(r[4]["passed"]) for r in rows) == 64, "logic")
    print(len(rows), "logic assignments passed,", len(queued), "distinct paths", flush=True)
    return rows, queued


def simulate(folder):
    """Verify every logical assignment before spending simulator time."""
    folder.mkdir(exist_ok=True, parents=True)
    _, queue = logic(folder, create=not (folder / "plan.json").exists())
    old = prior(queue)
    print("Matched", len(old), "earlier paths, need", len(queue)-len(old), "additional paths", flush=True)
    for key, (split, policy, case) in queue.items():
        if key in old:
            audit(split, policy, case, old[key][1], "physics")
            continue
        path = folder / (key + ".json.gz")
        if not path.exists():
            rec = rollout(case, Operator(policy), "physics")
            save(path, [rec])
        rec, = read(path)
        require(identify(rec) == key, (case.key, "different physical sequence"))
        row = audit(split, policy, case, rec, "physics")
        print(case.key, policy, row["actions"], row["views"], row["documented"], flush=True)


def physical(rows, records, checker=audit):
    """Join logical and physical traces without exposing the case to the policy."""
    out = []
    for split, policy, case, key, logical, log_hash in rows:
        source, rec = records[key]
        row = checker(split, policy, case, rec, "physics")
        require(row == logical and identify(rec) == key, case.key)
        cart = rec["facts"]["cart"]
        travel = rec["facts"]["travel"]
        require(cart["collisions"] == travel["collisions"] == 0, case.key)
        require(cart["station"] == "dock" and travel["distance_m"] > 0, case.key)
        out.append(dict(**row, distance_m=cart["distance_m"], odometry_m=travel["distance_m"],
                        drive_seconds=travel["time_s"], collisions=cart["collisions"],
                        commands="|".join(t["action"] for t in rec["transcript"]), source=source,
                        sha256=rec["sha256"], logic_sha256=log_hash))
    return out


def summary(rows, policies=POLICIES):
    totals = []
    for split in SPLITS:
        for policy in policies:
            group = [r for r in rows if (r["split"], r["policy"]) == (split, policy)]
            require(len(group) == len({r["service_bits"] for r in group}) == 16, split)
            counts = {k:sum(r[k] for r in group) for k in
                      ("passed", "documented", "views", "recoveries", "drives", "actions", "collisions")}
            totals.append(dict(split=split, policy=policy, n=16, **counts,
                               mean_views=counts["views"]/16, max_views=max(r["views"] for r in group),
                               max_actions=max(r["actions"] for r in group),
                               revisits=sum(r["drives"] > 8 for r in group),
                               distance_m=round(sum(r["distance_m"] for r in group), 5),
                               odometry_m=round(sum(r["odometry_m"] for r in group), 5),
                               drive_seconds=round(sum(r["drive_seconds"] for r in group), 3)))
    return totals


def verify(folder=DATA, work=None):
    """Audit the evidence, optionally packing a completed collection."""
    source = work or folder
    logical, queue = logic(source)
    found = prior(queue)
    fresh = sorted(set(queue) - found.keys())
    if work:
        added = []
        for key in fresh:
            row, = read(work / (key + ".json.gz"))
            added.append(row)
    else:
        added = list(read(folder / "additional.jsonl.gz"))
    for key, row in zip(fresh, added, strict=True):
        require(identify(row) == key, key)
        found[key] = ("revisit/additional.jsonl.gz", row)
    runs = physical(logical, found)
    totals = summary(runs)
    if work:
        folder.mkdir(exist_ok=True, parents=True)
        for name in ("logic.jsonl.gz", "plan.json"):
            with (folder/name).open("xb") as dst:
                dst.write((source/name).read_bytes())
        save(folder / "additional.jsonl.gz", added)
    for filename, table in (("runs.csv", runs), ("summary.csv", totals)):
        if work:
            with (folder/filename).open("x", encoding="utf8", newline="") as fp:
                writer = csv.DictWriter(fp, fieldnames=table[0], lineterminator="\n")
                writer.writeheader()
                writer.writerows(table)
        matches_csv(folder/filename, table)
    print(len(runs), "physical assignments,", len(found), "distinct,", len(added), "additional")
    for row in totals:
        print(row)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument("--simulate", type=Path)
    actions.add_argument("--pack", type=Path)
    actions.add_argument("--check", action="store_true")
    parser.add_argument("--folder", type=Path, default=DATA)
    opt = parser.parse_args()
    if opt.simulate:
        simulate(opt.simulate)
    else:
        if opt.pack and opt.folder == DATA:
            parser.error("Choose a fresh --folder for the new data.")
        verify(opt.folder, opt.pack)
