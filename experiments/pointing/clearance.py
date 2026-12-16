"""A causal controller for short, directional pushes around other moving discs.

The only runtime arguments are the pre-command anonymous detections, a selected
index, and then one new detection frame per time step. Coordinates are in metres.
"""
from __future__ import annotations

from itertools import product

import numpy as np

if __package__:
    from . import engine as e
else:
    import engine as e
FRAME, HOME, Tracker = e.FRAME, e.HOME, e.Tracker


# A launch is the final frame behind the disc, before three sweep increments.
OPTIONS = np.array(list(product((11, 12, 13), (.095, .065), (0, -20, 20, -35, 35, -50, 50, -62, 62))))
LAUNCH, STROKE, DEG = OPTIONS.T
DIR = np.stack((np.sin(np.deg2rad(DEG)), np.cos(np.deg2rad(DEG))), axis=1)
TIME = np.arange(.4, .901, .02)
START = LAUNCH * FRAME
DOWN = START - .15
UP = np.minimum(START + .2, .8)
CONTACT = START + np.where(STROKE > .08, .094, .115)
TOOL_OFFSET = -.055 + STROKE[:, None]*np.clip((TIME-START[:, None]-.050)/.15, 0, 1)
TOOL_PATH = TOOL_OFFSET[:, :, None] * DIR[:, None, :]
TOOL_ON = (TIME >= DOWN[:, None]+.035) & (TIME <= UP[:, None]+.035)
# Approximate the swept corridor of the pushed puck over a range of impact speeds.
ADVANCE = np.maximum(0, TIME-CONTACT[:, None]) * STROKE[:, None]
POST = TIME >= CONTACT[:, None]
PENALTY = .004*(DEG/62)**2 + .002*(LAUNCH-11) + .0012*(STROKE < .08)


def min_clearance(offset: np.ndarray, nearby: np.ndarray, enabled: np.ndarray) -> np.ndarray:
    """Minimum distance from any moving obstacle across the active time window."""
    delta = offset[:, :, None, :] - nearby[None, :, :, :]
    squared = np.einsum("ctod,ctod->cto", delta, delta)
    squared[~enabled] = np.inf
    return np.sqrt(squared.min(axis=(1, 2)))


def choose(age: int, xy: np.ndarray, vel: np.ndarray, index: int) -> tuple[int, float, np.ndarray]:
    """Predict relative motion from measurements, score only feasible approach times."""
    rel = np.delete(xy-xy[index], index, axis=0)
    speed = np.delete(vel-vel[index], index, axis=0)
    nearby = rel + (TIME-age*FRAME)[:, None, None]*speed
    tool = min_clearance(TOOL_PATH, nearby, TOOL_ON) - .030
    clearance = tool
    for gain in (6.5, 9.0, 11.5):
        puck_path = gain * ADVANCE[:, :, None] * DIR[:, None, :]
        clearance = np.minimum(clearance, min_clearance(puck_path, nearby, POST) - .040)
    # Preserve the ordinary straight approach in open space. Reward extra clearance
    # up to 16 mm and otherwise prefer an earlier, straighter, standard stroke.
    score = np.minimum(clearance, .016) - PENALTY
    score[LAUNCH < age+3] = -np.inf
    best = int(np.argmax(score))
    return int(LAUNCH[best]), float(STROKE[best]), DIR[best]


class AvoidingServo:
    """Same anonymous tracker, force-limited carriage, hover height and deadline."""

    def __init__(self, history, index):
        self.tr = Tracker(history[0])
        for frame in history[1:]:
            self.tr.update(frame)
        self.track = self.tr.indices.index(index)
        self.last = np.asarray(HOME)
        self.launch = 11
        self.stroke = .095
        self.direction = np.array([0., 1.])
        self.locked = False

    def command(self, age: int, frame: dict) -> np.ndarray:
        if age <= self.launch:
            if age:
                self.tr.update(frame)
            xy, vel = np.asarray(self.tr.xy), np.asarray(self.tr.velocity)
            if not self.locked and age >= 7:
                self.launch, self.stroke, self.direction = choose(age, xy, vel, self.track)
                self.locked = age >= self.launch - 3
            self.anchor = xy[self.track], vel[self.track]
        pos, velocity = self.anchor
        elapsed = max(age - self.launch, 0)
        goal = pos + velocity*(.055 + elapsed*FRAME)
        goal += self.direction*(-.055 + self.stroke*min(1., elapsed/3))
        delta = goal - self.last[:2]
        xy = self.last[:2] + delta*min(1., .085 / max(1e-9, np.linalg.norm(delta)))
        height = .018 if self.launch-3 <= age < min(self.launch+4, 16) else HOME[2]
        self.last = np.array([*xy, height])
        return self.last


RULES = ("left35", "right35", "delay100", "short65", "away35")


class SimpleServo:
    """Apply a fixed action or one nearest-neighbor heading decision at 350 ms."""

    def __init__(self, history, index, *, rule):
        self.rule = rule
        self.tr = e.Tracker(history[0])
        for frame in history[1:]:
            self.tr.update(frame)
        self.track = self.tr.indices.index(index)
        self.last = np.asarray(e.HOME)
        self.launch = 13 if rule == "delay100" else 11
        self.stroke = .065 if rule == "short65" else .095
        self.direction = np.array([0., 1.])

    def command(self, age, frame):
        if age <= self.launch:
            if age:
                self.tr.update(frame)
            pos = np.asarray(self.tr.xy[self.track])
            vel = np.asarray(self.tr.velocity[self.track])
            self.anchor = pos, vel
            if age == 7:
                heading = {"left35": -35, "right35": 35}.get(self.rule, 0)
                if self.rule == "away35":
                    other = min((p for i, p in enumerate(self.tr.xy) if i != self.track),
                                key=lambda p: e.dist2(p, pos))
                    heading = 35 if pos[0] >= other[0] else -35
                angle = np.deg2rad(heading)
                self.direction = np.array([np.sin(angle), np.cos(angle)])
        pos, vel = self.anchor
        elapsed = max(0, age-self.launch)
        goal = pos + vel*(.055+elapsed*e.FRAME)
        goal += self.direction*(-.055+self.stroke*min(1., elapsed/3))
        delta = goal - self.last[:2]
        xy = self.last[:2] + delta*min(1., .085/max(1e-9, np.linalg.norm(delta)))
        height = .018 if self.launch-3 <= age < min(self.launch+4, 16) else e.HOME[2]
        self.last = np.array([*xy, height])
        return self.last
