"""One dock per service request. All motion is produced by actuators and contacts."""
from __future__ import annotations

from numbers import Integral
from pathlib import Path

import mujoco as mj
import numpy as np

from . import model as plant
from .vision import inspect_rgb


# Adjacent pairs have identical visible initial conditions. Only the hidden
# coefficient of sliding friction differs. No outcomes are stored here.
SURFACES = (
    (.062, .085, .000), (.115, .085, .000),
    (.105, .085, .012), (.065, .085, .012),
    (.060, .085, -.014), (.120, .085, -.014),
    (.125, .085, .018), (.068, .085, .018),
)
RELEASE_STEPS = 1000
RECOVER_STEPS = 1300


class Receiver:
    """Single-use physical service. Forward only release, inspect and recover to a policy."""

    @staticmethod
    def _surface(layout: int):
        return SURFACES[layout % len(SURFACES)]

    def __init__(self, layout: int, kit: str):
        if not isinstance(layout, Integral) or isinstance(layout, bool) or layout < 0:
            raise ValueError("layout must be a nonnegative integer")
        self._layout = int(layout)
        self._kit = kit
        friction, mass, offset = self._surface(self._layout)
        self._m, self._d = plant.build(friction, kit, mass, offset)
        self._released = self._recovered = self._closed = False
        self._renderer = None
        self._image = None
        self._events = []
        self._samples = []
        self._record("loaded", 0., 0.)

    def _record(self, stage, ram_impulse, belt_impulse):
        self._samples.append(dict(ms=round(self._d.time*1000), stage=stage,
                                  qpos=self._d.qpos.tolist(), qvel=self._d.qvel.tolist(),
                                  ctrl=self._d.ctrl.tolist(), ram_impulse_ns=ram_impulse,
                                  belt_abs_shear_ns=belt_impulse))

    def _motion(self, stage, program, steps):
        if self._closed:
            raise RuntimeError("Receiver is closed")
        m, d = self._m, self._d
        item, ram, belt = (m.geom(n).id for n in ("item", "face", "surface"))
        wrench = np.zeros(6)
        ram_impulse = belt_shear = 0.
        start = round(d.time*1000)
        for i in range(steps):
            d.ctrl[:] = program(i*plant.STEP)
            mj.mj_step(m, d)
            for k in range(d.ncon):
                a, b = d.contact[k].geom
                if item not in (a, b):
                    continue
                other = a if b == item else b
                mj.mj_contactForce(m, d, k, wrench)
                if other == ram:
                    ram_impulse += float(max(wrench[0], 0.))*plant.STEP
                elif other == belt:
                    belt_shear += float(np.hypot(wrench[1], wrench[2]))*plant.STEP
            if (i+1) % 10 == 0:
                self._record(stage, ram_impulse, belt_shear)
        mj.mj_forward(m, d)
        if d.warning.number.any() or not np.isfinite(d.qpos).all():
            raise RuntimeError("MuJoCo instability")
        self._events.append(dict(stage=stage, start_ms=start, end_ms=round(d.time*1000),
                                 ram_impulse_ns=ram_impulse, belt_abs_shear_ns=belt_shear))
        self._image = None

    def release(self) -> dict:
        """Run the same two-second launch pulse in every layout."""
        if self._released:
            raise RuntimeError("One release per service request")
        self._motion("release", plant.release_command, RELEASE_STEPS)
        self._released = True
        return {"status": "sent"}

    def recover(self) -> dict:
        """Advance the belt one pitch. This operation is blind to package position."""
        if not self._released or self._recovered:
            raise RuntimeError("A single belt advance is available after release")
        self._motion("recover", plant.recover_command, RECOVER_STEPS)
        self._recovered = True
        return {"status": "sent"}

    def image(self) -> np.ndarray:
        """Return an unannotated copy of the actual MuJoCo RGB render."""
        if self._closed:
            raise RuntimeError("Receiver is closed")
        if self._image is None:
            if self._renderer is None:
                self._renderer = mj.Renderer(self._m, height=plant.HEIGHT, width=plant.WIDTH)
            self._renderer.update_scene(self._d, camera="inspection")
            self._image = self._renderer.render().copy()
        return self._image.copy()

    def inspect(self) -> str:
        """Only pixels cross the observation boundary."""
        return inspect_rgb(self.image())

    def truth(self) -> dict:
        """Evaluator only. Check full footprint, settled motion and support height."""
        geom = self._m.geom("item")
        pose = self._d.geom("item")
        x, y, z = map(float, pose.xpos)
        half = np.abs(pose.xmat.reshape(3, 3)) @ geom.size
        twist = self._d.joint("cargo").qvel
        speed = float(np.linalg.norm(twist[:3]))
        stable = speed < .005 and np.linalg.norm(twist[3:]) < .05
        on_belt = abs(y) + float(half[1]) < .079 and abs(z-float(half[2])) < .002
        settled = bool(stable and on_belt)
        received = settled and abs(x-plant.RECEIVED) + float(half[0]) <= plant.HALF_ZONE
        pending = settled and abs(x-plant.PENDING) + float(half[0]) <= plant.HALF_ZONE
        overrun = x+float(half[0]) > plant.RECEIVED+plant.HALF_ZONE
        loaded = settled and x < -.15 and not self._released
        status = ("received" if received else "pending" if pending else "overrun" if overrun
                  else "loaded" if loaded else "unknown")
        return dict(status=status, received=received, pending=pending, wrong_bin=overrun,
                    overrun=overrun, settled=settled, x_m=x, y_m=y, z_m=z,
                    speed_mps=speed, released=self._released, recovered=self._recovered)

    def save(self, directory: str | Path = "receiver-run", *, video: bool = True) -> Path:
        from .record import save_run
        return save_run(self, Path(directory), video=video)

    def close(self):
        if self._renderer is not None:
            self._renderer.close()
            self._renderer = None
        self._closed = True

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

