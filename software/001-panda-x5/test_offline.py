"""Portable tests. No systemd, camera, network, user profiles or BPU required."""
from pathlib import Path
from contextlib import redirect_stdout
import hashlib
import io
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import deploy
import fetch_models

sys.path.insert(0, str(Path(__file__).resolve().parent / "rdk-fair"))
from controls import GestureGate, destination
from names import Editor


class Navigation(unittest.TestCase):
    def test_five_pages(self):
        for i in range(5):
            self.assertEqual(destination(-1, i, 3), (i, i))
            self.assertEqual(destination(i, i, 5), (-1, i))
            for code, delta in [(12, -1), (13, 1)]:
                j = (i + delta) % 5
                self.assertEqual(destination(i, i, code), (j, j))
                self.assertEqual(destination(-1, i, code), (-1, j))

    def test_no_flicker_or_repeat(self):
        gate = GestureGate()
        t = 0
        hits = []
        right = (1, 13)
        for key in [right, None, (1, 12), None] * 8:
            t += .13
            self.assertIsNone(gate.feed((t, key), t))
            self.assertIsNone(gate.feedback(t))
        for key in [right] * 22 + [False] * 10 + [right] * 22 + [None] * 12 + [(1, 12)] * 18:
            t += .13
            code = gate.feed((t, key), t)
            if code:
                hits.append(code)
        self.assertEqual(hits, [13, 12])

    def test_opt_in_per_guest(self):
        first = Editor("测试")
        self.assertFalse(first.save)
        first.apply("persist")
        self.assertTrue(first.save)
        self.assertFalse(Editor("另一个").save)


class Files(unittest.TestCase):
    def setUp(self):
        silent = redirect_stdout(io.StringIO())
        silent.__enter__()
        self.addCleanup(silent.__exit__, None, None, None)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)

    def test_weights(self):
        (self.home / "models").mkdir()
        blob = self.home / "test.bin"
        blob.write_bytes(b"fixture")
        sha = hashlib.sha256(blob.read_bytes()).hexdigest()
        (self.home / "models/SHA256SUMS.txt").write_text(sha + "  models/test.bin")
        with patch.object(fetch_models, "APP", self.home):
            fetch_models.prepare(self.home)
            dest = self.home / "models/test.bin"
            self.assertEqual(dest.read_bytes(), blob.read_bytes())
            dest.write_bytes(b"existing")
            with self.assertRaises(ValueError):
                fetch_models.prepare(self.home)
            self.assertEqual(dest.read_bytes(), b"existing")

    def test_stage_runtime(self):
        # Use fixture weights and skip native compilation and model verification.
        import shutil
        fair = self.home / "src"
        (fair / "models").mkdir(parents=True)
        for pattern in ("*.py", "*.png"):
            for src in deploy.FAIR.glob(pattern):
                shutil.copy2(src, fair)
        for name in ("faceID.hbm", "yunet.onnx", "SHA256SUMS.txt"):
            (fair / "models" / name).touch()
        dest = self.home / "stage"
        with patch.object(deploy, "FAIR", fair), patch.object(subprocess, "run"):
            deploy.stage(dest)
        for module in ("app", "ui", "glass", "stream", "tros_pose", "depth_budget"):
            self.assertTrue((dest / "rdk-fair" / (module + ".py")).is_file(), module)
        unit = (deploy.FAIR / "rdk-stereo-depth.service").read_text()
        self.assertIn("stereo_image_topic:=/fair/stereo_input", unit)

    def test_install_and_restore(self):
        base = self.home / "install"
        units = self.home / "units"
        startup = self.home / "autostart/rdk-stereo.desktop"
        app = base / "app"
        units.mkdir()
        (units / deploy.MAIN).write_text("previous service")
        (self.home / "calibration").write_text("untouched")

        def stage(folder):
            folder.mkdir()
            (folder / "release").write_text("new")

        with patch.multiple(deploy, BASE=base, APP=app, UNITS=units, START=startup,
                            stage=stage, CALIB=self.home / "calibration"), patch.object(deploy, "service"):
            deploy.install(True)
            self.assertTrue(startup.is_file())
            self.assertEqual((app / "release").read_text(), "new")
            backup = base / (app / ".snapshot").read_text()
            deploy.restore(backup)
            self.assertFalse(app.exists())
            self.assertFalse(startup.exists())
            self.assertEqual((units / deploy.MAIN).read_text(), "previous service")
            self.assertEqual(deploy.CALIB.read_text(), "untouched")

    def test_failed_upgrade(self):
        app = self.home / "app"
        app.mkdir()
        (app / "release").write_text("previous")

        def fail_start(*args, **kwargs):
            if args[0] == "start":
                raise subprocess.CalledProcessError(1, "start")
            return False

        with patch.multiple(deploy, BASE=self.home, APP=app, UNITS=self.home / "units",
                            stage=lambda path: path.mkdir(), service=fail_start):
            with self.assertRaises(subprocess.CalledProcessError):
                deploy.install(False)
            self.assertEqual((app / "release").read_text(), "previous")
            self.assertFalse((self.home / "units" / deploy.MAIN).exists())


if __name__ == "__main__":
    unittest.main()
