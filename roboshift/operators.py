"""Transparent reference operators. Every operator receives public observations only."""
from __future__ import annotations
from .scenarios import BAYS, COLORS, PLACES, STOPS, target_shelf

POLICIES = {
    "software": ("live", "inspect"),
    "push-all": ("live", "inspect"),
    "snapshot": ("fixed", "retry"),
    "refresh": ("live", "retry"),
    "readback": ("fixed", "inspect"),
    "stop": ("live", "stop"),
    "always": ("live", "always"),
    "reconcile": ("live", "inspect"),
}


class Operator:
    """Schedule moves from what is visible now. Keep the two interventions separate."""
    def __init__(self, name="reconcile"):
        self.language, self.acks = POLICIES[name]
        self.plan = None
        self.proofs = {}
        self.views = {}
        self.pushed = set()
        self.name = name

    def __call__(self, obs):
        if self.plan is None or self.language == "live":
            self.plan = [o for o in obs["orders"] if not o["cancelled"]]
        signed = {s["code"] for s in obs["signed"]}
        pending = [o for o in self.plan if o["code"] not in signed]
        last = obs["last"]
        if last["status"] == "inspection":
            self.views[last["ref"]] = last["view"]
        if last["status"] == "actuated":
            self.pushed.add(last["ref"])
            self.views.pop(last["ref"], None)
        if last["status"] == "timeout":
            if self.acks == "stop":
                return "finish"
            if self.acks in ("inspect", "always"):
                return "receipts"
        if last["status"] == "receipt":
            if self.acks == "always":
                return "receipts"
            self.proofs[last["ref"]] = last
        if last["status"] == "journal":
            self.proofs = {r["ref"]: r for r in last["receipts"]}
        used = {s["ref"] for s in obs["signed"]}
        for order in pending:
            for ref, r in self.proofs.items():
                if (ref not in used and order["kit"] == r["kit"] and order["to"] == r["site"]
                        and order["since"] < r["at_step"]):
                    if r["site"] in STOPS and self.name != "software":
                        if self.name == "push-all":
                            if ref not in self.pushed:
                                return f"recover {ref}"
                        elif self.views.get(ref) != "received":
                            if obs["cart"]["station"] != r["site"]:
                                return f"drive {r['site']}"
                            if self.views.get(ref) == "pending" and ref not in self.pushed:
                                return f"recover {ref}"
                            if self.views.get(ref) in ("pending", "unknown"):
                                return "finish"
                            return f"inspect {ref}"
                    return f"sign {order['code']} {order['rev']} {ref}"
        slots = obs["slots"]
        where = {kit: slot for slot, kit in slots.items() if kit in COLORS}
        if len(where) + int(bool(obs['loaded'])) != len(COLORS):
            return "finish"
        target = target_shelf(obs["initial"], self.plan)
        loaded, here = obs["loaded"], obs["cart"]["station"]
        visits = [o for o in pending if o["to"] in STOPS]
        if loaded:
            service = next((o for o in visits if o["kit"] == loaded["kit"]), None)
            if service:
                if here != service["to"]:
                    return f"drive {service['to']}"
                if self.acks == "always" and last["status"] != "journal":
                    return "receipts"
                return "visit"
            return "unload" if here == "dock" else "drive dock"
        if here != "dock":
            return "drive dock"
        # Clear returned or superseded items before reserving another bay.
        for bay in BAYS:
            kit = slots[bay]
            if kit and kit in target and target[kit] != bay and slots[target[kit]] is None:
                if not any(o["kit"] == kit for o in visits):
                    return f"move {bay} {target[kit]}"
        if visits:
            src = where[visits[0]["kit"]]
            if src in BAYS:
                return f"load {src}"
            dest = next((p for p in BAYS if slots[p] is None), None)
            if dest:
                return f"move {src} {dest}"
        # Resolve directed inventory paths before breaking remaining cycles.
        displaced = [k for k in COLORS if target.get(k) != where[k]]
        for k in displaced:
            if target.get(k) and slots[target[k]] is None:
                return f"move {where[k]} {target[k]}"
        if displaced:
            free = next((p for p in PLACES if not slots[p]), None)
            if free:
                return f"move {where[displaced[0]]} {free}"
        for o in pending:
            if o["to"] in PLACES and slots[o["to"]] == o["kit"]:
                if self.acks == "always" and last["status"] != "journal":
                    return "receipts"
                return f"scan {o['to']}"
        return "finish"


def play(shift, agent):
    obs = shift.observe()
    while not obs["ended"]:
        obs = shift.step(agent(obs), expected=obs["revision"])
    return shift.evidence()
