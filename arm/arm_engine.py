"""Six-cell Franka station. Control uses only the calibrated RGB survey."""
from __future__ import annotations

from itertools import permutations
import json
from pathlib import Path
from time import perf_counter

import mujoco as mj
import numpy as np
from PIL import Image, ImageDraw, ImageFont

if __package__:
    from . import panda_station as rig
else:
    import panda_station as rig

SLOTS = tuple(rig.POINTS)
COLORS = rig.COLORS
UNKNOWN = "unknown"
_FOCAL = rig.H / (2 * np.tan(np.deg2rad(rig.FOV) / 2))
_AXES = rig.axes(rig.VIEW, rig.AIM)


def _pixel(x, y, z=rig.HEIGHT):
    u, v, w = _AXES @ (np.array([x, y, z]) - rig.VIEW)
    return np.array([rig.W / 2 - _FOCAL * u / w, rig.H / 2 + _FOCAL * v / w])


def _table(u, v, z=rig.HEIGHT):
    ray = _AXES.T @ [(u - rig.W / 2) / _FOCAL, (rig.H / 2 - v) / _FOCAL, -1.]
    return (rig.VIEW + ray * ((z - rig.VIEW[2]) / ray[2]))[:2]


def slot_points():
    """Normalized coordinates in the image, origin top left."""
    return {s: tuple(map(float, _pixel(*xy) / [rig.W, rig.H])) for s, xy in rig.POINTS.items()}


def slot_at(x, y):
    if not (0 <= x <= 1 and 0 <= y <= 1):
        return None
    xy = _table(x * rig.W, y * rig.H, 0.)
    return next((s for s, center in rig.POINTS.items() if abs(xy - center).max() < .078), None)


def _annotate(rgb):
    im = Image.fromarray(rgb)
    draw = ImageDraw.Draw(im)
    font = ImageFont.load_default(size=17)
    for slot, (x, y) in rig.POINTS.items():
        u, v = _pixel(x + .055, y - .054, 0.)
        color = "#174954" if len(slot) == 1 else "#27394b"
        draw.rounded_rectangle((u-15, v-12, u+15, v+12), radius=5, fill=color)
        draw.text((u, v), slot, font=font, fill="white", anchor="mm")
    return np.array(im)


def read_rgb(rgb):
    """Return occupancy, observed planar coordinates and heuristic confidence."""
    if rgb.shape != (rig.H, rig.W, 3) or rgb.dtype != np.uint8:
        raise ValueError("Expected unscaled uint8 RGB overhead image")
    if np.ptp(rgb) < 24:
        return dict.fromkeys(SLOTS, UNKNOWN), {}, dict.fromkeys(SLOTS, 0.)
    labels, estimates, scores = {}, {}, {}
    for slot, center in rig.POINTS.items():
        u, v = np.rint(_pixel(*center)).astype(int)
        tile = rgb[v-40:v+40, u-40:u+40].astype(np.int16)
        r, g, b = tile.transpose(2, 0, 1)
        masks = [(r - np.maximum(g, b) > 75) & (r > 158),
                 (b - np.maximum(r, g) > 72) & (b > 158),
                 (g - np.maximum(r, b) > 65) & (g > 145),
                 (np.minimum(r, g) - b > 75) & (np.abs(r-g) < 80) & (g > 150)]
        counts = np.array([np.count_nonzero(m) for m in masks])
        winner = int(counts.argmax())
        evidence = int(counts[winner])
        if evidence > 750 and counts.sum() - evidence < 70:
            ys, xs = np.nonzero(masks[winner])
            a, c = np.percentile(xs, [1, 99])
            d, e = np.percentile(ys, [1, 99])
            estimates[slot] = _table(u - 40 + (a + c + 1) / 2, v - 40 + (d + e + 1) / 2)
            labels[slot] = COLORS[winner]
            scores[slot] = min(1., evidence / 1800.)
        elif evidence < 24 and np.mean((tile.min(axis=2) >= 145) & (np.ptp(tile, axis=2) < 58)) > .84:
            labels[slot], scores[slot] = None, .98
        else:
            labels[slot], scores[slot] = UNKNOWN, 0.
    return labels, estimates, scores

