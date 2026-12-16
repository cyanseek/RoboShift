"""Classify the observed item using only pixels and a fixed camera calibration."""
from __future__ import annotations

import numpy as np


def inspect_rgb(rgb: np.ndarray) -> str:
    """Classify a 2.5:1 overhead RGB frame. Ambiguous images always return unknown."""
    if (not isinstance(rgb, np.ndarray) or rgb.dtype != np.uint8
            or rgb.ndim != 3 or rgb.shape[2] != 3):
        return "unknown"
    h, w, _ = rgb.shape
    if h < 128 or w*2 != h*5:
        return "unknown"
    # Only inspect the neutral interior of the guide rails. The rails, painted
    # labels and any exterior annotations are excluded from the color test.
    lo, hi = round(.34*h), round(.66*h)
    patch = rgb[lo:hi]
    bright = patch.max(axis=2)
    mask = (bright > 110) & (bright - patch.min(axis=2) >= 68)
    v, u = np.nonzero(mask)
    if not len(u):
        return "unknown"
    u0, u1 = int(u.min()), int(u.max())
    v0, v1 = int(v.min()), int(v.max())
    width, height = u1 + 1-u0, v1 + 1-v0
    metres = 1.024 / w
    if not (.040 <= width*metres <= .052 and .036 <= height*metres <= .049):
        return "unknown"
    if len(u) < .88*width*height or v0 == 0 or v1 == hi-lo-1:
        return "unknown"
    # The optical axis is 55 mm past the middle pocket. A 2 mm guard band
    # keeps a doubtful edge observation from being accepted as a delivery.
    x = .055 + ((u0+u1+1)/2 - w/2)*metres
    if abs(x - .200) <= .053:
        return "received"
    if abs(x) <= .053:
        return "pending"
    return "unknown"

