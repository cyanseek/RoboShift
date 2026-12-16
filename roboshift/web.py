"""Single-user, loopback-only desk. A browser cannot send robot commands off this host."""
from __future__ import annotations
from contextlib import ExitStack
from http.server import BaseHTTPRequestHandler, HTTPServer
from io import BytesIO
import json
from pathlib import Path
from urllib.parse import urlsplit
import webbrowser

from .env import BRIEF, Shift, canonical
from .closeout import advise
from .operators import Operator
from .mcp import camera
from .scenarios import suite

STATIC = Path(__file__).resolve().parent / "live"


class Workbench:
    def __init__(self, task, layout, mode, destination=None):
        self.layout = layout
        self.mode = mode
        self.out = Path(destination) if destination else None
        self.sim = None
        self.number = 0
        self.reset(task)

    def reset(self, task):
        if self.sim and not self.sim.ended:
            raise ValueError("Finish or end this shift first.")
        new_case = suite(self.layout).get(task)
        if not new_case:
            raise ValueError("Unknown shift")
        if self.sim:
            self.sim.close()
        self.sim = Shift(new_case, self.mode)
        self.number += 1
        self.last_frame = None
        self.album = {}
        self.preview = None
        self.stage = task

    def next_action(self):
        # Rebuild from public messages only so an operator can hand back control.
        op = Operator()
        for row in self.sim.history:
            result = row["after"]["last"]
            if result["status"] == "receipt":
                op.proofs[result["ref"]] = result
            elif result["status"] == "journal":
                op.proofs = {r["ref"]: r for r in result["receipts"]}
            elif result["status"] == "inspection":
                op.views[result["ref"]] = result["view"]
            elif result["status"] == "actuated":
                op.views.pop(result["ref"], None)
                op.pushed.add(result["ref"])
        return op(self.sim.observe())

    def packet(self):
        s = self.sim
        p = dict(state=s.observe(), mode=s.mode, task=self.stage, session=self.number,
                 known=[r for r in s._journal if r["ref"] in s._seen], checks=s._checks,
                 history=[dict(step=row["after"]["step"], action=row["action"],
                               status=row["after"]["last"]["status"]) for row in s.history],
                 instructions=BRIEF, points={}, has_receiver_image=self.last_frame is not None)
        if s.mode == "physics":
            from arm.arm_engine import slot_points
            p["points"] = slot_points()
        if self.preview and self.preview.revision == s.epoch:
            p["motion"] = self.preview.view
        if s.ended:
            p["score"] = s.evidence()["score"]
        else:
            p["review"] = advise(s.history, p["state"])
        return p

    def image(self, view):
        if self.mode != "physics":
            return None
        if view == "receiver":
            return self.last_frame
        if view not in ("arm", "courier"):
            return None
        if view not in self.album:
            self.album[view] = camera(self.sim, view)
        return self.album[view]

    def change(self, op, data):
        s = self.sim
        if op == "reset":
            self.reset(data["task"])
            return self.packet()
        if s.ended:
            raise ValueError("The shift has ended.")
        if type(data.get("revision")) is not int or data.get("revision") != s.epoch:
            raise ValueError("The desk changed. Refresh before acting.")
        if op == "revise":
            s.revise(data["code"], data["kit"], data["dest"])
        elif op in ("action", "auto"):
            cmd = data["command"] if op == "action" else self.next_action()
            if not isinstance(cmd, str) or not 0 < len(cmd) <= 80:
                raise ValueError("Enter one command")
            if self.mode == "physics":
                from .motion import lengths, Preview
                before = lengths(s)
            res = s.step(cmd, expected=data["revision"])["last"]
            if self.mode == "physics":
                self.preview = Preview(s, before, cmd)
            if res["status"] == "inspection" and s.mode == "physics":
                from PIL import Image
                buf = BytesIO()
                Image.fromarray(s._chutes[res["ref"]].image()).save(buf, "JPEG", quality=95)
                self.last_frame = buf.getvalue()
            if res["status"] in ("arm", "unloaded", "loaded"):
                self.album.pop("arm", None)
            if res["status"] == "cart":
                self.album.pop("courier", None)
            if s.ended and self.out:
                s.save(self.out / f"shift-{self.number:03d}.json")
        else:
            raise ValueError("Unknown request")
        return self.packet()

    def close(self):
        if self.sim:
            self.sim.close()


def serve(task, layout, mode, *, port=0, open_browser=False, destination=None, language="en",
          windows_voice=False):
    desk = Workbench(task, layout, mode, destination)
    running = True
    voice = None

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        @property
        def host(self):
            return f"127.0.0.1:{self.server.server_port}"

        def respond(self, body, status=200, mime="application/json; charset=utf-8"):
            payload = body if isinstance(body, bytes) else canonical(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                             "img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'")
            self.end_headers()
            try:
                self.wfile.write(payload)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass

        def packet(self, data):
            if voice:
                data["windows_voice"] = voice.info
            return self.respond(data)

        def do_GET(self):
            if self.headers.get("Host") != self.host:
                return self.respond({}, 403)
            path = urlsplit(self.path).path
            if path == "/api/motion":
                return self.respond(desk.preview.render() if desk.preview else {})
            if path == "/api/state":
                return self.packet(desk.packet())
            if path in ("/api/arm.jpg", "/api/courier.jpg", "/api/receiver.jpg"):
                data = desk.image(path[5:-4])
                return self.respond(data, mime="image/jpeg") if data else self.respond({}, 404)
            if path == "/api/export" and desk.sim.ended:
                return self.respond(desk.sim.evidence())
            files = {"/":"index.html", "/index.html":"index.html", "/desk.js":"desk.js",
                     "/desk.css":"desk.css", "/motion.js":"motion.js"}
            if voice:
                files.update({"/windows-voice.js":"windows-voice.js", "/voice-pcm.js":"voice-pcm.js"})
            if path in files:
                file = STATIC / files[path]
                mime = {".js":"text/javascript", ".css":"text/css", ".html":"text/html"}[file.suffix]
                return self.respond(file.read_bytes(), mime=mime+"; charset=utf-8")
            self.respond({}, 404)

        def do_POST(self):
            nonlocal running
            if self.path in ("/api/voice", "/api/voice/sample"):
                return voice.handle(self) if voice else self.respond({}, 404)
            if (self.headers.get("Host") != self.host
                    or self.headers.get("Origin") not in (None, f"http://{self.host}")
                    or self.headers.get_content_type() != "application/json"):
                return self.respond({}, 403)
            try:
                n = int(self.headers.get("Content-Length", "0"))
                if not 0 < n <= 2048 or not self.path.startswith("/api/"):
                    return self.respond({}, 400)
                data = json.loads(self.rfile.read(n))
                if not isinstance(data, dict):
                    return self.respond({}, 400)
                if self.path == "/api/quit":
                    running = False
                    return self.respond({"stopped": True})
                return self.packet(desk.change(self.path[5:], data))
            except (KeyError, TypeError, ValueError) as exc:
                return self.respond({"error": str(exc)[:150]}, 400)

    try:
        with ExitStack() as stack:
            if windows_voice:
                from integrations.windows_voice import bridge
                voice = stack.enter_context(bridge())
            server = stack.enter_context(HTTPServer(("127.0.0.1", port), Handler))
            url = f"http://127.0.0.1:{server.server_port}/?lang={language}"
            print(url, flush=True)
            if open_browser:
                webbrowser.open(url)
            server.timeout = 1
            while running:
                server.handle_request()
    except KeyboardInterrupt:
        pass
    finally:
        desk.close()
