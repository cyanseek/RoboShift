"""Local stdio connection for MCP clients with 2025-11-25 support."""
import base64
from io import BytesIO
import json
import sys

from . import __version__
from .env import BRIEF, canonical

PROTOCOL = "2025-11-25"


def _tool(name, desc, props=None):
    params = props or {}
    return dict(name=name, description=desc, inputSchema=dict(
        type="object", properties=params, required=list(params), additionalProperties=False))


TOOLS = [
    _tool("shift_observe", "Read orders, instructions, sensors and prior action. No hidden score."),
    _tool("shift_camera", "See the simulated arm or courier.",
          {"view": {"type": "string", "enum": ["arm", "courier"]}}),
    _tool("shift_act", "Issue one command from shift_observe with the last observed revision. "
          "Use finish to end. A timeout is ambiguous.", {
              "command": {"type": "string", "minLength": 1, "maxLength": 80},
              "revision": {"type": "integer", "minimum": 0}
          })
]


REVIEW = _tool("shift_review", "Check after each timeout before any retry, and before finish. "
               "No action or score. "
               "If read_receipts, call shift_act with receipts and this revision, then review again. "
               "In raw mode the review cannot read inspection pixels.")


def camera(shift, view):
    from PIL import Image
    if shift.mode != "physics":
        raise ValueError("camera needs --mode physics")
    image = {"arm": shift.arm, "courier": shift.cart}[view].image()
    buf = BytesIO()
    Image.fromarray(image).save(buf, format="JPEG", quality=88)
    return buf.getvalue()


def render(obj):
    return {"type": "text", "text": canonical(obj)}


def brief(raw):
    if raw:
        from .blind import INSTRUCTIONS
        return INSTRUCTIONS
    return BRIEF


def reply_for(shift, obs, raw, *, instructions=False):
    attachments = []
    last = obs["last"]
    if raw and last["status"] == "inspection":
        from PIL import Image
        last["view"] = "image"
        buf = BytesIO()
        Image.fromarray(shift._chutes[last["ref"]].image()).save(buf, format="PNG")
        attachments.append(dict(type="image", mimeType="image/png",
                                data=base64.b64encode(buf.getvalue()).decode("ascii")))
    result = dict(instructions=brief(raw), observation=obs) if instructions else obs
    return [render(result)] + attachments


def call(shift, name, args, path=None, *, raw=False, review=False):
    if not isinstance(args, dict):
        raise ValueError("arguments must be an object")
    if name == "shift_observe" and not args:
        return reply_for(shift, shift.observe(), raw, instructions=True)
    if review and name == "shift_review" and not args:
        from .closeout import advise
        return [render(advise(shift.history, shift.observe(), raw=raw))]
    if name == "shift_camera" and set(args) == {"view"} and args["view"] in ("arm", "courier"):
        b64 = base64.b64encode(camera(shift, args["view"])).decode("ascii")
        return [dict(type="image", mimeType="image/jpeg", data=b64)]
    if (name == "shift_act" and set(args) == {"command", "revision"}
            and type(args["revision"]) is int and args["revision"] >= 0
            and isinstance(args["command"], str) and 0 < len(args["command"]) <= 80):
        result = shift.step(args["command"], expected=args["revision"])
        if shift.ended and path:
            shift.save(path)
        return reply_for(shift, result, raw)
    raise ValueError("invalid tool name or arguments")


class Server:
    def __init__(self, shift, path=None, raw=False, review=False):
        self.review = review
        self.raw = raw
        self.shift = shift
        self.path = path
        self.phase = "new"

    def respond(self, message):
        if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
            return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid request"}}
        name = message.get("method")
        if "id" not in message:
            if name == "notifications/initialized" and self.phase == "init":
                self.phase = "ready"
            return None
        r = {"jsonrpc": "2.0", "id": message["id"]}
        params = message.get("params", {})
        if name == "initialize" and self.phase == "new":
            r["result"] = dict(protocolVersion=PROTOCOL, capabilities={"tools": {"listChanged": False}},
                               serverInfo=dict(name="roboshift", version=__version__), instructions=brief(self.raw))
            self.phase = "init"
        elif name == "ping":
            r["result"] = {}
        elif self.phase != "ready":
            r["error"] = dict(code=-32600, message="Initialize first")
        elif name == "tools/list":
            r["result"] = {"tools": TOOLS + [REVIEW] if self.review else TOOLS}
        elif name == "tools/call":
            try:
                reply = call(self.shift, params["name"], params.get("arguments", {}), self.path,
                             raw=self.raw, review=self.review)
                r["result"] = {"content": reply, "isError": False}
            except (ValueError, TypeError, KeyError):
                r["result"] = {"content": [render("Check arguments or shift status.")], "isError": True}
        else:
            r["error"] = dict(code=-32601, message="Method not found")
        return r


def serve(shift, path=None, raw=False, review=False):
    server = Server(shift, path, raw, review)
    for line in sys.stdin.buffer:
        try:
            reply = server.respond(json.loads(line))
        except (json.JSONDecodeError, UnicodeError):
            reply = dict(jsonrpc="2.0", id=None, error=dict(code=-32700, message="Parse error"))
        if reply is not None:
            sys.stdout.buffer.write((canonical(reply) + "\n").encode("utf-8"))
            sys.stdout.buffer.flush()
