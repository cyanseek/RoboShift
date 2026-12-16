"""Record supplemental sets once. Every image is an unmodified MuJoCo frame."""
from __future__ import annotations
import argparse
import hashlib
from io import BytesIO
import json
from pathlib import Path

from PIL import Image

from receiver.evaluate import STRESS
from receiver.station import SURFACES
from receiver.model import PALETTE
from .belt import Station

NEW = tuple((mu, mass, y) for mass in (.074, .095) for y in (-.018, .018) for mu in (.063, .110))
COLORS = ("red", "blue", "green", "amber")


class Alternate(Station):
    @staticmethod
    def _surface(layout):
        return NEW[layout]


class Border(Station):
    @staticmethod
    def _surface(layout):
        return STRESS[layout]


def series(dev, lost, folder):
    dev.release()
    rows = []
    for step in range(3):
        if step:
            dev.pulse(step == 1 and lost)
        buf = BytesIO()
        Image.fromarray(dev.image()).save(buf, format="PNG")
        payload = buf.getvalue()
        key = hashlib.sha256(payload).hexdigest()
        file = folder / "images" / (key+".png")
        if not file.exists():
            file.write_bytes(payload)
        elif payload != file.read_bytes():
            raise ValueError("Frame does not match its name")
        rows.append(dict(image=key, view=dev.inspect(), truth=dev.truth(), pulse=dev._events[-1],
                         belt_m=float(dev._d.joint("belt").qpos[0])))
    return rows


def build(out):
    out.mkdir(exist_ok=False, parents=True)
    (out / "images").mkdir()
    for key, cls, parameters in (("recolor", Station, SURFACES), ("new", Alternate, NEW), ("border", Border, STRESS)):
        settings = []
        for surface, values in enumerate(parameters):
            if key == "border":
                color = tuple(PALETTE)[surface % len(PALETTE)]
            else:
                color = COLORS[(surface//2 + int(key == "recolor")) % 4]
            for lost in (False, True):
                with cls(surface, color) as dev:
                    states = series(dev, lost, out)
                settings.append(dict(surface=surface, spec=values, color=color, dropped=lost, states=states))
            print(key, surface, [s["view"] for s in states], flush=True)
        (out/(key+".json")).write_bytes((json.dumps(settings, indent=2)+"\n").encode("utf-8"))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    build(p.parse_args().folder)