class Station:
    slot_points = staticmethod(slot_points)
    slot_at = staticmethod(slot_at)

    def __init__(self, layout=0, *, detail=False, handoff=False):
        if isinstance(layout, (int, np.integer)):
            if not 0 <= layout < 24:
                raise ValueError("Expected layout number in [0, 23]")
            layout = list(permutations(COLORS))[layout]
        self.layout = tuple(layout)
        if sorted(self.layout) != sorted(COLORS):
            raise ValueError("Expected each of the four parcel colours exactly once")
        self.detail = detail
        self.handoff = handoff
        self._pending = {}
        self._serial = 0
        self._model = m = rig.model_for(self.layout, detail, handoff)
        self._data = d = mj.MjData(m)
        self._ik = rig.Kinematics(m)
        self._waypoint = rig.HOME.copy()
        # Initialize only the seven robot joints and two fingers.
        d.qpos[:7] = self._ik.inverse(self._waypoint)
        d.qpos[7:9] = .04
        d.ctrl[:7] = d.qpos[:7]
        d.ctrl[7] = 255.
        mj.mj_step(m, d, nstep=100)
        mj.mj_forward(m, d)
        self._renderer = None
        self.confidence = {}
        self.history = []
        self._p = {m.geom(f"carton_{i}").id: i for i in range(4)}
        self._finger = {m.body("left_finger").id: 1, m.body("right_finger").id: 2}
        self._robot = set(range(1, m.body("right_finger").id + 1))
        self._trace = []
        self._record("start")

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self):
        if self._renderer is not None:
            self._renderer.close()
            self._renderer = None

    def image(self, camera="overhead", *, labels=True):
        if self._renderer is None:
            self._renderer = mj.Renderer(self._model, height=rig.H, width=rig.W)
        self._renderer.update_scene(self._data, camera=camera)
        rgb = self._renderer.render()
        return _annotate(rgb) if labels and camera == "overhead" else rgb

    def observe(self, rgb=None):
        occupancy, _, self.confidence = read_rgb(self.image() if rgb is None else rgb)
        return occupancy

    def truth(self):
        """Evaluator only. No perception or action method calls this."""
        out = dict.fromkeys(SLOTS)
        for i, color in enumerate(self.layout):
            pos = self._data.body(f"parcel_{i}").xpos
            for name, xy in rig.POINTS.items():
                if abs(pos[:2] - xy).max() < .05 and .008 < pos[2] < .039:
                    out[name] = color if out[name] is None else "conflict"
        return out

    @property
    def time(self):
        return float(self._data.time)

    def _record(self, phase):
        m, d = self._model, self._data
        flags = [0] * 4
        for a, b in d.contact.geom:
            if a in self._p:
                a, b = b, a
            if b in self._p and (body := m.geom_bodyid[a]) in self._robot:
                flags[self._p[b]] |= self._finger.get(body, 4)
        self._trace.append((d.time, phase, d.ctrl.copy(), d.qpos.copy(), flags))

    def _command(self, phase, robot_angles, jaw):
        d, m = self._data, self._model
        d.ctrl[:7] = robot_angles
        d.ctrl[7] = jaw
        mj.mj_step(m, d, nstep=rig.REPEAT)
        self._record(phase)

    def _go(self, phase, goal, closed=False, speed=.28):
        goal = np.asarray(goal)
        delta = goal - self._waypoint
        duration = max(.30, np.linalg.norm(delta) / speed)
        count = int(np.ceil(duration / rig.PERIOD))
        for i in range(1, count + 1):
            s = i / count
            target = self._waypoint + delta * (s*s*(3 - 2*s))
            self._command(phase, self._ik.inverse(target), 0. if closed else 255.)
        self._waypoint = goal.copy()

    def _hold(self, phase, duration, closed=False):
        ref = self._data.ctrl[:7].copy()
        for _ in range(round(duration / rig.PERIOD)):
            self._command(phase, ref, 0. if closed else 255.)

    def _transfer(self, xy, target):
        high = .146
        self._go("approach", [*xy, high])
        self._go("descend", [*xy, .022], speed=.21)
        self._hold("align", .30)
        self._hold("close", .36, True)
        self._go("lift", [*xy, high], True, speed=.22)
        self._hold("clear", .14, True)
        self._go("carry", [*target, high], True, speed=.26)
        self._go("lower", [*target, .026], True, speed=.21)
        self._hold("settle", .30, True)
        self._hold("release", .32)
        self._go("withdraw", [*target, high])
        self._go("park", rig.HOME)
        self._hold("inspect", .28)
        mj.mj_forward(self._model, self._data)

    def move(self, src, dst):
        start = perf_counter()
        ts = self.time
        idx = len(self._trace)
        before, poses, self.confidence = read_rgb(self.image())
        after, reason = before.copy(), "ok"
        if src not in SLOTS or dst not in SLOTS or src == dst:
            reason = "invalid_slot"
        elif UNKNOWN in before.values():
            reason = "uncertain"
        elif before[src] is None:
            reason = "empty_source"
        elif before[dst] is not None:
            reason = "occupied"
        else:
            self._transfer(poses[src], rig.POINTS[dst])
            after = self.observe()
            expected = dict(before)
            expected[src], expected[dst] = None, before[src]
            if after != expected:
                reason = "verification_failed"
        trace = self._trace[idx:]
        bilateral = sum(any((c & 3) == 3 for c in row[4]) for row in trace)
        result = dict(src=src, dst=dst, ok=reason == "ok", reason=reason, before=before,
                      after=after, sim_seconds=round(self.time-ts, 6), wall_seconds=perf_counter()-start,
                      bilateral_samples=bilateral, start_tick=idx-1, end_tick=len(self._trace)-1)
        self.history.append(result)
        return result

    def _slide(self, slot, part, target, duration=.72):
        """Drive a separate lift motor while keeping the arm parked."""
        i = self._model.actuator(part + "_" + slot).id
        ctrl = self._data.ctrl
        initial = ctrl[i]
        n = round(duration / rig.PERIOD)
        for tick in range(1, n + 12):
            u = min(1., tick / n)
            ctrl[i] = initial + (target-initial) * u*u*(3-2*u)
            self._command(part + "_" + slot, ctrl[:7], 255.)

    def _dock(self, slot, returning, color):
        start, ts, idx = perf_counter(), self.time, len(self._trace) - 1
        before = self.observe()
        if UNKNOWN in before.values():
            raise ValueError("uncertain")
        if returning:
            if before[slot] is not None:
                raise ValueError("occupied")
            self._slide(slot, "cover", 0.)
            self._slide(slot, "lift", 0.)
        else:
            if before[slot] is None:
                raise ValueError("empty_source")
            self._slide(slot, "lift", -.13)
            self._slide(slot, "cover", -.148)
        mj.mj_forward(self._model, self._data)
        after = self.observe()
        expected = dict(before)
        expected[slot] = color if returning else None
        ok = after == expected
        event = dict(src="dock" if returning else slot, dst=slot if returning else "dock",
                     ok=ok, reason="ok" if ok else "dock_verification_failed",
                     before=before, after=after, start_tick=idx, end_tick=len(self._trace)-1,
                     sim_seconds=round(self.time-ts, 6), wall_seconds=perf_counter()-start,
                     operation="checkin" if returning else "checkout")
        self.history.append(event)
        if not ok:
            raise RuntimeError(event["reason"])
        return event

    def checkout(self, slot):
        """Lower a loaded tray; the closed cover can receive another package."""
        if not self.handoff or slot not in ("A", "B"):
            raise ValueError("requires handoff=True and an A/B dock")
        if slot in self._pending:
            raise ValueError("dock_busy")
        event = self._dock(slot, False, None)
        self._serial += 1
        token = f"{slot}-{self._serial:06}"
        self._pending[slot] = (token, event["before"][slot])
        return token

    def checkin(self, slot, token):
        """Only the same physical lift can bring its cargo back."""
        if slot not in self._pending or self._pending[slot][0] != token:
            raise ValueError("invalid_token")
        result = self._dock(slot, True, self._pending[slot][1])
        del self._pending[slot]
        return result

    def save(self, path):
        """Write the control stream, actual state, contact evidence and action boundaries."""
        path = Path(path)
        ts, phases, controls, states, contacts = zip(*self._trace)
        with path.open("wb") as stream:
            np.savez_compressed(stream, time=ts, phase=phases, ctrl=controls, qpos=states,
                                contact=np.asarray(contacts, np.uint8), layout=self.layout,
                                history=json.dumps(self.history), detail=self.detail, handoff=self.handoff,
                                mujoco=mj.__version__, step=rig.DT, repeat=rig.REPEAT)
        return path
