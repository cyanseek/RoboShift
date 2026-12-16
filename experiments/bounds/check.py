"""Exact finite checks for the inspection bounds. Python 3.10+, standard library.

No simulator, archived trajectories, model, external files, or sampled worlds.
Run with python -B check.py. The output is deterministic JSON.
"""

from fractions import Fraction as F
from functools import lru_cache
from itertools import product
import json
from math import prod


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def outcome_cost(k, w):
    """Dyadic leaf partition with canonical skew-binary excess."""
    if w == 0:
        return 0
    n = 1 << k
    excess = n - w
    cost = k * n
    for r in range(k, 0, -1):
        digit, excess = divmod(excess, (1 << r) - 1)
        cost -= r * (1 << r) * digit
    require(excess == 0, "bad expansion")
    return cost


def immediate_cost(k, w):
    if w == 0:
        return 0
    return w + (1 << (k - 1)) + 3 * sum(
        ((w + (1 << r) - 1) >> r) << (r - 1) for r in range(1, k)
    )


def confirm_cost(k, w):
    """Extra costs for immediate witnesses if every outcome must pass."""
    if not w:
        return 0
    return w - (1 << (k - 1)) + sum(
        ((w + (1 << r) - 1) >> r) << (r - 1) for r in range(1, k)
    )


@lru_cache(None)
def shapes(k):
    """All full ordered binary trees of height at most k, represented by leaf depths."""
    if not k:
        return [(0,)]
    sub = shapes(k - 1)
    return [(0,)] + [tuple(d + 1 for d in a + b) for a, b in product(sub, repeat=2)]


def subset_cost(k, targets):
    """Charge each distinct live prefix directly. No minimization recurrence."""
    active = {(d, x >> (k - d)) for x in targets for d in range(k + 1)}
    initial = sum(1 << (k - d) for d, prefix in active if d < k)
    immediate = sum(1 << (k - d) for d, prefix in active if prefix & 1)
    delayed = sum(x.bit_count() for x in targets)
    return initial, immediate, delayed


def exhaustive(k, arrays):
    n = 1 << k
    bound = 2 * k * n + 1
    outcomes = [0] + [bound] * n
    for depths in shapes(k):
        cost = sum(d * (1 << (k - d)) for d in depths)
        outcomes[len(depths)] = min(outcomes[len(depths)], cost)
    require(outcomes == arrays["outcome"], ("depths", k))
    emin, dmin, cmin = [[bound] * (n + 1) for _ in range(3)]
    for mask in range(1 << n):
        targets = [x for x in range(n) if mask >> x & 1]
        w = len(targets)
        q, e, d = subset_cost(k, targets)
        emin[w] = min(emin[w], q + e)
        dmin[w] = min(dmin[w], q + d)
        cmin[w] = min(cmin[w], e)
    for actual, key in [(emin, "immediate"), (dmin, "deferred"), (cmin, "extra_if_all_pass")]:
        require(actual == arrays[key], (key, k, actual, arrays[key]))
    return {"k": k, "ordered_tree_shapes": len(shapes(k)), "target_sets": 1 << n}


def onestep(k, prev, mode):
    """Cross-check by splitting a win count, with no leaf partition or prefix counts."""
    half = 1 << (k - 1)
    values = [0]
    for w in range(1, 2 * half + 1):
        if w == 1 and mode == "outcome":
            values.append(0)
            continue
        options = []
        for right in range(max(0, w - half), min(w, half) + 1):
            charge = 0 if mode == "extra_if_all_pass" else 2 * half
            if mode == "deferred":
                charge += right
            if mode in ("immediate", "extra_if_all_pass") and right:
                charge += half
            options.append(prev[w - right] + prev[right] + charge)
        values.append(min(options))
    return values


def mean_curve(costs, k):
    n = 1 << k
    return [max(w for w, cost in enumerate(costs) if cost <= b * n) for b in range(2 * k + 1)]


