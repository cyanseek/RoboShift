"""Exploratory command grammar and read freshness comparison. No answer filtering."""
from __future__ import annotations
import argparse
from pathlib import Path
import json
import hashlib
import time

from roboshift.takeover import ROOT, cases, read_bank, ACTIONS, run
from .handoff_agent import prompt, query_id

MODES = ("grammar", "once", "both")
CELLS = tuple((m, v) for m in MODES for v in ("rgb", "gauge"))


def available(obs, mode):
    if mode == "grammar":
        return ACTIONS
    reads = []
    if obs["office"] is None:
        reads.append("desk")
    if not (obs["zone"] or obs["image"]):
        reads.append("look")
    return tuple(reads) + (() if mode == "both" and reads else ACTIONS[2:])


def choose(names, tokens, scores):
    """Greedy over a trie, never choosing by the true office or camera state."""
    left = {key:tokens[key] for key in names}
    prefix = ()
    while len(left) > 1:
        i = len(prefix)
        options = sorted({seq[i] for seq in left.values()})
        token = options[0]
        if len(options) > 1:
            values = scores(prefix)
            token = max(options, key=lambda v: values[str(v)])
        left = {key:seq for key,seq in left.items() if seq[i] == token}
        prefix += (token,)
    return next(iter(left))


def branches(tokens):
    tables = {}
    for name in ACTIONS:
        for i, token in enumerate(tokens[name]):
            tables.setdefault(tuple(tokens[name][:i]),set()).add(token)
    return {k:sorted(v) for k,v in tables.items() if len(v)>1}


def request_id(k, prefix):
    return k+"."+"-".join(map(str,prefix))


def inference(folder, program, question, image, prefix, options):
    import torch
    from PIL import Image
    proc, model = program
    content = [{"type":"text", "text":question}]
    extra = {}
    if image:
        content.insert(0, {"type":"image"})
        with Image.open(folder/"images"/(image+".png")) as fp:
            extra["images"] = [fp.convert("RGB")]
    user = [{"role":"user","content":content}]
    template = proc.apply_chat_template(user, tokenize=False, add_generation_prompt=True)
    batch = proc(text=[template], padding=True, return_tensors="pt", **extra).to(model.device)
    if prefix:
        p = torch.tensor([prefix],dtype=batch.input_ids.dtype, device=model.device)
        batch["input_ids"] = torch.cat([batch.input_ids,p],dim=-1)
        batch["attention_mask"] = torch.cat([batch.attention_mask,torch.ones_like(p)],dim=-1)
    with torch.inference_mode():
        logits = model(**batch,use_cache=False,logits_to_keep=1).logits[0,-1]
    return {str(n):float(logits[n]) for n in options}


def evaluate(folder, tokens, query):
    bank = read_bank(folder)
    tree = branches(tokens)
    for mode, view in CELLS:
        for world in cases():
            keys = []

            def decide(obs):
                q = prompt(obs,"manual-"+view)
                image = obs["image"]
                k = query_id(q,image)
                calls = []

                def score(prefix):
                    i = request_id(k,prefix)
                    calls.append(i)
                    return query(i,q,image,prefix,tree[prefix])

                command = choose(available(obs, mode), tokens, score)
                keys.append(",".join(calls) or "-")
                return command

            result = run(world,bank,decide,view)
            yield dict(interface=mode+"-"+view,**result,keys=keys)


def measure(folder, model, out):
    import torch
    import transformers
    from .vlm import prepare
    if out.exists():
        raise FileExistsError(out)
    torch.manual_seed(20261216)
    start = time.monotonic()
    program = prepare(model)
    enc = program[0].tokenizer
    tokens = {k:enc.encode(k, add_special_tokens=False) for k in ACTIONS}
    for k,t in tokens.items():
        if enc.decode(t) != k or any(t == v[:len(t)] for name,v in tokens.items() if name != k):
            raise ValueError("Expected prefix-free action spellings")
    cfg = hashlib.sha256((model/"config.json").read_bytes()).hexdigest()
    meta = dict(config_sha256=cfg,tokens=tokens,transformers=transformers.__version__,torch=torch.__version__)
    print(meta, flush=True)
    tmp = out.with_suffix(".tmp")
    raw = list(map(json.loads,tmp.read_bytes().splitlines())) if tmp.exists() else []
    if raw and raw[0] != meta:
        raise ValueError("Configuration mismatch")
    cache = {r["key"]:r for r in raw[1:]}
    with tmp.open("a",encoding="utf8") as stream:
        if not raw:
            stream.write(json.dumps(meta)+"\n")

        def query(k,q,image,prefix,options):
            if k not in cache:
                values = inference(folder,program,q,image,prefix,options)
                cache[k] = dict(key=k,scores=values)
                stream.write(json.dumps(cache[k],allow_nan=False)+"\n")
                stream.flush()
            return cache[k]["scores"]

        for i,row in enumerate(evaluate(folder,tokens,query),1):
            if i % 128 == 0:
                print(i, row["interface"], "unique queries", len(cache), round(time.monotonic()-start,2),flush=True)
    tmp.rename(out)
    print("Peak allocated GiB",round(torch.cuda.max_memory_allocated()/2**30,2),flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--model",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--folder",type=Path,default=ROOT)
    args = p.parse_args()
    measure(args.folder,args.model,args.out)
