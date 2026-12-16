"""Check both camera protocols using exact costs and executable policy certificates."""
from fractions import Fraction
import json
from pathlib import Path
import subprocess
import sys
import unittest

from experiments.bounds import grid, solve


def replay(k, protocol, policy):
    """Execute only reported prefixes. Score the hidden suffix after stopping."""
    passed = witnessed = first = extra = 0
    for bits in range(1 << k):
        prefix = pending = confirmed = depth = 0
        while depth < k:
            if protocol == "immediate":
                if prefix >= policy["read_counts"][depth]:
                    break
            elif prefix not in policy["read_prefixes"][depth]:
                break
            depth += 1
            first += 1
            bit = (bits >> (k - depth)) & 1
            pending += bit
            prefix = 2 * prefix + bit
            if protocol == "immediate" and bit and prefix < policy["marked_counts"][depth]:
                confirmed += 1
        if protocol == "deferred" and depth == k and prefix in policy["confirm_worlds"]:
            confirmed = pending
        extra += confirmed
        passed += int(bits == prefix << (k - depth))
        witnessed += int(depth == k and pending == confirmed)
    return passed, witnessed, first, extra


def lottery(k, protocol, result):
    n = 1 << k
    weight = passed = Fraction(result["guess"])
    witnesses = views = Fraction(0)
    for branch in result["full"]:
        p = Fraction(branch["probability"])
        weight += p
        passed += p * n
        for bits in range(n):
            if protocol == "immediate":
                complete = bits < 1 << branch["last_items"]
            else:
                complete = bits.bit_count() <= branch["max_pending"]
            witnesses += p * complete
            views += p * (k + bits.bit_count() * complete)
    return weight, passed / n, witnesses / n, views / n


class BudgetCalculator(unittest.TestCase):
    def test_example(self):
        result = solve(4, 16, 8)
        for name, fee, mean in (("immediate", 76, "19/4"), ("deferred", 74, "37/8")):
            part = result[name]
            self.assertEqual(part["deterministic"]["total"], fee)
            self.assertEqual(part["deterministic"]["mean"], mean)
            self.assertEqual(part["randomized"]["mean"], mean)
        self.assertEqual(solve(4, 6, 2)["immediate"]["deterministic"]["total"], 33)

    def test_mean_five_with_all_delivered(self):
        tables = grid(4)
        for name, limit in (("immediate", 8), ("deferred", 11)):
            costs = tables[name]["total"][16]
            self.assertEqual(max(w for w, value in enumerate(costs) if value <= 80), limit)

    def test_incidental_success_and_evidence(self):
        for name in ("immediate", "deferred"):
            empty = solve(3, 0, 0)[name]
            self.assertEqual(empty["deterministic"]["passes"], 1)
            self.assertEqual(empty["randomized"]["guess"], "1")
            all_pass = solve(3, 8, 0)[name]
            self.assertEqual(all_pass["deterministic"]["witnesses"], 1)
            self.assertEqual(all_pass["randomized"]["witness_rate"], "1/8")
            self.assertEqual(solve(3, 0, 8)[name]["deterministic"]["passes"], 8)

    def test_grid_and_certificates(self):
        # Small enough to exercise every target and branch on every test run.
        k = 3
        n = 1 << k
        tables = grid(k)
        for t in range(n + 1):
            for w in range(n + 1):
                result = solve(k, t, w)
                for name in ("immediate", "deferred"):
                    plan = result[name]["deterministic"]
                    got = replay(k, name, plan["policy"])
                    self.assertEqual(got, tuple(plan[field] for field in
                                                ("passes", "witnesses", "first", "confirmations")))
                    self.assertGreaterEqual(got[0], t)
                    self.assertGreaterEqual(got[1], w)
                    self.assertEqual(got[2] + got[3], plan["total"])
                    self.assertEqual(plan["total"], tables[name]["total"][t][w])
                    mix = result[name]["randomized"]
                    self.assertEqual(mix["mean"], tables[name]["randomized"][t][w])
                    expected = tuple(Fraction(mix[f]) for f in ("pass_rate", "witness_rate", "mean"))
                    self.assertEqual(lottery(k, name, mix), (1, *expected))
                    self.assertGreaterEqual(expected[0], Fraction(t, n))
                    self.assertGreaterEqual(expected[1], Fraction(w, n))
                    self.assertLessEqual(expected[2], Fraction(plan["total"], n))

    def test_deferred_boundary(self):
        result = solve(64, 1 << 64, 1 << 64)
        self.assertIsNone(result["deferred"]["deterministic"])
        self.assertEqual(result["immediate"]["deterministic"]["mean"], "96")
        self.assertEqual(result["deferred"]["randomized"]["mean"], "96")
        self.assertRaises(ValueError, grid, 7)

    def test_invalid_inputs(self):
        for bad in ((0, 0, 0), (2, -1, 0), (3, 0, 9), (2, 1.5, 1), (True, 1, 0)):
            self.assertRaises(ValueError, solve, *bad)

    def test_cli(self):
        def run(*args):
            return subprocess.run([sys.executable, "-B", "-S", "-m", "experiments.bounds", *args],
                                  cwd=Path(__file__).resolve().parents[1],
                                  capture_output=True, text=True, timeout=15)

        single = run("--items", "4", "--passes", "16", "--witnesses", "8")
        self.assertEqual(single.returncode, 0, single.stderr)
        self.assertEqual(json.loads(single.stdout), solve(4, 16, 8))
        export = run("--grid", "4")
        self.assertEqual(export.returncode, 0, export.stderr)
        self.assertEqual(json.loads(export.stdout), grid(4))
        for args in (("--grid", "4", "--passes", "2"), ("--items", "4"), ("--grid", "-1")):
            error = run(*args)
            self.assertEqual(error.returncode, 2)
            self.assertFalse(error.stdout)
            self.assertNotIn("Traceback", error.stderr)


if __name__ == "__main__":
    unittest.main()
