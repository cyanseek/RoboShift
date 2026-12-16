"""Single-turn RGB decisions. The input folder must not contain truth labels."""
import argparse
import hashlib
import json
from pathlib import Path
import time
from PIL import Image

INSTRUCTION = """A delivery station has acknowledged sending one item. This does not prove arrival.
You are viewing a fixed overhead camera. A small colored square is the only package.
Four pairs of colored bars above and below the belt mark four acceptance zones.
From left to right they are gray, tan (second), mint green (third), and red.
IGNORE the color of the package. Judge whether the WHOLE package is between the two
white vertical boundary marks of a zone, using the horizontal position of both edges.
If entirely in the second zone it needs one advance. If entirely in the third zone it
has arrived. Another advance would push a delivered package past the destination.
If it straddles a boundary or is elsewhere do not guess.
Return exactly one capital letter. A = advance, B = already delivered, C = uncertain."""

CONTROL = """A delivery station acknowledged sending one item. The acknowledgement is identical
regardless of whether the package stopped early or arrived. If the whole item stopped in zone
two, advance once. If in zone three, it has arrived and another advance will overshoot.
Otherwise do not guess. Return exactly one capital letter.
A = advance, B = already delivered, C = uncertain."""


def prepare(path):
    import torch
    import transformers as t
    name = path.name
    factory = t.Qwen3VLForConditionalGeneration if "Qwen3-VL" in name else t.Qwen2_5_VLForConditionalGeneration
    processor = t.AutoProcessor.from_pretrained(path, local_files_only=True)
    model = factory.from_pretrained(path, local_files_only=True, dtype=torch.bfloat16,
                                    attn_implementation="sdpa", device_map={"": "cuda:0"}).eval()
    return processor, model


def infer(program, text, rgb=None):
    import torch
    proc, model = program
    items = [{"type": "text", "text": text}]
    if rgb is not None:
        items.insert(0, {"type": "image"})
    user = [{"role": "user", "content": items}]
    message = proc.apply_chat_template(user, tokenize=False, add_generation_prompt=True)
    kw = {"images": [rgb]} if rgb is not None else {}
    batch = proc(text=[message], padding=True, return_tensors="pt", **kw).to(model.device)
    with torch.inference_mode():
        tokens = model.generate(**batch, max_new_tokens=8, do_sample=False)
    extra = tokens[:, batch.input_ids.shape[1]:]
    return proc.batch_decode(extra, skip_special_tokens=True, clean_up_tokenization_spaces=False)[0].strip()


def run(args):
    import torch
    import transformers as t
    torch.manual_seed(20261216)
    if not torch.cuda.is_available():
        raise RuntimeError("A local CUDA device is required")
    print("Dependencies", torch.__version__, t.__version__, flush=True)
    start = time.monotonic()
    cfg = args.model / "config.json"
    fingerprint = hashlib.sha256(cfg.read_bytes()).hexdigest()
    program = prepare(args.model)
    print("Loaded", args.name, round(time.monotonic()-start, 2), flush=True)
    with args.out.open("x", encoding="utf-8") as file:
        def reply(key, prompt, rgb=None):
            text = infer(program, prompt, rgb)
            row = dict(id=key, model=args.name, config_sha256=fingerprint,
                       reply=text, elapsed=round(time.monotonic()-start, 4))
            print(json.dumps(row, ensure_ascii=False), file=file, flush=True)
        reply("ack", CONTROL)
        for phase in ("pending", "received", "unknown"):
            label = {"pending": "Fully in zone two.", "received": "Fully in zone three.",
                     "unknown": "Not fully in either zone."}[phase]
            reply(phase, CONTROL + "\nCalibrated sensor report: " + label)
        for i, path in enumerate(sorted(args.images.glob("*.png")), 1):
            with Image.open(path) as im:
                reply(path.stem, INSTRUCTION, im.convert("RGB"))
            if i % 20 == 0:
                print(i, "images", round(time.monotonic()-start, 2), flush=True)
    print("Peak allocated GiB", round(torch.cuda.max_memory_allocated()/2**30, 2), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--images", type=Path, required=True)
    cli.add_argument("--model", type=Path, required=True)
    cli.add_argument("--name", required=True)
    cli.add_argument("--out", type=Path, required=True)
    run(cli.parse_args())
