"""Compute the minimum camera cost for delivery and evidence targets."""
import argparse
import json

from . import grid, solve


def main():
    parser = argparse.ArgumentParser(prog="python -m experiments.bounds",
                                     description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--items", type=int, metavar="K", help="1 to 1024 items. Deferred deterministic search requires K <= 6")
    mode.add_argument("--grid", type=int, metavar="K", help="all target pairs for 1 to 6 items")
    parser.add_argument("--passes", type=int, metavar="T", help="minimum completed shifts out of 2**K")
    parser.add_argument("--witnesses", type=int, metavar="W", help="minimum documented shifts out of 2**K")
    args = parser.parse_args()
    try:
        if args.grid is not None:
            if args.passes is not None or args.witnesses is not None:
                parser.error("--grid takes no individual targets")
            print(json.dumps(grid(args.grid), separators=(",", ":")))
        else:
            if args.passes is None or args.witnesses is None:
                parser.error("--items needs both --passes and --witnesses")
            print(json.dumps(solve(args.items, args.passes, args.witnesses), indent=2))
    except ValueError as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
