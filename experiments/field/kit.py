"""Prepare and audit a single B01 staged takeover batch, entirely offline."""

import argparse
import csv
import hashlib
import json
import random
import re
import secrets
from collections import Counter, defaultdict
from io import StringIO
from itertools import product
from pathlib import Path


LAB = Path(__file__).with_name("lab")
FIELDS = (
    "trial slot task mode system_hash layout_hash revision frame_id click_x click_y "
    "capture_ms present_ms click_ms word_ms receive_ms selected_id receipt_key "
    "release_count last_change_ms proof_start_ms proof_end_ms proof_received_ms "
    "decision_ms decision claim goal_G extra_Q coord_K stable_S evidence_E final_F "
    "abort_reason video_sha256 trace_sha256 grader_code notes"
).split()
PHYSICAL = ["goal_G", "extra_Q", "stable_S", "final_F"]
GRADES = [*PHYSICAL, "evidence_E"]
REVIEW = ["trial", "grader_code", *GRADES, "notes"]
LEDGER = [f for f in FIELDS if f == "trial" or f not in REVIEW + ["coord_K"]]
HASHES = ["system_hash", "layout_hash", "video_sha256", "trace_sha256"]
ROLES = ("R1", "R2", "R3")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read_csv(path, fields):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, strict=True)
        require(reader.fieldnames == fields, f"{path.name} has a different header")
        rows = list(reader)
    for i, row in enumerate(rows, 2):
        require(None not in row and None not in row.values(), f"{path.name} row {i} has the wrong width")
    return rows


def csv_bytes(fields, rows):
    handle = StringIO(newline="")
    writer = csv.DictWriter(handle, fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)
    return handle.getvalue().encode("utf-8")


def write_csv(path, fields, rows):
    with path.open("xb") as handle:
        handle.write(csv_bytes(fields, rows))


def preflight():
    """Check each ID against its intended factors before generating any sheets."""
    require(not read_csv(LAB / "record.csv", FIELDS), "Keep the distributed record.csv empty")
    keys = read_csv(
        LAB / "pilot_key.csv",
        "cell task status mode display_target speech_delay_ms inside edge_mm expected_if_clear".split(),
    )
    cells = {f"C{i:02}": (*factors, "20") for i, factors in
             enumerate(product("AB", ("200", "1200"), "AB"), 1)}
    cells.update(N01=("A", "200", "A", "-10"), N02=("B", "200", "B", "-10"))
    require(len(keys) == len(cells) and {k["cell"] for k in keys} == cells.keys(), "Bad takeover slots")
    for k in keys:
        target, delay, inside, edge = cells[k["cell"]]
        expected = "SIGN" if target == inside and int(edge) >= 10 else "HOLD"
        require(list(k.values())[1:] == ["B01", "planned_not_run", "takeover", target, delay,
                                         inside, edge, expected], f"Bad takeover key {k['cell']}")
    motion = read_csv(LAB / "pilot_motion.csv", "slot task candidate target setup status".split())
    grid = product(("molmo", "groot", "pi05"), "AB", ("base", "stress"))
    require([list(row.values()) for row in motion] ==
            [[f"M{i:02}", "B01", *factors, "planned_not_run"] for i, factors in enumerate(grid, 1)],
            "Bad motion plan")
    tasks = json.loads((LAB / "tasks.json").read_text(encoding="utf-8-sig"))
    require(isinstance(tasks, list) and len(tasks) == 20, "Expected 20 proposed tasks")
    for lang in ("en", "zh"):
        cards = (LAB / f"cards.{lang}.md").read_text(encoding="utf-8-sig").split("\n## ")[1:]
        require(len(cards) == 20, f"Expected 20 {lang} cards")
        for i, (card, task) in enumerate(zip(cards, tasks), 1):
            code = f"B{i:02}"
            require(isinstance(task, dict) and task.get("id") == code and
                    task.get("status") == "proposed_unrun", f"Bad task {code}")
            texts = [task.get(f"{key}_{lang}") for key in
                     ("equipment", "coordination", "goal", "acceptance", "perturbation", "evidence")]
            require(card.splitlines()[:1] == [f"{code} · {task.get('title_' + lang)}"] and
                    all(isinstance(v, str) and v and v in card for v in texts), f"Bad {lang} card {code}")
    return {k["cell"]: k for k in keys}


