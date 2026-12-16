"""Independent integer checks for the two mean-cost formulas. Python 3.10+.

No input files, model, simulator, sampling, or third-party packages.
All rewards are scaled by D. All value functions are totals over completions.
"""

from math import comb
import json


def check(predicate, *details):
    if not predicate:
        raise AssertionError(details)


def immediate(k, A, B, D):
    # A and B are the rewards for passing and witnessing. A stopped partial
    # history wins exactly one completion by guessing. A pending bit can be
    # confirmed now or left unconfirmed, in which case only the pass matters.
    lost, live = A, A + B
    for r in range(1, k + 1):
        half_fee = D << (r - 1)
        keep = live + max(lost, live - half_fee) - 2 * half_fee
        lost, live = max(A, 2 * (lost - half_fee)), max(A, keep)
    return live


def deferred(k, A, B, D):
    # j outstanding confirmations. Paying early gives no new information.
    values = [A + max(0, B - D * j) for j in range(k + 1)]
    for r in range(1, k + 1):
        values = [max(A, l + h - (D << r)) for l, h in zip(values, values[1:])]
    return values[0]


def supports(k, rule):
    # Return twice the slope and N times the negative intercept of f.
    yield 0, 0
    if rule is immediate:
        for j in range(k):
            yield j + 2, 1 << j
    else:
        cum = deficit = 0
        for j in range(k):
            cum += comb(k, j)
            deficit += cum
            yield 2 * (j + 1), deficit


def exact_dual(max_k):
    count = 0
    for k in range(1, max_k + 1):
        N = 1 << k
        D = 2 * (N - 1)
        for rule in (immediate, deferred):
            for twice_h, Nc in supports(k, rule):
                # lambda = (k-c)/(1-1/N), mu = h
                A, B = 2 * (k * N - Nc), (N - 1) * twice_h
                value = rule(k, A, B, D)
                check(value == A, "support", rule.__name__, k, A, B, value)
                count += 1
            value = rule(k, 0, 3 * k * (N - 1), D)
            check(value == 0, "witness only", rule.__name__, k, value)
            count += 1
    return {"k_min": 1, "k_max": max_k, "reward_optimizations": count}


def endpoint_checks(max_k):
    # Execute each nonzero full-pass vertex. Count actual witnessed paths,
    # including incidental ones, without treating marks as successes by fiat.
    checked = 0
    for k in range(1, max_k + 1):
        N = 1 << k
        for j in range(k + 1):
            T = 1 << j
            # Serve k-j items without confirmation. Keep witnessing possible
            # exactly when all k-j were zero, then confirm every pending item.
            fee = wins = 0
            for x in range(N):
                pending = x.bit_count()
                paid = pending if x < T else 0
                wins += int(paid == pending)
                fee += paid
            check(wins == T and 2 * fee == j * T, "immediate", k, j)
            checked += 1
            fee = wins = 0
            for x in range(N):
                pending = x.bit_count()
                paid = pending if pending <= j else 0
                wins += int(paid == pending)
                fee += paid
            check(wins == sum(comb(k, i) for i in range(j + 1)), "deferred wins", k, j)
            check(fee == sum(i * comb(k, i) for i in range(j + 1)), "deferred cost", k, j)
            checked += 1
    return {"k_min": 1, "k_max": max_k, "nonzero_full_pass_vertices": checked}


def greedy(max_k):
    # Independent unbounded-knapsack relaxation. The optimizer is given
    # *no* limit on the number of blocks or their total capacity.
    # Verify that greedy attains that upper bound and fits a tree anyway.
    checked = 0
    for k in range(1, max_k + 1):
        N = 1 << k
        ranks = [(2**r - 1, r * 2**r) for r in range(k, 0, -1)]
        relax = [0]
        for loss in range(1, N):
            relax.append(max(value + relax[loss - weight]
                             for weight, value in ranks if weight <= loss))
        for loss in range(N):
            rest = loss
            blocks = saved = mass = 0
            for weight, value in ranks:
                number, rest = divmod(rest, weight)
                blocks += number
                mass += number * (weight + 1)
                saved += number * value
            units = N - mass
            check(rest == 0 and units >= 0 and blocks + units == N - loss, "fit", k, loss)
            check(saved == relax[loss], "optimality", k, loss, saved, relax[loss])
            checked += 1
    return {"k_min": 1, "k_max": max_k, "positive_success_targets": checked}


