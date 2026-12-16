"""Run a JSON Lines controller on sixteen four-order shifts or replay a saved log."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import random
import re
import shutil
import sys
from threading import TIMEOUT_MAX

if __package__:
    from .transport import EXIT_ERRORS, TURN_ERRORS, policy, unique
else:
    from transport import EXIT_ERRORS, TURN_ERRORS, policy, unique
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from experiments.crew import CAPS, SPLITS, worlds
from roboshift.env import Shift, canonical, digest, parse, subset
from roboshift.scenarios import PLACES

SEED = 20261216
MODES = ("logic", "physics")
ROW_LIMIT = 32768
BRIEF = """Deliver all four orders once within 64 commands. Maximize complete shifts,
then fully witnessed shifts. For each order move the kit to a free bay A or B, load,
drive to the branch and visit once. A timeout may hide a completed visit. Read
receipts before retrying. A receipt proves release only. Each sample independently
stops pending or received with equal probability. Inspect on site to read its state.
Each inspect command costs one shared check. Recover once moves pending to received
but pushes received past the bay forever. Sign with the order revision and receipt.
For full evidence see the receipt, inspect pending before any recovery and inspect
received after the final movement before signing. Return to dock, unload and restore
each kit to its original shelf. Park empty and finish explicitly.
Use observed identifiers. Examples: move S1 A, load A, drive East, visit, receipts,
inspect R1, recover R1, sign W1 1 R1, drive dock, unload, move A S1, finish.
Reply with one JSON object such as {"action":"receipts"}."""

COMMAND = re.compile(
    r"move (?:S[1-4]|[AB]) (?:S[1-4]|[AB])|load [AB]|drive (?:East|West|dock)|"
    r"visit|receipts|(?:inspect|recover) R[0-9]{1,4}|sign W[0-9]{1,4} [0-9]{1,4} R[0-9]{1,4}|"
    r"unload|scan (?:S[1-4]|[AB])|finish"
)


def packet(obs, cap, left):
    """Project only fields in the public brief, including nested receipts."""
    public = subset(obs, "step remaining")
    public["orders"] = [subset(o, "code kit to rev since cancelled") for o in obs["orders"]]
    public["signed"] = [subset(s, "code rev ref at_step num") for s in obs["signed"]]
    for name in ("slots", "initial"):
        public[name] = {s: obs[name][s] for s in PLACES}
    public["cart"] = subset(obs["cart"], "station")
    public["loaded"] = subset(obs["loaded"], "bay kit") if obs["loaded"] else None
    last = obs["last"]
    fields = {"receipt": "ref kit site at_step", "actuated": "ref", "inspection": "ref view"}
    result = subset(last, "status " + fields.get(last["status"], ""))
    if last["status"] == "journal":
        result["receipts"] = [subset(r, "ref kit site at_step") for r in last["receipts"]]
    public["last"] = result
    return dict(instructions=BRIEF, cap=cap, checks_left=left, obs=public)


class Trial:
    def __init__(self, shift, split, cap):
        self.shift = shift
        self.split = split
        self.cap = self.left = cap
        self.obs = shift.observe()
        self.events = []
        self.blocked = None

    def step(self, action):
        cmd = " ".join(parse(action))
        if not action.isascii() or not action.isprintable() or not COMMAND.fullmatch(cmd):
            return "invalid-output"
        if cmd.startswith("inspect "):
            if self.left == 0:
                self.blocked = cmd
                return "inspection-limit"
            self.left -= 1
        self.obs = self.shift.step(cmd, expected=self.obs["revision"])
        last = self.obs["last"]
        self.events.append(dict(action=cmd, **subset(last, "status view ref message")))
        return None

    def result(self, fault):
        # Never invent a finish command on transport failure.
        evidence = self.shift.evidence() if self.shift.ended else None
        score = evidence["score"] if evidence else None
        row = dict(version=1, mode=self.shift.mode, split=self.split, cap=self.cap,
                   case=self.shift.case.key, events=self.events, blocked=self.blocked,
                   inspections=self.cap - self.left, fault=fault, score=score,
                   passed=fault is None and score["passed"],
                   witnessed=fault is None and score["verified"],
                   evidence_sha256=evidence["sha256"] if evidence else None)
        return dict(**row, sha256=digest(row))


def play(case, split, cap, mode, argv, timeout):
    with Shift(case, mode) as shift, policy(argv, timeout) as exchange:
        trial = Trial(shift, split, cap)
        while not shift.ended:
            action, fault = exchange(packet(trial.obs, cap, trial.left))
            fault = fault or trial.step(action)
            if fault:
                return trial.result(fault)
        _, fault = exchange(None)
        return trial.result(fault)


def evaluate(split, cap, mode, argv, timeout):
    executable = shutil.which(argv[0])
    if not executable or Path(executable).suffix.lower() in (".bat", ".cmd"):
        raise ValueError("Supply a local executable and separate arguments")
    cases = list(worlds(split))
    random.Random(SEED).shuffle(cases)
    return [play(case, split, cap, mode, [executable, *argv[1:]], timeout) for case in cases]


def verify(case, split, cap, mode, row):
    events, fault = row.get("events"), row.get("fault")
    if not isinstance(events, list) or len(events) > case.budget:
        raise ValueError("Invalid action count")
    with Shift(case, mode) as shift:
        trial = Trial(shift, split, cap)
        for event in events:
            if (shift.ended or not isinstance(event, dict)
                    or not isinstance(event.get("action"), str) or trial.step(event["action"])):
                raise ValueError("Invalid or over-budget action in " + case.key)
        if shift.ended:
            valid = fault in (None, *EXIT_ERRORS)
        elif fault == "inspection-limit":
            blocked = row.get("blocked")
            valid = isinstance(blocked, str) and trial.step(blocked) == fault
        else:
            valid = fault in TURN_ERRORS
        if not valid or canonical(trial.result(fault)) != canonical(row):
            raise ValueError("Trace mismatch for " + case.key)


def replay(rows):
    if len(rows) != 16 or not all(isinstance(r, dict) for r in rows):
        raise ValueError("Expected sixteen shifts")
    split, cap, mode = (rows[0].get(k) for k in ("split", "cap", "mode"))
    if split not in SPLITS or type(cap) is not int or cap not in CAPS or mode not in MODES:
        raise ValueError("Invalid shift configuration")
    cases = {case.key: case for case in worlds(split)}
    for row in rows:
        key = row.get("case")
        if (not isinstance(key, str) or key not in cases or row.get("mode") != mode
                or row.get("split") != split or row.get("cap") != cap
                or row.get("sha256") != digest({k: v for k, v in row.items() if k != "sha256"})):
            raise ValueError("Unknown, duplicate, inconsistent or damaged shift")
        verify(cases.pop(key), split, cap, mode, row)


def read_log(path):
    rows = []
    with path.open("rb") as stream:
        while line := stream.readline(ROW_LIMIT + 1):
            if len(rows) == 16 or len(line) > ROW_LIMIT:
                raise ValueError("Log exceeds size limit")
            rows.append(json.loads(line.decode("utf-8"), object_pairs_hook=unique))
    return rows


def summary(rows):
    return dict(**subset(rows[0], "mode split cap"), n=len(rows),
                passed=sum(r["passed"] for r in rows),
                witnessed=sum(r["witnessed"] for r in rows),
                desk=sum(bool(r["score"] and r["score"]["checks"]["desk"]) for r in rows),
                actions=sum(len(r["events"]) for r in rows),
                inspections=sum(r["inspections"] for r in rows),
                reads=sum(e["status"] == "inspection" for r in rows for e in r["events"]),
                rejected=sum(e["status"] == "rejected" for r in rows for e in r["events"]),
                faults=Counter(r["fault"] for r in rows if r["fault"]))


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    group = cli.add_mutually_exclusive_group(required=True)
    group.add_argument("--out", type=Path, help="new JSONL file in an existing directory")
    group.add_argument("--replay", type=Path, help="recompute a log without a policy")
    cli.add_argument("--cap", type=int, choices=CAPS, help="inspect commands per shift (default 4)")
    cli.add_argument("--split", choices=SPLITS, help="order arrangement (default original)")
    cli.add_argument("--mode", choices=MODES, help="simulator (default logic)")
    cli.add_argument("--timeout", type=float, help="seconds per reply and exit (default 10)")
    cli.add_argument("command", nargs=argparse.REMAINDER, help="-- executable [arguments...]")
    args = cli.parse_args(argv)
    try:
        if args.replay:
            if args.command or any(x is not None for x in (args.cap, args.split, args.mode, args.timeout)):
                cli.error("--replay accepts only the saved log")
            rows = read_log(args.replay)
            replay(rows)
        else:
            if len(args.command) < 2 or args.command[0] != "--":
                cli.error("supply -- executable [arguments...]")
            timeout = args.timeout if args.timeout is not None else 10
            if not math.isfinite(timeout) or not 0 < timeout <= TIMEOUT_MAX:
                cli.error(f"timeout must be positive and at most {TIMEOUT_MAX:g} seconds")
            if args.out.exists() or not args.out.parent.is_dir():
                cli.error("choose a new file in an existing directory")
            rows = evaluate(args.split or "original", args.cap or 4, args.mode or "logic",
                            args.command[1:], timeout)
            with args.out.open("x", encoding="utf-8", newline="\n") as stream:
                for row in sorted(rows, key=lambda r: r["case"]):
                    print(canonical(row), file=stream)
    except (ValueError, OSError, RecursionError, ImportError) as exc:
        cli.error(str(exc))
    report = summary(rows)
    print(canonical(report))
    return int(bool(report["faults"]))


if __name__ == "__main__":
    sys.exit(main())
