from collections import Counter
from itertools import product
import unittest

from experiments.crew import worlds, Menu, rollout, CAPS, SPLITS
from experiments.pilot import Pilot


class TestMenu(unittest.TestCase):
    def test_surface_permutation(self):
        a, b = (list(worlds(k)) for k in SPLITS)
        self.assertExactly(a)
        self.assertExactly(b)
        self.assertNotEqual(a[0].orders, b[0].orders)
        self.assertNotEqual(a[0].faults, b[0].faults)
        self.assertNotEqual(a[0].chutes, b[0].chutes)

    def assertExactly(self, tasks):
        self.assertEqual(len({t.chutes for t in tasks}), 16)
        for i in range(4):
            self.assertEqual(sorted(Counter(t.chutes[i] for t in tasks).values()), [8, 8])

    def test_first_choice_does_not_reveal_surface(self):
        class Pause(Exception):
            pass
        inputs = set()
        def answer(key, text, menu):
            if "inspect" in menu:
                inputs.add(key)
                raise Pause
            return {x:3 if x=="receipts" else int(x!="finish") for x in menu}

        for task in worlds("original"):
            with self.assertRaises(Pause):
                rollout(task, Menu(4, answer))
        self.assertEqual(len(inputs), 1)

    def test_public_policy_in_logic_mode(self):
        def answer(key, text, menu):
            scores = {x:10 if x=="receipts" else int(x!="finish") for x in menu}
            scores.update(inspect=6, sign=5, recover=8 if "Current inspection: pending" in text else 2)
            return scores
        for split in SPLITS:
            for task in worlds(split):
                item = rollout(task, Menu(8, answer))
                self.assertTrue(item["score"]["verified"])

    def test_generated_policy_contract(self):
        for split, cap in product(SPLITS, CAPS):
            for case in worlds(split):
                item = rollout(case, Pilot(cap))
                self.assertLessEqual(len(item["facts"]["inspection"]), cap)
                self.assertTrue(item["score"]["checks"]["finished"])
