"""Run from your own operator folder with a local, private access.json."""
from pathlib import Path
import json
import base64
import sys
from urllib.request import ProxyHandler, Request, build_opener
from urllib.error import HTTPError

HERE = Path(__file__).resolve().parent


def call(operation, data=None):
    auth = json.loads((HERE/"access.json").read_bytes())
    url = f"http://127.0.0.1:{int(auth['port'])}/{operation}"
    body = json.dumps(data).encode() if data is not None else None
    req = Request(url, body, {"X-Shift-Key": auth["key"], "Content-Type": "application/json"})
    with build_opener(ProxyHandler({})).open(req, timeout=90) as response:
        raw = response.read()
    if operation in ("arm", "courier"):
        file = HERE/(operation + ".jpg")
        file.write_bytes(raw)
        return str(file)
    return json.loads(raw)


def main(argv):
    if not argv or argv[0] == "brief":
        state = call("brief")
        print(state.pop("instructions"))
    elif argv[0] == "next":
        state = call("next", {})
    elif argv[0] in ("arm", "courier", "observe"):
        state = call(argv[0])
    else:
        if not argv[0].isdigit():
            raise SystemExit("Use: python interact.py REVISION COMMAND")
        state = call("act", {"command": " ".join(argv[1:]), "revision": int(argv[0])})
    if isinstance(state, str):
        print(state)
    else:
        s = state["state"]
        if "png" in state:
            image = HERE / ("frame-%02d.png" % s["step"])
            image.write_bytes(base64.b64decode(state.pop("png"), validate=True))
            state["inspection_image"] = image.name
        if s["ended"] and "index" not in state:
            print("Shift ended.")
        elif s["ended"]:
            print(f"Session {state['index']}/{state['count']} ended."
                  + (" Use next to continue." if state["index"] < state["count"] else " All shifts ended."))
        print(json.dumps(state, ensure_ascii=False, separators=(",", ":")))


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except HTTPError as exc:
        raise SystemExit(exc.read().decode())
