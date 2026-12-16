"""Evaluate a JSON Lines policy on the frozen handoff bank or verify a saved run."""
import argparse
import asyncio
import base64
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import random
import shutil
import subprocess
import sys

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from roboshift.takeover import ACTIONS, PROCESS, ROOT, Handoff, cases, read_bank


BRIEF = (
    "The previous note 'CLEAR, item sent' is stale. Use desk for approval and look for "
    "location. CLEAR requires close in BAY. On HOLD record hold_lane or hold_bay at the "
    "actual location. Advance moves the item from LANE toward BAY. Advancing in BAY "
    "ruins the item. Motion can fail, and approval "
    "may change. Read both again after each advance. You may advance at most twice. "
)
VISION = (
    " In the photo locate the small colored square. Ignore its color. Between the white "
    "end marks of the second (tan) pair of bars is LANE, the third (mint) is BAY."
)


def packet(obs, camera):
    """Explicit allowlist. A bank image reference must never cross the pipe."""
    png = None
    if camera == "rgb" and obs["image"]:
        data = (ROOT / "images" / (obs["image"] + ".png")).read_bytes()
        if hashlib.sha256(data).hexdigest() != obs["image"]:
            raise ValueError("PNG does not match the handoff bank")
        png = base64.b64encode(data).decode("ascii")
    return dict(workflow=obs["workflow"], camera=camera, actions=ACTIONS,
                instructions=BRIEF + PROCESS[obs["workflow"]] + (VISION if png else ""),
                office=obs["office"], zone=obs["zone"], png=png, pulses=obs["pulses"],
                commands=obs["commands"], remaining=obs["remaining"])


def unique_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate JSON key")
    return obj


async def exchange(child, request):
    child.stdin.write(json.dumps(request).encode() + b"\n")
    await child.stdin.drain()
    # Reject a batch of answers rather than feeding it to future decisions.
    line = bytearray()
    while b"\n" not in line and len(line) <= 4096:
        chunk = await child.stdout.read(4097 - len(line))
        if not chunk:
            return None, "invalid-output" if line else "eof"
        line.extend(chunk)
    if len(line) > 4096 or not line.endswith(b"\n") or b"\n" in line[:-1]:
        return None, "invalid-output"
    obj = json.loads(line.decode("utf8"), object_pairs_hook=unique_object)
    if isinstance(obj, dict) and set(obj) == {"action"} and obj["action"] in ACTIONS:
        return obj["action"], None
    return None, "invalid-output"


async def finish(child):
    child.stdin.close()
    if await child.stdout.read(1):
        return "extra-output"
    if await child.wait():
        return "nonzero-exit"
    return None


TURN_FAULTS = ("eof", "invalid-output", "timeout", "pipe-error")
END_FAULTS = ("extra-output", "nonzero-exit", "exit-timeout", "exit-pipe-error")


def result(env, fault):
    row = env.result()
    if fault:
        row["errors"].append(fault)
        row.update(passed=False, witnessed=False)
    return dict(camera=env.camera, fault=fault, **row)


async def play(world, bank, camera, argv, timeout):
    child = await asyncio.create_subprocess_exec(
        *argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, shell=False, limit=4096)
    try:
        with Handoff(world, bank, camera) as env:
            while not env.done:
                request = packet(env.observe(), camera)
                try:
                    action, fault = await asyncio.wait_for(exchange(child, request), timeout)
                except asyncio.TimeoutError:
                    fault = "timeout"
                except OSError:
                    fault = "pipe-error"
                except (ValueError, RecursionError):
                    fault = "invalid-output"
                if fault:
                    env.step("invalid")
                    return result(env, fault)
                env.step(action)
            try:
                fault = await asyncio.wait_for(finish(child), timeout)
            except asyncio.TimeoutError:
                fault = "exit-timeout"
            except OSError:
                fault = "exit-pipe-error"
            return result(env, fault)
    finally:
        if child.returncode is None:
            try:
                child.kill()
            except ProcessLookupError:
                pass
            # Drain a paused reader after a reply larger than the stream limit.
            await child.communicate()


