"""Unit tests for platform_audio.py (macOS + Windows, fake subprocesses only)."""

import base64
import os
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import platform_audio  # noqa: E402


def _decode_ps_script(argv):
    idx = argv.index("-EncodedCommand") + 1
    return base64.b64decode(argv[idx]).decode("utf-16-le")


class TestRateConversion(unittest.TestCase):
    def test_wpm_to_sapi_rate(self):
        self.assertEqual(platform_audio.wpm_to_sapi_rate(190), 0)
        self.assertEqual(platform_audio.wpm_to_sapi_rate("190"), 0)
        self.assertEqual(platform_audio.wpm_to_sapi_rate(150), -3)
        self.assertEqual(platform_audio.wpm_to_sapi_rate(235), 3)
        self.assertEqual(platform_audio.wpm_to_sapi_rate(130), -4)
        self.assertEqual(platform_audio.wpm_to_sapi_rate(260), 5)
        self.assertEqual(platform_audio.wpm_to_sapi_rate(0), -10)
        self.assertEqual(platform_audio.wpm_to_sapi_rate(500), 10)
        self.assertEqual(platform_audio.wpm_to_sapi_rate("invalid"), 0)

    def test_wpm_to_winrt_rate(self):
        self.assertEqual(platform_audio.wpm_to_winrt_rate(190), 1.0)
        self.assertEqual(platform_audio.wpm_to_winrt_rate(380), 2.0)
        self.assertEqual(platform_audio.wpm_to_winrt_rate(50), 0.5)
        self.assertEqual(platform_audio.wpm_to_winrt_rate("bad"), 1.0)


class TestSpeakCommand(unittest.TestCase):
    def test_macos_command_exact(self):
        self.assertEqual(
            platform_audio.speak_command("Stairs ahead", 190, platform="darwin"),
            ["say", "-r", "190", "Stairs ahead"],
        )
        self.assertEqual(
            platform_audio.speak_command("आगे सीढ़ियाँ हैं।", 175, voice="Lekha", platform="darwin"),
            ["say", "-v", "Lekha", "-r", "175", "आगे सीढ़ियाँ हैं।"],
        )

    def test_windows_command_safely_encodes_special_chars_and_devanagari(self):
        tricky = 'Careful; "chair" & \'table\' $(calc.exe); आगे सीढ़ियाँ हैं।'
        argv = platform_audio.speak_command(tricky, 150, voice="Microsoft Hemant", platform="win32")
        self.assertIn("-EncodedCommand", argv)
        self.assertIn("-NoProfile", argv)
        self.assertIn("-NonInteractive", argv)
        script = _decode_ps_script(argv)
        self.assertIn("$s.Rate = -3", script)
        # Raw dangerous characters must NOT be concatenated directly into script syntax
        self.assertNotIn("$(calc.exe)", script)
        self.assertNotIn('"chair"', script)
        # Decode the Base64 payloads inside the script and verify lossless round-trip
        import re
        b64_strings = re.findall(r"FromBase64String\('([A-Za-z0-9+/=]+)'\)", script)
        self.assertEqual(len(b64_strings), 2)
        decoded_voice = base64.b64decode(b64_strings[0]).decode("utf-8")
        decoded_text = base64.b64decode(b64_strings[1]).decode("utf-8")
        self.assertEqual(decoded_voice, "Microsoft Hemant")
        self.assertEqual(decoded_text, tricky)

    def test_windows_command_without_voice(self):
        argv = platform_audio.speak_command("Hello", 190, voice=None, platform="win32")
        script = _decode_ps_script(argv)
        self.assertNotIn("SelectVoice", script)
        self.assertIn("$s.Rate = 0", script)


