"""Recount published label tables without DuckDB, raw trials, or a network."""

from collections import Counter
import csv
from hashlib import sha256
from itertools import repeat
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from experiments.field import recount


def expand(name):
    """Use one tuple per comparison or trial, independent of the weighted reducer."""
    with (recount.RESULTS / name).open(encoding="utf-8", newline="") as file:
        reader = csv.reader(file)
        next(reader)
        for *key, count in reader:
            yield from repeat(tuple(key), int(count))


class PublishedTables(unittest.TestCase):
    def test_snapshot(self):
        # Histogram bins omit trial IDs. Keep the four public links anchored
        # separately, along with both histograms from the source recount.
        report = recount.check()
        self.assertEqual(report["revision"], "92ce78c1e34068547a8a7759736671081373316b")
        for name, digest in (
            ("pairs.csv", "fed9eee6dbd4d32d5834fb1e69cea883f54250a64995c0bd427b8538eec85980"),
            ("stops.csv", "6defa1fe8992be59399d92630e97898af5c5b13b415f62459fa8f89fff1cc20d"),
        ):
            text = (recount.RESULTS / name).read_text(encoding="utf-8")
            self.assertEqual(sha256(text.encode()).hexdigest(), digest, name)
            self.assertEqual(report["histogram_sha256"][name], digest)
        self.assertEqual(
            [(e["task"], e["trial"], e["points"], e["termination"], e["run"])
             for e in report["examples"]],
            [("T1", 6, 50, "done", "rig-4_be6867a0"),
             ("T1", 8, 100, "give_up", "rig-4_51f90935"),
             ("T1", 10, 100, "done", "rig-4_ee404b15"),
             ("T2", 1, 75, "done", "rig-6_61649666")])

    def test_completion_denominators(self):
        reports = {r["robot"]: r for r in recount.check()["open_track"]}
        self.assertEqual(set(reports), {"all", "franka", "bimanual-yam", "so101"})
        records = list(expand("pairs.csv"))
        for robot, r in reports.items():
            with self.subTest(robot=robot):
                group = [(v, int(x), int(y) if y else None) for name, v, x, y in records
                         if robot == "all" or name == robot]
                pairs = [(x, y) for v, x, y in group if v == "decided"]
                ties = [int(x == 100) + int(y == 100) for v, x, y in group if v == "tie"]
                singles = [(v, x) for v, x, y in group if y is None]
                self.assertEqual(r["rows"], 2 * len(group) - len(singles))
                self.assertEqual(r["pairs"], len(group) - len(singles))
                self.assertEqual(r["ties"], [ties.count(i) for i in range(3)])
                self.assertEqual(r["unpaired"], len(singles))
                for verdict in ("win", "loss", "tie"):
                    values = [x for v, x in singles if v == "single-" + verdict]
                    full = values.count(100)
                    self.assertEqual(r["single_by_verdict"][verdict], [len(values) - full, full])
                outcomes = Counter((x == 100, y == 100) for x, y in pairs)
                self.assertEqual(r["cells"], {
                    "both": outcomes[True, True],
                    "winner_only": outcomes[True, False],
                    "loser_only": outcomes[False, True],
                    "neither": outcomes[False, False],
                })
                self.assertEqual(r["decided"], len(pairs))
                self.assertEqual(r["winner_full"], sum(x == 100 for x, _ in pairs))
                self.assertEqual(r["any_full"], sum(100 in pair for pair in pairs))
                self.assertEqual(r["lower_progress"], sum(x < y for x, y in pairs))
                self.assertEqual(r["equal_progress"], sum(x == y for x, y in pairs))
                for g, cut in zip(r["gaps"], (0, 25, 50, 75, 90, 100), strict=True):
                    winners = [x for x, y in pairs if x >= y + cut]
                    self.assertEqual(g, dict(min_gap=cut, decided=len(winners),
                                             winner_full=winners.count(100)))
        all_rows = reports["all"]
        self.assertEqual((all_rows["winner_full"], all_rows["any_full"], all_rows["decided"]),
                         (1497, 1498, 9078))
        self.assertEqual(all_rows["cells"],
                         dict(winner_only=1469, loser_only=1, both=28, neither=7580))
        # The zero signed-gap cutoff still excludes 31 lower-scoring winners.
        self.assertEqual(all_rows["gaps"][0]["decided"], 9047)

    def test_missing_winner_bounds(self):
        records = list(expand("pairs.csv"))
        for r in recount.check()["open_track"]:
            with self.subTest(robot=r["robot"]):
                # An observed loss leaves the winner's grade unknown.
                winners = [int(x) if v != "single-loss" else None
                           for name, v, x, _ in records if r["robot"] in (name, "all")
                           and v in ("decided", "single-win", "single-loss")]
                bounds = r["with_missing"]
                self.assertEqual(bounds["decided"], len(winners))
                self.assertEqual(bounds["min_full"], winners.count(100))
                self.assertEqual(bounds["max_full"], sum(x in (None, 100) for x in winners))
                if r["robot"] == "all":
                    self.assertEqual(bounds, dict(min_full=1610, max_full=2091, decided=10034))

    def test_termination_and_grades(self):
        trials = list(expand("stops.csv"))
        reports = {(r["model"], r["task"]): r for r in recount.check()["stationery"]}
        for model in ("GPT-6 Astra", "MolmoAct2"):
            for task in ("all", "T1", "T2", "T3", "T4", "T5"):
                r = reports[model, task]
                rows = [(s, x) for t, m, s, x in trials if m == model and task in (t, "all")]
                self.assertEqual(r["n"], len(rows))
                self.assertEqual(len(rows), 100 if task == "all" else 20)
                self.assertEqual(r["terminations"], Counter(s for s, _ in rows))
                self.assertEqual(r["done"], sum(s == "done" for s, _ in rows))
                self.assertEqual(r["full"], sum(x == "100" for _, x in rows))
                self.assertEqual(r["done_full"], rows.count(("done", "100")))
                self.assertEqual(r["other_full"], sum(x == "100" and s != "done" for s, x in rows))
        all_rows = reports["GPT-6 Astra", "all"]
        self.assertEqual((all_rows["done"], all_rows["done_full"], all_rows["other_full"]),
                         (15, 6, 1))


