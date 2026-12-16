"""Compare a missing request and a missing acknowledgement over local MCP stdio."""
import argparse
from contextlib import contextmanager
import json
import subprocess
import sys

from roboshift.operators import Operator


@contextmanager
def session(task, physics):
    cmd = [sys.executable, "-B", "-m", "roboshift", "mcp", "--review",
           "--task", task, "--mode", "physics" if physics else "logic"]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as child:
        def rpc(method, params=None, *, notification=False):
            msg = dict(jsonrpc="2.0", method=method, params=params or {})
            if not notification:
                msg["id"] = 1
            child.stdin.write((json.dumps(msg) + "\n").encode())
            child.stdin.flush()
            if not notification:
                response = json.loads(child.stdout.readline())
                if "error" in response:
                    raise RuntimeError(response["error"])
                return response["result"]

        def call(name, **args):
            result = rpc("tools/call", dict(name=name, arguments=args))
            if result["isError"]:
                raise RuntimeError(result["content"])
            return json.loads(result["content"][0]["text"])

        try:
            rpc("initialize", dict(protocolVersion="2025-11-25", capabilities={},
                                   clientInfo=dict(name="order-review", version="1")))
            rpc("notifications/initialized", notification=True)
            if "shift_review" not in {t["name"] for t in rpc("tools/list")["tools"]}:
                raise RuntimeError("enable --review on the server")
            yield call
        finally:
            child.stdin.close()
            child.wait(timeout=30)
        if child.returncode:
            raise RuntimeError("local simulator exited early")


def example(task, physics=False):
    # This historical policy retries after timeout, deliberately exposing the failure.
    # In a new shift, reconcile first (Operator() does this by default).
    with session(task, physics) as call:
        op = Operator("refresh")
        obs = call("shift_observe")["observation"]
        while not obs["ended"]:
            cmd = op(obs)
            if cmd == "finish":
                break
            obs = call("shift_act", command=cmd, revision=obs["revision"])
        before = call("shift_review")
        if before["decision"] != "read_receipts":
            raise RuntimeError(before)
        call("shift_act", command="receipts", revision=before["revision"])
        after = call("shift_review")
        if after["step"] != before["step"] + 1:
            raise RuntimeError("unexpected step cost")
        # The example stops at the decision, without finishing either shift.
        print(f'{task:12} {len(obs["signed"])} signed | read log -> {after["decision"]}'
              f' | unused: {", ".join(after["unused"]) or "none"}')
        return after


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--physics", action="store_true", help="use MuJoCo for the two shifts")
    args = parser.parse_args()
    a = example("lost-before", args.physics)
    b = example("lost-after", args.physics)
    if a["decision"] != "ready" or b["decision"] != "hold" or b["unused"] != ["R1"]:
        raise RuntimeError("unexpected decisions")
