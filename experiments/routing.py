"""Compile a confirmation plan under both a camera budget and a return-trip budget.

The queue is fixed before dispatch. Two branches can keep recovered orders open.
A held signature must be posted on site. Every first view is on the delivery trip.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
from functools import lru_cache
from itertools import product
from pathlib import Path
import csv
import json

from . import revisit
from .check import require, matches_csv
from .crew import SPLITS, rollout, worlds
from .crew_scores import identify
from roboshift.env import canonical
from roboshift.scenarios import COLORS

DATA = Path(__file__).resolve().parents[1] / "results" / "routing"
POLICIES = ("no-return", "selective", "alternate")


@dataclass(frozen=True, order=True)
class Branch:
    prefix: str
    revisit: bool
    certify: tuple[str, ...]


@dataclass(frozen=True)
class Plan:
    documented: int
    trips: int
    confirmations: int
    branches: tuple[Branch, ...]

    def branch(self, bits):
        return next(b for b in self.branches if bits.startswith(b.prefix))


def schedule(orders, policy):
    if policy not in POLICIES:
        raise ValueError("Unknown route")
    if policy != "alternate":
        return orders
    first = orders[0]["to"]
    a = [o for o in orders if o["to"] == first]
    b = [o for o in orders if o["to"] != first]
    return [item for pair in zip(a, b, strict=True) for item in pair]


def strings(n):
    return ("".join(bits) for bits in product("01", repeat=n))


def site_plan(sites):
    if len(sites) != 4 or len(set(sites)) != 2 or sites.count(sites[0]) != 2:
        raise ValueError("Expected two orders at each of two branches")
    early, = set(sites) - {sites[-1]}
    depth = max(i+1 for i, site in enumerate(sites) if site == early)
    return early, depth


def options(prefix, sites):
    """Nondominated candidates in a subtree after the last delivery to branch A."""
    early, d = site_plan(sites)
    a = sum(z == "1" and s == early for z, s in zip(prefix, sites))
    b = prefix.count("1") - a
    tails = sorted(strings(4-d), key=lambda x:(x.count("1"), x))
    n = len(tails)
    late_fee = 0
    for count in range(n+1):
        if count:
            late_fee += b + tails[count-1].count("1")
        # If every parcel arrived, documentation already follows from the first views.
        if count == 0 and a+b == 0:
            continue
        chosen = tuple(prefix+tail for tail in tails[:count])
        yield Plan(count, 0, late_fee + (a*n if count else 0),
                   (Branch(prefix, False, chosen),))
        if a and 0 < count < n:
            yield Plan(count, n, late_fee + a*count, (Branch(prefix, True, chosen),))


@lru_cache(None)
def frontier(sites):
    """For each combination of costs considered, keep the most witnessed shifts."""
    _, d = site_plan(sites)
    table = {(0, 0):Plan(0, 0, 0, ())}
    for prefix in strings(d):
        new = {}
        for change in options(prefix, sites):
            for plan in table.values():
                fee = plan.confirmations + change.confirmations
                trips = plan.trips + change.trips
                key = (fee, trips)
                documented = plan.documented + change.documented
                if key not in new or new[key].documented < documented:
                    new[key] = Plan(documented, trips, fee, plan.branches+change.branches)
        table = new
    return tuple(table.values())


def optimize(sites, views=80, trips=16):
    """First maximize witnessed shifts, then minimize return trips, then views."""
    if views < 64 or trips < 0:
        raise ValueError("Four initial views for each of 16 assignments are mandatory")
    return min((p for p in frontier(tuple(sites)) if p.confirmations+64 <= views and p.trips <= trips),
               key=lambda p:(-p.documented, p.trips, p.confirmations, p.branches))


def certificate(sites):
    """Compact budget frontier at fixed total 80 views, for publication."""
    return [asdict(optimize(sites, trips=limit)) for limit in range(17)]



class Operator(revisit.Operator):
    """Apply a fixed prefix plan using the public queue and current inspections."""
    def __init__(self, policy):
        if policy not in POLICIES:
            raise ValueError("Unknown scheduling policy")
        self.policy = policy
        self.commands = self.route()
        next(self.commands)

    def route(self):
        initial = yield
        orders = schedule(initial["orders"], self.policy)
        sites = tuple(o["to"] for o in orders)
        early, d = site_plan(sites)
        plan = optimize(sites, trips=0 if self.policy == "no-return" else 16)
        bits = ""
        pending = {site: [] for site in sites}
        for i, order in enumerate(orders, 1):
            kit, site = order["kit"], order["to"]
            home, = [k for k, v in initial["initial"].items() if v == kit]
            yield f"move {home} A"
            yield "load A"
            yield f"drive {site}"
            receipt = (yield "visit")["last"]
            if receipt["status"] == "timeout":
                ledger = (yield "receipts")["last"]
                receipt, = [r for r in ledger["receipts"] if r["kit"] == kit and r["site"] == site]
            ref = receipt["ref"]
            zone = (yield f"inspect {ref}")["last"]["view"]
            bits += {"received": "0", "pending": "1"}[zone]
            if zone == "pending":
                yield f"recover {ref}"
                pending[site].append((order, ref))
            else:
                yield from self.post(order, ref, False)
            if i == d:
                branch = plan.branch(bits)
                if not branch.revisit:
                    for job, reference in pending[site]:
                        yield from self.post(job, reference, bool(branch.certify))
            if i == 4:
                for job, reference in pending[site]:
                    yield from self.post(job, reference, bits in branch.certify)
            yield "drive dock"
            yield "unload"
            yield f"move A {home}"
        if branch.revisit:
            yield f"drive {early}"
            for job, reference in pending[early]:
                yield from self.post(job, reference, bits in branch.certify)
            yield "drive dock"
        yield "finish"


def audit(split, policy, case, record, mode):
    bits, drives, inspections, pushes = revisit.audit_transcript(case, record, mode, Operator(policy))
    orders = schedule([asdict(o) for o in case.orders], policy)
    sites = tuple(o["to"] for o in orders)
    early, _ = site_plan(sites)
    branch = optimize(sites, trips=0 if policy == "no-return" else 16).branch(bits)
    fixture = case.name.rsplit("-", 1)[1]
    require(bits == "".join(fixture[COLORS.index(o["kit"])] for o in orders), case.key)
    # Check against actual outcomes as well as the minimum requested witnesses.
    documented = bits in branch.certify
    a = sum(site == early and bit == "1" for site, bit in zip(sites, bits))
    extra = a if branch.certify and not branch.revisit else 0
    expected = bits.count("1") if documented else extra
    score = record["score"]
    require(score["verified"] == documented and len(pushes) == bits.count("1"), case.key)
    require(len(inspections) == 4+expected and drives == 8+2*int(branch.revisit), case.key)
    return dict(split=split, policy=policy, case=case.key, service_bits=bits, passed=score["passed"],
                documented=documented, views=len(inspections), recoveries=len(pushes),
                drives=drives, actions=score["actions"], order="|".join(o["code"] for o in orders),
                sites="".join(s[0] for s in sites))


def plans():
    for split, policy in product(SPLITS, POLICIES):
        for case in worlds(split):
            rec = rollout(case, Operator(policy))
            row = audit(split, policy, case, rec, "logic")
            yield split, policy, case, identify(rec), row, rec["sha256"]


def catalogue(rows):
    ids = {r[3] for r in rows}
    old = revisit.prior(ids)
    for record in revisit.read(revisit.DATA / "additional.jsonl.gz"):
        key = identify(record)
        if key in ids:
            old.setdefault(key, ("revisit/additional.jsonl.gz", record))
    return old


def simulate(work):
    work.mkdir(parents=True, exist_ok=True)
    rows = list(plans())
    old = catalogue(rows)
    missing = {row[3]:row for row in rows if row[3] not in old}
    print(len(rows), "assignments", len(old), "cached", len(missing), "new", flush=True)
    for key, (split, policy, case, _, expected, _) in sorted(missing.items()):
        dest = work / (key+".json.gz")
        if not dest.exists():
            record = rollout(case, Operator(policy), "physics")
            revisit.save(dest, [record])
        record, = revisit.read(dest)
        require(identify(record) == key and audit(split, policy, case, record, "physics") == expected, key)
        print(split, policy, case.key, expected["views"], expected["actions"], flush=True)



def verify(folder=DATA, work=None):
    rows = list(plans())
    records = catalogue(rows)
    keys = sorted({row[3] for row in rows} - records.keys())
    if work is not None:
        folder.mkdir(exist_ok=True, parents=True)
        fresh = []
        for key in keys:
            row, = revisit.read(work / (key+".json.gz"))
            fresh.append(row)
    else:
        fresh = list(revisit.read(folder / "additional.jsonl.gz"))
    for key, record in zip(keys, fresh, strict=True):
        require(identify(record) == key, key)
        records[key] = ("routing/additional.jsonl.gz", record)
    runs = revisit.physical(rows, records, checker=audit)
    totals = revisit.summary(runs, POLICIES)
    bounds = {}
    for result in totals:
        group = [r for r in runs if r["split"] == result["split"] and r["policy"] == result["policy"]]
        sites, = {r["sites"] for r in group}
        plan = optimize(sites, trips=0 if result["policy"] == "no-return" else 16)
        require((result["documented"], result["views"], result["revisits"]) ==
                (plan.documented, 64+plan.confirmations, plan.trips), result)
        bounds[sites] = certificate(sites)
    require(len(runs) == 96 and all(r["passed"] and r["actions"]<=64 for r in runs), "invalid assignment")
    if work is not None:
        revisit.save(folder / "additional.jsonl.gz", fresh)
        with (folder / "certificates.json").open("x", encoding="utf8", newline="\n") as dst:
            dst.write(json.dumps(bounds, sort_keys=True, indent=2)+"\n")
    require(json.loads((folder / "certificates.json").read_bytes()) == json.loads(canonical(bounds)), "policy")
    for filename, table in (("runs.csv", runs), ("summary.csv", totals)):
        if work is not None:
            with (folder / filename).open("x", encoding="utf8", newline="") as fp:
                writer = csv.DictWriter(fp, fieldnames=table[0], lineterminator="\n")
                writer.writeheader()
                writer.writerows(table)
        matches_csv(folder / filename, table)
    print(len(runs), "assignments,", len(records), "distinct paths,", len(fresh), "additional")
    for row in totals:
        print(row)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--simulate", type=Path)
    modes.add_argument("--pack", type=Path)
    modes.add_argument("--check", action="store_true")
    parser.add_argument("--folder", type=Path, default=DATA)
    opt = parser.parse_args()
    if opt.simulate:
        simulate(opt.simulate)
    elif opt.pack and opt.folder == DATA:
        parser.error("Pass --folder with a fresh directory for your data")
    else:
        verify(opt.folder, opt.pack)