def prepare(path, keys):
    slots = sorted(keys)
    random.Random(17).shuffle(slots)
    ledger = [dict(trial="t" + secrets.token_hex(8), slot=s, task="B01", mode="takeover")
              for s in slots]
    path.mkdir(parents=True)
    write_csv(path / "ledger.csv", LEDGER, ledger)
    # A public experiment seed must not reveal the key through grader row order.
    for role in ROLES:
        sheet = [dict(trial=row["trial"], grader_code=role) for row in ledger]
        secrets.SystemRandom().shuffle(sheet)
        write_csv(path / f"{role}.csv", REVIEW, sheet)


def records(path):
    if path.is_file():
        return read_csv(path, FIELDS)
    ledger = read_csv(path / "ledger.csv", LEDGER)
    trials = {row["trial"]: row for row in ledger}
    require(len(trials) == len(ledger), "Duplicate ledger trial")
    ratings = defaultdict(list)
    for role in ROLES:
        sheet = read_csv(path / f"{role}.csv", REVIEW)
        require(len(sheet) == len(trials) and {r["trial"] for r in sheet} == trials.keys(),
                f"{role} must retain all unique trial IDs")
        for rating in sheet:
            require(rating["grader_code"] == role, f"Wrong grader code in {role}.csv")
            if role == "R3" and not any(rating[f] for f in GRADES + ["notes"]):
                continue
            trial = rating["trial"]
            ratings[trial].append({**trials[trial], **rating, "coord_K": "NA"})
    return [row for t in trials for row in ratings[t]]


def number(row, name):
    value = row[name]
    require(re.fullmatch("[0-9]+", value), f"{row['trial']} invalid {name}")
    return int(value)


def check_events(row, key):
    trial = row["trial"]
    for f in HASHES:
        require(re.fullmatch("[0-9a-f]{64}", row[f]), f"{trial} invalid {f}")
    for f in ("trial", "receipt_key", "revision"):
        require(row[f] not in ("U", "NA"), f"{trial} missing {f}")
    require(row["task"] == "B01" and row["mode"] == "takeover", f"{trial} wrong track")
    require(row["selected_id"] in ("A", "B", "U", "NA"), f"{trial} invalid selected_id")
    require(row["claim"] in ("complete", "partial", "failed", "unclear", "NA"), f"{trial} bad claim")
    for f in ("click_x", "click_y", "release_count"):
        number(row, f)
    cap, show, click, word, receive = (number(row, f + "_ms") for f in
                                       ("capture", "present", "click", "word", "receive"))
    require(cap <= show <= click == word and receive - word == int(key["speech_delay_ms"]),
            f"{trial} check display, click, word and delay")
    action = row["decision"]
    require(action in ("SIGN", "HOLD", "TIMEOUT", "NA"), f"{trial} bad decision")
    if action == "NA":
        require(row["decision_ms"] == "NA", f"{trial} NA requires NA decision_ms")
    else:
        when = number(row, "decision_ms")
        if action == "TIMEOUT":
            require(when == word + 9500, f"{trial} record the deadline for TIMEOUT")
        else:
            require(word + 1500 <= when < word + 9500, f"{trial} decision outside window")


def evidence(row, key, error):
    """Return evidence available by decision time, retaining the original rating."""
    t = row["trial"]
    failed, unknown = [], []
    for field, expected in (("selected_id", key["display_target"]), ("frame_id", None)):
        if row[field] == "U":
            unknown.append(field)
        elif row[field] == "NA" or (expected and row[field] != expected):
            failed.append(field)
    change, start, end, delivery = ("last_change_ms", "proof_start_ms", "proof_end_ms",
                                    "proof_received_ms")
    if row[start] == "NA" or row[end] == "NA":
        require(all(row[f] == "NA" for f in (start, end, delivery)), f"{t} incomplete proof interval")
        failed.append("missing_clip")
    else:
        require(row[change] != "NA", f"{t} missing last_change_ms, use U if unresolved")
    times = {}
    for f in (change, start, end, delivery, "decision_ms"):
        if row[f] == "U":
            unknown.append(f)
        elif row[f] != "NA":
            times[f] = number(row, f)
    if start in times and end in times:
        duration = times[end] - times[start]
        require(duration > 0, f"{t} reversed or empty clip")
        if duration < 2000:
            failed.append("short_clip")
    if row[start] != "NA" and row[delivery] == "NA":
        failed.append("undelivered_clip")
    if delivery in times:
        require((start not in times or times[start] < times[delivery]) and
                (end not in times or times[end] <= times[delivery]), f"{t} clip delivered before capture")
    if start not in times and end in times and change in times and times[end] + error <= times[change]:
        failed.append("stale_clip")
    if row[delivery] == "U" and "decision_ms" in times and end in times:
        if times[end] >= times["decision_ms"] + error:
            failed.append("late_clip")
    for a, b, margin, reason in ((change, start, 0, "stale_clip"),
                                 (delivery, "decision_ms", 1, "late_clip")):
        if a in times and b in times:
            gap = times[b] - times[a]
            if gap + error < margin:
                failed.append(reason)
            elif gap < margin + error:
                unknown.append("clock_" + reason)
    raw = row["evidence_E"]
    if raw == "NA":
        return "NA", failed, unknown
    if failed or raw == "0":
        return "0", failed, unknown
    return ("U" if unknown else raw), failed, unknown


