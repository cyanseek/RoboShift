"""Local protocol checks, including a row-by-row comparison with both offline controls."""
import asyncio
import base64
import csv
import json
from pathlib import Path
import sys
import unittest

if __package__:
    from . import evaluate as ev
else:
    import evaluate as ev


PYTHON = [sys.executable, "-B", "-S"]
EXAMPLE = Path(__file__).with_name("example.py").resolve()


def table(name, policy):
    with (ev.ROOT / name).open(encoding="utf8", newline="") as stream:
        return [r for r in csv.DictReader(stream) if r["model"] == "rule" and r["policy"] == policy]


class TestAgent(unittest.TestCase):
    bank = ev.read_bank()
    world = next(ev.cases())  # CLEAR, item already in BAY

    def play(self, code, timeout=3, camera="gauge"):
        return asyncio.run(ev.play(self.world, self.bank, camera, [*PYTHON, "-c", code], timeout))

    def test_offline_controls(self):
        for policy, passed in (("refresh-both", 128), ("assume-success", 92)):
            command = [*PYTHON, str(EXAMPLE), policy]
            rows = asyncio.run(ev.evaluate(self.bank, "gauge", command, 5))
            ev.replay(self.bank, rows)
            expected = {r["case"]: r for r in table("rollouts.csv", policy)}
            self.assertNotEqual([r["case"] for r in rows], list(expected))
            for row in rows:
                ref = expected[row["case"]]
                self.assertIsNone(row["fault"])
                for key in ("passed", "witnessed", "final", "hold"):
                    self.assertEqual(str(row[key]), ref[key])
                self.assertEqual(row["entry"] or "", ref["entry"])
                for key in ("commands", "errors"):
                    self.assertEqual("|".join(row[key]), ref[key])
            stats = ev.summary(self.bank, rows)
            self.assertEqual(stats["passed"], passed)
            ref, = table("summary.csv", policy)
            for key, value in ref.items():
                if key not in ("model", "policy"):
                    self.assertEqual(stats.get(key, stats["errors"][key]), int(value), key)
            rows[0]["witnessed"] = not rows[0]["witnessed"]
            with self.assertRaises(ValueError):
                ev.replay(self.bank, rows)
            with self.assertRaises(ValueError):
                ev.replay(self.bank, rows[1:])

    def test_observations(self):
        for camera in ("rgb", "gauge"):
            initial = {}
            for world in ev.cases():
                with ev.Handoff(world, self.bank, camera) as env:
                    first = ev.packet(env.observe(), camera)
                    self.assertEqual(set(first), {"workflow", "instructions", "camera", "actions",
                                                  "office", "zone", "png", "pulses", "commands", "remaining"})
                    self.assertEqual(first, initial.setdefault(world.workflow, first))
                    env.step("desk")
                    obs = env.step("look")
                    msg = ev.packet(obs, camera)
                    if camera == "rgb":
                        self.assertIsNone(msg["zone"])
                        self.assertNotIn(obs["image"], json.dumps(msg))
                        data = (ev.ROOT / "images" / (obs["image"] + ".png")).read_bytes()
                        self.assertEqual(base64.b64decode(msg["png"], validate=True), data)
                    else:
                        self.assertIn(msg["zone"], ("LANE", "BAY"))
                        self.assertIsNone(msg["png"])
                    moved = ev.packet(env.step("advance"), camera)
                    for key in ("office", "zone", "png"):
                        self.assertIsNone(moved[key])

    def test_rgb_pipe(self):
        row = self.play("""
import base64, json, sys
for action in ('desk', 'look', 'close'):
    obs = json.loads(input())
    assert obs['zone'] is None
    if action == 'close':
        assert base64.b64decode(obs['png']).startswith(b'\\x89PNG')
    print(json.dumps(dict(action=action)), flush=True)
assert not sys.stdin.read()
""", camera="rgb")
        self.assertTrue(row["witnessed"])

    def test_malformed_and_timeout(self):
        for raw in (b'{"action":"close","action":"close"}\n', b'{"action":"close "}\n',
                    b'{"action":"close","x":1}\n', b'{"action":"close"}', b'\xff\n',
                    b'{"action":"desk"}\n{"action":"close"}\n', b'x' * 5000):
            row = self.play(f"import sys; input(); sys.stdout.buffer.write({raw!r})")
            self.assertEqual(row["commands"], ["invalid"])
            self.assertEqual(row["fault"], "invalid-output")
            self.assertFalse(row["passed"])
        row = self.play("import time; input(); time.sleep(10)", timeout=0.25)
        self.assertEqual(row["errors"], ["invalid", "timeout"])
        self.assertEqual(self.play("input()")["fault"], "eof")

    def test_timeout_after_real_action(self):
        row = self.play("""import time
input()
print('{"action":"advance"}', flush=True)
input()
time.sleep(10)
""", timeout=1)
        self.assertEqual(row["commands"], ["advance", "invalid"])
        self.assertEqual(row["errors"], ["advanced-outside-lane", "invalid", "timeout"])

    def test_terminal_and_budget(self):
        close = """import sys
input()
print('{"action":"close"}', flush=True)
sys.stdin.read()
"""
        for tail, fault in (("sys.exit(7)", "nonzero-exit"), ("print(1)", "extra-output")):
            row = self.play(close + tail)
            self.assertFalse(row["passed"])
            self.assertEqual(row["fault"], fault)
            self.assertEqual(row["commands"], ["close"])
        row = self.play("""import sys
for line in sys.stdin:
    print('{"action":"look"}', flush=True)
""")
        self.assertEqual(row["errors"], ["out-of-actions"])
        self.assertEqual(row["commands"], ["look"] * 9)


if __name__ == "__main__":
    unittest.main()
