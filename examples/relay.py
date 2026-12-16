"""Copy this client and interact.py beside the session access file."""
import base64
import json
from pathlib import Path
import sys
from urllib.error import HTTPError

from interact import call

HERE = Path(__file__).resolve().parent


def show(packet):
    s = packet["state"]
    if "instructions" in packet:
        print(packet["instructions"])
    if "stopped" in packet:
        print(packet["stopped"])
    if "png" in packet:
        name = f"view-{packet['index']:02d}-{s['step']:02d}.png"
        (HERE/name).write_bytes(base64.b64decode(packet["png"], validate=True))
        print("Camera:", name)
    print(f"Shift {packet['index']}/{packet['count']} | Step {s['step']} | Commands left {s['remaining']}"
          f" | Views left {packet['views_left']} of {packet['cap']}")
    if s["ended"]:
        print("Shift ended." if packet["index"] != packet["count"] else "All shifts ended.")
        return
    print("Orders", " ".join(f"{o['code']} v{o['rev']} {o['kit']} to {o['to']}" for o in s["orders"]))
    print("Signed", " ".join(f"{o['code']}={o['ref']}" for o in s["signed"]) or "none")
    print("Shelf at start", s["initial"])
    print("Now", s["slots"], "| Cart", s["cart"]["station"], s["loaded"])
    print("Last", json.dumps(s["last"], ensure_ascii=False, separators=(",", ":")))
    print("Seen", " ".join(f"{o['ref']}/{o['kit']}/{o['site']}" for o in packet["known"]) or "none")


def main(args):
    if not args or args == ["brief"]:
        return show(call("brief"))
    if args == ["next"]:
        return show(call("next", {}))
    packet = call("observe")
    if args != ["state"]:
        for cmd in args:
            state = packet["state"]
            if state["ended"]:
                break
            packet = call("act", {"command": cmd, "revision": state["revision"]})
            print(cmd, "=>", packet["state"]["last"].get("status"), flush=True)
            if packet.get("stopped") or "png" in packet or packet["state"]["ended"]:
                break
    show(packet)


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except HTTPError as error:
        raise SystemExit(error.read().decode())
