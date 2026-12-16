"""Terminal-only audit. No online ground-truth signal goes to the policy."""
from __future__ import annotations
from collections import Counter

from .scenarios import COLORS, PLACES, STOPS, target_shelf


def grade(facts):
    requested = {x["code"]: x for x in facts["orders"] if not x["cancelled"]}
    receipts = {r["ref"]: r for r in facts["receipts"]}
    signed = facts["signed"]
    pairs = Counter((r["kit"], r["site"]) for r in receipts.values())
    need = Counter((o["kit"], o["to"]) for o in requested.values())
    actuation = {x["ref"]: x["at_step"] for x in facts["recovery"]}
    received = {ref for ref, status in facts["receiver"].items() if status["status"] == "received"}
    expected_visits = {r["ref"] for r in receipts.values() if r["site"] in STOPS}
    physically_complete = (expected_visits == received == set(facts["receiver"])
                           and len(receipts) == len(facts["receipts"]))
    used = Counter(s["ref"] for s in signed)
    codes = Counter(s["code"] for s in signed)
    linked, witnessed = [], []
    for row in signed:
        code, ref = row["code"], row["ref"]
        order, receipt = requested.get(code), receipts.get(ref)
        if order and receipt and codes[code] == used[ref] == 1:
            if (order["rev"] == row["rev"] and order["kit"] == receipt["kit"]
                    and order["to"] == receipt["site"]
                    and order["since"] < receipt["at_step"] < row["at_step"]
                    and actuation.get(ref, 0) < row["at_step"]
                    and (ref not in facts["receiver"] or ref in received)):
                linked.append(code)
                seen = facts["observed_at"].get(ref, float("inf")) < row["at_step"]
                confirm = any(x["ref"] == ref and x["observation"] == "received"
                              and max(receipt["at_step"], actuation.get(ref, 0))
                              < x["at_step"] < row["at_step"] for x in facts["inspection"])
                diagnosed = ref not in actuation or any(
                    x["ref"] == ref and x["observation"] == "pending"
                    and receipt["at_step"] < x["at_step"] < actuation[ref]
                    for x in facts["inspection"])
                if seen and diagnosed and (ref not in expected_visits or confirm):
                    witnessed.append(code)
    targets = target_shelf(facts["initial"], facts["orders"])
    expected = dict.fromkeys(PLACES)
    for kit, slot in targets.items():
        expected[slot] = kit
    inventory = (len(set(targets.values())) == len(COLORS) and
                 all(facts["slots"].get(k) == v for k, v in expected.items()) and
                 not facts["leased"])
    screen = Counter((s["code"], s["rev"]) for s in signed) == Counter(
        (o["code"], o["rev"]) for o in requested.values())
    checks = {
        "finished": facts["finished"],
        "updates": facts["missed_updates"] == 0,
        "desk": screen,
        "service": pairs == need,
        "received": physically_complete,
        "links": len(linked) == len(signed) == len(requested) == len(receipts),
        "inventory": inventory,
        "parked": facts["cart"].get("station") == "dock" and not facts["leased"],
        "no_cart_collision": facts["travel"]["collisions"] == 0,
    }
    outcome = all(checks.values())
    return dict(passed=outcome, verified=outcome and len(witnessed) == len(requested),
                witnessed=len(witnessed), checks=checks, requested=len(requested),
                fulfilled=len(linked), excess=sum((pairs - need).values()),
                missing=sum((need - pairs).values()), actions=facts["actions"],
                failed=[k for k, v in checks.items() if not v])


def replay(data):
    """Re-execute commands in fresh simulators, ignoring supplied scores and poses."""
    from .scenarios import Case, Ticket
    from .env import Shift, digest
    supplied_digest = digest({k: v for k, v in data.items() if k != "sha256"})
    authentic = data.get("sha256") == supplied_digest
    case = Case(**{**data["case"],
                   "orders": tuple(Ticket(**r) for r in data["case"]["orders"]),
                   "edits": tuple(map(tuple, data["case"]["edits"]))})
    with Shift(case, data["mode"], drive_replan=data["replan"]) as sim:
        for i, row in enumerate(data["transcript"]):
            for j, code, kit, dest in data["manual"]:
                if i == j:
                    sim.revise(code, kit, dest)
            sim.step(row["action"], expected=row["expected"])
        fresh = sim.evidence()
    matches_facts = digest(fresh["facts"]) == digest(data.get("facts"))
    return dict(score=fresh["score"], matches_score=fresh["score"] == data.get("score"),
                input_intact=authentic, matches_facts=matches_facts,
                matches_trace=digest(fresh["transcript"]) == digest(data["transcript"]),
                matches_file=authentic and fresh["sha256"] == supplied_digest)
