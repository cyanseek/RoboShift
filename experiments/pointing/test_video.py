"""Only hand-authored synthetic records. No data directory or network access."""
import csv
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

if __package__:
    from . import selector, verify_video, video
else:
    import selector
    import verify_video
    import video


def clip(name, path):
    """path contains rows of (x, y) pixel indices or None for each slot."""
    width, height = 103, 47
    frames, queries = [], []
    for t, row in enumerate(path):
        objects = []
        for j, pixel in enumerate(row):
            identity = 101-j*7  # intentionally unrelated to coordinate order
            box = None
            if pixel is not None:
                x, y = pixel
                box = [x/width, y/height, (x+1)/width, (y+1)/height]
                if t+6 < len(path):
                    queries.append(dict(video_id=name, split="holdout", frame=t, track_id=identity,
                                        point=[(x+.5)/width, (y+.5)/height], common=False,
                                        arrivals=[dict(frame=t+6, target_visible=False, pixel="void")]))
            objects.append(dict(visible=pixel is not None, track_id=identity, xyxy=box))
        frames.append(dict(frame=t, objects=objects))
    return dict(video_id=name, split="holdout", width=width, height=height,
                fps=24, frames=frames), queries


def rows(path, **keys):
    with path.open(encoding="utf-8", newline="") as f:
        return [r for r in csv.DictReader(f) if all(r[k] == str(v) for k, v in keys.items())]


def one(path, **keys):
    row, = rows(path, **keys)
    return row


class VideoTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent)
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name) / "scores"

    def test_anonymous_history_and_clocks(self):
        t, q = clip("anon", [[(80, 1), (3, 5)]] * 20)
        calls = []

        def spy(name, history, shown, gesture, pointer):
            self.assertIs(type(history), tuple)
            self.assertEqual(history, tuple((i, ((3.5, 5.5), (80.5, 1.5)))
                                            for i in range(shown, shown+19)))
            self.assertIn(pointer, ((3.5, 5.5), (80.5, 1.5)))
            self.assertIn(gesture-shown, (6, 0))
            calls.append((name, shown, gesture, pointer))
            return selector.choose(name, history, shown, gesture, pointer)

        video.score_clip(t, list(reversed(q)), spy)
        self.assertEqual(len(set(calls)), 2*2*2*5)
        for f in t["frames"]:
            for obj in f["objects"]:
                obj["track_id"] += 50
            f["objects"].reverse()
        for query in q:
            query["track_id"] += 50
        video.score_clip(t, list(reversed(q)), spy)
        self.assertEqual(calls[:40], calls[40:])

    def test_projection_and_exact_ties(self):
        t, q = clip("ties", [[(24, 3), (26, 3)]] * 19)
        # Concentric boxes have different bounds and identical anonymous centres.
        t["frames"][1]["objects"][0]["xyxy"] = [24/103, 2/47, 29/103, 5/47]
        t["frames"][18]["objects"][0]["xyxy"] = [23/103, 2/47, 25/103, 4/47]
        frames, _ = video.prepare(t)
        self.assertEqual(frames[1][1], ((26.5, 3.5), (26.5, 3.5)))
        self.assertEqual(frames[18][1][0], (24., 3.))
        cells, info = video.score_clip(t, q, selector.choose)
        self.assertEqual(info["tied_frames"], 1)
        self.assertEqual(cells[6, "all"][0]["tied_history"], 2)
        self.assertEqual(cells[6, "all"][0]["tied_receipt"], 0)
        self.assertTrue(video.pointer_tie(frames[0][1], (25.5, 3.5)))
        self.assertEqual(selector.choose("latest", frames[:1], 0, 0, (25.5, 3.5)), 0)
        video.evaluate([(t, q)], selector.choose, self.out)
        verify_video.verify([t], q, self.out)

    def test_missing_duplicate_and_invalid_index(self):
        t, q = clip("bad", [[(1, 1)]] * 19)
        for bad in (q[1:], q+q[:1]):
            with self.assertRaises(ValueError):
                video.score_clip(t, bad, selector.choose)
        for index in (-1, True, 1, 0.0):
            with self.assertRaises(ValueError):
                video.score_clip(t, q, lambda *args: index)
        with self.assertRaises(ValueError):
            video.grid(.1, 13, .5)

    def test_empty_frames_and_invisibility(self):
        path = [[(20, 3), (60, 8)]] * 19
        path[6] = [None, None]
        path[18] = [(20, 3), None]
        clips = [clip("gap", path), clip("empty", path[:-1]+[[None, None]]),
                 clip("too-short", path[:-1])]
        video.evaluate(clips, selector.choose, self.out)
        f = self.out / "by_video.csv"
        key = dict(video_id="gap", subset="all", controller="gesture-velocity")
        lagged = one(f, **key, lag_frames=6)
        self.assertEqual((lagged["n"], lagged["abstain"], lagged["invisible"]), ("2", "2", "1"))
        control = one(f, **key, lag_frames=0)
        self.assertEqual((control["correct"], control["wrong"]), ("1", "1"))
        self.assertTrue(all(r["abstain"] == "2" for r in rows(f, video_id="empty", subset="all")))
        self.assertTrue(all(r["n"] == "0" for r in rows(f, video_id="too-short")))
        self.assertTrue(all(r["macro"] == r["micro"] == "" and r["clips"] == "0"
                            for r in rows(self.out / "summary.csv", subset="multi")))
        verify_video.verify([v for v, _ in clips], [s for _, qs in clips for s in qs], self.out)

    def test_macro_pair_direction_and_exclusions(self):
        # Two visible starts, same translation. Latest jumps from the right to the left.
        moving = [[(4+2*i, 5), (40+2*i, 5)] for i in range(19)]
        clips = [clip("moving", moving), clip("fixed", [[(7, 8)]]*19),
                 clip("shooting", [[(12, 1)]]*19)]
        video.evaluate(clips, selector.choose, self.out)
        f = self.out / "summary.csv"
        keys = dict(subset="all", lag_frames=6)
        r = one(f, **keys, cohort="holdout", controller="latest")
        self.assertEqual((r["clips"], r["n"], r["correct"]), ("3", "4", "3"))
        self.assertAlmostEqual(float(r["macro"]), 5/6)
        self.assertAlmostEqual(float(r["micro"]), .75)
        s = one(f, **keys, cohort="sensitivity", controller="latest")
        self.assertEqual((s["clips"], s["n"], float(s["macro"])), ("2", "3", .75))
        p = self.out / "pairs.csv"
        for a, b, sign in [("latest", "displayed-nearest", 1), ("displayed-nearest", "latest", -1)]:
            pair = one(p, **keys, cohort="holdout", baseline=a, candidate=b)
            self.assertEqual(int(pair["gains"]) - int(pair["losses"]), sign)
            self.assertAlmostEqual(float(pair["macro_delta"]), sign/6)
            self.assertAlmostEqual(float(pair["micro_delta"]), sign/4)
        self.assertEqual(len(rows(p, **keys, cohort="holdout")), 25)
        self.assertEqual(len(rows(self.out / "pairs_by_video.csv")), 3*6*25)
        multi = one(f, subset="multi", lag_frames=6, cohort="holdout", controller="latest")
        self.assertEqual((multi["n"], multi["clips"]), ("2", "1"))
        verify_video.verify([v for v, _ in clips], [s for _, qs in clips for s in qs], self.out)
        with self.assertRaises(FileExistsError):
            video.evaluate(clips, selector.choose, self.out)

    def test_velocity_after_gap_and_direction_change(self):
        path = [[(1, 4), (90, 4)], [(3, 4), (90, 4)]] + [[None, None]]*2
        path += [[(9, 4), (3, 4)]] + [[(9+i, 4), (3, 4)] for i in range(1, 15)]
        t, q = clip("motion", path)
        frames, _ = video.prepare(t)
        self.assertEqual(selector.choose("displayed-nearest", frames, 0, 6, (1.5, 4.5)), 0)
        self.assertEqual(selector.choose("displayed-velocity", frames, 0, 6, (1.5, 4.5)), 1)
        video.evaluate([(t, q)], selector.choose, self.out)
        verify_video.verify([t], q, self.out)

    def test_cli_with_synthetic_input_and_tamper_detection(self):
        t, q = clip("synthetic", [[(i, 1), (33-i, 5)] for i in range(29)])
        with patch.object(video, "read_inputs", return_value=[(t, q)]), \
             patch.object(sys, "argv", ["video.py", "--input", "unused", "--out", str(self.out)]):
            video.main()
        verified = verify_video.verify([t], q, self.out)
        self.assertEqual(verified, {"by_video.csv": 30, "summary.csv": 60,
                                    "pairs_by_video.csv": 150, "pairs.csv": 300})
        f = self.out / "pairs.csv"
        contents = f.read_text(encoding="utf-8").splitlines()
        fields = contents[1].split(",")
        fields[contents[0].split(",").index("gains")] = "123"
        contents[1] = ",".join(fields)
        f.write_text("\n".join(contents)+"\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "gains"):
            verify_video.verify([t], q, self.out)

    def test_synthetic_files_full_shape_and_digest_check(self):
        src = self.out.parent / "synthetic"
        src.mkdir()
        names = ["drift-turn", "motocross-jump", "shooting"] + [f"v{i}" for i in range(27)]
        docs, clicks = [], []
        for i, name in enumerate(names + ["unused-dev"]):
            t, q = clip(name, [[((x*3+i) % 49, 4), (60-x, 9)] for x in range(19 + i % 6)])
            if name == "unused-dev":
                t["split"] = "dev"
                for row in q:
                    row["split"] = "dev"
            docs.append(t)
            clicks.extend(q)
        hashes = {}
        for file, records in [("queries.jsonl", clicks), ("trajectories.jsonl", docs)]:
            data = b"".join((json.dumps(r)+"\n").encode() for r in records)
            (src / file).write_bytes(data)
            hashes[file] = hashlib.sha256(data).hexdigest()
        fake_manifest = dict(sha256=hashes, videos=len(docs), masks=sum(len(d["frames"]) for d in docs),
                             mask_digest="synthetic", replay_fps=24, lag_frames=[6, 12, 24, 36])
        (src / "manifest.json").write_text(json.dumps(fake_manifest), encoding="utf-8")
        # Scope the synthetic pins to this test. Both readers still hash actual bytes.
        with patch.object(video, "EXPECTED", fake_manifest), \
             patch.object(verify_video, "SOURCES", tuple(hashes.items())), \
             patch.object(sys, "argv", ["video.py", "--input", str(src), "--out", str(self.out)]):
            video.main()
            verified = verify_video.verify(*verify_video.load(src), self.out)
            self.assertEqual(verified, {"by_video.csv": 900, "summary.csv": 60,
                                        "pairs_by_video.csv": 4500, "pairs.csv": 300})
            self.assertEqual(one(self.out / "summary.csv", subset="all", lag_frames=6,
                                 controller="latest", cohort="sensitivity")["clips"], "27")
            with (src / "queries.jsonl").open("ab") as stream:
                stream.write(b" ")
            with self.assertRaisesRegex(ValueError, "Digest mismatch"):
                video.read_inputs(src)
            with self.assertRaisesRegex(ValueError, "source hash"):
                verify_video.load(src)

    def test_invalid_manifest(self):
        self.out.mkdir()
        (self.out / "manifest.json").write_text(json.dumps({"sha256": {}}), encoding="utf-8")
        with self.assertRaises(ValueError):
            video.read_inputs(self.out)


if __name__ == "__main__":
    unittest.main()
