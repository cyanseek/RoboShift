"""Open-model shift protocol. The menu depends only on the public observation."""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from itertools import product
import argparse
import hashlib
import json

from roboshift.challenge import family, RECEIVED, PENDING
from roboshift.env import Shift, canonical, digest

CHECKPOINTS = ("Qwen2.5-VL-7B-Instruct", "Qwen3-4B-Instruct-2507")
CAPS = (2, 4, 8)
SPLITS = ("original", "permuted")
OUTPUT = Path(__file__).resolve().parents[1] / "results" / "crew"


def worlds(split):
    if split == "original":
        yield from family(12)
        return
    if split != "permuted":
        raise ValueError(split)
    for task, bits in zip(family(5), product((0, 1), repeat=4)):
        # Reverse destinations, change service order, rack, lookup pattern
        # and pair-to-color mapping. The bit vector remains indexed by kit.
        jobs = tuple(replace(task.orders[i], to=("West" if i % 2 == 0 else "East"))
                     for i in (2, 0, 3, 1))
        chutes = tuple((PENDING if bit else RECEIVED)[(i + 1) % 4] for i, bit in enumerate(bits))
        yield replace(task, name="permuted-" + "".join(map(str, bits)), orders=jobs,
                      faults=("ok", "after", "ok", "after"), chutes=chutes)


INSTRUCTIONS = """Deliver all four orders within one shift. You choose the next command, the desk fills its arguments.
First maximize the chance that ALL deliveries succeed. Among equally successful strategies maximize documentation.
Pack a kit from its shelf, load the bay, drive to the branch and visit exactly once.
A timeout can hide a successful release. Read receipts before retrying. A second visit makes a duplicate.
After a release the sample is equally likely to be pending or received, independently for each order.
Inspect reveals its location and costs one camera view. Your camera allowance is shared by all four orders.
Recover advances pending to received with certainty, but pushes a received item past the target forever.
Sign the order at the station. Only items in the receiving bay count as delivered, even if signed.
Full documentation needs a pending inspection before recovery and a received inspection after the last movement, before signing.
Return the kit to dock, unload and restore its original shelf. Finish only after doing all four orders.
Select exactly one of the offered command names. No explanations."""


class Menu:
    """One order at a time. A fixed route and staging bay, no automatic choices."""
    def __init__(self, cap, query):
        self.query = query
        self.left = cap
        self.index = 0
        self.ref = None
        self.moved = False
        self.view = None
        self.keys = []

    def __call__(self, obs):
        last = obs["last"]
        status = last["status"]
        if self.index >= len(obs["orders"]):
            self.keys.append(None)
            return "finish"
        order = obs["orders"][self.index]
        code, kit, dest = (order[k] for k in ("code", "kit", "to"))
        here = obs["cart"]["station"]
        signed = any(s["code"] == code for s in obs["signed"])
        home = next(s for s, item in obs["initial"].items() if item == kit)
        loc = next((s for s, item in obs["slots"].items() if item == kit), "cart")
        if status == "receipt":
            self.ref = last["ref"]
        if status == "journal":
            known = [r for r in last["receipts"] if r["kit"] == kit and r["site"] == dest]
            self.ref = known[-1]["ref"] if known else None
        if status == "inspection":
            self.view = last["view"]
        if status == "actuated":
            self.view = None
            self.moved = True

        if signed:
            if here != "dock":
                options = {"drive": "drive dock"}
            elif obs["loaded"]:
                options = {"unload": "unload"}
            else:
                options = {"move": f"move A {home}"}
        elif not obs["loaded"]:
            options = {"load": "load A"} if loc == "A" else {"move": f"move {home} A"}
        elif here != dest:
            options = {"drive": f"drive {dest}"}
        elif not self.ref:
            options = {"visit": "visit"}
            if status == "timeout":
                options["receipts"] = "receipts"
        else:
            options = {"sign": f"sign {code} {order['rev']} {self.ref}"}
            if self.view is None and self.left:
                options["inspect"] = f"inspect {self.ref}"
            if not self.moved:
                options["recover"] = f"recover {self.ref}"
        options["finish"] = "finish"
        menu = tuple(sorted(options))
        prompt = "\n".join([
            INSTRUCTIONS,
            f"Order {self.index+1} of 4: {code}, {kit} to {dest}. Signed this order: {signed}.",
            f"Kit location: {loc}. Home shelf: {home}. Cart station: {here}.",
            f"Previous response: {status}. Release receipt: {self.ref or 'none'}.",
            f"Advanced this sample: {self.moved}. Current inspection: {self.view or 'unread'}.",
            f"Camera views left this shift: {self.left}. Later orders: {3-self.index}.",
            f"Commands left this shift: {obs['remaining']}.",
            "Offered commands (name in parentheses):",
            *(f"({op}) {options[op]}" for op in menu),
            "Output only the command name, without parentheses.",
        ])
        key = digest([prompt, menu])
        self.keys.append(key)
        scores = self.query(key, prompt, menu)
        op = max(menu, key=scores.__getitem__)
        if op == "inspect":
            self.left -= 1
        if signed and op == "move":
            self.index += 1
            self.ref = self.view = None
            self.moved = False
        return options[op]


