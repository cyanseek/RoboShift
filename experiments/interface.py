"""One fixed camera, display aids which have no access to labels, three code orders."""
from __future__ import annotations
from pathlib import Path
import argparse
import json
import time

from PIL import Image, ImageDraw, ImageFont

if __package__:
    from .vlm import prepare
else:
    from vlm import prepare

# These are static physical markings in the 640 x 256 camera calibration.
CENTRES = (161, 286, 411, 536)
ACTIONS = ("ADVANCE", "ARRIVED", "UNCERTAIN")
MAPPINGS = ("ABC", "BCA", "CAB")
VIEWS = ("raw", "labels", "lines", "combined")


def draw_guide(im, view):
    frame = im.convert("RGB").copy()
    if frame.size != (640, 256) or view not in VIEWS:
        raise ValueError("unrecognized calibration or view")
    draw = ImageDraw.Draw(frame)
    if view in ("labels", "combined"):
        try:
            font = ImageFont.truetype("DejaVuSans-Bold.ttf", 17)
        except OSError:
            font = ImageFont.load_default(17)
        for x, name in zip(CENTRES, ("START", "ADVANCE", "ARRIVED", "PAST")):
            draw.text((x, 26), name, fill="white", font=font, anchor="mm")
    if view in ("lines", "combined"):
        for x in CENTRES:
            for edge in (x-49, x+49):
                for y in range(89, 171, 6):
                    draw.line((edge, y, edge, y + 2), fill="#f4f4f4", width=1)
    return frame


def prompt(mapping):
    letter = dict(zip(mapping, ACTIONS))
    return ("A fixed camera shows a conveyor. Find the single small colored package. "
            "The four pairs of bars above and below the conveyor define four bays. "
            "The second bay from the left is tan. The third is mint green. "
            "If the entire package is inside the tan bay, ADVANCE. If it is fully in "
            "the mint bay, ARRIVED. Otherwise choose UNCERTAIN. Ignore package color. "
            "Answer with one letter. "
            + " ".join(c + " = " + letter[c] + "." for c in "ABC"))


def predict(program, image, question):
    import torch
    proc, model = program
    messages = [{"role": "user", "content": [
        {"type": "image"}, {"type": "text", "text": question}]}]
    text = proc.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    batch = proc(text=[text], images=[image], padding=True, return_tensors="pt").to(model.device)
    ids = [proc.tokenizer.encode(c, add_special_tokens=False) for c in "ABC"]
    if not all(len(q) == 1 for q in ids):
        raise ValueError("Letter tokenizer changed")
    with torch.inference_mode():
        logits = model(**batch, use_cache=False, logits_to_keep=1).logits[0, -1].float()
        valid = logits[[q[0] for q in ids]]
        scores = valid.tolist()
        fraction = float(torch.softmax(logits, dim=-1)[[q[0] for q in ids]].sum())
    return scores, fraction


def run(args):
    import torch
    torch.manual_seed(20261216)
    program = prepare(args.model)
    started = time.monotonic()
    with args.out.open("x", encoding="utf-8") as file:
        for i, path in enumerate(sorted(args.images.glob("*.png")), 1):
            with Image.open(path) as im:
                rows = []
                for view in VIEWS:
                    rgb = draw_guide(im, view)
                    for mapping in MAPPINGS:
                        scores, fraction = predict(program, rgb, prompt(mapping))
                        rows.append(dict(id=path.stem, model=args.model.name.split("--")[-1],
                                         view=view, mapping=mapping, scores=scores, mass=fraction))
            for row in rows:
                print(json.dumps(row), file=file)
            file.flush()
            if i == 1 or i % 10 == 0:
                print(i, "of 80", round(time.monotonic()-started, 2), flush=True)
    print("Peak allocated GiB", round(torch.cuda.max_memory_allocated()/2**30, 2), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--images", type=Path, required=True)
    p.add_argument("--model", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    run(p.parse_args())
