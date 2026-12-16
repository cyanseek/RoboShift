"""MuJoCo scene for delayed pointing. All controls are position targets.

Anonymous position measurements are separate from the evaluator's object IDs.
The physical model has planar sliders, linear damping and normal contacts.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from functools import lru_cache
from itertools import permutations
from numbers import Integral
import random
from typing import Callable, Sequence

import mujoco as mj
import numpy as np

SEED = 20261216
STEP = 0.002
FRAME = 0.050
STEPS = round(FRAME / STEP)
PITCH = 0.002
RADIUS = 0.020
TIP_RADIUS = 0.010
MASS = 0.095
DRAG = 0.004
PUCKS = 3
HOME = (0.0, -0.175, 0.085)
ACT_FRAMES = 17
IMPULSE_MIN = 0.0005  # N s
PUSH_MIN = 0.025  # m relative to the no-action world
LAYOUTS = 4
Point = tuple[float, float]
History = tuple[dict, ...]
Selector = Callable[[History, int, Point], int | None]


@dataclass(frozen=True)
class Case:
    motion: str
    layout: int
    speed: float
    target: int
    display_ms: int
    delay_ms: int
    preview_ms: int
    pair_gap_ms: int = 0

    @property
    def case_id(self) -> str:
        return (f"{self.motion}-L{self.layout}-v{round(1000*self.speed)}-T{self.target}"
                f"-d{self.display_ms}-c{self.delay_ms}-p{self.preview_ms}-g{self.pair_gap_ms}")

    @property
    def event_id(self) -> int:
        return (self.pair_gap_ms or self.display_ms) // 50

    @property
    def shown_id(self) -> int:
        return self.event_id - self.display_ms // 50

    @property
    def receipt_id(self) -> int:
        return self.event_id + self.delay_ms // 50


def cases() -> list[Case]:
    """Ordinary factorial design. Layouts and targets are conditions, not seeds."""
    return [
        Case(motion, layout, speed, target, display, delay, preview)
        for motion in ("still", "convoy", "pass", "impact")
        for speed in ((0.0,) if motion == "still" else (0.12, 0.28))
        for display in (0, 250)
        for delay in (150, 450, 750)
        for preview in (50, 250)
        for layout in range(LAYOUTS)
        for target in range(PUCKS)
    ]


def matched_pairs() -> list[tuple[Case, Case]]:
    """Same scene, observations, pointer, event and receipt. Only the shown frame changes."""
    return [
        (Case("matched", layout, speed, 1, gap, delay, 50, gap),
         Case("matched", layout, speed, 0, 0, delay, 50, gap))
        for speed in (0.24, 0.30)
        for gap in (250, 500, 750)
        for delay in (150, 450, 750)
        for layout in range(LAYOUTS)
    ]


def dist2(a: Point, b: Point) -> float:
    return (a[0]-b[0])**2 + (a[1]-b[1])**2


def nearest(points: Sequence[Point], pointer: Point) -> int:
    return min(range(len(points)), key=lambda i: dist2(points[i], pointer))


class Tracker:
    """Causal smoothed-velocity tracker with exact global assignment for three pucks."""

    def __init__(self, frame: dict):
        self.frame_id = frame["frame_id"]
        self.xy = frame["xy"]
        self.velocity = [(0.0, 0.0)] * len(self.xy)
        self.indices = tuple(range(len(self.xy)))
        self.fresh = True

    def update(self, frame: dict) -> None:
        dt = (frame["frame_id"] - self.frame_id) * FRAME
        if dt <= 0 or len(frame["xy"]) != len(self.xy):
            raise ValueError("Expected increasing timestamps and constant detection count")
        pred = [(x + vx*dt, y + vy*dt) for (x, y), (vx, vy) in zip(self.xy, self.velocity)]
        cost = [[dist2(p, q) for q in frame["xy"]] for p in pred]
        self.indices = min(permutations(range(len(pred))),
                           key=lambda order: sum(cost[i][j] for i, j in enumerate(order)))
        xy = tuple(frame["xy"][j] for j in self.indices)
        gain = 1.0 if self.fresh else 0.8
        self.velocity = [
            ((1-gain)*vx + gain*(x-old_x)/dt, (1-gain)*vy + gain*(y-old_y)/dt)
            for (x, y), (old_x, old_y), (vx, vy) in zip(xy, self.xy, self.velocity)
        ]
        self.xy, self.frame_id, self.fresh = xy, frame["frame_id"], False


class Servo:
    """Every selector gets the same visual servo starting at command receipt."""

    def __init__(self, history: History, index: int):
        self.tr = Tracker(history[0])
        for frame in history[1:]:
            self.tr.update(frame)
        self.track = self.tr.indices.index(index)
        self.anchor = None
        self.last = np.asarray(HOME)

    def command(self, age: int, frame: dict) -> np.ndarray:
        # Follow through descent, then commit to a short sweep. No force or ID input.
        if age <= 11:
            if age:
                self.tr.update(frame)
            pos = np.asarray(self.tr.xy[self.track])
            vel = np.asarray(self.tr.velocity[self.track])
            self.anchor = (pos, vel)
        pos, vel = self.anchor
        goal = pos + (0.055 + max(0, age-11)*FRAME)*vel
        goal[1] += -0.055 + 0.095 * min(1.0, max(0.0, (age-11)/3))
        delta = goal - self.last[:2]
        xy = self.last[:2] + delta * min(1.0, 0.085 / max(1e-9, np.linalg.norm(delta)))
        height = 0.018 if 8 <= age < 15 else HOME[2]
        self.last = np.array([*xy, height])
        return self.last


def world_xml() -> str:
    pucks = "".join(
        f"""<body name="puck{i}" pos="0 0 .015">
             <joint type="slide" axis="1 0 0" damping="{DRAG}"/>
             <joint type="slide" axis="0 1 0" damping="{DRAG}"/>
             <geom name="disc{i}" type="cylinder" size="{RADIUS} .014" mass="{MASS}"
                   rgba=".05 .71 .78 1"/>
           </body>""" for i in range(PUCKS)
    )
    drives = "".join(
        f'<position joint="{axis}" kp="1260" kv="33" forcerange="-{force} {force}"/>'
        for axis, force in zip("xyz", (12, 12, 5))
    )
    return f"""<mujoco model="sliding pucks">
        <option timestep="{STEP}" gravity="0 0 0" integrator="implicitfast"/>
        <visual><global offwidth="800" offheight="480"/></visual>
        <default><geom condim="1" solref=".008 .85" solimp=".93 .99 .002"/></default>
        <worldbody>
            <geom type="box" pos="0 0 -.012" size=".80 .48 .012"
                  rgba=".09 .13 .19 1" contype="0" conaffinity="0"/>
            <camera name="overhead" projection="orthographic" pos="0 0 1.2" fovy=".96"/>
            <light pos="0 0 1.0" dir="0 0 -1" directional="true" castshadow="false"/>
            {pucks}
            <body name="carriage">
                <joint name="x" type="slide" axis="1 0 0"/>
                <joint name="y" type="slide" axis="0 1 0"/>
                <joint name="z" type="slide" axis="0 0 1"/>
                <geom name="tip" type="cylinder" mass=".22" size="{TIP_RADIUS} .017"
                      rgba="1 .45 .12 1"/>
            </body>
        </worldbody>
        <actuator>{drives}</actuator>
    </mujoco>"""


@lru_cache(maxsize=1)
def model() -> mj.MjModel:
    return mj.MjModel.from_xml_string(world_xml())


def layouts(count: int = LAYOUTS) -> list[tuple]:
    rng = random.Random(SEED)
    return [
        (1 if i % 2 == 0 else -1, rng.uniform(-.016, .016), rng.uniform(-.016, .016),
         rng.uniform(.085, .105), rng.uniform(.045, .058), rng.uniform(.008, .032),
         tuple((rng.uniform(-.006, .006), rng.uniform(-.006, .006)) for _ in range(PUCKS)))
        for i in range(count)
    ]


# Layouts 0-7 were used in development. Reserve the next four.
DESIGNS = layouts(3*LAYOUTS)


def initial(case: Case) -> mj.MjData:
    """Only reset writes positions or velocities. Thereafter MuJoCo integrates."""
    data = mj.MjData(model())
    sign, x0, y0, gap, lane, impact, _ = DESIGNS[case.layout]
    v = sign*case.speed
    if case.motion in ("still", "convoy"):
        xy = [(-gap, -.015), (0, .007), (gap, -.006)]
        vel = [(v, 0.0)] * PUCKS
    elif case.motion in ("pass", "impact"):
        offset = lane if case.motion == "pass" else impact
        xy = [(-gap, -offset/2), (gap, offset/2), (0.0, -.125)]
        vel = [(v, 0.0), (-v, 0.0), (-0.3*v, .13*case.speed)]
    elif case.motion == "matched":
        # Reset spacing for this ideal, damped conveyor so two different bodies
        # naturally cross one point at the two display times. No forcing thereafter.
        dt_steps = round(case.pair_gap_ms / (STEP*1000))
        gap = case.speed * MASS / DRAG * (1 - (1 + DRAG*STEP/MASS)**(-dt_steps))
        x0, y0 = round(x0/PITCH)*PITCH, round(y0/PITCH)*PITCH
        xy = [(-gap, 0.0), (0.0, 0.0), (-.055, -.12)]
        vel = [(v, 0.0)] * PUCKS
    else:
        raise ValueError(case.motion)
    data.qpos[:6] = np.ravel([(sign*x + x0, y + y0) for x, y in xy])
    data.qvel[:6] = np.ravel(vel)
    data.qpos[6:] = HOME
    data.ctrl[:] = HOME
    mj.mj_forward(model(), data)
    return data


def centers(data: mj.MjData) -> np.ndarray:
    return data.qpos[:6].reshape(PUCKS, 2)


def detect(data: mj.MjData) -> tuple[Point, ...]:
    """Analytic top view at 2 mm/pixel. Discard body order and all other state."""
    return tuple(sorted((round(float(x)/PITCH)*PITCH, round(float(y)/PITCH)*PITCH)
                        for x, y in centers(data)))


def click(case: Case, data: mj.MjData) -> Point:
    if case.motion == "matched":
        # Both members use the same fixed point, independent of the requested body.
        _, x0, y0, *_ = DESIGNS[case.layout]
        return round(x0/PITCH)*PITCH, round(y0/PITCH)*PITCH
    # A scripted human points near a center on the displayed frame, once.
    offset = DESIGNS[case.layout][-1][case.target]
    return tuple(round(float(a+b)/PITCH)*PITCH
                 for a, b in zip(centers(data)[case.target], offset))


def owner(data: mj.MjData, point: Point) -> int:
    """Evaluation only, never used by trackers or the controller."""
    return nearest(centers(data), point)


@lru_cache(maxsize=256)
def idle_end(motion: str, layout: int, speed: float, receipt_id: int, pair_gap_ms: int) -> np.ndarray:
    # This twin is evaluated only after the policy and physical rollout finish.
    twin = initial(Case(motion, layout, speed, 0, 0, 0, 50, pair_gap_ms))
    mj.mj_step(model(), twin, nstep=(receipt_id+ACT_FRAMES)*STEPS)
    return centers(twin).copy()


def run_case(case: Case, selector: Selector, *, trace: bool = False, servo_factory=Servo) -> dict:
    """Callback returns a current-frame index or None. No label enters the callback."""
    m, data = model(), initial(case)
    point = click(case, data)
    history = []
    trajectory = []
    impulse = np.zeros(PUCKS)
    peak_force = np.zeros(PUCKS)
    first_contact = [None] * PUCKS
    wrench = np.zeros(6)
    tip = m.geom("tip").id
    disc = {m.geom(f"disc{i}").id: i for i in range(PUCKS)}
    receipt = case.receipt_id
    servo = None
    for frame_id in range(receipt+ACT_FRAMES+1):
        age = frame_id - receipt
        visible = age >= 0 or frame_id % (case.preview_ms // 50) == 0
        frame = {"frame_id": frame_id, "xy": detect(data)} if visible else None
        if age <= 0 and visible:
            history.append(frame)
        if frame_id == case.shown_id:
            click_error = float(np.linalg.norm(centers(data)[case.target] - point))
            if click_error > RADIUS or owner(data, point) != case.target:
                raise ValueError("Displayed pointer missed the intended puck")
        if age == 0:
            # Copy the frame dictionaries so a callback cannot rewrite the servo input.
            selection = selector(tuple(f.copy() for f in history), case.shown_id, point)
            if selection is not None:
                if (isinstance(selection, bool) or not isinstance(selection, Integral)
                        or not 0 <= selection < PUCKS):
                    raise ValueError("Selector must return a current detection index or None")
                selection = int(selection)
                servo = servo_factory(tuple(frame.copy() for frame in history), selection)
            chosen = None if selection is None else owner(data, frame["xy"][selection])
            receipt_xy = centers(data).copy()
        if age >= 0 and age < ACT_FRAMES and servo is not None:
            data.ctrl[:] = servo.command(age, frame.copy())
        if trace:
            trajectory.append(dict(frame_id=frame_id, observed=visible, xy=frame["xy"] if visible else None,
                                   qpos=data.qpos.tolist(), ctrl=data.ctrl.tolist(), impulse=impulse.tolist()))
        if age == ACT_FRAMES:
            break
        # The tool is parked before delivery and raised until the descent.
        if age < 8:
            mj.mj_step(m, data, nstep=STEPS)
            continue
        for _ in range(STEPS):
            mj.mj_step(m, data)
            for k in range(data.ncon):
                contact = data.contact[k]
                a, b = contact.geom1, contact.geom2
                if tip != a and tip != b:
                    continue
                body = disc[b if a == tip else a]
                mj.mj_contactForce(m, data, k, wrench)
                force = max(0.0, float(wrench[0]))
                impulse[body] += STEP*force
                peak_force[body] = max(peak_force[body], force)
                if force > 0.0 and first_contact[body] is None:
                    first_contact[body] = round(data.time - receipt*FRAME, 6)
    if data.warning.number.any() or not np.isfinite(data.qpos).all():
        raise RuntimeError(f"Numerical instability for {case.case_id}")
    idle = idle_end(case.motion, case.layout, case.speed, receipt, case.pair_gap_ms)
    delta = centers(data) - idle
    target = case.target
    others = [i for i in range(PUCKS) if i != target]
    touched = bool(impulse[target] >= IMPULSE_MIN)
    wrong = bool(np.any(impulse[others] >= IMPULSE_MIN))
    delta_y = float(delta[target, 1])
    max_other = float(max(np.linalg.norm(delta[others], axis=1)))
    success = touched and not wrong and delta_y >= PUSH_MIN
    result = dict(
        case_id=case.case_id, **asdict(case), shown_id=case.shown_id, event_id=case.event_id,
        receipt_id=receipt, selection=selection, chosen_body=chosen, abstained=selection is None,
        selected_correct=chosen == target, target_touch=touched, wrong_touch=wrong,
        target_delta_y_m=delta_y, other_max_delta_m=max_other,
        target_impulse_ns=float(impulse[target]), other_max_impulse_ns=float(max(impulse[others])),
        target_peak_n=float(peak_force[target]), first_target_s=first_contact[target],
        click_error_m=click_error, success=success, strict_success=success and max_other < PUSH_MIN,
    )
    if trace:
        result["trace"] = dict(pointer=point, history=history, receipt_xy=receipt_xy.tolist(),
                               frames=trajectory, idle_end=idle.tolist(), delta=delta.tolist(),
                               impulse=impulse.tolist(), peak_force=peak_force.tolist(),
                               first_contact_s=first_contact)
    return result
