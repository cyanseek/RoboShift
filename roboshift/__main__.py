"""Command-line interface. Use python -m roboshift to play a local shift."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import __version__
from .audit import replay
from .challenge import family, limited
from .env import BRIEF, Shift
from .operators import POLICIES, play
from .scenarios import suite


def cli():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    subs = parser.add_subparsers(dest="operation")

    def task(command, help_text):
        cmd = subs.add_parser(command, help=help_text)
        cmd.add_argument("--mode", choices=["logic","physics"], default="physics",
                         help="logic exercises only the protocol")
        cmd.add_argument("--layout", type=int, choices=range(24), default=0)
        cmd.add_argument("--task", choices=tuple(suite()), default="second-shift")
        cmd.add_argument("--out", type=Path, help="Save a local record after finish")
        return cmd

    web = task("desk", "Open the live workbench in your browser")
    web.add_argument("--lang", choices=["zh","en"], default="en")
    web.add_argument("--port", type=int, default=0)
    web.add_argument("--open", action="store_true")
    web.add_argument("--windows-voice", action="store_true",
                     help="Use local Windows desktop speech for draft input (no cloud fallback)")
    demo = task("run", "Run one reference policy against the simulator")
    demo.add_argument("--policy", default="reconcile",
                      choices=list(POLICIES) + [f"look-{i}" for i in range(5)] +
                              ["station-memory", "global-memory"])
    demo.add_argument("--quiet", action="store_true")
    mcp = task("mcp", "Serve one shift over MCP stdio")
    mcp.add_argument("--raw", action="store_true", help="Return receiver PNGs instead of calibrated labels")
    mcp.add_argument("--review", action="store_true", help="Offer a read-only review before finish")
    for cmd in (mcp, demo):
        cmd.add_argument("--pattern", choices=("independent", "station", "common"))
        cmd.add_argument("--world", type=int, default=0)
    task("play", "Operate the simulator manually from a terminal")
    verify = subs.add_parser("replay", help="Re-execute an exported trace and compare reported results")
    verify.add_argument("log", type=Path)
    verify.add_argument("--portable", action="store_true",
                        help="Allow one arm tick and bounded cart round-off, report all differences")
    subs.add_parser("tasks", help="List all built-in tasks")
    handoff = subs.add_parser("handoff", help="Play through a business decision using measured receiver states")
    handoff.add_argument("--case", type=int, choices=range(128), default=11, metavar="0..127")
    handoff.add_argument("--auto", action="store_true")
    args = parser.parse_args()
    if args.operation == "handoff":
        from .takeover import Handoff, ACTIONS, PROCESS, Policy, read_bank, cases
        world = list(cases())[args.case]
        agent = Policy("refresh-both")
        print(PROCESS[world.workflow])
        print("The prior note says clear and sent, but it can be stale. Desk and look refresh the two sources.")
        print("Advance one place from LANE to BAY. Close only if CLEAR and in BAY. Otherwise record the HOLD location.")
        print("After any advance both readings expire. The office can change, or the motor can miss a pulse.")
        print("Commands:", ", ".join(ACTIONS))
        with Handoff(world, read_bank()) as env:
            while not env.done:
                obs = env.observe()
                print(f"{obs['remaining']} left | office {obs['office']} | location {obs['zone']}")
                cmd = agent(obs) if args.auto else input("> ").strip().lower()
                if args.auto:
                    print(">", cmd)
                env.step(cmd)
            print(json.dumps(env.result(),indent=2))
            return 0 if env.result()["passed"] else 1
    if getattr(args,"raw",False) and args.mode != "physics":
        parser.error("--raw requires physics")
    if args.operation is None:
        parser.print_help()
        return 0
    if args.operation == "tasks":
        print("\n".join(suite()))
        return 0
    if args.operation == "replay":
        data = json.loads(args.log.read_bytes())
        if args.portable:
            from .portable import replay_portable
            report = replay_portable(data)
        else:
            report = replay(data)
        print(json.dumps(report, indent=2))
        return 0 if report["matches_portable" if args.portable else "matches_file"] else 2
    if args.operation == "desk":
        from .web import serve
        try:
            serve(args.task, args.layout, args.mode, port=args.port, open_browser=args.open,
                  language=args.lang, destination=args.out, windows_voice=args.windows_voice)
        except RuntimeError as exc:
            if not args.windows_voice:
                raise
            parser.error(str(exc))
        return 0

    case = suite(args.layout)[args.task]
    if getattr(args, "pattern", None):
        cases = list(family(args.layout, args.pattern))
        if not 0 <= args.world < len(cases):
            parser.error(f"--world must be 0 to {len(cases)-1}")
        case = cases[args.world]

    def tell(row):
        res = row["after"]
        status = res["last"]
        print(f"{res['step']:02}  {row['action']:<17} {status['status']:<12} {status.get('view', '')}", flush=True)

    with Shift(case, args.mode) as shift:
        if args.operation == "mcp":
            from .mcp import serve
            serve(shift, args.out, raw=args.raw, review=args.review)
            return 0
        if args.operation == "play":
            print(BRIEF)
            while not shift.ended:
                print(json.dumps(shift.observe(), ensure_ascii=False, indent=2))
                shift.step(input("> "))
            report = shift.evidence()
        else:
            if not args.quiet:
                print(f"RoboShift {__version__} | {args.mode} | {case.key} | {args.policy}")
                shift.callback = tell
            report = play(shift, limited(args.policy))
        if args.out:
            shift.save(args.out)
        print(json.dumps(report["score"], indent=2))
        return 0 if report["score"]["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(cli())