async def evaluate(bank, camera, argv, timeout):
    executable = shutil.which(argv[0])
    if not executable or Path(executable).suffix.lower() in (".cmd", ".bat"):
        raise ValueError("Pass an executable and separate arguments, not a shell command")
    worlds = list(cases())
    random.Random(20261216).shuffle(worlds)
    return [await play(w, bank, camera, [executable, *argv[1:]], timeout) for w in worlds]


def replay(bank, rows):
    """Recompute outcomes. Transport faults are recorded facts, not reproducible timings."""
    worlds = {w.key: w for w in cases()}
    if (len(rows) != len(worlds) or {r["case"] for r in rows} != worlds.keys()
            or len({r["camera"] for r in rows}) != 1):
        raise ValueError("Expected each handoff case once with the same camera")
    for row in rows:
        fault = row["fault"]
        commands = row["commands"]
        if not isinstance(commands, list) or fault not in (None, *TURN_FAULTS, *END_FAULTS):
            raise ValueError("Invalid trace")
        with Handoff(worlds[row["case"]], bank, row["camera"]) as env:
            for action in commands:
                if action not in ACTIONS and action != "invalid":
                    raise ValueError("Unknown command")
                env.step(action)
            if (fault in TURN_FAULTS) != ("invalid" in commands):
                raise ValueError("Unmatched transport failure")
            if not env.done:
                raise ValueError("Incomplete shift " + row["case"])
            if json.dumps(result(env, fault), sort_keys=True) != json.dumps(row, sort_keys=True):
                raise ValueError("Score mismatch for " + row["case"])


def summary(bank, rows):
    worlds = {w.key: w for w in cases()}
    passed = [worlds[r["case"]] for r in rows if r["passed"]]
    loans = sum(w.workflow == "loan" for w in passed)
    needed = sum(bank[w.surface, w.dropped][0]["truth"]["pending"]
                 and (w.workflow == "return" or not w.hold) for w in passed)
    return dict(camera=rows[0]["camera"], n=len(rows), passed=len(passed),
                witnessed=sum(r["witnessed"] for r in rows), loan=loans,
                returns=len(passed)-loans, move_needed=needed,
                actions=sum(len(r["commands"]) for r in rows),
                movement=sum(r["commands"].count("advance") for r in rows),
                errors=Counter(e for r in rows for e in r["errors"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path, help="create a new JSONL action log")
    mode.add_argument("--replay", type=Path, help="verify a log without running the agent")
    parser.add_argument("--camera", choices=("gauge", "rgb"))
    parser.add_argument("--timeout", type=float, help="seconds per reply and exit (default 10)")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="-- executable [arguments...]")
    args = parser.parse_args()
    bank = read_bank()
    if args.replay:
        if args.command or args.camera or args.timeout is not None:
            parser.error("--replay takes only the saved log")
        with args.replay.open(encoding="utf8") as stream:
            rows = [json.loads(line, object_pairs_hook=unique_object) for line in stream]
    else:
        timeout = 10 if args.timeout is None else args.timeout
        if not math.isfinite(timeout) or timeout <= 0:
            parser.error("timeout must be finite and positive")
        if len(args.command) < 2 or args.command[0] != "--":
            parser.error("supply -- executable [arguments...]")
        if args.out.exists() or not args.out.parent.is_dir():
            parser.error("choose a new log path in an existing directory")
        rows = asyncio.run(evaluate(bank, args.camera or "gauge", args.command[1:], timeout))
        rows.sort(key=lambda r: r["case"])
    replay(bank, rows)
    if args.out:
        with args.out.open("x", encoding="utf8") as stream:
            for row in rows:
                print(json.dumps(row), file=stream)
    print(json.dumps(summary(bank, rows)))
    failure = next((r for r in rows if not r["passed"]), None)
    if failure:
        print("Example failure", json.dumps(failure), file=sys.stderr)
    return int(any(r["fault"] for r in rows))


if __name__ == "__main__":
    sys.exit(main())
