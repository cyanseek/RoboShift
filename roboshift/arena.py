"""Loopback-only, score-blind operator endpoint. A run uses one single-threaded
event loop so that the MuJoCo OpenGL contexts stay on the creating thread.
"""
from __future__ import annotations

from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from secrets import token_hex, compare_digest
import time
import json

from .env import BRIEF, Shift, canonical
from .mcp import camera


class Session:
    def __init__(self, jobs, out, *, mode="physics"):
        self.out = Path(out)
        self.out.mkdir(exist_ok=False, parents=True)
        self.jobs = jobs
        self.current = -1
        self.mode = mode
        self.sim = None
        self.started = time.monotonic()
        self.timing = []
        self.actions = []
        self.next()

    def next(self):
        if self.sim and not self.sim.ended:
            raise ValueError("Finish the current shift first.")
        if self.current + 1 >= len(self.jobs):
            raise ValueError("All shifts ended.")
        if self.sim:
            self.sim.close()
        self.current += 1
        self.sim = Shift(self.jobs[self.current], self.mode)
        self.timing = []
        self.started = time.monotonic()
        self.actions = []

    def packet(self, brief=False):
        d = dict(index=self.current + 1, count=len(self.jobs), state=self.sim.observe())
        if brief:
            d["instructions"] = BRIEF
        # Public journal, distinct from the evaluator's private physical truth.
        d["known"] = [r for r in self.sim._journal if r["ref"] in self.sim._seen]
        return d

    def apply(self, command, revision):
        if not isinstance(command, str) or not 0 < len(command) <= 80 or type(revision) is not int:
            raise ValueError("Send one command and the latest revision.")
        self.timing.append(round(time.monotonic()-self.started, 4))
        self.sim.step(command, expected=revision)
        folder = self.out / f"run-{self.current+1:02d}"
        folder.mkdir(exist_ok=True)
        row = self.sim.history[-1]
        self.actions.append(dict(action=row["action"], step=row["after"]["step"],
                                 seconds=self.timing[-1]))
        (folder/"events.json").write_text(canonical(self.actions)+"\n", encoding="utf8")
        if self.sim.ended:
            self.sim.save(folder/"evidence.json")
        return self.packet()

    def close(self):
        if self.sim:
            self.sim.close()


def serve(jobs, out, access_file, *, mode="physics", stop_when_done=True, session_factory=Session):
    key = token_hex(24)
    session = session_factory(jobs, out, mode=mode)
    access_file = Path(access_file)
    done = False

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def send(self, obj, status=200, media="application/json"):
            payload = obj if isinstance(obj, bytes) else canonical(obj).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", media)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def authorized(self):
            return (self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"
                    and self.headers.get("Origin") is None
                    and compare_digest(self.headers.get("X-Shift-Key", "").encode(), key.encode()))

        def do_GET(self):
            if not self.authorized():
                return self.send({}, 403)
            if self.path in ("/arm", "/courier") and mode == "physics":
                return self.send(camera(session.sim, self.path[1:]), media="image/jpeg")
            if self.path in ("/observe", "/brief"):
                return self.send(session.packet(self.path == "/brief"))
            return self.send({}, 404)

        def do_POST(self):
            nonlocal done
            if not self.authorized():
                return self.send({}, 403)
            try:
                n = int(self.headers.get("Content-Length", "0"))
                if not 0 < n <= 512:
                    raise ValueError
                message = json.loads(self.rfile.read(n))
                if self.path == "/act":
                    result = session.apply(message["command"], message["revision"])
                elif self.path == "/next":
                    session.next()
                    result = session.packet()
                else:
                    return self.send({}, 404)
            except (TypeError, ValueError, KeyError):
                return self.send({"message": "Invalid request or shift status. Read /observe."}, 400)
            self.send(result)
            done = stop_when_done and session.sim.ended and session.current == len(jobs)-1

    try:
        with HTTPServer(("127.0.0.1", 0), Handler) as server:
            access_file.parent.mkdir(exist_ok=True, parents=True)
            with access_file.open("x", encoding="utf-8") as file:
                file.write(canonical({"port": server.server_port, "key": key}))
            print(f"Ready for {len(jobs)} shifts on local loopback.", flush=True)
            server.timeout = 1
            while not done:
                server.handle_request()
    finally:
        session.close()
    print("Session finished.", flush=True)
