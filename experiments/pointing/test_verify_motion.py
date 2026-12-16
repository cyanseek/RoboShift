"""Small synthetic checks for the standalone recount."""

import io
import unittest
from contextlib import redirect_stdout

if __package__:
    from . import verify_motion as v
else:
    import verify_motion as v


class RecountTests(unittest.TestCase):
    def test_tracking_and_ties(self):
        self.assertEqual(v.nearest([(-1, 0), (1, 0)], 0, 0), 0)
        history = [(0, [(0, 0)]), (1, [(2, 0)]), (3, [(2, 0), (6, 0)])]
        self.assertEqual(list(v.track(history, (0, 0), 0)), [0, 0, 1])
        self.assertEqual(list(v.track(history, (0, 0), 0, False)), [0, 0, 0])
        smoothed = history[:2] + [(2, [(2, 0)]), (3, [(2, 0), (2.4, 0)])]
        self.assertEqual(list(v.track(smoothed, (0, 0), 0)), [0, 0, 0, 1])
        self.assertEqual(list(v.track(smoothed, (0, 0), 2)), [0, 0])

    def test_twin_and_thresholds(self):
        twin = [[0, 0], [0, 0], [0, 0]]
        pos = [0, 0.025, 0, 0, 0, 0, 0, 0, 0]
        impulses = [0.0005, 0, 0]
        sample = pos, [], impulses
        self.assertTrue(v.grade(sample, twin, 0, 0).strict)
        twin[0][1] = 0.001
        self.assertFalse(v.grade(sample, twin, 0, 0).pushed)
        twin[0][1] = 0
        pos[2:4] = [0.015, 0.020]
        score = v.grade(sample, twin, 0, 0)
        self.assertTrue(score.pushed and score.disturbed and not score.strict)
        impulses[1] = 0.0005
        score = v.grade(sample, twin, 0, 1)
        self.assertTrue(score.wrong_contact and not score.pushed and not score.correct)

    def test_rounded_assignments_remain_distinct(self):
        rows = [{"id": cue, "partial_after_cue_ms": "50.1", "final_after_cue_ms": "350"}
                for cue in ("a", "b")]
        plan = v.schedule(rows)
        self.assertEqual(sum(map(len, plan.values())), 12)
        self.assertCountEqual(plan[7], [("partial", "a", 5), ("partial", "b", 5),
                                        ("final", "a", 0), ("final", "b", 0)])

    def test_pair_direction_and_table_integrity(self):
        t = v.Table("id", "gain loss both neither")
        t.add(("x",), v.contrast(False, True))
        t.add(("x",), v.contrast(False, True))
        t.add(("x",), v.contrast(True, False))
        header = "id,gain,loss,both,neither\n"
        row = "x,2,1,0,0\n"
        with redirect_stdout(io.StringIO()):
            t.check(io.StringIO(header + row), "pairs")
        for data in ("", row * 2, "x,1,2,0,0\n", row + "y,0,0,0,0\n"):
            with self.assertRaises(ValueError):
                t.check(io.StringIO(header + data), "pairs")


if __name__ == "__main__":
    unittest.main()
