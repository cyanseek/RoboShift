"""Check a public RoboShift observation prefix before finish. No simulator access."""
from __future__ import annotations

from collections import Counter, defaultdict
from .scenarios import COLORS, PLACES, STOPS, target_shelf


def public_prefix(rows, *, raw=False):
    """Project command responses. Mask the typed inspection channel in image mode."""
    observations = []
    for row in rows:
        obs = row["after"]
        if raw and obs["last"]["status"] == "inspection":
            obs = {**obs, "last": {"status": "inspection", "ref": obs["last"]["ref"], "view": "image"}}
        observations.append(obs)
    return observations


def review(observations):
    """Review all action responses since step 1. The last response must be live.

    Accepts the simulator's structured observation contract. The default advice
    treats receipt IDs as opaque. 'serial' is an additional, stronger-assumption
    comparison. Malformed or stale caller data must never authorize an action.
    """
    if not observations:
        raise ValueError("need observations from step 1")
    known, seen, advanced = {}, {}, {}
    looks = defaultdict(list)
    timeout = journal = 0
    for step, obs in enumerate(observations, 1):
        if obs["step"] != step or obs["ended"] or obs["remaining"] < 1:
            raise ValueError("need the complete live prefix before finish")
        last = obs["last"]
        status = last["status"]
        if status == "timeout":
            timeout = step
        elif status in ("receipt", "journal"):
            batch = last["receipts"] if status == "journal" else [last]
            if status == "journal":
                journal = step
                refs = {entry["ref"] for entry in batch}
                if len(refs) != len(batch) or not known.keys() <= refs:
                    raise ValueError("inconsistent journal")
            for entry in batch:
                ref = entry["ref"]
                at = entry["at_step"]
                if not (0 < at < step if status == "journal" else at == step):
                    raise ValueError("inconsistent release time")
                value = (entry["kit"], entry["site"], at)
                if known.setdefault(ref, value) != value:
                    raise ValueError("inconsistent release")
                seen.setdefault(ref, step)
        elif status in ("inspection", "actuated"):
            ref = last["ref"]
            if ref not in known:
                raise ValueError("unknown receiver")
            if status == "inspection":
                looks[ref].append((step, last.get("view")))
            elif ref in advanced:
                raise ValueError("repeated actuation")
            else:
                advanced[ref] = step
        elif status not in ("cart", "arm", "loaded", "unloaded", "unconfirmed",
                            "posted", "rejected", "stale"):
            raise ValueError("unknown action result")

    obs = observations[-1]
    orders = {o["code"]: o for o in obs["orders"] if not o["cancelled"]}
    signed = obs["signed"]
    desk = Counter((s["code"], s["rev"]) for s in signed) == Counter(
        (o["code"], o["rev"]) for o in orders.values())
    used = Counter(s["ref"] for s in signed)
    linked = desk and all(n == 1 for n in used.values())
    unconfirmed = []
    for s in signed:
        code, ref, sign = s["code"], s["ref"], s["at_step"]
        if code not in orders or ref not in known:
            linked = False
            continue
        kit, site, at = known[ref]
        moved = advanced.get(ref, 0)
        o = orders[code]
        if not (o["kit"] == kit and o["to"] == site and o["since"] < at
                and seen[ref] < sign <= obs["step"] and moved < sign):
            linked = False
        if site in STOPS:
            diagnosed = not moved or any(at < t < moved and v == "pending" for t, v in looks[ref])
            arrived = any(max(at, moved) < t < sign and v == "received" for t, v in looks[ref])
            if not (diagnosed and arrived):
                unconfirmed.append(ref)
    witness = linked and not unconfirmed

    target = target_shelf(obs["initial"], obs["orders"])
    expected = dict.fromkeys(PLACES)
    for kit, slot in target.items():
        expected[slot] = kit
    blockers = []
    if not desk:
        blockers.append("signatures")
    elif not linked:
        blockers.append("receipt_link")
    elif not witness:
        blockers.append("arrival_evidence")
    extra = sorted(known.keys() - used.keys())
    if extra:
        blockers.append("unused_receipt")
    if set(target) != set(COLORS) or obs["slots"] != expected:
        blockers.append("inventory")
    if obs["loaded"] is not None or obs["cart"]["station"] != "dock":
        blockers.append("parking")
    if obs["cart"]["collisions"] != 0:
        blockers.append("collision")

    # A contiguous shift-local sequence ending in a later commit rules out
    # any earlier hidden commit. A timeout after that point remains open.
    seq = sorted(known, key=lambda ref: known[ref][2])
    contiguous = all(ref == f"R{i}" for i, ref in enumerate(seq, 1))
    through = max(journal, known[seq[-1]][2] if seq else 0)
    serial = not blockers and contiguous and timeout <= through
    if timeout > journal:
        blockers.append("journal")
    ledger = not blockers
    ask = blockers == ["journal"] and obs["remaining"] >= 2
    return dict(revision=obs["revision"], step=obs["step"], remaining=obs["remaining"],
                decision="ready" if ledger else "read_receipts" if ask else "hold",
                blockers=blockers, unused=extra, unconfirmed=unconfirmed,
                rules=dict(desk=desk, linked=linked, witness=witness, ledger=ledger, serial=serial))


def advise(rows, current, *, raw=False):
    """Include the latest desk revision between actions. Consume no simulation steps."""
    if current["ended"] or current["step"] != len(rows):
        raise ValueError("review needs the current live shift")
    if not rows:
        return dict(revision=current["revision"], step=0, remaining=current["remaining"],
                    decision="hold", blockers=["no_actions"], unused=[], unconfirmed=[],
                    rules=dict(desk=False, linked=False, witness=False, ledger=False, serial=False))
    result = review(public_prefix([*rows[:-1], {"after": current}], raw=raw))
    # Mid-shift, flag uncertainty before the next retry, even with unsigned orders.
    if current["last"]["status"] == "timeout" and current["remaining"] >= 2:
        result["decision"] = "read_receipts"
    return result
