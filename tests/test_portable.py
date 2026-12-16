"""Portable comparisons must never mask an outcome or integrity mismatch."""
from copy import deepcopy
import json
import unittest

from roboshift.env import digest, canonical, Shift
from roboshift.scenarios import suite
from roboshift.operators import play, Operator
from roboshift.portable import compare, replay_portable


def seal(payload):
    payload["sha256"] = digest({k: v for k, v in payload.items() if k != "sha256"})
    return payload


class TestPortable(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with Shift(suite()["second-shift"], "logic") as env:
            cls.sample = json.loads(canonical(play(env, Operator("reconcile"))))

    def test_exact(self):
        r = replay_portable(self.sample)
        self.assertTrue(r["matches_file"] and r["matches_portable"])

    def test_roundoff(self):
        a = deepcopy(self.sample)
        a["facts"]["arm_s"] = 1.0
        a["facts"]["cart"]["pose"] = [1.0, 0.0, 0.0]
        a["transcript"][0]["after"]["last"]["sim_seconds"] = 3.0
        b = seal(deepcopy(a))
        a["facts"]["cart"]["pose"][0] += 1e-13
        a["facts"]["arm_s"] += 0.02
        a["transcript"][0]["after"]["last"]["sim_seconds"] += 0.02
        r = compare(seal(a), b)
        self.assertFalse(r["matches_file"])
        self.assertTrue(r["matches_portable"])
        self.assertEqual(len(r["tolerated_fields"]), 3)
        a["facts"]["arm_s"] += 0.002
        self.assertFalse(compare(seal(a), b)["matches_portable"])
        a["facts"]["arm_s"] = 1.0
        a["facts"]["cart"]["pose"][1] = 1e-4
        self.assertFalse(compare(seal(a), b)["matches_portable"])

    def test_reject_changed_record(self):
        a = deepcopy(self.sample)
        a["sha256"] = ""
        self.assertFalse(replay_portable(a)["matches_portable"])
        for obj, key, value in [(a["score"], "passed", False), (a["score"], "passed", 1),
                                (a["facts"]["cart"], "station", "elsewhere"),
                                (a["transcript"][0], "action", "finish")]:
            before = obj[key]
            obj[key] = value
            self.assertFalse(compare(seal(a), self.sample)["matches_portable"])
            obj[key] = before
