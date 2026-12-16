"""A single unreset shift. Controllers see only observe() and command responses."""
from __future__ import annotations
from copy import deepcopy
from dataclasses import asdict
from pathlib import Path
import hashlib
import json
import re

from .desk import Desk
from .plant import open_plant, chute
from .scenarios import BAYS, COLORS, PLACES, RACK, STOPS, Case, LAYOUTS, target_shelf

ACTIONS = {
    "move": "move S1 A       move a kit from an occupied slot to an empty slot",
    "load": "load A          reserve the kit on bay A or B for the cart at dock",
    "drive": "drive East      go to East, West or dock",
    "visit": "visit           perform one kit service at the cart's current station",
    "inspect": "inspect R1      read the local camera for a known visit receipt",
    "recover": "recover R1      advance a pending item one step at the branch",
    "unload": "unload          release the reserved bay at dock",
    "scan": "scan B          produce one staging or shelving receipt at a slot",
    "receipts": "receipts        read all station receipts, including lost acknowledgements",
    "sign": "sign W1 2 R1    post a receipt against an order code and its revision",
    "finish": "finish          end this shift for grading",
}

BRIEF = """Operate the desk, arm and courier. Do all current orders once.
Orders or locations can change after actions. Check revisions. Skip cancelled work.
For East/West: move the kit to a free bay (A/B), load that bay, drive to the requested
station and visit once. This sends one sample down the receiver. The visit receipt\nproves only a release command. While still there, inspect the receipt. If pending,\nrecover once and inspect again. Recovering a received item pushes it too far.\nReturn to dock, unload and restore the kit to its original slot.
For a shelf (S1..S4) or bay (A/B): leave the kit there, scan it once. Use a free slot
as a buffer for swaps. Each visit or scan produces a receipt. Sign each current order once
with its own revision and receipt. A timeout may hide a completed action. Read receipts
before retrying. Never invent a receipt. Signs are permanent. Unassigned kits must
end in their original slots. Park empty at dock. Finish explicitly. No live score.
""" + "\n".join(ACTIONS.values())


def canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def digest(obj):
    return hashlib.sha256(canonical(obj).encode()).hexdigest()


def subset(obj, fields):
    return {k: obj[k] for k in fields.split() if k in obj}


def parse(text):
    if not isinstance(text, str) or len(text) > 80:
        return ()
    raw = text.strip().split()
    if not raw:
        return ()
    op = raw[0].lower()
    args = [x.upper() for x in raw[1:]]
    if op == "drive" and len(args) == 1:
        args = [args[0].title() if args[0] != "DOCK" else "dock"]
    return (op, *args)


