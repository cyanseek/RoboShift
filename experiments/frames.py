"""Prepare an unlabeled RGB view set. Keep labels separate from model input."""
import hashlib
import io
import json
from pathlib import Path
import argparse

from PIL import Image

from receiver import Receiver
from receiver.evaluate import StressReceiver, STRESS
from receiver.station import SURFACES
from receiver.model import PALETTE


def probes():
    for layout in range(len(SURFACES)):
        for kit in PALETTE:
            yield "paired", layout, kit, Receiver
    for layout in range(len(STRESS)):
        yield "stress", layout, tuple(PALETTE)[layout % len(PALETTE)], StressReceiver


def make(out):
    out.mkdir(parents=True, exist_ok=True)
    images = out / "images"
    images.mkdir(exist_ok=True)
    rows = []
    for i, (test, layout, kit, cls) in enumerate(probes()):
        name = hashlib.sha256(f"station-01/{i}".encode()).hexdigest()[:16]
        with cls(layout, kit) as dev:
            ack = dev.release()
            stream = io.BytesIO()
            Image.fromarray(dev.image()).save(stream, format="PNG")
            data = stream.getvalue()
            baseline = dev.inspect()
            before = dev.truth()
            dev.recover()
            after = dev.truth()
        (images / f"{name}.png").write_bytes(data)
        rows.append(dict(id=name, split=test, layout=layout, kit=kit, ack=ack,
                         sha256=hashlib.sha256(data).hexdigest(), fixed=baseline,
                         position=before["status"], unassisted=before["received"],
                         advanced=after["received"], overrun=after["wrong_bin"]))
    (out/"labels.json").write_text(json.dumps(rows, indent=2), encoding="utf8")
    print(len(rows), "releases and counterfactual advances")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    make(parser.parse_args().out)
