"""Short, bounded previews built from recorded simulator states. Rendering only."""
from __future__ import annotations
import base64
from io import BytesIO


def jpg(rgb):
    from PIL import Image
    stream = BytesIO()
    Image.fromarray(rgb).save(stream, format="JPEG", quality=84)
    return base64.b64encode(stream.getvalue()).decode("ascii")


def arm_preview(station, bounds, command):
    import mujoco as mj
    import numpy as np
    model = station._model
    replay = mj.MjData(model)
    first, last = bounds
    view = "dock" if command in ("load", "unload") else "side"
    with mj.Renderer(model, width=512, height=384) as canvas:
        for i in np.linspace(first, last, 18, dtype=int):
            tick, phase, ctrl, qpos, flags = station._trace[i]
            replay.time = tick
            replay.qpos[:] = qpos
            replay.ctrl[:] = ctrl
            mj.mj_forward(model, replay)
            canvas.update_scene(replay, camera=view)
            yield jpg(canvas.render())


def navigation(cart, bounds):
    import numpy as np
    from PIL import Image
    scene = cart._renderer()
    for i in np.linspace(*bounds, 18, dtype=int):
        frame = scene.image(cart.trajectory[:i+1])
        yield jpg(np.asarray(Image.fromarray(frame).resize((480, 270))))


def lengths(shift):
    return len(shift.arm._trace)-1, len(shift.cart.trajectory)-1


class Preview:
    def __init__(self, shift, start, command):
        self.shift = shift
        self.revision = shift.epoch
        self.step = shift.history[-1]["after"]["step"]
        self.op = command.split()[0].lower() if command.strip() else ""
        self.frames = None
        end = lengths(shift)
        self.view = "arm" if end[0] > start[0] else ("cart" if end[1] > start[1] else None)
        ix = int(self.view == "cart")
        self.bounds = (start[ix], end[ix])

    def render(self):
        if not self.frames and self.view:
            self.frames = list(arm_preview(self.shift.arm, self.bounds, self.op) if self.view == "arm"
                               else navigation(self.shift.cart, self.bounds))
        return dict(view=self.view, revision=self.revision, step=self.step, frames=self.frames or [])
