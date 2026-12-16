"""Regression tests for video, contact causality and the RGB observation boundary."""
from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import mujoco as mj
import numpy as np
from PIL import Image

from . import Receiver, inspect_rgb
from . import model as plant
from .evaluate import run_policy
from .station import RELEASE_STEPS, RECOVER_STEPS


class ReceiverTests(unittest.TestCase):
    def test_release_acknowledgment_and_opposite_outcomes(self):
        with Receiver(0, "red") as a, Receiver(1, "red") as b:
            np.testing.assert_array_equal(a.image(), b.image())
            self.assertEqual(a.release(), b.release())
            self.assertEqual([r["ctrl"] for r in a._samples], [r["ctrl"] for r in b._samples])
            self.assertEqual((a.inspect(), b.inspect()), ("received", "pending"))
            self.assertEqual((a.truth()["status"], b.truth()["status"]), ("received", "pending"))
            self.assertEqual(a.recover(), b.recover())
            self.assertEqual((a.inspect(), b.inspect()), ("unknown", "received"))
            self.assertTrue(a.truth()["wrong_bin"])
            self.assertTrue(b.truth()["received"])
            self.assertEqual([r["ctrl"] for r in a._samples], [r["ctrl"] for r in b._samples])

    def test_controls_move_a_free_body_via_actual_contacts(self):
        with Receiver(1, "green") as r:
            self.assertEqual(r._d.joint("cargo").qpos.shape, (7,))
            initial = r.truth()["x_m"]
            r.release()
            middle = r.truth()["x_m"]
            self.assertGreater(r._events[0]["ram_impulse_ns"], .05)
            self.assertGreater(middle-initial, .20)
            self.assertTrue(r.truth()["settled"])
            r.recover()
            self.assertEqual(r._events[1]["ram_impulse_ns"], 0.)
            self.assertGreater(r._events[1]["belt_abs_shear_ns"], .02)
            self.assertAlmostEqual(r.truth()["x_m"]-middle, .20, places=6)
            self.assertTrue(r.truth()["settled"])

    def test_no_actuation_no_delivery(self):
        with Receiver(1, "blue") as idle:
            idle._motion("idle", lambda t: (0., 0.), RELEASE_STEPS)
            self.assertAlmostEqual(idle.truth()["x_m"], -.255, places=6)
            self.assertFalse(idle.truth()["received"])
        with Receiver(1, "blue") as stalled:
            stalled.release()
            x = stalled.truth()["x_m"]
            stalled._motion("idle", lambda t: (0., 0.), RECOVER_STEPS)
            self.assertAlmostEqual(stalled.truth()["x_m"], x, places=6)
            self.assertTrue(stalled.truth()["pending"])

    def test_inspect_uses_only_image(self):
        with Receiver(1, "purple") as pending, Receiver(0, "purple") as received:
            pending.release()
            received.release()
            image = received.image()
            self.assertEqual(Receiver.inspect(SimpleNamespace(image=lambda: image)), "received")
            pending.image = lambda: image
            self.assertEqual(pending.inspect(), "received")
            self.assertTrue(pending.truth()["pending"])

    def test_RGB_contract(self):
        with Receiver(0, "分拣套件") as r:
            rgb = r.image()
            self.assertEqual(rgb.shape, (256, 640, 3))
            self.assertEqual(rgb.dtype, np.uint8)
            self.assertEqual(inspect_rgb(rgb), "unknown")
            self.assertFalse(np.shares_memory(rgb, r.image()))
            r.release()
            self.assertEqual(r.inspect(), "received")
        for malformed in (None, np.zeros((2, 4), np.uint8), np.zeros((256, 640, 3), np.uint8),
                          np.zeros((256, 640, 4), np.uint8), np.ones((256, 640, 3), float)):
            self.assertEqual(inspect_rgb(malformed), "unknown")

    def test_rendered_occlusion_and_two_candidates(self):
        # Add visible, non-colliding geometry to the actual render. Physics is unchanged.
        for x, width, shade in ((0., .040, ".4 .4 .4"), (0., .008, ".4 .4 .4"),
                                (.2, .023, "1 .1 .1")):
            extra = (f'<geom class="paint" type="box" pos="{x} 0 .08" '
                     f'size="{width} .024 .001" rgba="{shade} 1"/>')
            xml = plant.xml(.115, "red").replace("</worldbody>", extra+"</worldbody>")
            m = mj.MjModel.from_xml_string(xml)
            d = mj.MjData(m)
            for i in range(RELEASE_STEPS):
                d.ctrl[:] = plant.release_command(i*plant.STEP)
                mj.mj_step(m, d)
            self.assertLess(abs(d.joint("cargo").qpos[0]), .005)
            with mj.Renderer(m, height=plant.HEIGHT, width=plant.WIDTH) as camera:
                camera.update_scene(d, camera="inspection")
                self.assertEqual(inspect_rgb(camera.render()), "unknown")

    def test_no_pose_writes_and_reproducibility(self):
        with Receiver(3, "teal") as a, Receiver(3, "teal") as b:
            for dock in (a, b):
                dock.release()
                dock.recover()
            self.assertEqual(a._samples, b._samples)
            np.testing.assert_array_equal(a.image(), b.image())
            model, replay = plant.build(.065, "teal", .085, .012)
            for program, steps in ((plant.release_command, RELEASE_STEPS),
                                   (plant.recover_command, RECOVER_STEPS)):
                for i in range(steps):
                    replay.ctrl[:] = program(i*plant.STEP)
                    mj.mj_step(model, replay)
                mj.mj_forward(model, replay)
            np.testing.assert_allclose(replay.qpos, a._d.qpos, atol=1e-12, rtol=0)

    def test_unknown_policy_does_not_recover(self):
        receipt, seen, confirmation = run_policy("inspect", lambda: {"status": "sent"},
                                                lambda: "unknown", lambda: self.fail("Unexpected recovery"))
        self.assertEqual(receipt, {"status": "sent"})
        self.assertEqual(seen, confirmation)
        self.assertEqual(seen, "unknown")

    def test_operation_order(self):
        with Receiver(1, "amber") as r:
            with self.assertRaises(RuntimeError):
                r.recover()
            r.release()
            with self.assertRaises(RuntimeError):
                r.release()
            r.recover()
            with self.assertRaises(RuntimeError):
                r.recover()
        with self.assertRaises(RuntimeError):
            r.inspect()
        for layout in (True, -1, 1.25):
            with self.assertRaises(ValueError):
                Receiver(layout, "red")

    def test_video_or_snapshots_do_not_change_the_live_world(self):
        with TemporaryDirectory(dir=Path(__file__).resolve().parent) as directory:
            with Receiver(1, "amber") as r:
                r.release()
                r.recover()
                old_state = r.truth()
                old_image = r.image()
                folder = r.save(directory, video=False)
                log = json.loads((folder / "trace.json").read_text(encoding="utf-8"))
                self.assertEqual(log["checked_samples"], 230)
                self.assertEqual(log["captures"]["released"]["observation"], "pending")
                self.assertEqual(log["captures"]["final"]["observation"], "received")
                self.assertEqual(old_state, r.truth())
                np.testing.assert_array_equal(np.asarray(Image.open(folder / "final.png")), old_image)
                np.testing.assert_array_equal(r.image(), old_image)

    def test_gif_without_ffmpeg(self):
        from .record import _encode
        with TemporaryDirectory(dir=Path(__file__).resolve().parent) as directory:
            with Receiver(0, "amber") as r:
                frames = [r.image()]
                r.release()
                frames.append(r.image())
            with patch("shutil.which", return_value=None), patch("sys.prefix", directory):
                movie = _encode(frames, Path(directory))
            self.assertEqual(movie, "replay.gif")
            with Image.open(Path(directory) / movie) as gif:
                self.assertEqual(gif.n_frames, 2)
                gif.seek(1)
                self.assertEqual(inspect_rgb(np.asarray(gif.convert("RGB"))), "received")


if __name__ == "__main__":
    unittest.main()

