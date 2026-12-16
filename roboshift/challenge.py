"""Counterfactual shifts. Plate friction varies, all operator-visible orders stay fixed."""
from itertools import product

from .scenarios import Case, Ticket, COLORS
from .operators import Operator

# Paired friction settings, including different masses and offsets.
RECEIVED = (0, 3, 4, 7)
PENDING = (1, 2, 5, 6)


def family(layout=0, pattern="independent"):
    """Four visits. Jams vary independently or persist by branch."""
    jobs = tuple(Ticket(f"W{i+1}", kit, ("East", "West")[i % 2]) for i, kit in enumerate(COLORS))
    width = {"independent": 4, "station": 2, "common": 1}[pattern]
    for bits in product((0, 1), repeat=width):
        chutes = tuple((PENDING if bits[i % width] else RECEIVED)[i] for i in range(4))
        yield Case(pattern + "-" + "".join(map(str, bits)), layout, jobs,
                   faults=("after", "ok", "after", "ok"), blocked=True,
                   budget=64, chutes=chutes, surface_rule={
                       "independent": "kit", "station": "station", "common": "shared"}[pattern])


class LimitedViews(Operator):
    """Independent of the case: a camera quota, optional reuse by branch or globally.

    A successful recovery is predicted to advance one zone. This controller does
    not make a second observation after a recovery. Check it against 'reconcile'.
    """
    def __init__(self, views=4, reuse="never"):
        super().__init__("reconcile")
        if not 0 <= views <= 4 or reuse not in ("branch", "global", "never"):
            raise ValueError("invalid inspection policy")
        self.left = views
        self.reuse = reuse
        self.learned = {}

    def group(self, ref):
        if self.reuse == "branch":
            return self.proofs[ref]["site"]
        if self.reuse == "global":
            return "all"
        return ref

    def __call__(self, obs):
        previous = obs["last"]
        if previous["status"] == "inspection":
            self.learned[self.group(previous["ref"])] = previous["view"]
        action = super().__call__(obs)
        if not action.startswith("inspect "):
            return action
        ref = action.split()[1]
        key = self.group(ref)
        if ref in self.pushed:
            self.views[ref] = "received"
        elif key in self.learned:
            self.views[ref] = self.learned[key]
        elif self.left:
            self.left -= 1
            return action
        else:
            self.views[ref] = "received"
        # Resolve the internal prediction without replaying the preceding observation.
        return super().__call__({**obs, "last": {"status": "internal"}})


def limited(name):
    if name.startswith("look-"):
        return LimitedViews(int(name[5:]))
    if name == "station-memory":
        return LimitedViews(4, "branch")
    if name == "global-memory":
        return LimitedViews(4, "global")
    return Operator(name)
