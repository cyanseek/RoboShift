"""Reintegrate exact actuator commands for evaluator-only video and audit artifacts."""
from __future__ import annotations

import copy
import json
from pathlib import Path
import shutil
import subprocess
import sys

import mujoco as mj
import numpy as np
from PIL import Image

from . import model as plant
from .vision import inspect_rgb


def _encode(frames: list[np.ndarray], output: Path) -> str:
    ffmpeg = shutil.which("ffmpeg")
    local = Path(sys.prefix) / "Library" / "bin" / "ffmpeg.exe"
    if ffmpeg is None and local.is_file():
        ffmpeg = str(local)
    if ffmpeg:
        cmd = [
            ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo",
            "-pixel_format", "rgb24", "-video_size", f"{plant.WIDTH}x{plant.HEIGHT}",
            "-framerate", "25", "-i", "pipe:0", "-an", "-c:v", "libx264",
            "-pix_fmt", "yuv420p", "-threads", "1", "-crf", "16", "-movflags",
            "+faststart", str(output / "replay.mp4"),
        ]
        with subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as proc:
            try:
                for frame in frames:
                    proc.stdin.write(frame.tobytes())
                proc.stdin.close()
            except BrokenPipeError:
                pass
            if proc.wait() == 0:
                return "replay.mp4"
    images = [Image.fromarray(a).quantize(colors=128, dither=Image.Dither.NONE) for a in frames]
    images[0].save(output / "replay.gif", save_all=True, append_images=images[1:], duration=40, loop=0)
    return "replay.gif"


def save_run(receiver, output: Path, *, video: bool = True) -> Path:
    """Write raw RGBs and dynamics logs. Do not expose the log to a policy."""
    output.mkdir(parents=True, exist_ok=True)
    m = receiver._m
    data = mj.MjData(m)
    mj.mj_forward(m, data)
    frames = []
    captures = {}
    step, checked = 0, 0
    with mj.Renderer(m, height=plant.HEIGHT, width=plant.WIDTH) as renderer:
        def capture(name=None):
            # Render a copy. Additional forward calls must not affect the rollout.
            state = copy.copy(data)
            mj.mj_forward(m, state)
            renderer.update_scene(state, camera="inspection")
            rgb = renderer.render().copy()
            if name:
                Image.fromarray(rgb).save(output / f"{name}.png")
                captures[name] = dict(ms=round(data.time*1000), observation=inspect_rgb(rgb))
            return rgb

        start = capture("loaded")
        if video:
            frames.append(start)
        for event in receiver._events:
            launch = event["stage"] == "release"
            program = plant.release_command if launch else plant.recover_command
            count = round((event["end_ms"]-event["start_ms"])/(1000*plant.STEP))
            for i in range(count):
                data.ctrl[:] = program(i*plant.STEP)
                mj.mj_step(m, data)
                step += 1
                if step % 10 == 0:
                    reference = receiver._samples[step//10]
                    if (not np.allclose(reference["qpos"], data.qpos, atol=1e-11, rtol=0)
                            or not np.allclose(reference["qvel"], data.qvel, atol=1e-11, rtol=0)):
                        raise ValueError(f"Physical replay diverged at step {step}")
                    checked += 1
                if video and step % 20 == 0:
                    frames.append(capture())
            mj.mj_forward(m, data)
            capture("released" if launch else "recovered")
        last = capture("final")
    if not np.allclose(receiver._d.qpos, data.qpos, atol=1e-11, rtol=0):
        raise ValueError("Final physical state differs")
    if receiver._image is not None and not np.array_equal(last, receiver._image):
        raise ValueError("Final RGB differs from the inspection camera")
    movie = _encode(frames, output) if video else None
    trace = dict(
        mujoco=mj.__version__, layout=receiver._layout, kit=receiver._kit,
        step_ms=2, sample_ms=20, video=movie, video_fps=25 if movie else None,
        checked_samples=checked, captures=captures, events=receiver._events,
        qpos_fields=["belt_m", "ram_m", "x_m", "y_m", "z_m", "qw", "qx", "qy", "qz"],
        qvel_fields=["belt_mps", "ram_mps", "vx", "vy", "vz", "wx", "wy", "wz"],
        ctrl_fields=["ram_m", "belt_m"], samples=receiver._samples, truth=receiver.truth(),
    )
    (output / "trace.json").write_text(json.dumps(trace, indent=2, allow_nan=False,
                                                   ensure_ascii=False)+"\n", encoding="utf-8")
    return output