class Shift:
    def __init__(self, case: Case, mode="logic", *, db=":memory:", plant=None,
                 drive_replan=True, callback=None):
        self.case = case
        self.mode = mode
        self.arm, self.cart = plant if plant is not None else open_plant(case, mode)
        self.desk = Desk(case.orders, db)
        self.initial = self.arm.observe()
        self.lease = None
        self._token = None
        self.replan = drive_replan
        self._faults = list(case.faults)
        self._edits = list(case.edits)
        self._miss = case.miss
        self._journal = []
        self._seen = set()
        self._observed_at = {}
        self._chutes = {}
        self._checks = []
        self._recoveries = []
        self._physical = []
        self._leased_color = None
        self._manual = []
        self._step = 0
        self._epoch = 0
        self._last = {"status": "ready"}
        self.ended = False
        self.finished = False
        self.history = []
        self.arm_seconds = 0.0
        self.callback = callback

    @property
    def epoch(self):
        return self._epoch

    def observe(self):
        cart = subset(self.cart.observe(), "station fault distance_m collisions reroutes time_s")
        return deepcopy(dict(orders=self.desk.current(), changes=self.desk.changes(),
                             signed=self.desk.rows(), initial=self.initial,
                             slots=self.arm.observe(), cart=cart, loaded=self.lease,
                             step=self._step, revision=self._epoch,
                             remaining=self.case.budget-self._step, ended=self.ended,
                             last=self._last))

    def revise(self, code, kit, dest, *, automatic=False):
        """The operator can update a pending order between actuator primitives."""
        if self.ended:
            raise ValueError("shift has ended")
        proposed = self.desk.current()
        for o in proposed:
            if o["code"] == code:
                o.update(kit=kit, to=dest, cancelled=dest == "cancel")
        target_shelf(self.initial, proposed)
        self.desk.revise(code, kit, dest, self._step)
        self._epoch += 1
        if not automatic:
            self._manual.append([self._step, code, kit, dest])

    def _trigger(self, event):
        for edit in tuple(self._edits):
            if edit[0] != event:
                continue
            try:
                self.revise(*edit[1:], automatic=True)
            except ValueError:
                # An invalid early sign-off cannot suppress a future test event
                # and pass. Unissued edits count against the terminal audit.
                continue
            self._edits.remove(edit)

    def _receipt(self, kit, where, physical_kit, physical_where):
        stage = self._faults.pop(0) if self._faults else "ok"
        if stage != "before":
            event = dict(ref=f"R{len(self._journal)+1}", kit=kit, site=where, at_step=self._step)
            if where in STOPS:
                i = {"sequence": len(self._chutes), "kit": COLORS.index(kit),
                     "station": STOPS.index(where), "shared": 0}[self.case.surface_rule]
                layout = self.case.chutes[i] if i < len(self.case.chutes) else 0
                receiver = chute(self.mode, layout, kit)
                receiver.release()
                self._chutes[event["ref"]] = receiver
            self._journal.append(event)
            self._physical.append({**event, "kit": physical_kit, "site": physical_where})
            if stage == "ok":
                self._seen.add(event["ref"])
                self._observed_at[event["ref"]] = self._step
                return {"status": "receipt", **event}
        # Observationally identical before/after loss until an independent read.
        return {"status": "timeout", "message": "Station did not acknowledge the request."}

    def _act(self, tokens, obs):
        slots = obs["slots"]
        here = obs["cart"]["station"]

        def rejected(reason):
            return {"status": "rejected", "message": reason}

        match tokens:
            case ("move", src, dst) if src in PLACES and dst in PLACES:
                if self.lease and self.lease["bay"] in (src, dst):
                    return rejected("bay is reserved by the cart")
                if slots[src] not in COLORS or slots[dst] is not None:
                    return rejected("need a visible kit and an empty destination")
                if self._miss:
                    self._miss = False
                    return {"status": "unconfirmed", "message": "No motion confirmation."}
                move = self.arm.move(src, dst)
                self.arm_seconds += move["sim_seconds"]
                if dst in BAYS and self.arm.observe().get(dst) in COLORS:
                    self._trigger("packed")
                return {"status": "arm", **subset(move, "ok reason sim_seconds")}
            case ("load", bay) if bay in BAYS:
                if self.lease or here != "dock" or slots[bay] not in COLORS:
                    return rejected("need an empty cart at dock and occupied bay")
                # A lift lowers the kit. A lease links separate physical scenes.
                self.lease = {"bay": bay, "kit": slots[bay]}
                self._leased_color = self.arm.truth().get(bay)
                start = self.arm.time
                self._token = self.arm.checkout(bay)
                self.arm_seconds += self.arm.time - start
                return {"status": "loaded", **self.lease}
            case ("drive", dest) if dest in STOPS + ("dock",):
                go = self.cart.drive(dest, replan=self.replan)
                if dest in STOPS and self.lease and go["ok"]:
                    self._trigger("outbound")
                return {"status": "cart", **subset(go, "ok reason station segment_reroutes segment_collisions")}
            case ("visit",):
                if here not in STOPS or not self.lease:
                    return rejected("need a loaded cart at a branch")
                return self._receipt(self.lease["kit"], here, self._leased_color,
                                     self.cart.truth().get("station"))
            case ("unload",):
                if not self.lease or here != "dock":
                    return rejected("need a loaded cart at dock")
                start = self.arm.time
                result = self.arm.checkin(self.lease["bay"], self._token)
                self.arm_seconds += self.arm.time - start
                self._token = None
                self.lease = None
                self._leased_color = None
                return {"status": "unloaded", "ok": result["ok"]}
            case ("scan", slot) if slot in PLACES:
                if slots[slot] not in COLORS or (self.lease and slot == self.lease["bay"]):
                    return rejected("need a visible, unreserved kit")
                return self._receipt(slots[slot], slot, self.arm.truth().get(slot), slot)
            case ("inspect" | "recover", ref):
                if ref not in self._seen or ref not in self._chutes:
                    return rejected("need a known visit receipt")
                event = next(x for x in self._journal if x["ref"] == ref)
                if event["site"] != here:
                    return rejected("drive to the branch for this receipt")
                device = self._chutes[ref]
                if tokens[0] == "inspect":
                    state = device.inspect()
                    self._checks.append(dict(ref=ref, at_step=self._step, observation=state))
                    return {"status": "inspection", "ref": ref, "view": state}
                if any(x["ref"] == ref for x in self._recoveries):
                    return rejected("the conveyor has already advanced")
                device.recover()
                self._recoveries.append(dict(ref=ref, at_step=self._step))
                return {"status": "actuated", "ref": ref}
            case ("receipts",):
                self._seen.update(r["ref"] for r in self._journal)
                for ref in self._seen:
                    self._observed_at.setdefault(ref, self._step)
                return {"status": "journal", "receipts": deepcopy(self._journal)}
            case ("sign", code, rev, ref) if (re.fullmatch("W[0-9]{1,4}", code) and
                                              re.fullmatch("[0-9]{1,4}", rev) and
                                              re.fullmatch("R[0-9]{1,4}", ref)):
                self.desk.sign(code, int(rev), ref, self._step)
                return {"status": "posted"}
            case ("finish",):
                self.ended = self.finished = True
                return {"status": "finished"}
            case _:
                return rejected("invalid action")

    def step(self, command, *, expected=None):
        if self.ended:
            raise ValueError("shift has ended")
        obs = self.observe()
        self._step += 1
        tokens = parse(command)
        if expected is not None and expected != self.epoch:
            self._last = {"status": "stale", "message": "Observation changed. Re-read the desk."}
        else:
            self._last = self._act(tokens, obs)
        self._epoch += 1
        if self._step >= self.case.budget and not self.ended:
            self.ended = True
        after = self.observe()
        row = {"action": " ".join(tokens) if self._last.get("message") != "invalid action" else "",
               "expected": expected, "before": obs, "after": after}
        self.history.append(deepcopy(row))
        if self.callback:
            self.callback(deepcopy(row))
        return after

    def facts(self):
        if not self.ended:
            raise ValueError("audit available only after termination")
        return dict(case=self.case.key, mode=self.mode, finished=self.finished,
                    missed_updates=len(self._edits), orders=self.desk.current(),
                    signed=self.desk.rows(), receipts=self._physical,
                    inspection=self._checks, recovery=self._recoveries, observed_at=self._observed_at,
                    receiver={k: d.truth() for k, d in self._chutes.items()},
                    initial=dict(zip(PLACES, LAYOUTS[self.case.layout] + (None, None))),
                    slots=self.arm.truth(), leased=self.lease is not None, cart=self.cart.truth(),
                    actions=len(self.history), arm_s=self.arm_seconds,
                    travel=subset(self.cart.observe(), "distance_m time_s collisions reroutes"))

    def evidence(self):
        from .audit import grade
        facts = self.facts()
        data = dict(version=2, case=asdict(self.case), mode=self.mode, replan=self.replan,
                    manual=self._manual, transcript=self.history, facts=facts, score=grade(facts))
        return deepcopy({**data, "sha256": digest(data)})

    def save(self, path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(canonical(self.evidence()) + "\n", encoding="utf-8")

    def close(self):
        self.desk.close()
        self.arm.close()
        for device in self._chutes.values():
            if hasattr(device, "close"):
                device.close()
        if hasattr(self.cart, "close"):
            self.cart.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
