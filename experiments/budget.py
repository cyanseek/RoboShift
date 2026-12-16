"""Decision-tree bounds for four independent receiver states. Python 3.10+, stdlib only.

Without --runs this computes mathematical bounds. With --runs, it additionally
checks the archived independent trajectories and constructs feasible trees
using their logged actions and public observations. No simulation is started.
"""

import argparse
import gzip
import hashlib
import json
from collections import Counter, defaultdict
from fractions import Fraction
from functools import lru_cache
from itertools import product
from math import comb
from pathlib import Path

K = 4
N = 1 << K
CAPS = range(2 * K + 1)
PROFILES = tuple(f"look-{i}" for i in range(K + 1)) + (
    "station-memory",
    "global-memory",
    "reconcile",
)


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(data):
    raw = json.dumps(
        data, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    )
    return hashlib.sha256(raw.encode()).hexdigest()


def join(children, hard, stop):
    """Cost at each required win count. One new inspection is charged in every world here."""
    merged = [0]
    for child in children:
        new = [float("inf")] * (len(merged) + len(child) - 1)
        for a, x in enumerate(merged):
            for b, y in enumerate(child):
                new[a + b] = min(new[a + b], max(x, y) if hard else x + y)
        merged = new
    charge = 1 if hard else len(merged) - 1
    return tuple(0 if w <= stop else cost + charge for w, cost in enumerate(merged))


@lru_cache(maxsize=None)
def ideal(unread, pending, witness, hard):
    """Relaxed oracle costs. For verification, final confirmations can wait until a leaf."""
    if unread == 0:
        return (0, pending if witness else 0)
    children = [ideal(unread - 1, pending + bit, witness, hard) for bit in (0, 1)]
    return join(children, hard, 0 if witness else 1)


def envelope(costs, hard):
    return [max(w for w, c in enumerate(costs) if c <= b * (1 if hard else N)) for b in CAPS]


def bounds(witness):
    worst = ideal(K, 0, witness, True)
    total = ideal(K, 0, witness, False)
    hard_curve = envelope(worst, True)
    formula = (
        [sum(comb(K, j) for j in range(K + 1) if K + j <= b) for b in CAPS]
        if witness
        else [min(N, 1 << b) for b in CAPS]
    )
    check(hard_curve == formula, "hard bound disagrees with counting argument")
    # Every deterministic point lies below the line through the zero- and full-cost endpoints.
    base = 0 if witness else 1
    check(
        all((w - base) * total[-1] <= (N - base) * c for w, c in enumerate(total)),
        "bad convex envelope",
    )
    mixed = [str(min(Fraction(N), base + Fraction((N - base) * b * N, total[-1]))) for b in CAPS]
    return dict(
        min_max_cost_by_required_wins=list(worst),
        relaxed_min_total_cost_by_required_wins=list(total),
        hard_cap_wins=hard_curve,
        mean_cap_deterministic_wins=envelope(total, False),
        mean_cap_randomized_expected_wins=mixed,
    )


def checked_record(row, data):
    computed = sha({k: v for k, v in data.items() if k != "sha256"})
    check(computed == row["log_sha256"] == data["sha256"], "record digest")
    check(
        data["mode"] == "physics" and data["case"]["surface_rule"] == "kit",
        "expected per-kit physics",
    )
    check(data["case"]["budget"] == 64 and data["case"]["layout"] == 12, "unexpected setup")
    check(data["facts"]["case"] == row["case"] == data["case"]["name"] + "-12", "case label")
    return row, data


