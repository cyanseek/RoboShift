"""Start the local RoboShift desk with a compatible interpreter. Standard library only."""
import argparse
import json
import locale
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
LOCAL = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
REQUIREMENTS = ROOT / "requirements.txt"
FLAGS = ["-B", "-E", "-X", "utf8"]


def language():
    if sys.platform == "win32":
        try:
            import ctypes
            return "zh" if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 4 else "en"
        except (AttributeError, OSError):
            pass
    try:
        return "zh" if (locale.getlocale()[0] or "").lower().startswith("zh") else "en"
    except ValueError:
        return "en"


def arguments(argv):
    parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    parser.add_argument("--lang", choices=("zh", "en"), default=language())
    parser.add_argument("--mode", choices=("logic", "physics"), default="physics")
    parser.add_argument("--yes", action="store_true")
    parser.add_argument("--check", action="store_true")
    opening = parser.add_mutually_exclusive_group()
    opening.add_argument("--no-open", action="store_true")
    opening.add_argument("--open", action="store_true")
    opts, extra = parser.parse_known_args(argv)
    command = ["-m", "roboshift", "desk", "--mode", opts.mode, "--lang", opts.lang]
    if not opts.no_open:
        command.append("--open")
    return opts, command + extra


def pins():
    result = {}
    for line in REQUIREMENTS.read_text(encoding="utf-8-sig").splitlines():
        line = line.partition("#")[0].strip()
        if line:
            match = re.fullmatch(r"([a-zA-Z0-9._-]+)==([a-zA-Z0-9.+_-]+)", line)
            if not match:
                raise ValueError("Expected package==version in requirements.txt")
            result[match[1]] = match[2]
    if not result:
        raise ValueError("Empty requirements.txt")
    return result


def interpreters():
    """Try project Python, caller, Windows launcher registrations and PATH."""
    yield LOCAL
    yield Path(sys.executable)
    if os.name == "nt" and shutil.which("py"):
        try:
            result = subprocess.run(["py", "-0p"], capture_output=True, timeout=8)
            for line in result.stdout.decode("mbcs", "replace").splitlines():
                path = re.search(r"((?:[A-Z]:\\|\\\\).+\\python\.exe)\s*$", line, re.I)
                if path:
                    yield Path(path[1])
        except (OSError, subprocess.TimeoutExpired):
            pass
    for name in ("python3", "python"):
        path = shutil.which(name)
        if path and "windowsapps" not in path.lower():
            yield Path(path)


# Probe in the candidate process. A distribution can be installed but fail to import.
PROBE = """
import importlib.metadata as metadata, json, sys
version = sys.version_info[:2]
if not (3, 10) <= version <= (3, 13):
    sys.exit(2)
expected = json.loads(sys.argv[1])
missing = []
for name, pin in expected.items():
    try:
        if metadata.version(name) != pin:
            missing.append(name)
    except metadata.PackageNotFoundError:
        missing.append(name)
if expected and not missing:
    try:
        import mujoco, numpy
        from PIL import Image
    except Exception as exc:
        missing.append(type(exc).__name__)
print(json.dumps({"version": list(version), "missing": missing, "prefix": sys.prefix}))
"""


def probe(exe, packages):
    try:
        result = subprocess.run([exe] + FLAGS + ["-c", PROBE, json.dumps(packages)],
                                cwd=ROOT, capture_output=True, timeout=40)
        if result.returncode == 0:
            return json.loads(result.stdout.decode("utf-8").strip().splitlines()[-1])
    except (OSError, UnicodeError, IndexError, ValueError, subprocess.TimeoutExpired):
        pass
    return None


def choose(packages):
    seen, base = set(), None
    for path in interpreters():
        if path in seen or not path.is_file():
            continue
        seen.add(path)
        info = probe(path, packages)
        if not info:
            continue
        if not info["missing"]:
            return path, info
        if base is None and path != LOCAL:
            base = (path, info)
    return base or (None, None)