def uniform():
    keys = ("outcome", "immediate", "deferred", "extra_if_all_pass")
    a = {key: [0, 0] for key in keys}
    checks, examples = [], {}
    differences = []
    for k in range(1, 9):
        n = 1 << k
        a = {key: onestep(k, a[key], key) for key in keys}
        for w in range(n + 1):
            require(outcome_cost(k, w) == a["outcome"][w], ("outcome", k, w))
            require(immediate_cost(k, w) == a["immediate"][w], ("immediate", k, w))
            require(confirm_cost(k, w) == a["extra_if_all_pass"][w], ("confirm", k, w))
            require(2 * a["deferred"][w] >= 3 * k * w, ("randomized W", k, w))
            require(a["deferred"][w] <= a["immediate"][w], ("relaxation", k, w))
            require((n - 1) * a["outcome"][w] >= k * n * (w - 1), ("randomized P", k, w))
            if w:
                j = w.bit_length() - 1
                lower = (j + 2) * w - (2 << j)
                require(2 * confirm_cost(k, w) >= lower, ("all pass", k, w))
                if w == 1 << j:
                    require(2 * confirm_cost(k, w) == lower, ("dyadic", k, w))
        if k <= 4:
            checks.append(exhaustive(k, a))
        if k in (4, 5):
            curves = {key: mean_curve(a[key], k) for key in keys[:3]}
            examples[str(k)] = {"total_cost_by_w": a, "wins_by_integer_mean": curves}
        first = mean_curve(a["deferred"], k)
        second = mean_curve(a["immediate"], k)
        differences.extend([k, b, v, second[b]] for b, v in enumerate(first) if v != second[b])
    require(differences[0] == [5, 5, 18, 16], "first integer discrepancy")
    require(examples["4"]["wins_by_integer_mean"] == {
        "outcome": [1, 2, 6, 10, 16, 16, 16, 16, 16],
        "immediate": [0, 0, 2, 6, 8, 12, 16, 16, 16],
        "deferred": [0, 0, 2, 6, 8, 12, 16, 16, 16],
    }, "integer table")
    chosen = list(range(14)) + list(range(16, 20))
    q, _, d = subset_cost(5, chosen)
    require((q, d) == (126, 33), "size-18 construction")
    require(sum(sorted(x.bit_count() for x in range(32))[:19]) == 34, "nineteen weights")
    return {
        "exhaustive": checks,
        "split_cross_check_k": [1, 8],
        "first_gap_k_mean_deferred_immediate": differences[0],
        "k5_delayed_example": {"successful_words": chosen, "first_looks": q, "confirmations": d},
        "tables": examples,
    }


@lru_cache(None)
def adaptive(indices, full):
    """Enumerate coordinate choices, left and right subtrees independently."""
    trees = [None] if not indices or not full else []
    for i in indices:
        sub = adaptive(tuple(j for j in indices if j != i), full)
        trees.extend((i, a, b) for a, b in product(sub, repeat=2))
    return trees


def read_order(tree, x):
    indices = []
    while tree is not None:
        i, zero, one = tree
        indices.append(i)
        tree = one if x[i] else zero
    return tuple(indices)


def weighted():
    """Exhaustively check product-prior assertions with adaptive ordering at k=3."""
    indices = (0, 1, 2)
    worlds = list(product((0, 1), repeat=3))
    priors = [(F(3, 4),) * 3, (F(1, 2), F(1, 5), F(9, 10))]
    rows = []
    for prior in priors:
        mass = [prod(p if bit else 1 - p for p, bit in zip(prior, x)) for x in worlds]
        require(sum(mass) == 1, "prior normalization")
        order_trees = adaptive(indices, True)
        witness_checks = 0
        for tree in order_trees:
            addresses = [tuple(x[i] for i in read_order(tree, x)) for x in worlds]
            require(len(set(addresses)) == len(worlds), "full response bijection")
            for mask in range(1 << len(worlds)):
                won = [s for s in range(len(worlds)) if mask >> s & 1]
                active = {addresses[s][:d] for s in won for d in range(3)}
                target = sum(mass[s] for s in won)
                cost = sum(m * sum(z[:d] in active for d in range(3))
                           for m, z in zip(mass, addresses))
                cost += sum(mass[s] * sum(worlds[s]) for s in won)
                require(cost >= (3 + sum(prior)) * target, ("biased witness", prior, mask))
                witness_checks += 1
        checks = []
        for blind in (True, False):
            mode = [max(p, 1 - p) if blind else 1 - p for p in prior]
            g = [prod(sorted(mode)[d:], start=F(1)) for d in range(4)]
            # Any expected score is bounded by the best mixture of two depths.
            trees = adaptive(indices, False)
            ext = set()
            for tree in trees:
                cost = score = F(0)
                for x, m in zip(worlds, mass):
                    seen = read_order(tree, x)
                    cost += m * len(seen)
                    success = all(x[i] == int(blind and prior[i] > F(1, 2))
                                  for i in indices if i not in seen)
                    score += m * success
                best = max(((b - cost) * g[a] + (cost - a) * g[b]) / (b - a)
                           for a in range(4) for b in range(a + 1, 4) if a <= cost <= b)
                require(score <= best, ("biased outcome", prior, cost, score))
                ext.add((cost, score))
            require(all((d, gd) in ext for d, gd in enumerate(g)), "attainment")
            checks.append({"blind_allowed": blind, "best_by_depth": list(map(str, g)),
                           "adaptive_trees": len(trees)})
        rows.append({"p": list(map(str, prior)), "witness_tree_subset_pairs": witness_checks,
                     "outcome": checks})
    return rows


if __name__ == "__main__":
    result = {"method": "exact integer and rational enumeration", "sampling": False,
              "uniform": uniform(), "independent_biased": weighted()}
    print(json.dumps(result, indent=2))
