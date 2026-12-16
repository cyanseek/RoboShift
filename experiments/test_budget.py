"""Run with python -m unittest test_budget from the same directory as budget.py."""

import unittest
from fractions import Fraction

if __package__:
    from .budget import calculate, ideal
else:
    from budget import calculate, ideal


class Bounds(unittest.TestCase):
    def test_base(self):
        for hard in (True, False):
            self.assertEqual(ideal(0, 3, False, hard), (0, 0))
            self.assertEqual(ideal(0, 3, True, hard), (0, 3))
            self.assertEqual(ideal(1, 1, False, hard), (0, 0, 1 if hard else 2))
            self.assertEqual(ideal(1, 1, True, hard), (0, 2, 3) if hard else (0, 3, 5))

    def test_curves(self):
        result = calculate()
        self.assertNotIn("archive", result)
        for name, hard, mean in (
            ("passed", [1, 2, 4, 8, 16, 16, 16, 16, 16], [1, 2, 6, 10, 16, 16, 16, 16, 16]),
            ("verified", [0, 0, 0, 0, 1, 5, 11, 15, 16], [0, 0, 2, 6, 8, 12, 16, 16, 16]),
        ):
            values = result[name]
            self.assertEqual(hard, values["hard_cap_wins"])
            self.assertEqual(mean, values["mean_cap_deterministic_wins"])
            for h, m, r in zip(hard, mean, values["mean_cap_randomized_expected_wins"]):
                self.assertLessEqual(h, m)
                self.assertLessEqual(m, Fraction(r))

    def test_all_full_information_costs(self):
        self.assertEqual(ideal(4, 0, False, False)[16], 64)
        self.assertEqual(ideal(4, 0, True, False)[16], 96)
        self.assertEqual(ideal(4, 0, True, True)[16], 8)


if __name__ == "__main__":
    unittest.main()
