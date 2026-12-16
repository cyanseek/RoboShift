"""Run an indoor trip, write a portable replay and optionally encode a silent H.264 video."""
import argparse
import bisect
import json
import math
from pathlib import Path
import subprocess

from PIL import Image

if __package__:
    from .courier import Courier, STATIONS
else:
    from courier import Courier, STATIONS


def video(bot, directory, ffmpeg):
    # Resample recorded states. No simulated input or position interpolation.
    fps = 10
    frames = bot.trajectory
    times = [f["time_s"] for f in frames]
    count = math.ceil(times[-1]*fps) + fps  # one second on the final state
    command = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
               "-f", "rawvideo", "-pixel_format", "rgb24", "-video_size", "960x540",
               "-framerate", str(fps), "-i", "-", "-an", "-c:v", "libx264",
               "-pix_fmt", "yuv420p", "-crf", "16", "-threads", "2", "-movflags",
               "+faststart", str(directory/"courier.mp4")]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as proc:
        for i in range(count):
            j = bisect.bisect_right(times, i/fps)
            rgb = bot._renderer().image(frames[:j])
            proc.stdin.write(rgb.tobytes())
        proc.stdin.close()
        if proc.wait() != 0:
            raise RuntimeError("H.264 encoding failed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("courier-run"))
    parser.add_argument("--layout", type=int, choices=range(5), default=1)
    parser.add_argument("--goals", nargs="+", choices=STATIONS, default=["East"])
    parser.add_argument("--no-replan", action="store_true")
    parser.add_argument("--video", action="store_true", help="Also encode courier.mp4 with FFmpeg")
    parser.add_argument("--ffmpeg", default="ffmpeg", help="Path to FFmpeg with libx264")
    args = parser.parse_args()

    c = Courier(args.layout)
    for goal in args.goals:
        result = c.drive(goal, replan=not args.no_replan)
        print(json.dumps({k: result[k] for k in ("goal", "station", "reason", "segment_steps",
                         "segment_time_s", "segment_distance_m", "segment_collisions",
                         "segment_reroutes")}))
        if not result["ok"]:
            break
    path = Path(c.save(args.output))
    for label, kind in (("detected", "obstacle"), ("detour", "reroute")):
        event = next((e for e in c.events if e["type"] == kind), None)
        if event:
            frames = [f for f in c.trajectory if f["steps"] <= event["steps"]]
            Image.fromarray(c._renderer().image(frames)).save(args.output/(label+".png"))
    Image.fromarray(c.image()).save(args.output/"final.png")
    if args.video:
        video(c, args.output, args.ffmpeg)
    print(path)


if __name__ == "__main__":
    main()