class InputChecks(unittest.TestCase):
    def setUp(self):
        common = dict(comparison_id="pair", preference="B", instruction="test", scene="test",
                      site="test", evaluator_id="test")
        self.a = dict(common, side="A", episode_index=1, opponent_episode_index=2, run_id="a",
                      opponent_run_id="b", policy="p", success=True, partial_success=1, result="loss")
        self.b = dict(common, side="B", episode_index=2, opponent_episode_index=1, run_id="b",
                      opponent_run_id="a", policy="q", success=False, partial_success=0.29, result="win")

    def test_orientation_and_singleton(self):
        self.assertEqual(recount.scores([self.b, self.a]), {("decided", 29, 100): 1})
        prefer_a = [dict(self.a, preference="A", result="win"),
                    dict(self.b, preference="A", result="loss")]
        self.assertEqual(recount.scores(prefer_a), {("decided", 100, 29): 1})
        tied = [dict(row, preference="tie", result="tie") for row in (self.b, self.a)]
        self.assertEqual(recount.scores(tied), {("tie", 100, 29): 1})
        single = dict(self.a, opponent_episode_index=None)
        self.assertEqual(recount.scores([single]), {("single-loss", 100, None): 1})
        self.assertRaises(ValueError, recount.scores, [self.a])
        other = dict(self.b, comparison_id="other", opponent_episode_index=None)
        self.assertRaises(ValueError, recount.scores, [single, other])

    def test_inconsistent_pair(self):
        for change in (dict(success=True), dict(partial_success=0.291), dict(result="loss"),
                       dict(opponent_run_id="z"), dict(opponent_episode_index=3), dict(run_id="a"),
                       dict(preference="A", result="loss"), dict(policy="p"), dict(scene="other")):
            with self.subTest(change=change):
                self.assertRaises(ValueError, recount.scores, [self.a, dict(self.b, **change)])

    def test_trial_link_and_duplicate(self):
        row = ('<tr><td>Uncap the marker</td><td>GPT-6 Astra</td><td>6</td>'
               '<td>50</td><td>done</td><td></td><td></td>'
               '<td><a href="runs/videos/rig-1_abc.mp4">video</a></td>'
               '<td><a href="runs/transcripts/rig-1_abc.html">text</a></td></tr>')
        runs = recount.Runs()
        runs.feed(row)
        self.assertEqual(runs.links["T1", 6]["run"], "rig-1_abc")
        self.assertRaises(ValueError, runs.feed, row)
        self.assertRaises(ValueError, recount.Runs().feed, row.replace("abc.html", "def.html"))

    def test_altered_inputs(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("pairs.csv", "stops.csv", "summary.json"):
                (root / name).write_bytes((recount.RESULTS / name).read_bytes())
            with patch.object(recount, "RESULTS", root):
                report = recount.check()
                path = root / "summary.json"
                original = path.read_bytes()
                report["open_track"][0]["any_full"] = 9078
                path.write_bytes((json.dumps(report, indent=2) + "\n").encode())
                self.assertRaises(ValueError, recount.check)
                path.write_bytes(original)
                report = recount.check()
                report["examples"][0]["run"] = "rig-4_11111111"
                path.write_bytes((json.dumps(report, indent=2) + "\n").encode())
                self.assertRaisesRegex(ValueError, "published snapshot", recount.check)
                path.write_bytes(original)
                pairs = root / "pairs.csv"
                lines = pairs.read_bytes().splitlines(keepends=True)
                pairs.write_bytes(b"".join(lines + [lines[1]]))
                self.assertRaises(ValueError, recount.read_csv, pairs, recount.HIST)
                pairs.write_bytes(b"".join(lines[:1] + lines[2:]))
                self.assertRaises(ValueError, recount.check)
            (root / "stationery.html").write_bytes(b"altered")
            self.assertRaisesRegex(ValueError, "source version", recount.stationery, root)


if __name__ == "__main__":
    unittest.main()
