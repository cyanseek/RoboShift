"""Exact mean inspection costs for independent, equally likely arrival states."""

from fractions import Fraction
from functools import lru_cache

MAX_ITEMS = 1024
PROFILE_LIMIT = 6


def _validate(k, passes, witnesses):
    if type(k) is not int or not 1 <= k <= MAX_ITEMS:
        raise ValueError(f"items must be an integer from 1 to {MAX_ITEMS}")
    for name, x in (("passes", passes), ("witnesses", witnesses)):
        if type(x) is not int or not 0 <= x <= 1 << k:
            raise ValueError(f"{name} must be an integer from 0 to 2**items")


def _first_views(k, t, marked):
    """Place required internal nodes as deep as their subtree capacities allow."""
    remaining = max(t - 1, sum(marked[:-1]))
    reads = []
    first = 0
    for d in range(k):
        size = 1 << (k - d)
        # Each depth-d node can support at most size-1 internal nodes.
        count = max(marked[d], (remaining + size - 2) // (size - 1))
        first += count * size
        remaining -= count
        reads.append(count)
    return first, reads


@lru_cache(maxsize=128)
def _profiles(k, w):
    """Yield one minimum-weight leaf set per feasible sequence of prefix counts."""
    def visit(counts, leaves):
        left = k + 1 - len(counts)
        if left == 0:
            yield counts, leaves, sum(x.bit_count() for x in leaves)
            return
        # Give every active prefix a 0 child. Add 1 children to the
        # lightest parents, breaking ties by the prefix interpreted as an int.
        parents = sorted(leaves, key=lambda x: (x.bit_count(), x))
        zeros = tuple(2 * x for x in parents)
        need = ((w - 1) >> (left - 1)) + 1
        for size in range(max(need, len(zeros)), min(w, 2 * len(zeros)) + 1):
            ones = tuple(x + 1 for x in zeros[:size - len(zeros)])
            yield from visit(counts + (size,), zeros + ones)

    if not w:
        return (((0,) * (k + 1), (), 0),)
    return tuple(visit((1,), (0,)))


def _deferred_tree(k, reads, leaves):
    """Include every marked prefix, then fill spare nodes from available children."""
    available = {0}
    tree = []
    for d, count in enumerate(reads):
        required = {x >> (k - d) for x in leaves}
        spare = sorted(available - required)[:count - len(required)]
        nodes = sorted(required.union(spare))
        tree.append(nodes)
        available = {2 * x + b for x in nodes for b in (0, 1)}
    return tree


def _deterministic(k, t, w, defer):
    if defer:
        if k > PROFILE_LIMIT:
            return None
        best = None
        for marks, leaves, extra in _profiles(k, w):
            first, reads = _first_views(k, t, marks)
            if best is None or first + extra < best[0]:
                best = first + extra, first, reads, leaves
        total, first, reads, leaves = best
        policy = {"read_prefixes": _deferred_tree(k, reads, leaves),
                  "confirm_worlds": sorted(leaves)}
    else:
        # Use the first w strings in binary order. A newly marked 1 child
        # costs a confirmation in every world under that prefix.
        marks = [((w - 1) >> (k - d)) + 1 for d in range(k + 1)]
        first, reads = _first_views(k, t, marks)
        total = first + sum((marks[d] - marks[d - 1]) << (k - d)
                            for d in range(1, k + 1))
        policy = {"read_counts": reads, "marked_counts": marks}
    # Every leaf wins once by guessing arrival on unread items. A full
    # all-arrived path needs no extra views, even with no witnesses requested.
    return {"total": total, "mean": str(Fraction(total, 1 << k)),
            "first": first, "confirmations": total - first,
            "passes": sum(reads) + 1, "witnesses": max(w, int(reads[-1] > 0)),
            "policy": policy}


def _vertices(k, defer):
    """Full inspection policies, in (witnessed worlds, extra views) units."""
    count, fee, multiplicity = 1, 0, 1
    yield count, fee
    for j in range(1, k + 1):
        if defer:
            multiplicity = multiplicity * (k - j + 1) // j
            count += multiplicity
            fee += j * multiplicity
        else:
            count = 1 << j
            fee = j * (count // 2)
        yield count, fee


def _randomized(k, t, w, defer):
    n = 1 << k
    # A blind all-arrived guess passes one assignment. Inspect on a
    # fraction rho of shifts and mix neighboring full-inspection policies.
    rho = max(Fraction(w, n), Fraction(t - 1, n - 1))
    branches = []
    mean = actual = Fraction(0)
    if rho:
        target = max(Fraction(1), w / rho)
        prev, low = 0, 0
        for j, (count, fee) in enumerate(_vertices(k, defer)):
            if count >= target:
                hi = (target - prev) / (count - prev)
                mean = rho * (k + (low + hi * (fee - low)) / n)
                actual = rho * target / n
                field = "max_pending" if defer else "last_items"
                if hi < 1:
                    branches.append({"probability": str(rho * (1 - hi)), field: j - 1})
                branches.append({"probability": str(rho * hi), field: j})
                break
            prev, low = count, fee
    return {"mean": str(mean), "pass_rate": str(rho + (1 - rho) / n),
            "witness_rate": str(actual), "guess": str(1 - rho), "full": branches}


def solve(items, passes, witnesses):
    """Return costs and attaining policies for two simultaneous lower bounds."""
    _validate(items, passes, witnesses)
    out = {"items": items, "worlds": 1 << items, "passes": passes, "witnesses": witnesses}
    for name, defer in (("immediate", False), ("deferred", True)):
        out[name] = {"deterministic": _deterministic(items, passes, witnesses, defer),
                     "randomized": _randomized(items, passes, witnesses, defer)}
    return out


def grid(items):
    """Tables indexed by [minimum passes][minimum witnesses] for the web demo."""
    _validate(items, 0, 0)
    if items > PROFILE_LIMIT:
        raise ValueError(f"grid supports 1 to {PROFILE_LIMIT} items")
    n = 1 << items
    out = {"items": items, "worlds": n}
    for name, defer in (("immediate", False), ("deferred", True)):
        totals, means = [], []
        for t in range(n + 1):
            totals.append([_deterministic(items, t, w, defer)["total"] for w in range(n + 1)])
            means.append([_randomized(items, t, w, defer)["mean"] for w in range(n + 1)])
        out[name] = {"total": totals, "randomized": means}
    return out
