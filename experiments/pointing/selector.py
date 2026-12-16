"""Five deterministic pointing policies with identical public inputs.

A history is a chronological sequence of (time, sorted_xy) frames. Coordinates
can be in pixels or metres and times in any one consistent unit. The output
is the zero-based index in the final frame, or None to abstain.
"""
from __future__ import annotations

NAMES = ("latest", "gesture-nearest", "gesture-velocity",
         "displayed-nearest", "displayed-velocity")


def nearest(xy, point):
    x, y = point
    return min(range(len(xy)), key=lambda i: (xy[i][0]-x)**2 + (xy[i][1]-y)**2)


def choose(name, history, shown_id, event_id, pointer):
    """Identify one current detection without access to instance labels."""
    if name not in NAMES:
        raise ValueError("Unknown selector")
    if not history or not shown_id <= event_id <= history[-1][0]:
        raise ValueError("Expected displayed, gesture and receipt times in order")
    if any(a[0] >= b[0] for a,b in zip(history, history[1:])):
        raise ValueError("Frames must be chronological")
    if not history[-1][1]:
        return None
    if name == "latest":
        return nearest(history[-1][1], pointer)
    clock, update = name.split("-")
    anchor = event_id if clock == "gesture" else shown_id
    start = next((i for i,frame in enumerate(history) if frame[0] == anchor), None)
    if start is None:
        raise ValueError("Missing anchor frame")
    t, xy = history[start]
    if not xy:
        return None
    index = nearest(xy, pointer)
    x, y = xy[index]
    vx = vy = 0.0
    gain = 1.0
    for t2, xy in history[start+1:]:
        if not xy:
            continue
        dt = t2-t
        index = nearest(xy, (x+vx*dt, y+vy*dt))
        x2, y2 = xy[index]
        if update == "velocity":
            vx = gain*((x2-x)/dt)+(1-gain)*vx
            vy = gain*((y2-y)/dt)+(1-gain)*vy
            gain = 0.8
        t, x, y = t2, x2, y2
    return index
