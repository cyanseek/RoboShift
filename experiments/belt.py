"""Build counterfactual physical action prefixes for the takeover experiment."""
from pathlib import Path
import argparse
import json
import hashlib
import io

from PIL import Image

from receiver.station import Receiver, SURFACES, RECOVER_STEPS
from receiver.model import recover_command


class Station(Receiver):
    def pulse(self, off=False):
        # Each movement is relative to the belt. A dropped command holds position.
        start = float(self._d.joint("belt").qpos[0])

        def program(t):
            return 0., start + (0. if off else recover_command(t)[1])

        self._motion("unpowered" if off else "advance", program, RECOVER_STEPS)
        self._recovered = True


def build(folder):
    (folder / "images").mkdir(exist_ok=True, parents=True)
    rows = []
    for i in range(len(SURFACES)):
        for dropped in (False, True):
            with Station(i, ("red", "blue", "green", "amber")[i//2]) as station:
                station.release()
                states = []
                for attempt in range(3):
                    if attempt:
                        station.pulse(attempt == 1 and dropped)
                    data = io.BytesIO()
                    Image.fromarray(station.image()).save(data, format="PNG")
                    blob = data.getvalue()
                    key = hashlib.sha256(blob).hexdigest()
                    (folder/"images"/(key+".png")).write_bytes(blob)
                    truth = station.truth()
                    states.append(dict(image=key, view=station.inspect(), truth=truth,
                                       pulse=station._events[-1], belt_m=float(station._d.joint("belt").qpos[0])))
                rows.append(dict(surface=i, dropped=dropped, states=states))
                print(i, dropped, [(s["view"],s["truth"]["status"]) for s in states])
    (folder/"belt.json").write_text(json.dumps(rows, indent=2)+"\n", encoding="utf8")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    build(p.parse_args().folder)
