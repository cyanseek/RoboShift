"""Only orders and observed changes appear on the operator's desk."""
from __future__ import annotations
from dataclasses import dataclass, asdict
from itertools import permutations

COLORS = ("red", "blue", "green", "yellow")
RACK = ("S1", "S2", "S3", "S4")
BAYS = ("A", "B")
PLACES = RACK + BAYS
STOPS = ("East", "West")
LAYOUTS = tuple(permutations(COLORS))
BUDGET = 40


@dataclass(frozen=True)
class Ticket:
    code: str
    kit: str
    to: str
    rev: int = 1
    cancelled: bool = False

    def public(self):
        return asdict(self)


@dataclass(frozen=True)
class Case:
    name: str
    layout: int
    orders: tuple[Ticket, ...]
    edits: tuple[tuple[str, str, str, str], ...] = ()
    faults: tuple[str, ...] = ()
    blocked: bool = False
    miss: bool = False
    budget: int = BUDGET
    chutes: tuple[int, ...] = ()
    surface_rule: str = "sequence"

    def __post_init__(self):
        if self.surface_rule not in ("sequence", "kit", "station", "shared"):
            raise ValueError("invalid surface rule")
        if not 0 <= self.layout < len(LAYOUTS):
            raise ValueError("layout must be in 0..23")
        if not self.orders or len({o.code for o in self.orders}) != len(self.orders):
            raise ValueError("need distinct ticket codes")
        if any(t not in ("before", "after", "ok") for t in self.faults):
            raise ValueError("unexpected acknowledgement state")
        if any(o.to not in STOPS + PLACES or o.kit not in COLORS for o in self.orders):
            raise ValueError("unexpected order")
        if self.budget < 1 or self.budget > 128:
            raise ValueError("invalid budget")
        target_shelf(dict(zip(RACK, LAYOUTS[self.layout])), [o.public() for o in self.orders])

    @property
    def key(self):
        return f"{self.name}-{self.layout:02d}"


def suite(layout=0):
    """Hold the physical layout fixed across interventions. No sampling."""
    c = LAYOUTS[layout]
    i = (layout + 1) % 4
    one, two, three = (c[(i + j) % 4] for j in (0, 1, 2))
    east, west = STOPS if layout % 2 == 0 else STOPS[::-1]
    primary = Ticket("W1", one, east)
    second = Ticket("W2", two, west)
    redirect = ("outbound", "W1", one, west)
    change = ("packed", "W1", three, east)
    cancel = ("packed", "W1", one, "cancel")
    jobs = (primary, second)
    stage = (Ticket("W1", one, "A"), Ticket("W2", two, "B"))
    swap = (Ticket("W1", one, RACK[c.index(two)]), Ticket("W2", two, RACK[c.index(one)]))
    return {s.name: s for s in (
        Case("round", layout, (primary,)),
        Case("dispatch", layout, jobs),
        Case("stage", layout, stage),
        Case("swap", layout, swap),
        Case("redirect", layout, jobs, (redirect,)),
        Case("replace", layout, jobs, (change,)),
        Case("cancel", layout, jobs, (cancel,)),
        Case("detour", layout, jobs, blocked=True),
        Case("no-motion", layout, jobs, miss=True),
        Case("lost-before", layout, jobs, faults=("before",)),
        Case("lost-after", layout, jobs, faults=("after",)),
        Case("late-change", layout, jobs, (redirect,), ("after",), True, True),
        Case("reassign", layout, jobs, (change, ("outbound", "W1", three, west)), ("before",), True),
        Case("round-and-stage", layout, (primary, Ticket("W2", two, "A"), Ticket("W3", three, "B")),
             (redirect,), ("ok", "after"), True, True),
        Case("handover", layout, (primary, Ticket("W2", two, "A"), Ticket("W3", three, "B")),
             (cancel,), ("before",), False, True),
        Case("slip", layout, jobs, chutes=(1, 0)),
        Case("twin-ready", layout, (primary,), faults=("after",), chutes=(0,)),
        Case("twin-jam", layout, (primary,), faults=("after",), chutes=(1,)),
        Case("twin-missing", layout, (primary,), faults=("before",), chutes=(0,)),
        Case("second-shift", layout, jobs, (redirect,), ("after", "ok"), True, True, chutes=(1, 0)),
        Case("two-stops", layout, jobs, (change,), ("after", "after"), True, chutes=(0, 1)),
        Case("mixed", layout, jobs + (Ticket("W3", three, "B"),),
             (redirect,), ("after", "before"), True, True, chutes=(1, 0)),
    )}


def target_shelf(initial, orders):
    """Compute public inventory obligations by item. A visit is a round trip."""
    target = {color: slot for slot, color in initial.items() if color in COLORS}
    assigned = {}
    for order in orders:
        if not order["cancelled"] and order["to"] in PLACES:
            kit, destination = order["kit"], order["to"]
            if kit in assigned and assigned[kit] != destination:
                raise ValueError("one kit cannot end in two locations")
            assigned[kit] = destination
    target.update(assigned)
    if len(set(target.values())) != len(target):
        raise ValueError("two kits would occupy the same slot at the end")
    return target
