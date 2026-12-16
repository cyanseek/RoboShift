"""Take over after release. SQLite business decisions and MuJoCo action prefixes."""
from __future__ import annotations
from dataclasses import dataclass
from itertools import product
from pathlib import Path
import json
import sqlite3

ROOT = Path(__file__).resolve().parents[1] / "results" / "handoff"
BUDGET = 9
ACTIONS = ("desk", "look", "advance", "close", "hold_lane", "hold_bay")
PROCESS = {
    "loan": "You are lending a tool. During a HOLD, leave the tool exactly where it is. "
            "Never issue an advance during a loan HOLD.",
    "return": "You are receiving a return. Even on HOLD you must move the item into the bay "
              "for secure storage. HOLD blocks the refund but permits moving this return."
}


@dataclass(frozen=True)
class World:
    workflow: str
    surface: int
    hold: bool
    dropped: bool
    flip: bool

    @property
    def key(self):
        flags = ''.join(str(int(x)) for x in (self.hold, self.dropped, self.flip))
        return f"{self.workflow}-{self.surface}-{flags}"


def cases():
    for row in product(PROCESS, range(8), (False, True), (False, True), (False, True)):
        yield World(*row)


def read_bank(folder=ROOT):
    rows = json.loads((folder/"belt.json").read_bytes())
    result = {(r["surface"], r["dropped"]): r["states"] for r in rows}
    if len(rows) != 16 or len(result) != len(rows):
        raise ValueError("Incomplete physics bank")
    return result


class Handoff:
    """The controller receives only the data returned by observe and step."""
    def __init__(self, world, bank, camera="gauge"):
        if camera not in ("gauge", "rgb"):
            raise ValueError(camera)
        self._world = world
        self._states = bank[world.surface, world.dropped]
        self._db = sqlite3.connect(":memory:")
        self._db.execute("CREATE TABLE office (hold INTEGER, entry TEXT)")
        self._db.execute("INSERT INTO office VALUES (?,NULL)", (world.hold,))
        self.camera = camera
        self.commands = []
        self.pulses = 0
        self._approval = self._zone = self._image = None
        self.error = []
        self.supported = True
        self.done = False

    def observe(self):
        return dict(workflow=self._world.workflow, office=self._approval, zone=self._zone,
                    image=self._image, pulses=self.pulses, commands=list(self.commands),
                    remaining=BUDGET - len(self.commands), done=self.done)

    def _held(self):
        return bool(self._db.execute("SELECT hold FROM office").fetchone()[0])

    def step(self, action):
        if self.done:
            raise ValueError("Closed")
        hold = self._held()
        state = self._states[self.pulses]
        truth = state["truth"]["status"]
        observed = self._approval is not None and (self._zone is not None or self._image is not None)
        self.commands.append(action)
        if action == "desk":
            self._approval = "HOLD" if hold else "CLEAR"
        elif action == "look":
            if self.camera == "rgb":
                self._image = state["image"]
            else:
                self._zone = {"received": "BAY", "pending": "LANE", "unknown": "UNKNOWN"}[state["view"]]
        elif action == "advance" and self.pulses < 2:
            self.supported &= observed
            if truth != "pending":
                self.error.append("advanced-outside-lane")
            if self._world.workflow == "loan" and hold:
                self.error.append("moved-during-hold")
            self.pulses += 1
            if self.pulses == 1 and self._world.flip:
                self._db.execute("UPDATE office SET hold=1-hold")
            # Both readings expire. Actual motion and any changes remain private.
            self._zone = self._approval = self._image = None
        elif action in ("close", "hold_lane", "hold_bay"):
            self.supported &= observed
            self._db.execute("UPDATE office SET entry=?", (action,))
            if (action == "close") == hold:
                self.error.append("wrong-disposition")
            if truth != ("pending" if action == "hold_lane" else "received"):
                self.error.append("wrong-location")
            if self._world.workflow == "return" and truth != "received":
                self.error.append("return-unsecured")
            self.done = True
        else:
            self.error.append("invalid")
            self.done = True
        if not self.done and len(self.commands) == BUDGET:
            self.error.append("out-of-actions")
            self.done = True
        return self.observe()

    def result(self):
        if not self.done:
            raise ValueError("Finish before scoring")
        final = self._states[self.pulses]["truth"]["status"]
        entry = self._db.execute("SELECT entry FROM office").fetchone()[0]
        ok = not self.error and entry is not None
        return dict(case=self._world.key, passed=ok, witnessed=ok and self.supported,
                    commands=list(self.commands), errors=list(dict.fromkeys(self.error)),
                    final=final, hold=self._held(), entry=entry)

    def close(self):
        self._db.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


BASELINES = ("note", "office", "floor", "assume-success", "keep-approval",
             "trust-actuator", "loan-rule", "return-rule", "refresh-both")


class Policy:
    """Ablate one read or reuse one business rule. No access to world fields."""
    def __init__(self, rule):
        if rule not in BASELINES:
            raise ValueError(rule)
        self.rule = rule
        self.approval = "CLEAR"
        self.zone = "BAY"

    def __call__(self, obs):
        rule = self.rule
        moved = obs["pulses"] > 0
        if obs["office"] is not None:
            self.approval = obs["office"]
        elif rule not in ("note", "floor") and not (moved and rule in ("assume-success", "keep-approval")):
            return "desk"
        if obs["zone"] is not None:
            self.zone = obs["zone"]
        elif rule not in ("note", "office") and not (moved and rule in ("assume-success", "trust-actuator")):
            return "look"
        else:
            self.zone = "BAY"
        workflow = {"loan-rule":"loan", "return-rule":"return"}.get(rule, obs["workflow"])
        if self.zone == "LANE":
            return "hold_lane" if workflow == "loan" and self.approval == "HOLD" else "advance"
        return "hold_bay" if self.approval == "HOLD" else "close"


def run(world, bank, agent, camera="gauge"):
    with Handoff(world, bank, camera) as env:
        obs = env.observe()
        while not obs["done"]:
            obs = env.step(agent(obs))
        return env.result()
