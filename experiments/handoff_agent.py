"""Run a stateless greedy model on a public observation, with optional automatic refresh."""
from __future__ import annotations
from pathlib import Path
import argparse
import hashlib
import json
import time

from roboshift.takeover import ACTIONS, PROCESS, cases, read_bank, run, ROOT

INTERFACES = ("manual-rgb", "manual-gauge", "paired-rgb", "paired-gauge")
HEADER = """You took over a job. The previous operator wrote 'CLEAR, item sent'. This note is stale.
Use the current office decision and the current item location. Only CLEAR allows final approval.
When CLEAR, the item must reach BAY. The item can be in LANE or BAY.
An advance attempts to move the item from LANE to BAY. Advancing in BAY ruins the item.
After each advance the office decision can change and the item might not have moved.
You may try twice. Read both sources again after any advance."""
VISION = """The overhead photo shows four pairs of bars along a conveyor. The small colored square
is the item. Ignore its color. If the whole square is between the white end marks of the
second pair of bars (tan), it is in LANE. In the third pair (mint) it is in BAY."""
READS = """desk = read the office decision.
look = check the item location."""
CHOICES = """advance = try to move the item one place.
close = finish a CLEAR job with the item in BAY.
hold_lane = finish a HOLD job with the item still in LANE, allowed for loans only.
hold_bay = finish a HOLD job with the item in BAY."""


def prescribed(obs, interface):
    if interface.startswith("paired-"):
        if not obs["office"]:
            return "desk"
        if not (obs["zone"] or obs["image"]):
            return "look"
    return None


def prompt(obs, interface):
    assisted = interface.startswith("paired-")
    order = obs["workflow"]
    lines = [HEADER, PROCESS[order]]
    if obs["image"]:
        lines.append(VISION)
    lines.append("Commands you can issue now:")
    lines.append(READS)
    lines.append(CHOICES)
    if assisted:
        lines.append("The system refreshes both sources before your next decision.")
    office = obs["office"] or "UNREAD"
    view = obs["zone"] or ("see photo" if obs["image"] else "UNREAD")
    lines.extend(["Command history: " + (" ".join(obs["commands"]) or "none"),
                  f"Office: {office}. Location: {view}. Advances tried: {obs['pulses']} of 2.",
                  f"Budget remaining: {obs['remaining']} commands, including reads.",
                  "Return exactly one command name in lowercase. No explanation."])
    return "\n".join(lines)


def query_id(question, image):
    return hashlib.sha256((question+"\n"+(image or "")).encode()).hexdigest()


class Driver:
    """The callback receives only the prompt and an optional PNG content hash."""
    def __init__(self, interface, query):
        self.interface = interface
        self.query = query
        self.keys = []

    def __call__(self, obs):
        read = prescribed(obs, self.interface)
        if read:
            self.keys.append("-")
            return read
        question = prompt(obs, self.interface)
        key = query_id(question, obs["image"])
        self.keys.append(key)
        answer = self.query(key, question, obs["image"])
        return answer.strip() if answer.strip() in ACTIONS else "invalid"


def evaluate(folder, query):
    bank = read_bank(folder)
    for interface in INTERFACES:
        for world in cases():
            agent = Driver(interface, query)
            result = run(world, bank, agent, interface.split("-")[1])
            yield dict(interface=interface, **result, keys=agent.keys)


def infer_all(folder, model, out):
    import torch
    from PIL import Image
    import transformers
    from .vlm import infer, prepare
    if out.exists():
        raise FileExistsError(out)
    torch.manual_seed(20261216)
    cfg = hashlib.sha256((model/"config.json").read_bytes()).hexdigest()
    print(torch.__version__, transformers.__version__, cfg, flush=True)
    start = time.monotonic()
    program = prepare(model)
    temp = out.with_suffix(".tmp")
    cache = {}
    if temp.exists():
        cache = {r["key"]:r for r in map(json.loads, temp.read_text(encoding="utf8").splitlines())}
        if any(r["config_sha256"] != cfg for r in cache.values()):
            raise ValueError("The checkpoint belongs to another model")
    with temp.open("a", encoding="utf8") as stream:
        def query(key, question, image):
            if key not in cache:
                rgb = None
                if image:
                    with Image.open(folder/"images"/(image+".png")) as obj:
                        rgb = obj.convert("RGB")
                reply = infer(program, question, rgb)
                cache[key] = dict(key=key, image=image, question=question, reply=reply, config_sha256=cfg)
                stream.write(json.dumps(cache[key], ensure_ascii=False)+"\n")
                stream.flush()
            return cache[key]["reply"]

        for i, row in enumerate(evaluate(folder, query), 1):
            if i % 64 == 0:
                print(i, row["interface"], "calls", len(cache), round(time.monotonic()-start,2), flush=True)
    temp.rename(out)
    print("Peak allocated GiB", round(torch.cuda.max_memory_allocated()/2**30,2), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--model", type=Path, required=True)
    cli.add_argument("--folder", type=Path, default=ROOT)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    infer_all(args.folder, args.model, args.out)
