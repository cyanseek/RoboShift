"""Optional Apache-2.0 Panda visual meshes, pinned to the bundled revision."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "detail_assets"
REV = json.loads((ROOT / "panda" / "manifest.json").read_text())["revision"]
SOURCE = f"https://raw.githubusercontent.com/google-deepmind/mujoco_menagerie/{REV}/franka_emika_panda/assets/"


def download(item):
    name, (size, blob) = item
    if not name.endswith(".obj") or Path(name).name != name:
        raise ValueError(name)
    path = DATA / name
    if path.exists():
        data = path.read_bytes()
    else:
        with urlopen(SOURCE + name, timeout=30) as r:
            data = r.read(size + 1)
    digest = hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
    if len(data) != size or digest != blob:
        raise ValueError(f"Upstream content mismatch for {name}")
    if not path.exists():
        path.write_bytes(data)
    return len(data)


if __name__ == "__main__":
    DATA.mkdir(exist_ok=True)
    entries = json.loads((ROOT / "detail_files.json").read_text())
    with ThreadPoolExecutor(max_workers=3) as pool:
        print(f"Verified {len(entries)} files, {sum(pool.map(download, entries.items()))} bytes")
