"""Read only the DAVIS 2017 semi-supervised 480p trainval annotations."""
from __future__ import annotations

import argparse
import hashlib
import io
from pathlib import Path
from urllib.request import Request, urlopen
from zipfile import ZipFile

URL = "https://data.vision.ee.ethz.ch/csergi/share/davis/DAVIS-2017-trainval-480p.zip"
SIZE = 832_766_765
PARTS = (
    ("head.bin", 0, 20_303_881,
     "828fbc5ef10f17f59805c37ff67aaf5368e52f2eec8bc149cc9641f3d9767cdb"),
    ("tail.bin", 831_363_315, SIZE,
     "908408b36dec7497cfbe1050d365c7c9a02ce785ea57d3ece430414d53ae33f1"),
)


def part(cache: Path, spec: tuple, download: bool) -> bytes:
    name, start, end, digest = spec
    path = cache / name
    if path.is_file():
        data = path.read_bytes()
    elif download:
        request = Request(URL, headers={"Range": f"bytes={start}-{end - 1}",
                                        "Accept-Encoding": "identity"})
        with urlopen(request, timeout=60) as response:
            expected = f"bytes {start}-{end - 1}/{SIZE}"
            if response.status != 206 or response.headers.get("Content-Range") != expected:
                raise OSError("Exact HTTP range required. Use a local archive instead.")
            data = response.read(end - start + 1)
    else:
        raise FileNotFoundError(f"{path} missing. Supply a local archive or use --fetch.")
    if len(data) != end - start or hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"{name} did not match the pinned DAVIS release")
    if not path.exists():
        cache.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return data


class Ranges(io.RawIOBase):
    """A seekable ZIP view that refuses every read inside the JPEG range."""
    def __init__(self, cache: Path, download: bool):
        self.parts = [(spec[1], spec[2], part(cache, spec, download)) for spec in PARTS]
        self.pos = 0

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, offset, whence=io.SEEK_SET):
        pos = (0, self.pos, SIZE)[whence] + offset
        if not 0 <= pos <= SIZE:
            raise OSError("Invalid offset")
        self.pos = pos
        return pos

    def read(self, n=-1):
        pos = self.pos
        end = SIZE if n < 0 else min(SIZE, pos + n)
        for start, stop, data in self.parts:
            if start <= pos <= end <= stop:
                self.pos = end
                return data[pos - start:end - start]
        raise OSError("Attempted to access media bytes")


class Annotations:
    def __init__(self, archive=None, root=None, cache=Path("cache"), fetch=False):
        self.root = root
        self.ranges = None
        self.zip = None
        if root:
            if (root / "DAVIS").is_dir():
                self.root = root / "DAVIS"
        elif archive:
            self.zip = ZipFile(archive)
        else:
            self.ranges = Ranges(cache, fetch)
            self.zip = ZipFile(self.ranges)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        if self.zip:
            self.zip.close()
        if self.ranges:
            self.ranges.close()

    def read(self, name):
        if self.root:
            return (self.root / name).read_bytes()
        return self.zip.read("DAVIS/" + name)

    def splits(self):
        splits = {}
        for split, filename, expected in (("dev", "train", 60), ("holdout", "val", 30)):
            rows = self.read(f"ImageSets/2017/{filename}.txt").decode().split()
            if len(rows) != expected or len(set(rows)) != expected or splits.keys() & set(rows):
                raise ValueError(f"Unexpected split in {filename}")
            for video in sorted(rows):
                if not video.replace("-", "").isalnum():
                    raise ValueError("Invalid sequence name")
                splits[video] = split
        return splits

    def masks(self, video):
        directory = f"Annotations/480p/{video}/"
        if self.root:
            names = sorted(p.name for p in (self.root / directory).glob("*.png"))
        else:
            prefix = "DAVIS/" + directory
            names = sorted(p[len(prefix):] for p in self.zip.namelist()
                           if p.startswith(prefix) and p.endswith(".png"))
        if not names or names != [f"{i:05}.png" for i in range(len(names))]:
            raise ValueError(f"Missing or non-contiguous frames in {video}")
        for name in names:
            yield self.read(directory + name)


def source_options(parser: argparse.ArgumentParser):
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--archive", type=Path, help="Official DAVIS-2017-trainval-480p.zip")
    source.add_argument("--root", type=Path, help="Extracted DAVIS tree")
    source.add_argument("--fetch", action="store_true", help="Allow pinned annotation downloads")
    parser.add_argument("--cache", type=Path, default=Path("cache"))
