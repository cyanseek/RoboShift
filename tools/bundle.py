"""Build a dependency-free download of the lab source or the full repository.

Only files in the Git index are included. Run the checks on the exact index before release.
The lightweight lab includes the handoff data and hardware models, without the paper,
web page, generative model answers or optional training resources.
"""
from pathlib import Path
import argparse
import hashlib
import subprocess
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED


ROOT = Path(__file__).resolve().parents[1]
RUNTIME = {"RoboShift.cmd", "bootstrap.py", "interact.py", "requirements.txt",
           "START.md", "LICENSE", "THIRD_PARTY.md", "CITATION.cff"}
FOLDERS = ("arm/", "receiver/", "mobile/", "roboshift/", "integrations/", "examples/")
HANDOFF = ("results/handoff/images/", "results/handoff/belt.json",
           "results/handoff/rollouts.csv", "results/handoff/summary.csv")


def items(full):
    listing = subprocess.check_output(["git", "ls-files", "-s", "-z"], cwd=ROOT)
    for line in listing.split(b"\0"):
        if not line:
            continue
        header, filename = line.split(b"\t", 1)
        mode, digest, level = header.split()
        if level != b"0" or mode not in (b"100644", b"100755"):
            raise ValueError("Unexpected repository entry")
        name = filename.decode()
        # The full shift adapter and operator relay use the study modules.
        if not full and name.startswith(("integrations/shifts/", "examples/relay.py")):
            continue
        if full or name in RUNTIME or name.startswith(FOLDERS + HANDOFF):
            yield name, digest


def make(output, full):
    files = dict(items(full))
    if not RUNTIME <= files.keys() or "roboshift/env.py" not in files:
        raise ValueError("Incomplete Git index")
    if not full:
        files["README.md"] = files["START.md"]
    if output.resolve().is_relative_to(ROOT) and full:
        raise ValueError("Save full archive outside the source directory")
    output.parent.mkdir(exist_ok=True, parents=True)
    prefix = "RoboShift/" if full else "RoboShift-lab/"
    with ZipFile(output, "w", compression=ZIP_DEFLATED, compresslevel=9) as archive:
        proc = subprocess.Popen(["git", "cat-file", "--batch"], stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, cwd=ROOT)
        try:
            for name, rev in sorted(files.items()):
                proc.stdin.write(rev+b"\n")
                proc.stdin.flush()
                sha, kind, length = proc.stdout.readline().split()
                if sha != rev or kind != b"blob":
                    raise ValueError(name)
                data = proc.stdout.read(int(length))
                if proc.stdout.read(1) != b"\n" or len(data) != int(length):
                    raise ValueError(name)
                if name.endswith(".cmd"):
                    data = data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
                z = ZipInfo(prefix+name, (2026, 12, 16, 0, 0, 0))
                z.create_system, z.external_attr = 3, 0o100644 << 16
                archive.writestr(z, data, compress_type=ZIP_DEFLATED, compresslevel=9)
        finally:
            proc.stdin.close()
            proc.wait()
    print(len(files), output.stat().st_size, hashlib.sha256(output.read_bytes()).hexdigest(), output.name)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--full", action="store_true")
    p.add_argument("output", type=Path)
    a = p.parse_args()
    make(a.output, a.full)