def rollout(case, agent, mode="logic"):
    with Shift(case, mode) as task:
        obs = task.observe()
        while not obs["ended"]:
            obs = task.step(agent(obs), expected=obs["revision"])
        return task.evidence()


def new_model(model):
    import torch
    import transformers as tr
    if "Qwen2.5-VL" in model.name:
        from .vlm import prepare
        proc, net = prepare(model)
        return proc.tokenizer, proc, net
    tok = tr.AutoTokenizer.from_pretrained(model, local_files_only=True)
    net = tr.AutoModelForCausalLM.from_pretrained(model, local_files_only=True, dtype=torch.bfloat16,
                                                 attn_implementation="sdpa", device_map={"":"cuda:0"}).eval()
    return tok, tok, net


def inference(tokenizer, templater, net, prompt, menu):
    import torch
    tokens = {op: tokenizer.encode(op, add_special_tokens=False)[0] for op in menu}
    if len(set(tokens.values())) != len(menu):
        raise ValueError("The first tokens must be distinct")
    content = prompt if templater is tokenizer else [{"type": "text", "text": prompt}]
    text = templater.apply_chat_template([dict(role="user", content=content)],
                                         tokenize=False, add_generation_prompt=True)
    inputs = tokenizer(text, return_tensors="pt", add_special_tokens=False).to(net.device)
    with torch.inference_mode():
        logits = net(**inputs, use_cache=False, logits_to_keep=1).logits[0, -1]
    return dict(tokens=tokens, scores={op:float(logits[pos]) for op, pos in tokens.items()})


def collect(checkpoint, out):
    import torch
    import transformers
    if out.exists():
        raise FileExistsError(out)
    torch.manual_seed(20261216)
    config = hashlib.sha256((checkpoint/"config.json").read_bytes()).hexdigest()
    print(torch.__version__, transformers.__version__, config, flush=True)
    tokenizer, templater, net = new_model(checkpoint)
    partial = out.with_suffix(".partial")
    cache = {}
    if partial.exists():
        for row in map(json.loads, partial.read_text(encoding="utf-8").splitlines()):
            if row["config_sha256"] != config:
                raise ValueError("Checkpoint mismatch")
            cache[row["key"]] = row
    with partial.open("a", encoding="utf-8", newline="\n") as fp:
        def query(key, prompt, menu):
            if key not in cache:
                row = dict(config_sha256=config, key=key, question=prompt, menu=menu,
                           **inference(tokenizer, templater, net, prompt, menu))
                cache[key] = row
                fp.write(canonical(row)+"\n")
                fp.flush()
            return cache[key]["scores"]

        for split, cap in product(SPLITS, CAPS):
            for case in worlds(split):
                rollout(case, Menu(cap, query))
            print(split, cap, len(cache), "unique inputs", flush=True)
    partial.rename(out)
    print("Peak GiB", round(torch.cuda.max_memory_allocated()/2**30, 2), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    collect(args.model, args.out)
