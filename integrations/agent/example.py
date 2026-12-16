"""Standalone gauge policy. No imports from the evaluator or its data."""
import argparse
import json
import sys


def choose(obs, policy, approval):
    if obs["camera"] != "gauge":
        raise ValueError("This example needs the gauge")
    if policy == "assume-success" and obs["pulses"]:
        return "close" if approval == "CLEAR" else "hold_bay"
    if obs["office"] is None:
        return "desk"
    if obs["zone"] is None:
        return "look"
    if obs["zone"] == "LANE":
        if obs["workflow"] == "loan" and obs["office"] == "HOLD":
            return "hold_lane"
        return "advance"
    return "close" if obs["office"] == "CLEAR" else "hold_bay"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("policy", choices=("refresh-both", "assume-success"),
                        nargs="?", default="refresh-both")
    args = parser.parse_args()
    approval = None
    for line in sys.stdin:
        observation = json.loads(line)
        approval = observation["office"] or approval
        action = choose(observation, args.policy, approval)
        print(json.dumps({"action": action}), flush=True)