def install(exe, packages, text, approved):
    # Never adopt or upgrade the contents of an unrelated .venv.
    marker = VENV / ".roboshift-incomplete"
    signature = json.dumps({"root": str(ROOT), "base": str(exe), "pins": packages}, sort_keys=True)
    existing = os.path.lexists(VENV)
    if existing and (VENV.resolve() != VENV or not marker.is_file()
                     or marker.read_text(encoding="utf-8") != signature):
        raise RuntimeError(text("已有 .venv 不匹配，未修改。请用匹配的 Python 运行，或在新目录解压。",
                                "Existing .venv left unchanged. Use a matching Python or a fresh extraction."))
    print(text("物理仿真需要以下版本。安装仅写入项目的 .venv，可能需要联网。",
               "Physics needs these packages. Installation uses the project's .venv and may download files."))
    print("  " + "  ".join(name + "==" + version for name, version in packages.items()), flush=True)
    if not approved:
        try:
            answer = input(text("在这里安装并继续？[y/N] ", "Install here and continue? [y/N] "))
        except EOFError:
            answer = ""
        if answer.strip().lower() not in ("y", "yes", "是"):
            print(text("已取消。可用 --mode logic 运行逻辑模式。",
                       "Cancelled. Use --mode logic for the dependency-free desk."))
            return False
    if not existing:
        VENV.mkdir()
        marker.write_text(signature, encoding="utf-8")
    if not LOCAL.is_file():
        subprocess.run([exe] + FLAGS + ["-m", "venv", str(VENV)], cwd=ROOT, check=True)
    info = probe(LOCAL, {})
    if not info or Path(info["prefix"]).resolve() != VENV:
        raise RuntimeError(text("专用环境不可用。", "The project environment is unavailable."))
    env = os.environ.copy()
    for key in ("PIP_TARGET", "PIP_PREFIX", "PIP_ROOT", "PIP_USER", "PYTHONHOME", "PYTHONPATH"):
        env.pop(key, None)
    subprocess.run([LOCAL] + FLAGS + ["-m", "pip", "--disable-pip-version-check", "--require-virtualenv",
                   "install", "--no-user", "--only-binary=:all:", "-r", str(REQUIREMENTS)],
                   cwd=ROOT, env=env, check=True)
    verified = probe(LOCAL, packages)
    if not verified or verified["missing"]:
        raise RuntimeError(text("依赖导入检查失败。", "Package import check failed."))
    marker.unlink()
    return True


def main(argv=None):
    opts, command = arguments(sys.argv[1:] if argv is None else argv)

    def text(zh, en):
        return zh if opts.lang == "zh" else en

    if "--help" in command or "-h" in command:
        print(text("启动选项  --yes 自动确认安装  --check 只查看环境  --no-open 不启动浏览器",
                   "Launcher options  --yes approve setup  --check inspect only  --no-open skip browser"),
              flush=True)
    try:
        if not (ROOT / "roboshift" / "__main__.py").is_file():
            raise RuntimeError(text("请先解压完整项目。", "Extract the complete project first."))
        packages = {} if opts.mode == "logic" or any(x in command for x in ("--help", "-h")) else pins()
        exe, info = choose(packages)
        if not exe:
            raise RuntimeError(text("需要 Python 3.10 至 3.13。", "Python 3.10 through 3.13 is required."))
        if opts.check:
            print(json.dumps(dict(ready=not info["missing"], python=str(exe), version=info["version"],
                                  missing=info["missing"], command=command), ensure_ascii=False))
            return int(bool(info["missing"]))
        if info["missing"]:
            if not install(exe, packages, text, opts.yes):
                return 1
            exe = LOCAL
        if "--help" not in command and "-h" not in command:
            print(text("正在启动 RoboShift。请保留此窗口，按 Ctrl+C 停止。",
                       "Starting RoboShift. Keep this window open. Press Ctrl+C to stop."), flush=True)
        return subprocess.call([exe] + FLAGS + command, cwd=ROOT)
    except subprocess.CalledProcessError as exc:
        print(text("安装失败。请检查网络和磁盘空间后重试。",
                   "Setup failed. Check connectivity and disk space, then retry."), file=sys.stderr)
        return exc.returncode or 1
    except (OSError, RuntimeError, ValueError) as exc:
        print("RoboShift:", exc, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
