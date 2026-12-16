"""Short-lived, stdin-only local speech helper. Never import a device or a cloud client."""
from __future__ import annotations

from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic

ROOT = Path(__file__).resolve().parent
MIN_PCM, MAX_PCM = 6_400, 256_000  # 0.2 to 8 seconds, 16 kHz / 16-bit LE / mono
PCM = "application/octet-stream"


def _run(args, data=b"", timeout=12):
    return subprocess.run(args, input=data, stdin=None, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, shell=False, timeout=timeout,
                          creationflags=subprocess.CREATE_NO_WINDOW, check=True).stdout


@contextmanager
def bridge():
    if os.name != "nt":
        raise RuntimeError("--windows-voice requires Windows and .NET Framework 4.8.")
    root = Path(os.environ["SystemRoot"]) / "Microsoft.NET"
    fx = next((root / name / "v4.0.30319" for name in ("Framework64", "Framework")
               if (root / name / "v4.0.30319" / "csc.exe").is_file()), None)
    if fx is None:
        raise RuntimeError("Windows .NET Framework 4.8 compiler not found.")
    with TemporaryDirectory(prefix="roboshift-speech-") as temp:
        exe = Path(temp) / "Connector.exe"
        try:
            _run([fx / "csc.exe", "/nologo", "/codepage:65001", "/langversion:5", "/optimize+",
                  "/r:System.Core.dll", "/r:System.Web.Extensions.dll",
                  f"/r:{fx / 'WPF' / 'WindowsBase.dll'}", f"/r:{fx / 'WPF' / 'System.Speech.dll'}",
                  f"/out:{exe}", ROOT / "Connector.cs", ROOT / "upstream" / "Voice.cs",
                  ROOT / "upstream" / "MeteredInput.cs"], timeout=30)
            info = json.loads(_run([exe, "--probe"]))
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            raise RuntimeError("Cannot start local speech. Check .NET Framework and System.Speech.") from exc
        if not info["languages"]:
            raise RuntimeError("No Chinese or English Windows desktop speech recognizer installed.")
        yield WindowsVoice(exe, info)


class WindowsVoice:
    def __init__(self, exe, info):
        self.exe, self.info = exe, info

    def handle(self, request):
        """Only HTTP/1.x loopback requests. HTTPServer serializes work and closes each connection."""
        h = request.headers
        request.close_connection = True
        host = request.host
        if (request.client_address[0] != "127.0.0.1" or h.get_all("Host") != [host]
                or h.get_all("Origin") != [f"http://{host}"]
                or h.get("Sec-Fetch-Site", "same-origin") != "same-origin"):
            return request.respond({}, 403)
        if (h.get_all("Content-Type") != [PCM] or "Transfer-Encoding" in h
                or "Content-Encoding" in h or "Expect" in h):
            return request.respond({}, 415)
        size = h.get_all("Content-Length", [])
        if len(size) != 1 or not re.fullmatch(r"0|[1-9][0-9]{0,5}", size[0]):
            return request.respond({}, 400)
        n = int(size[0])
        lang = h.get_all("X-Voice-Language", [])
        if len(lang) != 1 or lang[0] not in self.info["languages"]:
            return request.respond({}, 400)
        try:
            if request.path == "/api/voice/sample":
                key = h.get_all("X-Voice-Sample", [])
                if n or lang[0] not in self.info["samples"] or key not in (["west"], ["east"]):
                    return request.respond({}, 400)
                pcm = _run([self.exe, "--sample", lang[0], key[0]])
                if not MIN_PCM <= len(pcm) <= MAX_PCM or len(pcm) % 2:
                    return request.respond({}, 502)
                return request.respond(pcm, mime=PCM)
            if "X-Voice-Sample" in h or n % 2 or not MIN_PCM <= n <= MAX_PCM:
                return request.respond({}, 413)
            # A fixed deadline also bounds clients that trickle individual bytes.
            data = bytearray()
            end = monotonic() + 3
            while len(data) < n:
                remaining = end - monotonic()
                if remaining <= 0:
                    raise TimeoutError()
                request.connection.settimeout(remaining)
                chunk = request.rfile.read1(n - len(data))
                if not chunk:
                    return request.respond({}, 400)
                data.extend(chunk)
            request.connection.settimeout(3)
            draft = json.loads(_run([self.exe, "--pcm", lang[0]], bytes(data)))
            return request.respond({"text": draft["text"], "confidence": draft["confidence"]})
        except (OSError, ValueError, subprocess.SubprocessError):
            return request.respond({}, 503)
