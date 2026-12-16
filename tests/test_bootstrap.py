"""Check the launcher in place without a browser or dependency installation."""
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
import unittest
from urllib.request import ProxyHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[1]
ENTRY = ([str(ROOT / "RoboShift.cmd")] if os.name == "nt" else
         [sys.executable, "-B", str(ROOT / "bootstrap.py")])
ENV = dict(os.environ, ROBOSHIFT_NO_PAUSE="1")
HTTP = build_opener(ProxyHandler({}))


class Bootstrap(unittest.TestCase):
    def test_forwarding(self):
        def check(*args):
            result = subprocess.run(ENTRY + ["--mode", "logic", "--check", *args],
                                    env=ENV, capture_output=True, check=True, timeout=45)
            return json.loads(result.stdout)["command"]

        base = check()
        self.assertEqual(base[:3], ["-m", "roboshift", "desk"])
        self.assertIn("--open", base)
        self.assertNotIn("--windows-voice", base)
        self.assertIn(base[base.index("--lang") + 1], ("zh", "en"))
        opts = check("--lang", "en", "--no-open", "--windows-voice", "--out", "new 班次")
        self.assertNotIn("--open", opts)
        self.assertEqual(opts[opts.index("--lang") + 1], "en")
        self.assertEqual(opts[-3:], ["--windows-voice", "--out", "new 班次"])

    def test_loopback(self):
        proc = subprocess.Popen(ENTRY + ["--mode", "logic", "--lang", "zh", "--port", "0", "--no-open"],
                                env=ENV, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, encoding="utf-8", errors="replace")
        inbox = queue.Queue()

        def read():
            for line in proc.stdout:
                if line.startswith("http://127.0.0.1:"):
                    inbox.put(line.strip())
            inbox.put("")

        threading.Thread(target=read, daemon=True).start()
        origin = None
        try:
            url = inbox.get(timeout=45)
            self.assertRegex(url, r"^http://127\.0\.0\.1:\d+/\?lang=zh$")
            origin = url.split("/?")[0]
            with HTTP.open(origin + "/api/state", timeout=10) as response:
                initial = json.load(response)
            self.assertEqual(initial["mode"], "logic")
            self.assertEqual(initial["state"]["step"], 0)
            self.assertNotIn("score", initial)
            req = Request(origin + "/api/auto", b'{"revision":0}', {"Content-Type":"application/json"})
            with HTTP.open(req, timeout=10) as response:
                self.assertEqual(json.load(response)["state"]["step"], 1)
        finally:
            if origin:
                quit_request = Request(origin + "/api/quit", b"{}", {"Content-Type":"application/json"})
                with HTTP.open(quit_request, timeout=10):
                    pass
            elif proc.poll() is None:
                proc.terminate()
            proc.wait(timeout=15)
            proc.stdout.close()
        self.assertEqual(proc.returncode, 0)


if __name__ == "__main__":
    unittest.main()
