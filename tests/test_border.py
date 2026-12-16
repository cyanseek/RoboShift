"""Independent checks on the border experiment's controller and accounting."""
from collections import Counter
from copy import deepcopy
import csv
from pathlib import Path
import unittest

from experiments import border
from roboshift.takeover import BUDGET, Policy, World, run


class BorderCases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bank = border.load_bank()
        cls.tables = border.tables(cls.bank)
        cls.cases = {w.key: w for w in border.cases()}

    def test_public_tables(self):
        folder = Path(__file__).resolve().parents[1] / "results" / "paired"
        for name, rows in self.tables.items():
            with (folder / f"border_{name}.csv").open(encoding="utf8", newline="") as f:
                self.assertEqual(list(csv.DictReader(f)),
                                 [{k: str(v) for k, v in r.items()} for r in rows])

    def test_oracle_ceiling_and_coverage(self):
        start = Counter(self.bank[i, False][0]["truth"]["status"] for i in range(32))
        self.assertEqual(start, {"received": 8, "pending": 11, "unknown": 11, "overrun": 2})
        for i in range(32):
            self.assertEqual(self.bank[i, False][0], self.bank[i, True][0])
        rows = self.tables["runs"]
        self.assertEqual(len(self.cases), 512)
        self.assertEqual(len(rows), 1536)
        self.assertEqual({(r["case"], r["policy"]) for r in rows},
                         {(k, p) for k in self.cases for p in border.RULES})
        for r in rows:
            # Outside these zones all three entries and the first motion fail.
            self.assertEqual(r["reachable"], r["start"] in ("pending", "received"))
            self.assertEqual(r["passed"], r["reachable"])
            self.assertEqual(r["witnessed"], r["passed"])
            self.assertEqual(r["passed"] + r["deferred"] + r["failed"], 1)
            self.assertLessEqual(r["actions_plus_referral"], BUDGET)
            self.assertEqual(r["actions_plus_referral"], 3 * (r["pulses"] + 1))

    def test_as_bay_matches_existing_controller(self):
        for r in self.tables["runs"]:
            if r["policy"] == "as-bay":
                original = run(self.cases[r["case"]], self.bank, Policy("refresh-both"))
                self.assertEqual(r["commands"], "|".join(original["commands"]))
                self.assertEqual(r["passed"], original["passed"])

    def test_distinct_failure_modes(self):
        summary = {r["policy"]: r for r in self.tables["summary"]}
        bay, lane, refer = (summary[p] for p in border.RULES)
        self.assertEqual((bay["wrong_entry"], bay["false_close"], bay["outside"]),
                         (208, 104, 0))
        self.assertEqual((lane["wrong_entry"], lane["outside"], lane["outside_pulses"],
                          lane["new_overrun"], lane["referred_after_error"]),
                         (78, 156, 286, 97, 130))
        self.assertEqual((refer["failed"], refer["deferred"], refer["end_overrun"]),
                         (0, 208, 32))
        # The two types of violations can share a job.
        overlaps = sum(r["wrong_entry"] and r["outside"] for r in self.tables["runs"])
        self.assertEqual(overlaps, 26)
        for r in self.tables["runs"]:
            if r["referral"] == "refer-limit":
                self.assertEqual((r["pulses"], r["failed"], r["entry"]), (2, 1, ""))
            if r["referral"] == "refer-unknown":
                self.assertEqual((r["commands"], r["deferred"], r["entry"]),
                                 ("desk|look", 1, ""))

    def test_errors_cannot_stop_controller(self):
        # Same observations, different evaluator verdict on advancing.
        world = World("return", 10, False, False, False)
        other = deepcopy(self.bank)
        for state in other[10, False]:
            state["truth"]["status"] = "pending"
        actual = border.score("as-lane", world, self.bank)
        altered = border.score("as-lane", world, other)
        self.assertNotEqual(actual["errors"], altered["errors"])
        self.assertEqual(actual["commands"], altered["commands"])
        self.assertEqual(actual["referral"], "refer-limit")
        self.assertEqual((actual["failed"], altered["deferred"]), (1, 1))

    def test_hold_and_cap_after_two_attempts(self):
        for rule in border.RULES:
            self.assertEqual(border.decide(rule, "return", "HOLD", "LANE", 2), "refer-limit")
            self.assertEqual(border.decide(rule, "loan", "HOLD", "LANE", 2), "hold_lane")
            self.assertEqual(border.decide(rule, "loan", "CLEAR", "BAY", 2), "close")


if __name__ == "__main__":
    unittest.main()
