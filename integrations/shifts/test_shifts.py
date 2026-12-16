"""Exercise real subprocesses, archived controls, fault handling and read-only replay."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import csv
import io
from itertools import product
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

if __package__:
    from . import evaluate as ev
else:
    import evaluate as ev

from experiments.crew import OUTPUT

PYTHON = [sys.executable, "-B", "-S"]
EXAMPLE = Path(__file__).with_name("example.py").resolve()
CASE = next(ev.worlds("original"))


def reseal(row):
    row["sha256"] = ev.digest({k: v for k, v in row.items() if k != "sha256"})


class Controls(unittest.TestCase):
    def test_all_conditions_against_published_commands(self):
        with (OUTPUT / "runs.csv").open(encoding="utf-8", newline="") as stream:
            controls = {(r["split"], int(r["cap"]), r["case"]): r
                        for r in csv.DictReader(stream) if r["model"] == "synthesized-program"}
        for split, cap in product(ev.SPLITS, ev.CAPS):
            rows = ev.evaluate(split, cap, "logic", [*PYTHON, str(EXAMPLE)], 5)
            self.assertNotEqual([r["case"] for r in rows], [c.key for c in ev.worlds(split)])
            ev.replay(rows)
            for row in rows:
                ref = controls.pop((split, cap, row["case"]))
                self.assertIsNone(row["fault"])
                self.assertEqual("|".join(e["action"] for e in row["events"]), ref["commands"])
                self.assertEqual(row["inspections"], int(ref["reads"]))
                self.assertLessEqual(row["inspections"], cap)
                for k in ("passed", "witnessed"):
                    self.assertEqual(str(row[k]), ref[k])
        self.assertFalse(controls)

    def test_hidden_world_is_absent_until_inspection(self):
        for split in ev.SPLITS:
            starts, views = set(), set()
            for case in ev.worlds(split):
                with ev.Shift(case) as sim:
                    obs = sim.observe()
                    kit = obs["orders"][0]["kit"]
                    home = next(s for s, k in obs["initial"].items() if k == kit)
                    prefix = []
                    for action in (f"move {home} A", "load A", "drive " + obs["orders"][0]["to"],
                                   "visit", "receipts", "inspect R1"):
                        request = ev.packet(obs, 4, 4)
                        self.assertEqual(set(request), {"obs", "cap", "checks_left", "instructions"})
                        self.assertEqual(set(request["obs"]), {"orders", "signed", "slots", "initial",
                                                             "loaded", "cart", "step", "remaining", "last"})
                        self.assertNotIn(case.key, ev.canonical(request))
                        prefix.append(request)
                        obs = sim.step(action)
                    starts.add(ev.digest(prefix))
                    views.add(ev.packet(obs, 4, 3)["obs"]["last"]["view"])
            self.assertEqual(len(starts), 1)
            self.assertEqual(views, {"pending", "received"})

    def test_nested_fields_are_allowlisted(self):
        with ev.Shift(CASE) as sim:
            obs = sim.observe()
        obs["last"] = dict(status="journal", receipts=[dict(ref="R1", view="secret")])
        obs["orders"][0]["chute"] = obs["cart"]["layout"] = obs["last"]["score"] = "secret"
        self.assertNotIn("secret", ev.canonical(ev.packet(obs, 4, 4)))


class Protocol(unittest.TestCase):
    def run_code(self, code, timeout=3):
        row = ev.play(CASE, "original", 2, "logic", [*PYTHON, "-c", code], timeout)
        ev.verify(CASE, "original", 2, "logic", row)
        return row

    def test_output_limits(self):
        valid = b'{"action":"finish"}'
        for output in (b'{"action":"visit","action":"visit"}\n', b'{"action":true}\n',
                       b'{"action":"visit","other":1}\n', b'{"action":"edit W1"}\n', b'\xff\n',
                       valid, (valid + b"\n") * 2, valid.ljust(4096) + b"\n"):
            with self.subTest(size=len(output)):
                row = self.run_code(f"import sys; input(); sys.stdout.buffer.write({output!r})")
                self.assertEqual(row["fault"], "invalid-output")
                self.assertEqual(row["events"], [])
        flood = self.run_code("import sys; input(); sys.stdout.buffer.write(b'x'*65536)")
        self.assertEqual(flood["fault"], "invalid-output")
        row = self.run_code(f"import sys; input(); sys.stdout.buffer.write({valid!r}.ljust(4095)+b'\\n')")
        self.assertIsNone(row["fault"])
        self.assertFalse(row["passed"])

    def test_cap_stops_before_third_view(self):
        row = self.run_code("""
import json
for cmd in ['move S2 A','load A','drive East','visit','receipts','inspect R1','inspect R1','INSPECT r1']:
    q = json.loads(input())
    if q['obs']['step'] == 7:
        assert q['checks_left'] == 0
    print(json.dumps(dict(action=cmd)), flush=True)
