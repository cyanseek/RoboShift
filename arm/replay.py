"""Replay actuator controls with MuJoCo and verify every sampled state and contact."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess

import mujoco as mj
import numpy as np
from PIL import Image, ImageDraw, ImageFont

if __package__:
    from .arm_engine import Station, _annotate, rig, SLOTS
else:
    from arm_engine import Station, _annotate, rig, SLOTS


def checked_replay(path, visit=None):
    """Resimulate using actuator targets, never set a body to its stored state."""
    with np.load(path, allow_pickle=False) as raw:
        data = dict(raw)
    if int(data["repeat"]) != rig.REPEAT or float(data["step"]) != rig.DT:
        raise ValueError("Simulation rate mismatch")
    history = json.loads(str(data["history"]))
    boundaries = {r["end_tick"] for r in history if r["end_tick"] > r["start_tick"]}
    ticks = range(len(data["time"]))
    peak = 0.
    with Station(data["layout"].tolist(), detail=bool(data["detail"]),
                 handoff=bool(data.get("handoff", False))) as s:
        for tick in ticks:
            if tick:
                command = data["ctrl"][tick]
                s._data.ctrl[8:] = command[8:]
                s._command(str(data["phase"][tick]), command[:7], command[7])
            current = s._trace[-1]
            err = float(np.abs(current[3] - data["qpos"][tick]).max())
            peak = max(peak, err)
            if err > 1e-8 or not np.isfinite(err):
                raise ValueError(f"State mismatch at tick {tick}: {err}")
            if current[0] != data["time"][tick] or not np.array_equal(current[4], data["contact"][tick]):
                raise ValueError(f"Time/contact mismatch at tick {tick}")
            if tick in boundaries:
                mj.mj_forward(s._model, s._data)
            if visit:
                visit(s, tick, history)
        return {"ticks": len(ticks), "max_abs_error": peak, "mujoco": mj.__version__,
                "simulated_s": round(s.time - float(data["time"][0]), 6), "final": s.truth()}


def _paint(wide, top, tick, phase, elapsed, history):
    canvas = Image.new("RGB", (1280, 720), "#131d28")
    canvas.paste(Image.fromarray(wide), (0, 72))
    overhead = Image.fromarray(_annotate(top)).resize((472, 354), Image.Resampling.LANCZOS)
    canvas.paste(overhead, (788, 104))
    draw = ImageDraw.Draw(canvas)
    fonts = {k: ImageFont.load_default(size=k) for k in (16, 19, 22, 24, 32)}
    def put(x, y, text, size=19, color="#ebeff4"):
        draw.text((x, y), text, fill=color, font=fonts[size], anchor="lm")
    action = next((a for a in history if a["start_tick"] < max(tick, 1) <= a["end_tick"]
                   and a["end_tick"] > a["start_tick"]), {})
    put(22, 36, "PARCEL STATION", 24)
    put(275, 36, "FRANKA PANDA     /     MuJoCo simulation", 19, "#acbed0")
    put(1043, 36, f"{elapsed:06.2f} s   /   {tick:04d}", 19, "#8ddbbe")
    put(788, 81, "OVERHEAD CAMERA", 16, "#acbed0")
    src, dst = action.get("src", ""), action.get("dst", "")
    put(793, 501, action.get("operation", "transfer").upper(), 16, "#acbed0")
    put(793, 543, f"{src}   to   {dst}", 32)
    put(1026, 501, "PHASE", 16, "#acbed0")
    put(1026, 543, phase.upper(), 24, "#8ddbbe")
    for i, slot in enumerate(SLOTS):
        x = 791 + i * 78
        selected = slot == src or slot == dst
        draw.rounded_rectangle((x, 591, x + 68, 644), radius=8,
                               fill="#315e5a" if selected else "#223343")
        put(x + 20, 617, slot, 22, "#aefbe0" if selected else "#d9e2ea")
    put(22, 686, "ACTUATOR REPLAY      /      Continuous physics      /      1x simulation time", 16, "#acbed0")
    return canvas


def replay(path, *, movie=None, poses=None, ffmpeg="ffmpeg", stride=2):
    """Optionally export synchronized views and actual world-space link poses."""
    if stride not in (1, 2, 5, 10):
        raise ValueError("Choose a stride dividing 50 Hz")
    pipe, renderer, render_data = None, None, None
    rows = []
    if movie:
        pipe = subprocess.Popen(
            [str(ffmpeg), "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
             "-s", "1280x720", "-r", str(50 // stride), "-i", "-", "-an", "-threads", "2",
             "-vcodec", "libx264", "-crf", "19", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
             str(movie)], stdin=subprocess.PIPE)
    header = {}

    def sample(s, tick, history):
        nonlocal renderer, render_data
        if tick % stride:
            return
        m = s._model
        if render_data is None:
            render_data = mj.MjData(m)
            header.update(layout=s.layout, hz=50 // stride, pose="x y z qw qx qy qz", unit="m",
                          bodies=[m.body(i).name for i in range(1, m.nbody)])
        mj.mj_copyData(render_data, m, s._data)
        mj.mj_forward(m, render_data)
        phase = s._trace[-1][1]
        if poses:
            transforms = np.column_stack((render_data.xpos[1:], render_data.xquat[1:]))
            rows.append([tick, phase, render_data.qpos[:9].round(7).tolist(),
                         transforms.round(7).tolist(), s._trace[-1][4]])
        if pipe:
            if renderer is None:
                renderer = mj.Renderer(m, rig.H, rig.W)
            camera = "dock" if phase.startswith(("lift_", "cover_")) else "wide"
            renderer.update_scene(render_data, camera=camera)
            wide = renderer.render()
            renderer.update_scene(render_data, camera="overhead")
            top = renderer.render()
            image = _paint(wide, top, tick, phase, tick * rig.PERIOD, history)
            pipe.stdin.write(image.tobytes())

    try:
        report = checked_replay(path, sample if movie or poses else None)
    finally:
        if renderer is not None:
            renderer.close()
        if pipe:
            pipe.stdin.close()
            status = pipe.wait()
            if status:
                raise RuntimeError(f"FFmpeg failed with status {status}")
    if poses:
        header.update(frames=rows, columns=["tick", "phase", "robot_qpos", "body_poses", "contacts"])
        Path(poses).write_text(json.dumps(header, separators=(",", ":")), encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--movie", type=Path)
    parser.add_argument("--poses", type=Path)
    parser.add_argument("--ffmpeg", default="ffmpeg")
    parser.add_argument("--stride", default=2, type=int)
    print(json.dumps(replay(**vars(parser.parse_args())), indent=2))
