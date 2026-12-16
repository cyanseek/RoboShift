"""Exact-tree and permission-change controls. Runs without model weights."""
import unittest

from experiments.inspection import family, read_bank, study, replay, compile_trees


class TestInspection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bank = read_bank()
        cls.rows = study(cls.bank)

    def test_cost(self):
        for key, first, last, size in [("original", 516, 588, 128),
                                       ("second_change", 1040, 1176, 256)]:
            grid = self.rows[key]
            steps = grid["frontier"]
            self.assertEqual(steps[0]["actions"], first)
            self.assertEqual(steps[-1]["actions"], last)
            self.assertEqual(steps[-1]["witnessed"], size)
            self.assertEqual(steps[-1]["actions"], grid["refresh"]["actions"])
            self.assertTrue(all(b["witnessed"] > a["witnessed"] and b["actions"] > a["actions"]
                                for a, b in zip(steps, steps[1:])))

    def test_transfer(self):
        first = self.rows["original"]["frontier"][0]
        reverse = replay(family(True)[::-1], self.bank, first["program"])
        self.assertEqual(self.rows["transfer"], reverse)
        self.assertEqual(reverse["errors"], {"wrong-disposition": 20})
        self.assertEqual(reverse["actions"], 1032)

    def test_tie_break_under_shift(self):
        alt = self.rows["delayed_return"]
        original = self.rows["original"]["frontier"][0]
        self.assertEqual(alt["original"], {k:v for k,v in original.items() if k != "program"})
        self.assertEqual(alt["transfer"]["passed"], 252)
        self.assertEqual(alt["transfer"]["actions"], 1032)
        self.assertEqual(alt["transfer"]["errors"], {"wrong-disposition": 4})

    def test_public_observations_only(self):
        # Reversing scenario labels cannot change the emitted branches or their costs.
        programs = compile_trees(family()[::-1], self.bank)
        for row in self.rows["original"]["frontier"]:
            self.assertEqual(programs[row["witnessed"]], (row["actions"], row["program"]))
