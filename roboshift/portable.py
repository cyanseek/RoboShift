"""An opt-in, bounded comparison for replays across different math libraries."""
from __future__ import annotations

import json
import math

from .env import Shift, canonical, digest
from .scenarios import Case, Ticket

# One arm control tick is 20 ms. No tolerance for contact or receiver outcomes.
SECONDS = 0.020000001
ROUND_OFF = 1e-10


def tolerance(path):
    if path == ("facts", "arm_s") or (
        len(path) == 5 and path[:2] == ("transcript", "*")
        and path[2] in ("before", "after") and path[3:] == ("last", "sim_seconds")
    ):
        return SECONDS
    if path[:2] == ("facts", "cart") and (
        path[2:] in (("speed_mps",), ("odometry_error_m",), ("yaw_rate_rad_s",), ("pose", "*"))
        or (len(path) == 4 and path[2] == "station_error_m")
    ):
        return ROUND_OFF
    return 0


def compare(record, fresh):
    """Compare canonical JSON values. Never silently relax a result or a command."""
    fresh = json.loads(canonical(fresh))  # traces can contain Python tuples
    tolerated, mismatches = set(), set()

    def visit(a, b, path):
        if type(a) is not type(b):
            mismatches.add(".".join(path))
        elif isinstance(a, dict) and a.keys() == b.keys():
            for key in a:
                if path or key != "sha256":
                    visit(a[key], b[key], (*path, key))
        elif isinstance(a, list) and len(a) == len(b):
            for x, y in zip(a, b):
                visit(x, y, (*path, "*"))
        elif a != b:
            limit = tolerance(path)
            if limit and type(a) is float and math.isclose(a, b, rel_tol=0, abs_tol=limit):
                tolerated.add(".".join(path))
            else:
                mismatches.add(".".join(path) or "document")

    visit(record, fresh, ())
    valid = record.get("sha256") == digest({k: v for k, v in record.items() if k != "sha256"})
    return dict(input_intact=valid, score=fresh["score"],
                matches_score=digest(fresh["score"]) == digest(record.get("score")),
                matches_facts=digest(fresh["facts"]) == digest(record.get("facts")),
                matches_trace=digest(fresh["transcript"]) == digest(record["transcript"]),
                matches_file=valid and fresh["sha256"] == record["sha256"],
                matches_portable=valid and not mismatches,
                tolerated_fields=sorted(tolerated), other_differences=sorted(mismatches))


def replay_portable(record):
    # Rebuild from public actions, following the frozen v2 replay protocol.
    task = record["case"]
    case = Case(**{**task, "orders": tuple(Ticket(**o) for o in task["orders"]),
                   "edits": tuple(map(tuple, task["edits"]))})
    with Shift(case, record["mode"], drive_replan=record["replan"]) as sim:
        for step, row in enumerate(record["transcript"]):
            for when, code, kit, destination in record["manual"]:
                if step == when:
                    sim.revise(code, kit, destination)
            sim.step(row["action"], expected=row["expected"])
        return compare(record, sim.evidence())
