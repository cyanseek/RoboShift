"""Public observations alone must explain a closeout recommendation."""
from copy import deepcopy
import json
import unittest

from experiments.field.monitor import opaque, indistinguishable
from roboshift.closeout import advise, public_prefix, review
from roboshift.env import Shift
from roboshift.mcp import call, Server
from roboshift.operators import Operator
from roboshift.scenarios import suite
from roboshift.web import Workbench


class Review(unittest.TestCase):
    def start(self, task="lost-before", policy="refresh"):
        s = Shift(suite()[task])
        self.addCleanup(s.close)
        agent = Operator(policy)
        obs = s.observe()
        while (command := agent(obs)) != "finish":
            obs = s.step(command, expected=obs["revision"])
        return s

    def test_read_one_more(self):
        for task, answer, unused in [("lost-before", "ready", []), ("lost-after", "hold", ["R1"])]:
            with self.subTest(task=task):
                s = self.start(task)
                first = advise(s.history, s.observe())
                self.assertEqual(first["decision"], "read_receipts")
                self.assertTrue(first["rules"]["witness"])
                self.assertEqual(first["rules"]["serial"], not unused)
                after = s.step("receipts", expected=first["revision"])
                checked = advise(s.history, after)
                self.assertEqual((checked["decision"], checked["unused"]), (answer, unused))
                self.assertEqual(checked["remaining"] + 1, first["remaining"])
                s.step("finish")
                self.assertEqual(s.evidence()["score"]["verified"], not unused)
                with self.assertRaises(ValueError):
                    advise(s.history, s.observe())

    def test_early_review_before_retry(self):
        with Shift(suite()["lost-after"]) as s:
            for op in ("move S2 A", "load A", "drive East", "visit"):
                s.step(op)
            self.assertEqual(s.observe()["last"]["status"], "timeout")
            early = json.loads(call(s, "shift_review", {}, review=True)[0]["text"])
            self.assertEqual(early["decision"], "read_receipts")
            self.assertFalse(early["rules"]["desk"])
            self.assertIn("journal", early["blockers"])
            self.assertEqual(early["step"], 4)
            obs = s.step("receipts", expected=early["revision"])
            self.assertEqual(obs["last"]["receipts"][0]["ref"], "R1")
            self.assertEqual(advise(s.history, obs)["decision"], "hold")

    def test_id_assumption(self):
        a, b = self.start(), self.start("lost-after")
        self.assertNotEqual(a.history, b.history)
        self.assertEqual(opaque(a.history), opaque(b.history))
        rewritten = public_prefix(json.loads(opaque(b.history)))
        # Reissuing visible IDs conceals a missing commitment from serial.
        result = review(rewritten)
        self.assertTrue(result["rules"]["serial"])
        self.assertEqual(result["decision"], "read_receipts")

    def test_timeout_after_last_receipt(self):
        s = self.start("round", "reconcile")
        trace = public_prefix(s.history)
        self.assertTrue(review(trace)["rules"]["serial"])
        last = trace[-1]
        trace.append({**last, "step": last["step"] + 1, "revision": last["revision"] + 1,
                      "remaining": 1, "last": {"status": "timeout"}})
        r = review(trace)
        self.assertFalse(r["rules"]["serial"])
        self.assertEqual(r["decision"], "hold")
        self.assertEqual(r["blockers"], ["journal"])

    def test_return_to_dock_is_not_arrival(self):
        s = self.start("round", "software")
        r = review(public_prefix(s.history))
        self.assertTrue(r["rules"]["linked"])
        self.assertEqual(r["blockers"], ["arrival_evidence"])

    def test_no_late_proof(self):
        s = self.start("round", "reconcile")
        trace = deepcopy(public_prefix(s.history))
        self.assertEqual(review(trace)["decision"], "ready")
        step = next(o["step"] for o in trace if o["last"]["status"] == "inspection")
        trace[-1]["signed"][0]["at_step"] = step
        self.assertFalse(review(trace)["rules"]["witness"])

    def test_new_confirmation_required_after_movement(self):
        s = self.start("slip", "reconcile")
        trace = deepcopy(public_prefix(s.history))
        self.assertTrue(review(trace)["rules"]["witness"])
        move = next(o for o in trace if o["last"]["status"] == "actuated")
        checks = [o["last"] for o in trace if o["last"]["status"] == "inspection"
                  and o["last"]["ref"] == move["last"]["ref"]]
        self.assertEqual([o["view"] for o in checks], ["pending", "received"])
        checks[0]["view"] = "received"
        self.assertFalse(review(trace)["rules"]["witness"])
        checks[0]["view"] = "pending"
        checks[1]["view"] = "image"
        self.assertFalse(review(trace)["rules"]["witness"])

    def test_live_revision_and_frame_sequence(self):
        s = self.start("round")
        trace = public_prefix(s.history)
        for short in ([], trace[1:], trace + trace[-1:]):
            with self.assertRaises(ValueError):
                review(short)
        obs = deepcopy(s.observe())
        obs["revision"] += 1
        obs["orders"][0]["rev"] += 1
        self.assertEqual(advise(s.history, obs)["blockers"], ["signatures"])
        obs["orders"][0]["rev"] -= 1
        obs["cart"]["collisions"] = 1
        obs["loaded"] = {"kit": "red", "bay": "A"}
        obs["slots"]["S2"] = None
        self.assertEqual(advise(s.history, obs)["blockers"], ["inventory", "parking", "collision"])

    def test_changed_journal(self):
        s = self.start()
        s.step("receipts")
        trace = deepcopy(public_prefix(s.history))
        trace[-1]["last"]["receipts"].pop()
        with self.assertRaises(ValueError):
            review(trace)

    def test_zero_action_tool_and_masking(self):
        s = self.start("round")
        before = deepcopy(s.history)
        with self.assertRaises(ValueError):
            call(s, "shift_review", {})
        for raw, expected in ((False, "ready"), (True, "hold")):
            info = json.loads(call(s, "shift_review", {}, raw=raw, review=True)[0]["text"])
            self.assertEqual(info["decision"], expected)
            self.assertEqual(set(info), {"step", "revision", "decision", "blockers", "unused",
                                         "unconfirmed", "remaining", "rules"})
        self.assertEqual(before, s.history)
        server = Server(s, review=True)
        server.respond({"jsonrpc":"2.0","id":1,"method":"initialize"})
        server.respond({"jsonrpc":"2.0","method":"notifications/initialized"})
        tools = server.respond({"jsonrpc":"2.0","id":2,"method":"tools/list"})
        self.assertIn("shift_review", [t["name"] for t in tools["result"]["tools"]])

    def test_workbench(self):
        desk = Workbench("lost-after", 0, "logic")
        self.addCleanup(desk.close)
        p = desk.packet()
        self.assertEqual(p["review"]["blockers"], ["no_actions"])
        for row in self.start("lost-after").history:
            p = desk.change("action", dict(command=row["action"], revision=p["state"]["revision"]))
        self.assertNotIn("score", p)
        self.assertEqual(p["review"]["decision"], "read_receipts")
        p = desk.change("action", dict(command="receipts", revision=p["state"]["revision"]))
        self.assertEqual(p["review"]["unused"], ["R1"])
        p = desk.change("action", dict(command="finish", revision=p["state"]["revision"]))
        self.assertNotIn("review", p)
        self.assertFalse(p["score"]["passed"])

    def test_binary_lower_bound(self):
        counts = indistinguishable([{"x":i, "ok":int(k)} for i,labels in enumerate(("001", "0101", "1"))
                                    for k in labels], "x", "ok")
        self.assertEqual(counts["min_errors"], 3)
        self.assertEqual(counts["mixed"], 2)
        self.assertEqual(counts["rows"], 7)


if __name__ == "__main__":
    unittest.main()