""")
        self.assertEqual(row["fault"], "inspection-limit")
        self.assertEqual(row["blocked"], "inspect R1")
        self.assertEqual(len(row["events"]), 7)
        self.assertEqual(row["inspections"], 2)
        self.assertIsNone(row["score"])
        self.assertFalse(row["passed"])
        row["events"].append(row["events"][-1])
        reseal(row)
        with self.assertRaises(ValueError):
            ev.verify(CASE, "original", 2, "logic", row)

    def test_rejections_and_command_limit(self):
        row = self.run_code("""import sys
for line in sys.stdin:
    print('{"action":"inspect R1"}', flush=True)""")
        self.assertEqual(row["fault"], "inspection-limit")
        self.assertEqual(ev.summary([row])["reads"], 0)
        self.assertEqual(ev.summary([row])["rejected"], 2)
        row = self.run_code("""import sys
for line in sys.stdin:
    print('{"action":"receipts"}', flush=True)""")
        self.assertEqual(len(row["events"]), 64)
        self.assertFalse(row["score"]["checks"]["finished"])
        self.assertIsNone(row["fault"])

    def test_timeout_reaps_child_and_closes_inherited_pipe(self):
        started = []
        spawn = subprocess.Popen

        def capture(*args, **kwargs):
            started.append(spawn(*args, **kwargs))
            return started[-1]

        with patch.object(subprocess, "Popen", capture):
            row = self.run_code("""import subprocess, time, sys
input()
helper = subprocess.Popen([sys.executable, '-B', '-S', '-c', 'import time; time.sleep(15)'],
                          stdin=subprocess.DEVNULL, stdout=sys.stdout)
print('{"action":"receipts"}', flush=True)
input()
sys.stdout.write('{')
sys.stdout.flush()
time.sleep(15)""", timeout=1.5)
        self.assertEqual(row["fault"], "timeout")
        self.assertEqual(len(row["events"]), 1)
        self.assertIsNotNone(started[0].poll())
        self.assertTrue(started[0].stdout.closed)

    def test_eof_and_exit(self):
        self.assertEqual(self.run_code("input()")["fault"], "eof")
        finish = """import time, sys
input()
print('{"action":"finish"}', flush=True)
sys.stdin.read()
"""
        for tail, fault in (("print(1)", "extra-output"), ("sys.exit(3)", "nonzero-exit"),
                            ("time.sleep(15)", "exit-timeout")):
            row = self.run_code(finish + tail, timeout=1)
            self.assertEqual(row["fault"], fault)
            self.assertFalse(row["passed"])

    def test_bad_exit_voids_completed_shift(self):
        row = self.run_code(f"import runpy; runpy.run_path({str(EXAMPLE)!r}, run_name='__main__'); "
                            "raise SystemExit(7)")
        self.assertTrue(row["score"]["passed"])
        self.assertEqual(row["fault"], "nonzero-exit")
        self.assertFalse(row["passed"])


class Replay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = []
        for case in ev.worlds("original"):
            with ev.Shift(case) as sim:
                trial = ev.Trial(sim, "original", 4)
                trial.step("finish")
                cls.rows.append(trial.result(None))

    def test_reject_missing_duplicate_and_resealed_changes(self):
        for rows in (self.rows[1:], [self.rows[0]] * 16):
            with self.assertRaises(ValueError):
                ev.replay(rows)
        for change in (dict(passed=True), dict(fault="timeout"), dict(events=[]),
                       dict(inspections=1), dict(evidence_sha256=""), dict(cap=8)):
            rows = deepcopy(self.rows)
            rows[1].update(change)
            reseal(rows[1])
            with self.assertRaises(ValueError):
                ev.replay(rows)

    def test_read_only_replay_and_no_overwrite(self):
        data = "".join(ev.canonical(row) + "\n" for row in self.rows).encode()
        with TemporaryDirectory() as folder, patch.object(subprocess, "Popen") as spawn:
            path = Path(folder) / "shifts.jsonl"
            path.write_bytes(data)
            with redirect_stdout(io.StringIO()):
                self.assertEqual(ev.main(["--replay", str(path)]), 0)
            for options in (["--out", str(path), "--", *PYTHON], ["--replay", str(path), "--", *PYTHON],
                            ["--replay", str(path), "--cap", "2"]):
                with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                    ev.main(options)
            spawn.assert_not_called()
            self.assertEqual(list(path.parent.iterdir()), [path])
            self.assertEqual(path.read_bytes(), data)

    def test_bounded_log(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "shifts.jsonl"
            for raw in (b"{}\n" * 17, b" " * ev.ROW_LIMIT + b"{}", b'{"cap":4,"cap":2}'):
                path.write_bytes(raw)
                with self.assertRaises(ValueError):
                    ev.read_log(path)


if __name__ == "__main__":
    unittest.main()
