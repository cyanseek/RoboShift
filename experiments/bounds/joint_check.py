"""Exhaustive certificates for joint.tex. Run with Python 3.10+ and -B."""

from fractions import Fraction as F
from math import comb
import json

from check import require, shapes, subset_cost


def insert(table, p, w, cost):
    key = (p, w)
    if key not in table or table[key] > cost:
        table[key] = cost


def explicit(k):
    """All ordered first-view tree shapes, each possible marking of its full-depth leaves."""
    n = 1 << k
    direct, delayed = {}, {}
    charges = []
    for mask in range(1 << n):
        targets = [i for i in range(n) if mask & (1 << i)]
        _, eager, late = subset_cost(k, targets)
        charges.append((eager, late))
    total = 0
    for depths in shapes(k):
        p = len(depths)
        base = block = eligible = 0
        for d in depths:
            size = 1 << (k - d)
            if size == 1:
                eligible |= 1 << block
            base += size * d
            block += size
        require(block == n, "partition")
        marked = eligible
        while True:
            w = marked.bit_count()
            first, second = charges[marked]
            insert(direct, p, w, base + first)
            insert(delayed, p, w, base + second)
            total += 1
            if not marked:
                break
            marked = (marked - 1) & eligible
    return direct, delayed, total


def combine(k, child, defer):
    """All nonredundant counts, with the minimum deterministic cost for each pair."""
    n = 1 << k
    merged = {(1, 0): 0}
    for (p0, w0), c0 in child.items():
        for (p1, w1), c1 in child.items():
            charge = w1 if defer else (n // 2 if w1 else 0)
            insert(merged, p0 + p1, w0 + w1, n + c0 + c1 + charge)
    return merged


def vertices(k, defer):
    """Full-pass vertices, in total confirmations versus marked worlds."""
    if not defer:
        return [(0, 0)] + [(1 << j, j * (1 << j) // 2) for j in range(k + 1)]
    x = y = 0
    result = [(0, 0)]
    for j in range(k + 1):
        x += comb(k, j)
        y += j * comb(k, j)
        result.append((x, y))
    return result


def minimum(k, p, w, polyline):
    """The joint formula in units of total cost and expected number of successes."""
    n = 1 << k
    rho = max(F(w, n), F(p - 1, n - 1))
    if not rho:
        return F(0)
    x = w / rho
    for (left, a), (right, b) in zip(polyline, polyline[1:]):
        if left <= x <= right:
            return rho * (k * n + a + F(b - a, right - left) * (x - left))
    raise ValueError((k, p, w))


def all_pass_best(k, b, defer):
    polyline = vertices(k, defer)
    n = 1 << k
    extra = (b - k) * n
    for (lo, a), (hi, c) in zip(polyline, polyline[1:]):
        if a <= extra < c:
            return lo + F(extra - a, c - a) * (hi - lo)
    if extra >= polyline[-1][1]:
        return F(n)
    raise ValueError("outcome target infeasible")


def verify():
    direct = delayed = {(1, 0): 0, (1, 1): 0}
    rows = []
    deterministic = []
    for k in range(1, 7):
        direct = combine(k, direct, False)
        delayed = combine(k, delayed, True)
        n = 1 << k
        require(direct.keys() == delayed.keys(), "count support")
        row = {"k": k, "pairs_per_rule": len(direct)}
        if k <= 4:
            eager, late, count = explicit(k)
            require(eager == direct and late == delayed, ("exhaustive", k))
            row["all_trees_with_markings"] = count
        if k == 4:
            for label, table in [("immediate", direct), ("deferred", delayed)]:
                for b in (2, 5):
                    feasible = [point for point, cost in table.items() if cost <= n * b]
                    completed, simultaneous = max(feasible)
                    witnessed = max(w for p, w in feasible)
                    expected = (6, 2, 1) if b == 2 else (16, 12, 8 if label == "immediate" else 11)
                    require((completed, witnessed, simultaneous) == expected, (label, b))
                    require(table[6, 2] == 33, (label, "two witnesses"))
                    deterministic.append({
                        "rule": label, "mean": b, "max_outcome": completed,
                        "max_witness": witnessed, "max_witness_at_max_outcome": simultaneous,
                        "min_cost_for_6_outcomes_2_witnesses": table[6, 2],
                    })
        for table, defer in [(direct, False), (delayed, True)]:
            polyline = vertices(k, defer)
            slopes = [F(d - b, c - a) for (a, b), (c, d) in zip(polyline, polyline[1:])]
            require(sorted(slopes) == slopes, ("convexity", k, defer))
            for w, fee in polyline:
                require(table[(n, w)] == k * n + fee, ("full-pass vertex", k, defer, w))
            for (p, w), cost in table.items():
                require(cost >= minimum(k, p, w, polyline), ("joint bound", k, defer, p, w))
        rows.append(row)
    examples = {}
    for defer, name in [(False, "immediate"), (True, "deferred")]:
        knots = vertices(4, defer)
        half = minimum(4, 16, 8, knots) / 16
        opt = all_pass_best(4, 5, defer)
        require(half == (F(37, 8) if defer else F(19, 4)), "half witnessed")
        require(opt == (F(11) if defer else F(48, 5)), "five views")
        require(minimum(4, F(17, 2), F(1, 2), knots) == 32, "mean two")
        examples[name] = {
            "full_pass_points_witnesses_and_total_extra_views": knots,
            "mean_for_all_outcomes_and_eight_witnesses": str(half),
            "max_expected_witnesses_at_mean_five_and_all_outcomes": str(opt),
        }
    return {"checks": rows, "k4": examples, "k4_deterministic": deterministic}


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