def inspect_trace(row, d):
    """Extract service bits from final bins and the actual control, independent of case name."""
    f = d["facts"]
    contacts = f["receiver"]
    events = f["receipts"]
    orders = {x["code"]: x for x in f["orders"] if not x["cancelled"]}
    refs = [e["ref"] for e in events]
    kits = ("red", "blue", "green", "yellow")
    check(tuple(e["kit"] for e in events) == kits and set(refs) == set(contacts), "service mapping")
    check(len(orders) == len(contacts) == 4 and len(f["signed"]) == 4, "service count")
    check(
        len({s["ref"] for s in f["signed"]}) == len({s["code"] for s in f["signed"]}) == 4,
        "signatures",
    )
    state = {}
    for ref, v in contacts.items():
        # Conservative enclosing sphere, radius less than 36 mm for this parcel.
        x = v["x_m"]
        before = abs(x) < 0.042
        received = abs(x - 0.20) < 0.042
        overrun = x > 0.314
        check(
            sum([before, received, overrun]) == 1 and v["settled"] and abs(v["y_m"]) < 0.043,
            "unclassified bin or support",
        )
        check(
            (v["pending"], v["received"], v["overrun"]) == (before, received, overrun),
            "position mismatch",
        )
        check(
            (not before or not v["recovered"]) and (not overrun or v["recovered"]),
            "unexpected transition",
        )
        state[ref] = int(before or (received and v["recovered"]))
    trace = d["transcript"]
    check(len(trace) == row["actions"] <= 64 and trace[-1]["action"] == "finish", "action count")
    check(
        f["initial"] == f["slots"]
        and f["cart"]["collisions"] == 0
        and f["cart"]["station"] == "dock"
        and not f["leased"]
        and not f["missed_updates"],
        "incomplete plant",
    )
    check(row["commands"] == "|".join(t["action"] for t in trace), "command mismatch")
    views, advance, seen, sign = defaultdict(list), {}, {}, {}
    symbols = []
    end_points = []
    pre = []
    public = sha(trace[0]["before"])
    for step, t in enumerate(trace, 1):
        a = t["action"].split()
        before, after = t["before"], t["after"]
        if step > 1:
            check(before == trace[step - 2]["after"], "broken history")
        check(
            before["step"] == step - 1
            and after["step"] == step
            and before["revision"] == t["expected"],
            "clock",
        )
        last = after["last"]
        if last["status"] == "journal":
            for e in last["receipts"]:
                seen.setdefault(e["ref"], step)
        if last["status"] == "receipt":
            seen.setdefault(last["ref"], step)
        if a[0] in ("inspect", "recover"):
            ref = a[1]
            check(ref in seen and last["ref"] == ref, "unknown reference")
            if a[0] == "recover":
                check(
                    ref not in advance and last["status"] == "actuated",
                    "repeated or rejected recovery",
                )
                advance[ref] = step
            else:
                check(last["status"] == "inspection", "failed inspection")
                symbol = last["view"]
                expected = (
                    ("received" if state[ref] else "unknown")
                    if ref in advance
                    else ("pending" if state[ref] else "received")
                )
                check(symbol == expected, "unexpected sensor reply")
                pre.append(sha([public, t["action"]]))
                views[ref].append((step, symbol))
                symbols.append(symbol)
                end_points.append(step)
        if a[0] == "sign":
            _, code, rev, ref = a
            o = orders[code]
            e = events[refs.index(ref)]
            check(
                (o["kit"], o["to"], o["rev"]) == (e["kit"], e["site"], int(rev)), "order mismatch"
            )
            check(
                o["since"] < e["at_step"] < step and seen[ref] < step,
                "unknown or postdated receipt",
            )
            sign[ref] = step
        public = sha([public, t])
    check(len(symbols) == row["look"] and len(advance) == row["recover"], "counter mismatch")
    check(
        set(refs) == set(sign) and all((r in advance) == contacts[r]["recovered"] for r in refs),
        "terminal controls",
    )
    world = tuple(state[r] for r in refs)
    passed = all((r in advance) == bool(state[r]) and contacts[r]["received"] for r in refs)
    verified = passed
    for ref in refs:
        verify = any(s == "received" and advance.get(ref, 0) < t < sign[ref] for t, s in views[ref])
        diagnose = ref not in advance or any(
            s == "pending" and t < advance[ref] for t, s in views[ref]
        )
        verified = verified and verify and diagnose
    for field, truth in (("passed", passed), ("verified", verified)):
        check(row[field] == d["score"][field] == truth, "reported " + field)
    return world, dict(
        trace=trace,
        public=public,
        case=sha(d["case"]),
        pre=pre,
        symbols=symbols,
        end=end_points,
        passed=passed,
        verified=verified,
        control=tuple(int(r in advance) for r in refs),
        digest=d["sha256"],
    )