class TestStopSpeech(unittest.TestCase):
    def test_macos_stop_calls_killall(self):
        calls = []
        ok = platform_audio.stop_speech(platform="darwin", run_fn=lambda cmd, **kw: calls.append(cmd))
        self.assertTrue(ok)
        self.assertEqual(calls, [["killall", "say"]])

    def test_windows_stop_terminates_only_tracked_process(self):
        class FakeProc:
            def __init__(self, alive=True, timeout_on_wait=False):
                self.alive = alive
                self.timeout_on_wait = timeout_on_wait
                self.terminated = False
                self.killed = False

            def poll(self):
                return None if self.alive else 0

            def terminate(self):
                self.terminated = True

            def wait(self, timeout=None):
                if self.timeout_on_wait:
                    raise TimeoutError("still alive")

            def kill(self):
                self.killed = True

        p1 = FakeProc(alive=True, timeout_on_wait=False)
        platform_audio.track_process(p1)
        self.assertTrue(platform_audio.stop_speech(platform="win32"))
        self.assertTrue(p1.terminated)
        self.assertFalse(p1.killed)
        # Calling again when nothing is tracked is a safe no-op
        self.assertFalse(platform_audio.stop_speech(platform="win32"))

        p2 = FakeProc(alive=True, timeout_on_wait=True)
        platform_audio.track_process(p2)
        self.assertTrue(platform_audio.stop_speech(platform="win32"))
        self.assertTrue(p2.terminated)
        self.assertTrue(p2.killed)


class TestEarconsAndVoices(unittest.TestCase):
    def test_macos_earcons(self):
        popens = []
        with mock.patch("platform_audio.os.path.exists", return_value=True):
            self.assertTrue(platform_audio.play_earcon("listen", platform="darwin",
                                                       popen_fn=lambda cmd, **kw: popens.append(cmd)))
            self.assertTrue(platform_audio.play_earcon("alert", platform="darwin",
                                                       popen_fn=lambda cmd, **kw: popens.append(cmd)))
        self.assertEqual(popens, [["afplay", platform_audio.MAC_LISTEN_EARCON],
                                  ["afplay", platform_audio.MAC_ALERT_EARCON]])

    def test_windows_earcons_non_blocking(self):
        played = []
        fake_winsound = types.SimpleNamespace(
            SND_ALIAS=1,
            SND_ASYNC=2,
            SND_NODEFAULT=4,
            PlaySound=lambda alias, flags: played.append((alias, flags)),
        )
        with mock.patch.dict(sys.modules, {"winsound": fake_winsound}):
            self.assertTrue(platform_audio.play_earcon("listen", platform="win32"))
            self.assertTrue(platform_audio.play_earcon("alert", platform="win32"))
        self.assertEqual(len(played), 2)
        self.assertTrue(all(flags & fake_winsound.SND_ASYNC for _, flags in played))

    def test_invalid_earcon_raises(self):
        with self.assertRaises(ValueError):
            platform_audio.play_earcon("unknown", platform="win32")

    def test_list_voices_both_platforms(self):
        mac_out = b"Lekha               hi_IN    # namaste\nSamantha            en_US    # hello\n"
        win_out = "Microsoft David Desktop\ten-US\nMicrosoft Hemant\thi-IN\n".encode("utf-8")

        class Res:
            def __init__(self, stdout):
                self.stdout = stdout

        mac_voices = platform_audio.list_voices(platform="darwin", run_fn=lambda *a, **k: Res(mac_out))
        win_voices = platform_audio.list_voices(platform="win32", run_fn=lambda *a, **k: Res(win_out))
        self.assertEqual(mac_voices, {"Lekha": "hi_IN", "Samantha": "en_US"})
        self.assertEqual(win_voices, {"Microsoft David Desktop": "en-US", "Microsoft Hemant": "hi-IN"})
        self.assertEqual(platform_audio.find_hindi_voice(mac_voices, platform="darwin"), "Lekha")
        self.assertEqual(platform_audio.find_hindi_voice(win_voices, platform="win32"), "Microsoft Hemant")
        self.assertIsNone(platform_audio.find_hindi_voice({"Microsoft David": "en-US"}, platform="win32"))

    def test_has_speech(self):
        with mock.patch("platform_audio.shutil.which", side_effect=lambda cmd: "/usr/bin/say" if cmd == "say" else None):
            self.assertTrue(platform_audio.has_speech(platform="darwin"))
            self.assertFalse(platform_audio.has_speech(platform="win32"))
        with mock.patch("platform_audio.shutil.which", side_effect=lambda cmd: "C:\\ps.exe" if cmd == "powershell" else None):
            self.assertFalse(platform_audio.has_speech(platform="darwin"))
            self.assertTrue(platform_audio.has_speech(platform="win32"))

    def test_missing_hindi_notice_per_platform(self):
        self.assertIn("System Settings", platform_audio.missing_hindi_notice(platform="darwin"))
        win_notice = platform_audio.missing_hindi_notice(platform="win32")
        self.assertIn("Windows Settings", win_notice)
        self.assertNotIn("System Settings", win_notice)


if __name__ == "__main__":
    unittest.main()
