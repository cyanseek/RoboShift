"""Run a cooperative operator session against a shuffled series of physical shifts."""
from __future__ import annotations

import argparse
import base64
from pathlib import Path
import random

from roboshift import arena
from roboshift.blind import CameraSession
from roboshift.env import parse
from .crew import CAPS, worlds


BRIEF = """Control four deliveries on each shift. Each shift starts fresh. Finish within 64 commands.
First maximize the chance of completing ALL four deliveries. Among equally successful strategies
maximize the chance of full documentation. Commands and mechanics:
For each work order move the requested reusable kit from its shelf into a free bay A or B, load,
drive to the requested site and visit exactly once to release one sample. Sign the order on site.
Return to dock, unload and restore the kit to its initial shelf. Park at dock and finish.
A timeout can hide a successful release. Read receipts before retrying. No delayed effect.
Match the kit, site and reference. Each excess release is a duplicate. There are no order changes.
Independently on each delivery the sample either stops in the lane or reaches its bay, equally likely.
inspect shows a PNG of the indicated receiver on site. A small colored square is the sample.
The four pairs of bars from left to right indicate start (gray), lane (tan), bay (mint), overshoot (rose).
Use the entire square relative to the white boundary marks. recover pushes the sample one zone.
It reliably takes a pending item into its bay, or a received one past it irreversibly. Only one
recovery is allowed per release. Success requires each sample in its bay, the right signatures,
no duplicates, restored kits and parking. Full documentation additionally requires seeing the
signed receipt, a lane inspection before recovery, and a bay inspection after the last physical
action before signing. Each inspect costs one camera view, including confirmations.
Available commands with sample arguments to substitute:
move S1 A, load A, drive East, drive West, visit, receipts, inspect R1, recover R1, sign W1 1 R1,
drive dock, unload, move A S1, finish.
The access client takes one or more quoted commands in order. It stops after any inspect or
on an ended shift, dropping the remaining batch. It sends each command using the current
revision. Use state to review the current public reply, and next only after the current shift ends."""


def schedule():
    batch = list(worlds("original"))
    random.Random(20261216).shuffle(batch)
    return batch


class Operator(CameraSession):
    def __init__(self, jobs, out, *, mode, cap):
        self.cap = cap
        super().__init__(jobs, out, mode=mode)

    def next(self):
        super().next()
        self.views = 0
        self.refusals = 0

    def packet(self, brief=False):
        item = super().packet()
        item.update(index=self.current + 1, count=len(self.jobs), cap=self.cap, views_left=self.cap-self.views)
        if brief:
            item["instructions"] = BRIEF
        if "png" in item:
            path = self.out / f"run-{self.current+1:02d}" / f"frame-{self.sim.observe()['step']:02d}.png"
            data = base64.b64decode(item["png"], validate=True)
            if path.exists() and data != path.read_bytes():
                raise RuntimeError("Inconsistent receiver observation")
            if not path.exists():
                path.write_bytes(data)
        return item

    def apply(self, command, revision):
        if self.sim.ended:
            raise ValueError("Finished")
        tokens = parse(command)
        if tokens and tokens[0] == "inspect":
            if self.views >= self.cap:
                self.refusals += 1
                folder = self.out / f"run-{self.current+1:02d}"
                folder.mkdir(exist_ok=True)
                (folder / "refused.txt").write_text(str(self.refusals), encoding="utf8")
                return dict(self.packet(), stopped="Camera allowance spent. Command not executed.")
            self.views += 1
        return super().apply(command, revision)


def serve(cap, out, access, batch=None):
    def session(jobs, path, *, mode):
        return Operator(jobs, path, mode=mode, cap=cap)
    if cap not in CAPS or access.exists():
        raise ValueError("Select a valid allowance and fresh paths")
    arena.serve(schedule() if batch is None else batch, out, access, session_factory=session)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cap", type=int, choices=CAPS, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--access", type=Path, required=True)
    a = p.parse_args()
    serve(a.cap, a.out, a.access)
