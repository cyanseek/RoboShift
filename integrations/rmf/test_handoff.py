"""Run with python integrations/rmf/test_handoff.py. No services or network needed."""
from copy import deepcopy
import hashlib
import json
import subprocess
import sys
import unittest

if __package__:
    from . import handoff as h
else:
    import handoff as h


class Upstream(unittest.TestCase):
    def setUp(self):
        self.state, self.log = h.bundled()

    def test_pinned_blobs(self):
        base = h.HERE / "upstream"
        manifest = h.read(base / "manifest.json")
        self.assertEqual(manifest["commit"], "c80262b7da536d659dd97191b80133053bd1a12d")
        self.assertEqual(len(manifest["files"]), 7)
        for file in manifest["files"]:
            data = (base / file["file"]).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), file["sha256"])
            blob = f"blob {len(data)}\0".encode() + data
            self.assertEqual(hashlib.sha1(blob).hexdigest(), file["git_blob"])

    def test_scoped_join(self):
        result = h.snapshot(self.state, self.log)
        self.assertTrue(result["plan_matches_phases"])
        self.assertEqual(result["event_log_entries"], 31)
        self.assertEqual([(p["id"], p["events"], p["dependencies"]) for p in result["phase_summary"]],
                         [(1, 9, 8), (2, 15, 14), (3, 0, 0)])
        self.assertEqual(result["phase_summary"][1]["statuses"], {"completed":1, "underway":5, "standby":9})
        self.assertFalse(result["phase_summary"][2]["event_table_present"])
        self.assertEqual([r["decision"] for r in result["records"]], ["active", "pending"])
        self.assertFalse(any(r["may_register"] for r in result["records"]))
        self.assertIsNone(result["records"][1]["event_key"])
        self.assertIsNone(result["records"][0]["posted"])
        self.assertIsNone(result["records"][0]["expected_serial"])
        self.assertIsNone(result["task_status"])

    def test_deliberately_bad_join(self):
        result = h.snapshot(self.state, self.log)
        wrong = result["counterexample"]
        self.assertEqual((wrong["scoped_count"], wrong["merged_count"], wrong["wrong_status_count"]),
                         (24, 15, 8))
        self.assertEqual(wrong["reused_ids"], list(range(9)))
        pair = next(x for x in wrong["wrong_statuses"] if x["actual"][-1] == 2)
        self.assertEqual(pair["actual"][1:], [2, 2])
        self.assertEqual(pair["wrong_source"][1:], [1, 2])
        self.assertEqual([pair[k] for k in ("status", "wrong_status", "actual_log_entries",
                                            "wrong_log_entries")], ["standby", "completed", 0, 4])
        self.state["phases"] = dict(reversed(list(self.state["phases"].items())))
        self.assertEqual(h.snapshot(self.state, self.log), result)

    def test_wrong_task_and_unmatched_event(self):
        self.log["task_id"] = "other"
        with self.assertRaisesRegex(ValueError, "different task"):
            h.snapshot(self.state, self.log)
        self.log["task_id"] = self.state["booking"]["id"]
        self.log["phases"]["1"]["events"]["10"] = []
        with self.assertRaisesRegex(ValueError, "unmatched event"):
            h.snapshot(self.state, self.log)

    def test_structural_errors(self):
        for mutation in ("dangling", "cycle", "bad id", "two stages"):
            with self.subTest(mutation):
                s = deepcopy(self.state)
                event = s["phases"]["1"]["events"]["2"]
                if mutation == "dangling":
                    event["deps"] = [10]  # Valid in phase 2 only.
                elif mutation == "cycle":
                    event["deps"] = [0]
                elif mutation == "bad id":
                    event["id"] = 0
                else:
                    s["pending"].append(2)
                with self.assertRaises(ValueError):
                    h.snapshot(s)
        with self.assertRaisesRegex(ValueError, "duplicate JSON"):
            json.loads('{"0":1,"0":2}', object_pairs_hook=h.unique)