def archive(path):
    root = path if (path / "plan.json").exists() else path / "independent"
    plan = json.loads((root / "plan.json").read_text(encoding="utf-8"))
    check(
        plan["part"] == "independent" and plan["mode"] == "physics" and plan["protocol"] == 2,
        "wrong plan",
    )
    check(len(plan["plan"]) == N * len(PROFILES), "plan size")
    all_rows = defaultdict(dict)
    logs = []
    initial = set()
    bundle = root.parent / "traces.jsonl.gz"
    records = {}
    if bundle.exists():
        import csv
        with gzip.open(bundle, "rt", encoding="utf-8") as src:
            cases = [d for d in map(json.loads, src) if d["case"]["surface_rule"] == "kit"]
        with (root / "runs.csv").open(encoding="utf-8", newline="") as src:
            for row, data in zip(csv.DictReader(src), cases, strict=True):
                for k in ("actions", "look", "recover", "witnessed", "requested", "fulfilled"):
                    row[k] = int(row[k])
                for k in ("passed", "verified"):
                    check(row[k] in ("True","False"), k)
                    row[k] = row[k] == "True"
                records[row["case"], row["policy"]] = row, data
    for case, profile in plan["plan"]:
        check(
            profile in PROFILES
            and case.startswith("independent-")
            and case.replace("-", "").isalnum(),
            "invalid plan row",
        )
        if records:
            row, data = checked_record(*records[case,profile])
        else:
            with gzip.open(root / "traces" / f"{case}-{profile}.json.gz", "rt", encoding="utf-8") as src:
                row, data = checked_record(*json.load(src))
        check((row["case"], row["policy"]) == (case, profile), "plan vs trace")
        world, r = inspect_trace(row, data)
        check(profile not in all_rows[world], "duplicate assignment")
        all_rows[world][profile] = r
        logs.append([case, profile, r["digest"]])
        initial.add(sha(r["trace"][0]["before"]))
    check(
        len(initial) == 1 and set(all_rows) == set(product((0, 1), repeat=K)), "unbalanced worlds"
    )
    check(len({sha(p["look-0"]["trace"]) for p in all_rows.values()}) == 1, "zero-look leak")
    check(len({p["look-0"]["case"] for p in all_rows.values()}) == N, "duplicate setup")
    for bits, p in all_rows.items():
        check(set(p) == set(PROFILES), "missing policy")
        check(len({r["case"] for r in p.values()}) == 1, "same inferred state, different setup")
        guide = p["look-4"]
        for b in range(K + 1):
            rec = p[f"look-{b}"]
            check(
                len(rec["symbols"]) == b and rec["control"] == bits[:b] + (0,) * (K - b),
                "quota policy",
            )
            # The stop policy can be picked after observing exactly this camera prefix.
            if b:
                step = guide["end"][b - 1]
                check(guide["trace"][:step] == rec["trace"][:step], "different quota prefix")
        check(
            p["reconcile"]["verified"] and len(p["reconcile"]["symbols"]) == K + sum(bits),
            "full verification",
        )
    return dict(all_rows), sha(logs)