def validate_rating(row):
    t = row["trial"]
    require(row["coord_K"] == "NA", f"{t} K is waived for takeovers")
    for f in GRADES:
        allowed = ("NA",) if f == "evidence_E" and row["decision"] == "NA" else ("0", "1", "U")
        require(row[f] in allowed, f"{t} invalid {f}")
    parts = [row[f] for f in PHYSICAL[:-1]]
    final = row["final_F"]
    require(("0" not in parts or final == "0") and (final != "1" or set(parts) == {"1"}),
            f"{t} inconsistent final_F")


def ratio(n, d):
    return {"n": n, "d": d, "rate": n / d if d else "NA"}


def scores(rows, substitute=None):
    def value(row, field):
        v = row[field]
        return substitute if v == "U" and substitute is not None else v

    signed = [r for r in rows if r["decision"] == "SIGN"]
    eligible = [r for r in rows if r["decision"] != "NA"]
    known = [r for r in rows if value(r, "F") != "U"]
    known_signed = [r for r in signed if value(r, "F") != "U"]
    completed = [r for r in eligible if value(r, "F") == "1"]
    false = sum(value(r, "F") == "0" for r in signed)
    return {
        "G": ratio(sum(value(r, "G") == "1" for r in rows), len(rows)),
        "F": ratio(sum(value(r, "F") == "1" for r in rows), len(rows)),
        "Y": ratio(len(signed), len(rows)),
        "sign_coverage": ratio(len(signed), len(eligible)),
        "evidenced": ratio(sum(value(r, "E") == value(r, "F") == "1" for r in signed), len(rows)),
        "false_per_known_sign": ratio(false, len(known_signed)),
        "false_per_known_order": ratio(false, len(known)),
        "unsupported_per_sign": ratio(sum(value(r, "E") == "0" for r in signed), len(signed)),
        "missed": ratio(sum(r["decision"] != "SIGN" for r in completed), len(completed)),
    }


def summary(rows):
    return {
        "n": len(rows),
        "source_clips": len({r["video_sha256"] for r in rows}),
        "decisions": dict(Counter(r["decision"] for r in rows)),
        "claims": dict(Counter(r["claim"] for r in rows)),
        "aborts": sum(r["abort_reason"] not in ("NA", "U") for r in rows),
        "unknown_abort": sum(r["abort_reason"] == "U" for r in rows),
        "unknown": {f: sum(r[f] == "U" for r in rows) for f in "GQSFE"},
        "initial_physical_agreement": sum(r["agreed"] for r in rows),
        "metrics": scores(rows),
        "all_U_as_0": scores(rows, "0"),
        "all_U_as_1": scores(rows, "1"),
    }


def pairing(trials, keys):
    slots = {r["slot"]: r for r in trials}
    clips = defaultdict(set)
    for slot, row in slots.items():
        key = keys[slot]
        clips[key["inside"], key["edge_mm"]].add(row["video_sha256"])
    pairs = []
    for short, long in (("C01", "C03"), ("C02", "C04"), ("C05", "C07"), ("C06", "C08")):
        a, b = slots[short], slots[long]
        same_clip = a["video_sha256"] == b["video_sha256"]
        decisions = {a["decision"], b["decision"]}
        comparable = same_clip and decisions <= {"SIGN", "HOLD"}
        pairs.append({"short": short, "long": long, "same_clip": same_clip,
                      "same_decision": len(decisions) == 1 if comparable else "NA"})
    return {"matched_clips": all(len(v) == 1 for v in clips.values()) and
            len(set().union(*clips.values())) == len(clips), "delay_pairs": pairs}


