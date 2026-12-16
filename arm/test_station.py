"""Local CPU integration checks for visual feedback and continuous dynamics."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

if __package__:
    from .arm_engine import Station, UNKNOWN, slot_at, slot_points
    from .replay import checked_replay
    from .verify_arm import Jammed
else:
    from arm_engine import Station, UNKNOWN, slot_at, slot_points
    from replay import checked_replay
    from verify_arm import Jammed


class StationTests(unittest.TestCase):
    def test_upstream_digests(self):
        root = Path(__file__).resolve().parent / "panda"
        for entry in json.loads((root / "manifest.json").read_text())["files"]:
            data = (root / entry["path"]).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), entry["sha256"])
            blob = hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
            self.assertEqual(blob, entry["blob"])

    def test_calibration_and_rgb_only(self):
        for slot, point in slot_points().items():
            self.assertEqual(slot, slot_at(*point))
        self.assertIsNone(slot_at(-1, .2))
        self.assertIsNone(slot_at(.02, .02))
        with Station(layout=1) as s:
            first = s.image()
            expected = s.truth()
            self.assertEqual(s.observe(first), expected)
            self.assertEqual(set(s.observe(np.zeros_like(first)).values()), {UNKNOWN})
            self.assertEqual(set(s.observe(np.full_like(first, 255)).values()), {UNKNOWN})
            s.truth = lambda: self.fail("Evaluator called during control")
            self.assertTrue(s.move("S1", "A")["ok"])
            self.assertNotEqual(s.observe(), expected)
            self.assertEqual(s.observe(first), expected)

    def test_guarded_move_and_handoff(self):
        with Station(handoff=True) as s:
            home = s.observe()
            stamp = s.time
            for src, dst in (("S1", "S1"), ("S1", "S3"), ("A", "B"), ("unknown", "B")):
                self.assertFalse(s.move(src, dst)["ok"])
                self.assertEqual(stamp, s.time)
            self.assertTrue(s.move("S2", "B")["ok"])
            token = s.checkout("B")
            self.assertIsNone(s.observe()["B"])
            with self.assertRaises(ValueError):
                s.checkin("A", token)
            self.assertTrue(s.checkin("B", token)["ok"])
            with self.assertRaises(ValueError):
                s.checkin("B", token)
            self.assertTrue(s.move("B", "S2")["ok"])
            self.assertEqual(s.truth(), home)
            with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as directory:
                p = s.save(Path(directory) / "log.npz")
                self.assertEqual(checked_replay(p)["max_abs_error"], 0.)

    def test_jammed_gripper(self):
        with Jammed() as s:
            before = s.observe()
            result = s.move("S1", "A")
            self.assertFalse(result["ok"])
            self.assertEqual(result["reason"], "verification_failed")
            self.assertEqual(result["bilateral_samples"], 0)
            self.assertEqual(before, s.truth())


if __name__ == "__main__":
    unittest.main()
