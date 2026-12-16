"""Independent lower bounds for the two-station confirmation schedules."""
import unittest
from itertools import permutations, product

from experiments.routing import optimize, site_plan, options, schedule, strings


def brute(sites):
    """Consider all witness subsets, without sorting or the planner's recurrence.

    Paying all early confirmations costs an extra a*(n-selected) below a prefix.
    Each returned prefix costs n trips instead. For one route n is constant,
    so the largest avoidable fees should be saved first.
    """
    early, = set(sites)-{sites[-1]}
    depth = 4-sites[::-1].index(early)
    width = 1 << (4-depth)
    early_masks = []
    for prefix in range(1<<depth):
        a = sum(sites[i] == early and (prefix >> (depth-i-1)) & 1 for i in range(depth))
        mask = ((1<<width)-1) << (prefix * width)
        if a:
            early_masks.append((mask, a))
    table = {}
    for chosen in range(1<<16):
        n = chosen.bit_count()
        baseline = sum(v.bit_count() for v in range(16) if chosen & (1<<v))
        excess = []
        for group, a in early_masks:
            selected = (chosen & group).bit_count()
            if selected:
                excess.append(a*(width-selected))
        cost = baseline + sum(excess)
        for trips, saved in enumerate([0]+sorted(excess, reverse=True)):
            cost -= saved
            k = (cost, width*trips)
            table[k] = max(n, table.get(k, 0))
    return table


class RouteTests(unittest.TestCase):
    def test_all_return_budgets(self):
        for sites in ("AABB", "ABAB", "ABBA"):
            lower = brute(sites)
            for budget, trips in product(range(33), range(17)):
                want = min((-w, r, c) for (c,r), w in lower.items() if c <= budget and r <= trips)
                actual = optimize(sites, 64+budget, trips)
                self.assertEqual((-actual.documented, actual.trips, actual.confirmations), want)

    def test_six_service_orders(self):
        for sites in set(permutations("AABB")):
            fast = optimize(sites)
            self.assertEqual(fast.documented, 11)
            self.assertEqual(fast.confirmations, 16)
            self.assertEqual(fast.trips, 12 if sites[0] == sites[1] else 6)
            self.assertEqual(optimize(sites, trips=0).documented, 10)

    def test_certificates_depend_only_on_visible_prefix(self):
        for sites in ("AABB", "ABAB", "ABBA"):
            early, d = site_plan(sites)
            for prefix in strings(d):
                for plan in options(prefix, sites):
                    branch = plan.branches[0]
                    n = spent = visits = 0
                    for tail in strings(4-d):
                        bits = prefix + tail
                        visits += int(branch.revisit)
                        confirmed = 0
                        for site, bit in zip(sites, bits):
                            if bit != "1":
                                continue
                            if site == early and not branch.revisit:
                                confirmed += int(bool(branch.certify))
                            else:
                                confirmed += int(bits in branch.certify)
                        spent += confirmed
                        n += int(confirmed == bits.count("1"))
                    self.assertEqual((n, spent, visits),
                                     (plan.documented, plan.confirmations, plan.trips))

    def test_reorder_never_rewrites_an_order(self):
        orders = [{"code":i, "to":dest} for i, dest in enumerate("XXYY")]
        result = schedule(orders, "alternate")
        self.assertEqual([o["code"] for o in result], [0,2,1,3])
        self.assertEqual([o["code"] for o in orders], [0,1,2,3])
        self.assertTrue(all(orders[o["code"]] is o for o in result))

    def test_invalid_requests(self):
        for sites in ("XXXY", "XYZW", "XX"):
            with self.assertRaises(ValueError):
                optimize(sites)
        with self.assertRaises(ValueError):
            optimize("XXYY", views=63)


if __name__ == "__main__":
    unittest.main()
