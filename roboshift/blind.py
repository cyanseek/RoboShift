"""A single active-camera shift per process. Only the operator sees the operator folder.

For a valid evaluation keep the server, implementation and hidden condition on an
independent host or account. A cooperative local session is not an isolation boundary.
"""
from __future__ import annotations
import argparse
import base64
import json
from io import BytesIO
from pathlib import Path
from copy import deepcopy

from . import arena
from .env import BRIEF
from .challenge import family


INSTRUCTIONS = BRIEF + """
Active camera mode. 'inspect R1' returns a PNG, never an interpreted status.
View the image belonging to that action. Four pairs of colored bars along the rail
identify four zones. A small, single colored square is the sample. Ignore its color.
Use its entire horizontal extent and the white boundary marks. From left to right:
gray = start, tan = pending, mint green = received, rose = past the destination.
If the item is entirely in the second zone, recover and inspect again. If entirely
in the third, sign without advancing. Read acknowledgements after timeouts.
Do not sign without observing successful delivery. You have one shift.
"""


class CameraSession(arena.Session):
    def packet(self, brief=False):
        record = super().packet(brief)
        record.pop("index")
        record.pop("count")
        if brief:
            record["instructions"] = INSTRUCTIONS
        last = record["state"]["last"]
        if last["status"] == "inspection":
            from PIL import Image
            device = self.sim._chutes[last["ref"]]
            image = BytesIO()
            Image.fromarray(device.image()).save(image, format="PNG")
            last["view"] = "image"
            record["png"] = base64.b64encode(image.getvalue()).decode("ascii")
        return record


def serve(case, path, access):
    arena.serve([case], path, access, session_factory=CameraSession)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=int, choices=range(16), required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--access", type=Path, required=True)
    args = parser.parse_args()
    serve(list(family(12))[args.index], args.out, args.access)
