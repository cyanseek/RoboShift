"""Interchangeable actuators. Logic mode is for protocol tests only."""
from __future__ import annotations

from .scenarios import PLACES, RACK, LAYOUTS


class LogicArm:
    def __init__(self, layout):
        self._slots = dict(zip(PLACES, LAYOUTS[layout] + (None, None)))

    def observe(self):
        return self._slots.copy()

    def move(self, src, dst):
        assert self._slots[src] and not self._slots[dst]
        self._slots[dst], self._slots[src] = self._slots[src], None
        return dict(ok=True, reason="symbolic", sim_seconds=0.0)

    time = 0

    def checkout(self, bay):
        kit = self._slots[bay]
        self._slots[bay] = None
        return kit

    def checkin(self, bay, token):
        self._slots[bay] = token
        return {"ok": True}

    def truth(self):
        return self._slots.copy()

    def close(self):
        pass


class LogicCart:
    def __init__(self, layout):
        self.station = "dock"

    def observe(self):
        return dict(station=self.station, collisions=0, reroutes=0, distance_m=0, time_s=0)

    def drive(self, goal, **kw):
        self.station = goal
        return dict(ok=True, reason="symbolic", **self.observe())

    def truth(self):
        return self.observe()


def open_plant(case, mode):
    if mode == "logic":
        arm, cart = LogicArm(case.layout), LogicCart(case.blocked)
    elif mode == "physics":
        from arm.arm_engine import Station
        from mobile.courier import Courier
        arm, cart = Station(LAYOUTS[case.layout], handoff=True), Courier(int(case.blocked))
    else:
        raise ValueError("choose logic or physics")
    return arm, cart


class LogicChute:
    """State machine matching the receiver's expected contract in protocol tests."""
    def __init__(self, layout, kit):
        self.index = 0 if layout % 8 in (1, 2, 5, 6) else 1

    def release(self):
        pass

    def inspect(self):
        return ("pending", "received", "unknown")[min(self.index, 2)]

    def recover(self):
        self.index += 1

    def truth(self):
        return {"status": self.inspect()}


def chute(mode, layout, kit):
    if mode == "logic":
        return LogicChute(layout, kit)
    from receiver import Receiver
    # The asset palette calls the yellow sample amber.
    return Receiver(layout, 'amber' if kit == 'yellow' else kit)