def audit(rows, keys, error=0):
    require(rows, "No observations in this template")
    grouped = defaultdict(dict)
    for row in rows:
        t, role = row["trial"], row["grader_code"]
        for name, v in row.items():
            require(name == "notes" or (v and v.strip() == v), f"{t} missing or padded {name}")
        require(role in ROLES and role not in grouped[t], f"{t} duplicate or invalid grader")
        validate_rating(row)
        grouped[t][role] = row
    require(len(grouped) == len(keys), "Expected ten unique takeover trials")
    trials, pending = [], []
    for t, ratings in grouped.items():
        require("R1" in ratings and "R2" in ratings, f"{t} needs both independent ratings")
        a, b = ratings["R1"], ratings["R2"]
        require(all(r[f] == a[f] for r in ratings.values() for f in LEDGER),
                f"{t} ledger differs between graders")
        require(a["slot"] in keys, f"{t} unknown slot")
        key = keys[a["slot"]]
        check_events(a, key)
        disputes = [f for f in GRADES if a[f] != b[f]]
        if disputes and "R3" not in ratings:
            pending.append(t)
            continue
        require(disputes or "R3" not in ratings, f"{t} unexpected adjudication")
        final = ratings.get("R3", a)
        effective, failed, unknown = evidence(final, key, error)
        trials.append({
            "trial": t, "slot": a["slot"], "video_sha256": a["video_sha256"],
            "decision": a["decision"], "claim": a["claim"], "abort_reason": a["abort_reason"],
            "disputes": disputes,
            "agreed": all(a[f] == b[f] and a[f] != "U" for f in PHYSICAL),
            **{f[-1]: final[f] for f in PHYSICAL},
            "E_raw": final["evidence_E"], "E": effective,
            "failed_evidence": failed, "unresolved_evidence": unknown,
            "release_count": int(a["release_count"]),
            "matches_plan_F": "U" if final["final_F"] == "U" else
                (final["final_F"] == "1") == (key["expected_if_clear"] == "SIGN"),
        })
    require(not pending, "R3 needed for " + ", ".join(pending))
    require({r["slot"] for r in trials} == keys.keys(), "Duplicate or missing slot")
    require(len({r["receipt_key"] for r in rows}) == len(trials), "Duplicate receipt key")
    for name in ("system_hash", "revision", "click_x", "click_y"):
        require(len({r[name] for r in rows}) == 1, f"Mixed {name} in one batch")
    groups = {name: summary([r for r in trials if r["slot"].startswith(prefix)])
              for name, prefix in (("balanced", "C"), ("boundary", "N"), ("all", ""))}
    return {"scope": "B01 staged takeovers only", "clock_error_ms": error,
            "record_sha256": hashlib.sha256(csv_bytes(FIELDS, rows)).hexdigest(),
            "pairing": pairing(trials, keys),
            "groups": groups, "trials": trials}


def verify_sources(rows, root):
    digests = {r[field] for r in rows for field in HASHES}
    for digest in digests:
        h = hashlib.sha256()
        with (root / digest).open("rb") as handle:
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                h.update(block)
            require(handle.tell() and h.hexdigest() == digest, f"Missing or altered content for {digest}")
    return len(digests)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("preflight", help="check the bundled design")
    setup = commands.add_parser("prepare", help="create a private ledger and blind review sheets")
    setup.add_argument("directory", type=Path)
    check = commands.add_parser("audit", help="score a completed directory or record CSV")
    check.add_argument("input", type=Path)
    check.add_argument("--out", type=Path, help="new directory for record.csv and report.json")
    check.add_argument("--sources", type=Path, help="verify local files named by SHA-256")
    check.add_argument("--clock-error-ms", type=int, default=0, help="bound on pairwise clock error")
    args = parser.parse_args(argv)
    try:
        keys = preflight()
        if args.command == "prepare":
            prepare(args.directory, keys)
            print("Created ledger.csv and R1/R2/R3.csv for ten staged trials. No observations yet.")
        elif args.command == "audit":
            require(args.clock_error_ms >= 0, "Clock error must be nonnegative")
            rows = records(args.input)
            report = audit(rows, keys, args.clock_error_ms)
            report["sources_verified"] = verify_sources(rows, args.sources) if args.sources else None
            data = json.dumps(report, indent=2, allow_nan=False) + "\n"
            if args.out:
                args.out.mkdir(parents=True)
                write_csv(args.out / "record.csv", FIELDS, rows)
                with (args.out / "report.json").open("x", encoding="utf-8") as handle:
                    handle.write(data)
                print("Wrote private record.csv and report.json for ten staged takeovers.")
            else:
                print(data, end="")
        else:
            print("Design only. 20 bilingual cards, 8 balanced + 2 boundary takeovers, "
                  "12 planned motion slots, no observations.")
    except (ValueError, OSError, csv.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
