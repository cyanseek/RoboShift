"""Create evaluator-only trajectories and delayed synthetic pointing events."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image

if __package__:
    from .davis_source import Annotations, source_options
else:
    from davis_source import Annotations, source_options

FPS = 24
LAGS = (6, 12, 24, 36)
MASK_DIGEST = "59646c4f14c82695857d12d6ac48437f22057b384f1d8a35ddf72a942be12582"


def decode(data):
    with Image.open(io.BytesIO(data)) as im:
        if im.mode not in {"P", "L"} or im.height != 480:
            raise ValueError("Expected indexed DAVIS 480p masks")
        return np.array(im)


def box_and_point(mask, track_id):
    """Project the box centre onto a labelled pixel. Ties use raster order."""
    inside = mask == track_id
    rows = np.flatnonzero(inside.any(axis=1))
    if not rows.size:
        return None, None
    cols = np.flatnonzero(inside.any(axis=0))
    x1, x2 = int(cols[0]), int(cols[-1]) + 1
    y1, y2 = int(rows[0]), int(rows[-1]) + 1
    x, y = (x1 + x2 - 1) // 2, (y1 + y2 - 1) // 2
    if not inside[y, x]:
        ys, xs = np.nonzero(inside[y1:y2, x1:x2])
        dist2 = (2 * xs + 1 - (x2 - x1)) ** 2 + (2 * ys + 1 - (y2 - y1)) ** 2
        index = int(dist2.argmin())
        x, y = x1 + int(xs[index]), y1 + int(ys[index])
    h, w = mask.shape
    return [x1 / w, y1 / h, x2 / w, y2 / h], (x, y)


def outcome(label, target):
    if label == 255:
        return "void"
    if label == 0:
        return "background"
    return "same" if label == target else "other"


def build(video, split, masks):
    height, width = masks[0].shape
    observed = set()
    for mask in masks:
        if mask.shape != (height, width):
            raise ValueError("Resolution changed")
        observed.update(map(int, np.flatnonzero(np.bincount(mask.ravel()))))
    ids = sorted(observed - {0, 255})
    if not ids:
        raise ValueError("No labelled instances")
    frames, starts = [], []
    for frame, mask in enumerate(masks):
        objects = []
        for slot, track_id in enumerate(ids):
            xyxy, pixel = box_and_point(mask, track_id)
            objects.append(dict(track_id=track_id, visible=xyxy is not None, xyxy=xyxy))
            if pixel is not None and frame + min(LAGS) < len(masks):
                starts.append((frame, slot, pixel))
        frames.append(dict(frame=frame, t_s=frame / FPS, objects=objects))
    trajectory = dict(video_id=video, split=split, fps=FPS, width=width, height=height,
                      frames=frames)
    queries = []
    for frame, slot, (x, y) in starts:
        track_id = ids[slot]
        if masks[frame][y, x] != track_id:
            raise ValueError("Invalid click")
        arrivals = []
        for lag in LAGS:
            end = frame + lag
            if end >= len(masks):
                continue
            visible = frames[end]["objects"][slot]["visible"]
            pixel = outcome(int(masks[end][y, x]), track_id)
            arrivals.append(dict(delay_s=lag / FPS, frame=end, target_visible=visible,
                                 pixel=pixel))
        queries.append(dict(video_id=video, split=split, frame=frame, t_s=frame / FPS,
                            point=[(x + .5) / width, (y + .5) / height],
                            track_id=track_id, common=len(arrivals) == len(LAGS),
                            arrivals=arrivals))
    return trajectory, queries


def line(record):
    return (json.dumps(record, separators=(",", ":"), allow_nan=False) + "\n").encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source_options(parser)
    parser.add_argument("--out", type=Path, default=Path("."))
    parser.add_argument("--sample", action="store_true", help="One multi-object dev clip")
    args = parser.parse_args()
    out = args.out / "sample" if args.sample else args.out
    out.mkdir(parents=True, exist_ok=True)
    with Annotations(args.archive, args.root, args.cache, args.fetch) as source:
        splits = source.splits()
        if args.sample:
            splits = {"bmx-bumps": splits["bmx-bumps"]}
        digest = hashlib.sha256()
        count = 0
        with (out / "trajectories.jsonl.tmp").open("wb") as tf, \
             (out / "queries.jsonl.tmp").open("wb") as qf:
            for video, split in splits.items():
                masks = []
                for data in source.masks(video):
                    digest.update(hashlib.sha256(data).digest())
                    masks.append(decode(data))
                count += len(masks)
                trajectory, queries = build(video, split, masks)
                tf.write(line(trajectory))
                qf.writelines(map(line, queries))
        if not args.sample and (count != 6208 or digest.hexdigest() != MASK_DIGEST):
            raise ValueError("Expected the original 6,208 DAVIS 2017 trainval 480p PNGs")
        manifest = {"videos": len(splits), "masks": count, "mask_digest": digest.hexdigest(),
                    "replay_fps": FPS, "lag_frames": list(LAGS), "sha256": {}}
        for name in ("trajectories.jsonl", "queries.jsonl"):
            file = out / name
            (out / (name + ".tmp")).replace(file)
            manifest["sha256"][name] = hashlib.sha256(file.read_bytes()).hexdigest()
        (out / "manifest.json").write_bytes(line(manifest))
        print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