def empirical(rows, witness, hard, depth=0):
    """Forward value DP over the actual inspection trie. No closed-form recurrence is reused."""
    anchor = "reconcile" if witness else "look-4"
    cap = 2 * K * (1 if hard else len(rows))
    ended = [len(p[anchor]["symbols"]) == depth for p in rows]
    if any(ended):
        check(all(ended) and len(rows) == 1, "nonterminal merge")
        return [1] * (cap + 1)
    check(len({p[anchor]["pre"][depth] for p in rows}) == 1, "side information before a look")
    if witness:
        # Stop immediately before this mandatory look. There is no credit for this shift.
        stop = 0
    else:
        stop = sum(p[f"look-{depth}"]["passed"] for p in rows)
        check(stop == 1, "stop predictor")
        check(len({p[f"look-{depth}"]["public"] for p in rows}) == 1, "post-stop public divergence")
    groups = defaultdict(list)
    for p in rows:
        groups[p[anchor]["symbols"][depth]].append(p)
    children = [empirical(child, witness, hard, depth + 1) for child in groups.values()]
    check(len(children) in (1, 2), "unexpected alphabet")
    charge = 1 if hard else len(rows)
    values = [stop] * (cap + 1)
    for b in range(charge, cap + 1):
        left = b - charge
        if hard or len(children) == 1:
            got = sum(v[min(left, len(v) - 1)] for v in children)
        else:
            a, c = children
            got = max(a[min(x, len(a) - 1)] + c[min(left - x, len(c) - 1)] for x in range(left + 1))
        values[b] = max(stop, got)
    return values


def verify(path, result):
    table, source = archive(path)
    rows = list(table.values())
    summary = {}
    for profile in PROFILES:
        points = [p[profile] for p in rows]
        summary[profile] = dict(
            passed=sum(q["passed"] for q in points),
            verified=sum(q["verified"] for q in points),
            looks=sum(len(q["symbols"]) for q in points),
        )
    # Deterministic adaptive rule: read one, continue only on pending, then
    # inspect both remaining items only if the second also needs an advance.
    picked = []
    for p in rows:
        q = p["look-1"]
        if q["symbols"][0] == "pending":
            q = p["look-2"]
            if q["symbols"][1] == "pending":
                q = p["look-4"]
        picked.append(q)
    example = dict(
        total_looks=sum(len(q["symbols"]) for q in picked),
        passed=sum(q["passed"] for q in picked),
        verified=sum(q["verified"] for q in picked),
        look_counts=dict(sorted(Counter(len(q["symbols"]) for q in picked).items())),
    )
    check(example["total_looks"] == 32 and example["passed"] == 6, "adaptive example")
    result["archive"] = dict(
        ordered_trace_manifest_sha256=source,
        logs=N * len(PROFILES),
        worlds=N,
        profiles=summary,
        adaptive=example,
    )
    for name, witness in (("passed", False), ("verified", True)):
        hard = empirical(rows, witness, True)
        total = empirical(rows, witness, False)
        costs = [next(i for i, wins in enumerate(total) if wins >= w) for w in range(N + 1)]
        observed = [total[b * N] for b in CAPS]
        part = result[name]
        check(hard == part["hard_cap_wins"], "hard oracle gap")
        check(observed == part["mean_cap_deterministic_wins"], "integer mean oracle gap")
        check(
            all(a <= b for a, b in zip(part["relaxed_min_total_cost_by_required_wins"], costs)),
            "relaxation invalid",
        )
        part["archive_min_total_cost_by_required_wins"] = costs
        part["archive_hard_cap_wins"] = hard
        part["archive_mean_cap_deterministic_wins"] = observed
    return result


def calculate(path=None):
    result = dict(
        integer_caps=list(CAPS),
        required_wins=list(range(N + 1)),
        worlds=N,
        passed=bounds(False),
        verified=bounds(True),
    )
    return result if path is None else verify(Path(path), result)


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument(
        "--runs", type=Path, help="v2 study directory or its independent subdirectory"
    )
    print(json.dumps(calculate(args.parse_args().runs), indent=2))
