"""tools/doctor.py: each check reports PASS / WARN / FAIL correctly, never changes the
database and never prints a secret."""

import os
import sqlite3
import sys
import tempfile
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import doctor  # noqa: E402


class FakeCap:
    def __init__(self, frame, opened=True):
        self.frame, self.opened, self.released = frame, opened, False

    def isOpened(self):
        return self.opened

    def read(self):
        return (self.frame is not None), self.frame

    def release(self):
        self.released = True


def status(results, name):
    return next(r for r in results if r.name == name).status


class TestDoctor(unittest.TestCase):
    def test_camera_dark_bright_closed(self):
        rng = np.random.default_rng(1)
        dark = rng.integers(0, 30, (480, 640, 3), dtype=np.uint8)
        ok = rng.integers(60, 200, (480, 640, 3), dtype=np.uint8)
        r = doctor.check_camera(0, opener=lambda i: FakeCap(dark))
        self.assertEqual(status(r, "camera"), doctor.PASS)
        self.assertEqual(status(r, "camera light"), doctor.WARN)
        r = doctor.check_camera(0, opener=lambda i: FakeCap(ok))
        self.assertEqual(status(r, "camera light"), doctor.PASS)
        cap = FakeCap(None, opened=False)
        r = doctor.check_camera(0, opener=lambda i: cap)
        self.assertEqual(status(r, "camera"), doctor.FAIL)
        self.assertTrue(cap.released)
        r = doctor.check_camera(0, opener=lambda i: FakeCap(None))
        self.assertEqual(status(r, "camera"), doctor.FAIL)

    def test_microphone(self):
        self.assertEqual(doctor.check_microphone(lambda: ["MacBook Air Microphone"])[0].status, doctor.PASS)
        self.assertEqual(doctor.check_microphone(lambda: [])[0].status, doctor.FAIL)

        def broken():
            raise OSError("no portaudio")
        self.assertEqual(doctor.check_microphone(broken)[0].status, doctor.FAIL)

    def test_speech_voices(self):
        class R:
            stdout = ("Samantha            en_US    # Hello! My name is Samantha.\n"
                      "Lekha               hi_IN    # नमस्ते\n").encode("utf-8")
        r = doctor.check_speech(runner=lambda *a, **k: R(), which=lambda n: "/usr/bin/say",
                                platform_name="darwin")
        self.assertTrue(all(x.status == doctor.PASS for x in r), [(x.name, x.status) for x in r])

        class NoHindi:
            stdout = b"Samantha            en_US    # Hello\n"
        r = doctor.check_speech(runner=lambda *a, **k: NoHindi(), which=lambda n: "/usr/bin/say",
                                platform_name="darwin")
        self.assertEqual(status(r, "voice Hindi (Lekha)"), doctor.WARN)
        self.assertEqual(doctor.check_speech(which=lambda n: None, platform_name="darwin")[0].status, doctor.FAIL)

    def test_speech_voices_windows(self):
        class WinR:
            stdout = "Microsoft David\ten-US\nMicrosoft Hemant\thi-IN\n".encode("utf-8")
        r = doctor.check_speech(runner=lambda *a, **k: WinR(),
                                which=lambda n: "C:\\ps.exe" if n == "powershell" else None,
                                platform_name="win32")
        self.assertTrue(all(x.status == doctor.PASS for x in r), [(x.name, x.status) for x in r])
        self.assertEqual(next(x for x in r if x.name == "voice Hindi").detail, "Microsoft Hemant")

        class WinEnOnly:
            stdout = b"Microsoft David\ten-US\n"
        r2 = doctor.check_speech(runner=lambda *a, **k: WinEnOnly(),
                                 which=lambda n: "C:\\ps.exe" if n == "powershell" else None,
                                 platform_name="win32")
        self.assertEqual(status(r2, "voice Hindi"), doctor.WARN)
        self.assertNotIn("macOS", doctor.show(r2))
        fail = doctor.check_speech(which=lambda n: None, platform_name="win32")
        self.assertEqual(fail[0].status, doctor.FAIL)
        self.assertNotIn("run it on a Mac", fail[0].fix)

    def test_database_is_read_only_and_checked(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "sense_memory.db")
            conn = sqlite3.connect(path)
            conn.execute("CREATE TABLE environmental_memory (name TEXT)")
            conn.execute("INSERT INTO environmental_memory VALUES ('my cup')")
            conn.commit()
            conn.close()
            before = (os.path.getmtime(path), os.path.getsize(path), open(path, "rb").read())
            r = doctor.check_database(path)
            self.assertEqual(r[0].status, doctor.PASS)
            self.assertIn("environmental_memory 1", r[0].detail)
            self.assertEqual(before, (os.path.getmtime(path), os.path.getsize(path), open(path, "rb").read()))
            self.assertEqual(sorted(os.listdir(d)), ["sense_memory.db"])      # no -wal / -journal left
            bad = os.path.join(d, "bad.db")
            with open(bad, "wb") as f:
                f.write(b"not a database at all" * 100)
            r = doctor.check_database(bad)
            self.assertEqual(r[0].status, doctor.FAIL)
            self.assertIn("Do NOT delete", r[0].fix)
            self.assertTrue(os.path.exists(bad))
        self.assertEqual(doctor.check_database("/nonexistent/x.db")[0].status, doctor.WARN)

    def test_guardian_never_prints_secrets(self):
        with tempfile.TemporaryDirectory() as d:
            env = {"SENSE_TELEGRAM_BOT_TOKEN": "123456:SECRET-TOKEN-abc", "SENSE_TELEGRAM_CHAT_ID": "987654321"}
            r = doctor.check_guardian(env=env, base=d)
            self.assertEqual(r[0].status, doctor.PASS)
            text = doctor.show(r)
            self.assertNotIn("SECRET", text)
            self.assertNotIn("987654321", text)
            self.assertEqual(doctor.check_guardian(env={}, base=d)[0].status, doctor.WARN)

    @unittest.skipIf(os.name == "nt", "POSIX file mode bits do not apply on Windows")
    def test_private_dir_mode(self):
        with tempfile.TemporaryDirectory() as d:
            old = os.environ.get("SENSE_PRIVATE_DIR")
            os.environ["SENSE_PRIVATE_DIR"] = d
            try:
                os.chmod(d, 0o755)
                self.assertEqual(doctor.check_private_dir()[0].status, doctor.WARN)
                os.chmod(d, 0o700)
                self.assertEqual(doctor.check_private_dir()[0].status, doctor.PASS)
            finally:
                if old is None:
                    os.environ.pop("SENSE_PRIVATE_DIR", None)
                else:
                    os.environ["SENSE_PRIVATE_DIR"] = old

    def test_private_dir_windows_note(self):
        with tempfile.TemporaryDirectory() as d:
            old = os.environ.get("SENSE_PRIVATE_DIR")
            os.environ["SENSE_PRIVATE_DIR"] = d
            try:
                r = doctor.check_private_dir(platform_name="win32")
                self.assertEqual(r[0].status, doctor.PASS)
                self.assertIn("Windows NTFS", r[0].detail)
            finally:
                if old is None:
                    os.environ.pop("SENSE_PRIVATE_DIR", None)
                else:
                    os.environ["SENSE_PRIVATE_DIR"] = old

    def test_packages_and_summary(self):
        def importer(name):
            if name == "pyaudio":
                raise ImportError(name)

            class M:
                __version__ = "4.9.0" if name == "cv2" else "1.0"
            return M
        r = doctor.check_packages(importer, platform_name="darwin")
        self.assertEqual(status(r, "package PyAudio"), doctor.FAIL)
        self.assertIn("portaudio", next(x for x in r if x.name == "package PyAudio").fix)
        self.assertEqual(status(r, "package opencv-python"), doctor.PASS)

        rw = doctor.check_packages(importer, platform_name="win32")
        self.assertNotIn("brew", next(x for x in rw if x.name == "package PyAudio").fix)
        self.assertIn("WINDOWS.md", next(x for x in rw if x.name == "package PyAudio").fix)

        def old_cv(name):
            class M:
                __version__ = "4.5.1"
            return M
        self.assertEqual(status(doctor.check_packages(old_cv), "package opencv-python"), doctor.FAIL)
        self.assertIn("NOT READY", doctor.show(r))

    def test_quick_run_never_raises(self):
        results = doctor.run(quick=True)
        self.assertTrue(results)
        self.assertTrue(all(r.status in (doctor.PASS, doctor.WARN, doctor.FAIL) for r in results))


if __name__ == "__main__":
    unittest.main()
