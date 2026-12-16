"""Minimal JSONL client using the published four-order controller."""
import json
from pathlib import Path
import sys

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from experiments.pilot import Pilot


def main():
    pilot = None
    for line in sys.stdin.buffer:
        request = json.loads(line.decode("utf-8"))
        if pilot is None:
            pilot = Pilot(request["cap"])
        action = pilot(request["obs"])
        print(json.dumps({"action": action}), flush=True)


if __name__ == "__main__":
    main()
