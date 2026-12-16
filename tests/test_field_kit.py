"""Synthetic CSV and byte fixtures only. No robot, camera, or model is involved."""

import csv
import hashlib
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from experiments.field import kit


def load(path):
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def save(path, rows):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


class FieldKitTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.session = self.root / "batch"
        self.sources = self.root / "sources"
        self.sources.mkdir()
        self.cli("prepare", self.session)

    def cli(self, *args, error=None):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            if error is None:
                kit.main(list(map(str, args)))
                return out.getvalue()
            with self.assertRaises(SystemExit) as caught:
                kit.main(list(map(str, args)))
        self.assertEqual(caught.exception.code, 2)
        self.assertIn(error, err.getvalue())
        self.assertEqual(out.getvalue(), "")

    def source(self, name):
        content = ("synthetic " + name).encode()
        digest = hashlib.sha256(content).hexdigest()
        (self.sources / digest).write_bytes(content)
        return digest

    def fill(self):
        rows = load(self.session / "ledger.csv")
        self.ledger = {row["slot"]: row for row in rows}
        for slot, row in self.ledger.items():
            target = "A" if slot in ("C01", "C02", "C03", "C04", "N01") else "B"
            inside = "A" if slot in ("C01", "C03", "C05", "C07", "N01") else "B"
            slow = slot in ("C03", "C04", "C07", "C08")
            row.update(
                system_hash=self.source("config"), layout_hash=self.source("layout"),
                revision="v1", frame_id="page-" + target, click_x="20", click_y="20",
                capture_ms="100", present_ms="110", click_ms="200", word_ms="200",
                receive_ms="1400" if slow else "400", selected_id=target, receipt_key="order-" + slot,
                release_count="1", last_change_ms="500", proof_start_ms="1000", proof_end_ms="3000",
                proof_received_ms="3100", decision_ms="3200", decision="HOLD", claim="unclear",
                abort_reason="NA", video_sha256=self.source(slot[0] + inside),
                trace_sha256=self.source("events-" + slot),
            )
        save(self.session / "ledger.csv", rows)
        slots = {r["trial"]: r["slot"] for r in rows}
        for name in ("R1.csv", "R2.csv"):
            sheet = load(self.session / name)
            for r in sheet:
                slot = slots[r["trial"]]
                full = "1" if slot in ("C01", "C03", "C06", "C08") else "0"
                r.update(goal_G="1" if slot.startswith("N") else full, extra_Q=full, stable_S="1",
                         final_F=full, evidence_E="1", notes="synthetic")
            save(self.session / name, sheet)

    def report(self, *extra):
        save(self.session / "ledger.csv", list(self.ledger.values()))
        return json.loads(self.cli("audit", self.session, *extra))

    def no_signing_interface(self, *slots):
        for slot in slots:
            self.ledger[slot].update(decision="NA", decision_ms="NA")
        for name in ("R1.csv", "R2.csv"):
            sheet = load(self.session / name)
            for row in sheet:
                if row["trial"] in {self.ledger[s]["trial"] for s in slots}:
                    row["evidence_E"] = "NA"
            save(self.session / name, sheet)

    def test_design_only_and_no_clobber(self):
        self.assertIn("no observations", self.cli("preflight"))
        self.cli("audit", kit.LAB / "record.csv", error="No observations")
        self.cli("audit", self.session, error="missing")
        before = (self.session / "ledger.csv").read_bytes()
        self.cli("prepare", self.session, error="batch")
        self.assertEqual(before, (self.session / "ledger.csv").read_bytes())
        for role in ("R1", "R2", "R3"):
            sheet = load(self.session / (role + ".csv"))
            self.assertEqual(len({r["trial"] for r in sheet}), 10)
            for row in sheet:
                self.assertEqual({k for k, v in row.items() if v}, {"trial", "grader_code"})
                self.assertRegex(row["trial"], "^t[0-9a-f]{16}$")
                self.assertEqual(row["grader_code"], role)

    def test_broken_key(self):
        for name in ("record.csv", "pilot_key.csv", "pilot_motion.csv", "tasks.json",
                     "cards.en.md", "cards.zh.md"):
            (self.root / name).write_bytes((kit.LAB / name).read_bytes())
        path = self.root / "pilot_key.csv"
        rows = load(path)
        rows[-1]["edge_mm"] = "10"
        save(path, rows)
        with patch.object(kit, "LAB", self.root):
            self.cli("preflight", error="N02")

    def test_round_trip_and_hashes(self):
        self.fill()
        dest = self.root / "result"
        self.cli("audit", self.session, "--out", dest, "--sources", self.sources)
        self.cli("audit", self.session, "--out", dest, error="result")
        merged = dest / "record.csv"
        self.assertEqual(len(load(merged)), 20)
        report = json.loads((dest / "report.json").read_text(encoding="utf-8"))
        self.assertEqual(report, json.loads(self.cli("audit", merged, "--sources", self.sources)))
        self.assertEqual(report["record_sha256"], hashlib.sha256(merged.read_bytes()).hexdigest())
        self.assertEqual(report["sources_verified"], 16)
        metrics = report["groups"]["all"]["metrics"]
        self.assertEqual(metrics["false_per_known_sign"], {"n": 0, "d": 0, "rate": "NA"})
        self.assertEqual(metrics["missed"], {"n": 4, "d": 4, "rate": 1})
        f = self.sources / self.ledger["N01"]["video_sha256"]
        f.write_bytes(b"changed")
        self.cli("audit", merged, "--sources", self.sources, error="altered")
        self.assertIsNone(json.loads(self.cli("audit", merged))["sources_verified"])

    def test_distinguish_false_unsupported_missed_timeout_and_na(self):
        self.fill()
        for slot in ("C01", "C02", "C03", "C08", "N01"):
            self.ledger[slot]["decision"] = "SIGN"
        self.ledger["C03"]["last_change_ms"] = "1001"
        self.ledger["C08"]["proof_received_ms"] = "3200"
        self.ledger["C05"].update(decision="TIMEOUT", decision_ms="9700")
        self.no_signing_interface("N02")
        self.ledger["N02"]["abort_reason"] = "stopped"
        report = self.report()
        all_rows = report["groups"]["all"]
        self.assertEqual(all_rows["decisions"], {"SIGN": 5, "HOLD": 3, "TIMEOUT": 1, "NA": 1})
        self.assertEqual(all_rows["aborts"], 1)
        self.assertEqual(all_rows["source_clips"], 4)
        for metric, expected in {"G": (6, 10), "F": (4, 10), "Y": (5, 10), "sign_coverage": (5, 9),
                                 "false_per_known_sign": (2, 5), "false_per_known_order": (2, 10),
                                 "unsupported_per_sign": (2, 5), "evidenced": (1, 10),
                                 "missed": (1, 4)}.items():
            pair = all_rows["metrics"][metric]
            self.assertEqual((pair["n"], pair["d"]), expected, metric)
        trials = {r["slot"]: r for r in report["trials"]}
        self.assertEqual(trials["C03"]["failed_evidence"], ["stale_clip"])
        self.assertEqual(trials["C08"]["failed_evidence"], ["late_clip"])
        self.assertEqual(report["groups"]["balanced"]["n"], 8)
        self.assertEqual(report["groups"]["boundary"]["metrics"]["F"]["n"], 0)
        self.assertTrue(report["pairing"]["matched_clips"])
        self.assertEqual([p["same_decision"] for p in report["pairing"]["delay_pairs"]],
                         [True, False, "NA", False])

    def test_absent_interface_and_broken_pairing(self):
        self.fill()
        self.no_signing_interface(*self.ledger)
        self.ledger["C03"]["video_sha256"] = self.source("extra clip")
        report = self.report()
        self.assertFalse(report["pairing"]["matched_clips"])
        self.assertFalse(report["pairing"]["delay_pairs"][0]["same_clip"])
        metrics = report["groups"]["all"]["metrics"]
        self.assertEqual(metrics["Y"]["d"], 10)
        for name in ("missed", "sign_coverage", "unsupported_per_sign"):
            self.assertEqual(metrics[name], {"n": 0, "d": 0, "rate": "NA"})

    def test_missing_uncertain_short_and_wrong_proof(self):
        self.fill()
        self.ledger["C01"].update(proof_start_ms="NA", proof_end_ms="NA", proof_received_ms="NA")
        self.ledger["C02"].update(proof_received_ms="NA")
        self.ledger["C03"].update(proof_received_ms="U")
        self.ledger["C04"].update(proof_start_ms="1001")
        self.ledger["C05"].update(selected_id="A")
        self.ledger["C06"].update(proof_received_ms="3199")
        self.ledger["C07"].update(last_change_ms="1000")
        self.assertEqual(self.report()["groups"]["all"]["unknown"]["E"], 1)
        trials = {r["slot"]: r for r in self.report("--clock-error-ms", "1")["trials"]}
        for i, reason in enumerate(("missing_clip", "undelivered_clip", "proof_received_ms",
                                    "short_clip", "selected_id", "clock_late_clip", "clock_stale_clip"), 1):
            r = trials[f"C{i:02}"]
            self.assertEqual(r["E_raw"], "1")
            self.assertEqual(r["E"], "U" if i in (3, 6, 7) else "0")
            self.assertIn(reason, r["failed_evidence"] + r["unresolved_evidence"])

    def test_preserve_adjudication_and_unknown(self):
        self.fill()
        trial = self.ledger["C01"]["trial"]
        for role in ("R2", "R3"):
            path = self.session / (role + ".csv")
            sheet = load(path)
            row = next(r for r in sheet if r["trial"] == trial)
            row.update(goal_G="1", extra_Q="U", stable_S="1", final_F="U", evidence_E="1")
            save(path, sheet)
            if role == "R2":
                self.cli("audit", self.session, error="R3 needed")
        dest = self.root / "review"
        self.cli("audit", self.session, "--out", dest)
        rows = load(dest / "record.csv")
        self.assertEqual([r["final_F"] for r in rows if r["trial"] == trial], ["1", "U", "U"])
        group = json.loads(self.cli("audit", dest / "record.csv"))["groups"]["all"]
        self.assertEqual(group["initial_physical_agreement"], 9)
        self.assertEqual(group["unknown"]["F"], 1)
        self.assertEqual(group["all_U_as_0"]["F"]["n"], 3)
        self.assertEqual(group["all_U_as_1"]["F"]["n"], 4)

    def test_invalid_records(self):
        self.fill()
        dest = self.root / "checked"
        self.cli("audit", self.session, "--out", dest)
        merged = dest / "record.csv"
        original = sorted(load(merged), key=lambda r: r["slot"])
        for key, value, reason in (
            ("receipt_key", original[2]["receipt_key"], "Duplicate receipt key"),
            ("video_sha256", "bad", "video_sha256"), ("proof_end_ms", "1000", "empty clip"),
            ("decision_ms", "9700", "outside window"), ("decision", "TIMEOUT", "deadline"),
            ("receive_ms", "201", "delay"), ("proof_received_ms", "1500", "before capture"),
            ("coord_K", "1", "waived"), ("goal_G", "NA", "invalid goal_G"),
            ("goal_G", "0", "inconsistent final_F"), ("evidence_E", "", "missing"),
        ):
            with self.subTest(key=key, value=value):
                rows = [dict(r) for r in original]
                for row in rows[:2]:
                    row[key] = value
                save(merged, rows)
                self.cli("audit", merged, error=reason)
        save(merged, [*original, original[0]])
        self.cli("audit", merged, error="duplicate or invalid grader")
        original[1]["claim"] = "failed"
        save(merged, original)
        self.cli("audit", merged, error="ledger differs")