def first_cost(k, t, lower):
    N = 1 << k
    remaining = max(t - 1, sum(lower[:-1]))
    internal = []
    for d in range(k):
        capacity = (N >> d) - 1
        count = max(lower[d], (remaining + capacity - 1) // capacity)
        check(count <= (2 * internal[-1] if d else 1), "prefix feasibility", k, t, lower, d)
        internal.append(count)
        remaining -= count
    check(remaining == 0, "unused nodes", k, t, lower)
    first = sum((N >> d) * n for d, n in enumerate(internal))
    return first, internal


def joint_prefixes(k, t, w):
    N = 1 << k
    lower = [(w + (N >> d) - 1) // (N >> d) for d in range(k + 1)]
    first, internal = first_cost(k, t, lower)
    extra = sum((N >> d) * (lower[d] - lower[d - 1]) for d in range(1, k + 1))
    return first + extra, internal, lower


def joint_direct(k, t, w):
    # Execute the actual leftmost-prefix policy, counting incidental witnesses.
    expected, internal, lower = joint_prefixes(k, t, w)
    passed = witnessed = fee = 0
    for x in range(1 << k):
        confirmations_ok = True
        r = k
        while r and (x >> r) < internal[k - r]:
            r -= 1
            fee += 1
            prefix = x >> r
            if prefix % 2:
                if prefix < lower[k - r]:
                    fee += 1
                else:
                    confirmations_ok = False
        passed += int(x % (1 << r) == 0)
        witnessed += int(r == 0 and confirmations_ok)
    check(fee == expected and passed >= t and witnessed >= w, "policy", k, t, w, fee)
    return fee


def split_targets(k, previous, defer):
    # Independent split recurrence over two LOWER bounds, including w>t and
    # t=w=0. No prefix counts, canonical partitions or greedy choices in DP.
    N = 1 << k
    half = N // 2
    table = [[2 * k * N + 1 for _ in range(N + 1)] for _ in range(N + 1)]
    table[0][0] = table[1][0] = 0
    for t0, left in enumerate(previous):
        for t1, right in enumerate(previous):
            target = table[t0 + t1]
            for w0, a in enumerate(left):
                for w1, b in enumerate(right):
                    v = N + a + b + (w1 if defer else half if w1 else 0)
                    if v < target[w0 + w1]:
                        target[w0 + w1] = v
    return table


def joint_deterministic(max_k):
    previous = [[0, 0], [0, 0]]
    count = 0
    for k in range(1, max_k + 1):
        table = split_targets(k, previous, False)
        for t, row in enumerate(table):
            for w, optimum in enumerate(row):
                actual = joint_direct(k, t, w)
                check(actual == optimum, "joint", k, t, w, actual, optimum)
                count += 1
        previous = table
    return {"k_min": 1, "k_max": max_k, "all_target_pairs": count}


def profiles(k):
    # For a fixed profile, a histogram of active prefix weights suffices.
    # Any extra one-children go to light parents.
    def visit(prefix, hist):
        if len(prefix) == k + 1:
            yield prefix, sum(i * number for i, number in enumerate(hist))
            return
        size = prefix[-1]
        for next_size in range(size, 2 * size + 1):
            extra = next_size - size
            children = hist + [0]
            for h, number in enumerate(hist):
                take = min(number, extra)
                children[h + 1] += take
                extra -= take
                if not extra:
                    break
            yield from visit(prefix + (next_size,), children)

    yield (0,) * (k + 1), 0
    yield from visit((1,), [1])


def subset_weights(k):
    # Independent check for every selected subset of the response strings.
    best = {}
    for mask in range(1 << (1 << k)):
        chosen = [x for x in range(1 << k) if (mask >> x) & 1]
        key = tuple(len({x >> r for x in chosen}) for r in range(k, -1, -1))
        weight = sum(x.bit_count() for x in chosen)
        if key not in best or best[key] > weight:
            best[key] = weight
    return best


def deferred_profiles(max_k):
    previous = [[0, 0], [0, 0]]
    count = selected_subsets = 0
    sizes = []
    for k in range(1, max_k + 1):
        N = 1 << k
        table = split_targets(k, previous, True)
        choices = dict(profiles(k))
        sizes.append(len(choices))
        if k <= 4:
            check(choices == subset_weights(k), "optimal weights by profile", k)
            selected_subsets += 1 << N
        proposed = [[2 * k * N + 1 for _ in range(N + 1)] for _ in range(N + 1)]
        for lower, weight in choices.items():
            w = lower[-1]
            start = sum(lower[:-1]) + 1
            for t in range(start, N + 1):
                fee = first_cost(k, t, lower)[0] + weight
                proposed[t][w] = min(proposed[t][w], fee)
        for t in range(N - 1, -1, -1):
            for w in range(N + 1):
                proposed[t][w] = min(proposed[t][w], proposed[t + 1][w])
        check(proposed == table, "deferred profiles", k)
        count += (N + 1) ** 2
        previous = table
    return {"k_min": 1, "k_max": max_k, "all_target_pairs": count,
            "profiles_including_empty_by_k": sizes,
            "selected_subsets_through_k4": selected_subsets}


def boundary_examples():
    # Exact arithmetic. With compulsory confirmation before any next first
    # view, the first item in a two-item full pass costs one extra view
    # in two of four worlds. A zero-view uniform blind guess has full support.
    per_world = [2 + (x >> 1) for x in range(4)]
    check(sum(per_world) == 10, "mandatory")
    wins = [sum(guess == x for guess in range(4)) for x in range(4)]
    check(wins == [1] * 4, "blind guesses")
    return {"k2_compulsory_total_views_p1_w0": sum(per_world),
            "k2_optional_total_views_p1_w0": 8,
            "k2_b0_winning_blind_guesses_per_world": wins}


if __name__ == "__main__":
    print(json.dumps({"integer_reward_dp": exact_dual(64),
                      "full_pass": endpoint_checks(12),
                      "outcome_knapsack": greedy(14),
                      "deterministic_joint_immediate": joint_deterministic(6),
                      "deterministic_joint_deferred": deferred_profiles(6),
                      "interpretation": boundary_examples()}, indent=2))