class Evidence(unittest.TestCase):
    def setUp(self):
        self.state, self.proof = h.example()
        self.link = self.proof["lines"][0]

    def first(self, **kwargs):
        return h.snapshot(self.state, evidence=self.proof, **kwargs)["records"][0]

    def test_only_one_line_ready(self):
        rows = h.snapshot(self.state, evidence=self.proof)["records"]
        self.assertEqual([r["decision"] for r in rows], ["ready", "pending"])
        self.assertEqual([r["may_register"] for r in rows], [True, False])
        self.assertEqual(h.snapshot(self.state)["records"][0]["decision"], "insufficient")
        self.link["order"]["posted"] = True
        self.assertEqual(self.first()["decision"], "recorded")
        self.assertFalse(self.first()["may_register"])
        del self.link["order"]["posted"]
        self.assertIn("ledger_state", self.first()["missing"])

    def test_no_temporal_shortcut(self):
        original, log = h.bundled()
        self.assertFalse(h.snapshot(original, log, self.proof)["records"][0]["may_register"])
        self.state["phases"]["2"]["events"]["2"]["status"] = "standby"
        self.assertEqual(self.first()["decision"], "conflict")

    def test_bindings(self):
        for path, value in [
            (("event_id",), 3), (("order", "quantity"), 2), (("order", "item"), "water"),
            (("request", "target_guid"), "other"), (("result", "request_guid"), "other"),
            (("result", "source_guid"), "other"), (("receipt", "destination"), "room_521"),
            (("receipt", "revision"), 1), (("receipt", "order_id"), "other"),
            (("receipt", "request_guid"), "other"), (("receipt", "quantity"), True)
        ]:
            with self.subTest(path=path):
                proof = deepcopy(self.proof)
                entry = proof["lines"][0]
                if len(path) == 2:
                    entry = entry[path[0]]
                entry[path[-1]] = value
                row = h.snapshot(self.state, evidence=proof)["records"][0]
                self.assertEqual(row["decision"], "conflict")
                self.assertFalse(row["may_register"])

    def test_no_ack_or_event_only_proof(self):
        self.link["result"]["status"] = 0
        self.assertEqual(self.first()["decision"], "insufficient")
        self.link["result"]["status"] = 2
        self.assertEqual(self.first()["decision"], "conflict")
        self.link["result"]["status"] = 1
        del self.link["receipt"]
        self.assertIn("receiver_confirmation", self.first()["missing"])

    def test_unique_instance_policy(self):
        self.assertFalse(self.first(require_serial=True)["may_register"])
        self.link["order"]["serial"] = "S1"
        self.assertFalse(self.first()["may_register"])
        self.link["receipt"]["serial"] = "S2"
        self.assertEqual(self.first()["decision"], "conflict")
        self.link["receipt"]["serial"] = "S1"
        self.assertTrue(self.first(require_serial=True)["may_register"])

    def test_untrusted_plan_or_duplicate_binding(self):
        self.state["detail"][1]["params"]["items"][0]["quantity"] = 2
        self.assertIn("plan_phase_disagreement", self.first()["conflicts"])
        self.proof["lines"].append(self.link)
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            self.first()

    def test_no_double_posting_across_rows(self):
        a = self.first()
        b = deepcopy(a)
        b["line_key"][1] += 1
        both = h.check([a, b])
        self.assertTrue(all("reused_receipt_id" in r["conflicts"] for r in both))
        b["line_key"][0] = "another-task"
        self.assertTrue(all(r["may_register"] for r in h.check([a, b])))


def fixture():
    # Minimal synthetic test fragment, with deliberately uninformative score.
    return dict(case="logic-example", actions=8,
                orders=[dict(code="W1", kit="green", to="West", rev=2, since=1, cancelled=False)],
                signed=[dict(code="W1", ref="R1", rev=2, at_step=7)],
                receipts=[dict(ref="R1", kit="green", site="West", at_step=2)],
                observed_at={"R1":3}, receiver={"R1":{"status":"received"}},
                inspection=[dict(ref="R1", observation="pending", at_step=4),
                            dict(ref="R1", observation="received", at_step=6)],
                recovery=[dict(ref="R1", at_step=5)])


def export(facts):
    data = dict(mode="logic", version=2, facts=facts, score={"passed": False})
    return {**data, "sha256":h.digest(data)}


class Simulator(unittest.TestCase):
    def test_current_revision_and_recovery(self):
        facts = fixture()
        self.assertEqual(h.simulation(export(facts))["records"][0]["decision"], "recorded")
        facts["inspection"].pop()
        self.assertEqual(h.simulation(export(facts))["records"][0]["decision"], "unverified_posting")
        facts["signed"][0]["rev"] = 1
        self.assertIn("posted_revision", h.simulation(export(facts))["records"][0]["conflicts"])

    def test_unknown_wrong_and_duplicate(self):
        facts = fixture()
        facts["signed"] = []
        self.assertTrue(h.simulation(export(facts))["records"][0]["may_register"])
        facts["receiver"] = {}
        self.assertFalse(h.simulation(export(facts))["records"][0]["may_register"])
        facts["receiver"]["R1"] = {"status":"overrun"}
        self.assertEqual(h.simulation(export(facts))["records"][0]["decision"], "conflict")
        facts["receipts"].append(facts["receipts"][0])
        self.assertIn("duplicate_release", h.simulation(export(facts))["records"][0]["conflicts"])

    def test_duplicate_signature_and_checksum(self):
        f = fixture()
        f["signed"].append(f["signed"][0])
        data = export(f)
        self.assertIn("duplicate_posting", h.simulation(data)["records"][0]["conflicts"])
        f["signed"].pop()
        with self.assertRaisesRegex(ValueError, "checksum"):
            h.simulation(data)


class CommandLine(unittest.TestCase):
    def test_saved_reports(self):
        for name, args in (("published", ["--full"]), ("synthetic", ["--example"])):
            result = subprocess.run([sys.executable, "-B", str(h.HERE / "handoff.py"), *args],
                                    capture_output=True, check=True)
            self.assertEqual(json.loads(result.stdout), h.read(h.HERE / "reports" / (name + ".json")))

    def test_cli(self):
        for args, n in [([],0), (["--example"],1), (["--example","--require-serial"],0)]:
            result = subprocess.run([sys.executable, "-B", str(h.HERE / "handoff.py"), *args],
                                    capture_output=True, check=True)
            self.assertEqual(json.loads(result.stdout)["registerable"], n)


if __name__ == "__main__":
    unittest.main()
