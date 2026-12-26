"""Spatial pings for "find my ..." (spatial_audio.py) - unit tests.

The 10,000-case randomised version is tools/stress_spatial_audio.py.
"""
import contextlib
import io
import os
import sys
import types
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import guidance  # noqa: E402
import spatial_audio as sa  # noqa: E402

SR = sa.SAMPLE_RATE


def rms(x):
    return float(np.sqrt(np.mean(np.square(x, dtype=np.float64))))


def lag(stereo):
    """+ = right ear hears it later."""
    c = np.correlate(stereo[:, 1].astype(np.float64), stereo[:, 0].astype(np.float64), "full")
    return int(np.argmax(c) - (len(stereo) - 1))


class TestDirection(unittest.TestCase):
    def test_left_is_left(self):
        x = sa.render_ping(-60, 0.6)
        self.assertGreater(rms(x[:, 0]), 2 * rms(x[:, 1]))
        self.assertGreater(lag(x), 10)          # right ear later

    def test_right_is_right(self):
        x = sa.render_ping(60, 0.6)
        self.assertGreater(rms(x[:, 1]), 2 * rms(x[:, 0]))
        self.assertLess(lag(x), -10)

    def test_ahead_is_centred_double_ping(self):
        x = sa.render_ping(0, 0.6)
        self.assertAlmostEqual(rms(x[:, 0]), rms(x[:, 1]), places=6)
        self.assertEqual(lag(x), 0)
        self.assertGreater(len(x), len(sa.render_ping(40, 0.6)))   # "ding-ding"

    def test_itd_woodworth_max(self):
        self.assertAlmostEqual(sa.itd_seconds(90) * 1000, 0.656, places=2)
        self.assertAlmostEqual(sa.itd_seconds(-90), -sa.itd_seconds(90))
        self.assertEqual(sa.itd_seconds(0), 0)

    def test_cone_of_confusion_fold(self):
        self.assertAlmostEqual(sa.lateral_angle(150), 30)
        self.assertAlmostEqual(sa.lateral_angle(-150), -30)
        self.assertAlmostEqual(sa.lateral_angle(180), 0)
        self.assertAlmostEqual(sa.lateral_angle(-180), 0)
        self.assertAlmostEqual(sa.lateral_angle(370), 10)

    def test_equal_power_and_far_ear_never_silent(self):
        for az in range(-180, 181, 5):
            left, right = sa.ear_gains(az)
            self.assertAlmostEqual(left * left + right * right, 1.0, places=9)
            self.assertGreater(min(left, right), 0.15)

    def test_behind_is_duller(self):
        def centroid(x):
            spec = np.abs(np.fft.rfft(x.sum(axis=1)))
            return (spec * np.fft.rfftfreq(len(x), 1 / SR)).sum() / spec.sum()
        for a in (20, 45, 70):
            self.assertLess(centroid(sa.render_ping(180 - a, 0.6)), centroid(sa.render_ping(a, 0.6)) * 0.8)

    def test_no_clip_no_click(self):
        for az in (-180, -90, -10, 0, 10, 90, 179):
            for vol in (0.0, 0.3, 1.0, 5.0):
                x = sa.render_ping(az, vol)
                self.assertLessEqual(np.abs(x).max(), sa.PEAK + 1e-6)
                self.assertTrue(np.all(np.isfinite(x)))
                if vol:
                    self.assertLess(np.abs(x[0]).max(), 0.01)
                    self.assertLess(np.abs(x[-1]).max(), 0.01)

    def test_wav_bytes(self):
        data = sa.wav_bytes(sa.render_ping(30, 0.5))
        self.assertEqual(data[:4], b"RIFF")
        self.assertEqual(data[8:12], b"WAVE")


class TestPacing(unittest.TestCase):
    def target(self, angle=30, band="steps", dist=None, mode="guide"):
        return {"rel_angle": angle, "band": band, "dist_m": dist, "mode": mode}

    def test_closer_is_faster_and_louder(self):
        self.assertLess(sa.ping_interval("reach"), sa.ping_interval("close"))
        self.assertLess(sa.ping_interval("close"), sa.ping_interval("steps"))
        self.assertLess(sa.ping_interval("steps"), sa.ping_interval("far"))
        self.assertGreater(sa.ping_volume("reach"), sa.ping_volume("far"))
        self.assertLess(sa.ping_interval(None, 1.0), sa.ping_interval(None, 3.0))
        self.assertEqual(sa.ping_interval(None, 0.2), sa.MIN_INTERVAL_S)
        self.assertEqual(sa.ping_interval(None, 20), sa.MAX_INTERVAL_S)
        self.assertGreater(sa.ping_interval("reach", mode="memory"), sa.ping_interval("far"))

    def test_rhythm(self):
        p = sa.PingPacer()
        times = [t / 30 for t in range(0, 300) if p.tick(t / 30, self.target(band="close"), True)]
        gaps = np.diff(times)
        self.assertTrue(len(times) > 10)
        self.assertTrue(np.all(gaps >= sa.INTERVAL["close"] - 1e-9))
        self.assertTrue(np.all(gaps < sa.INTERVAL["close"] + 0.05))

    def test_never_while_blocked_and_gap_after_speech(self):
        p = sa.PingPacer()
        for t in range(30):
            self.assertIsNone(p.tick(t / 30, self.target(), can_ping=False))
        self.assertIsNone(p.tick(1.0, self.target(), True))           # speech just ended
        self.assertIsNone(p.tick(1.0 + sa.AFTER_SPEECH_S - 0.01, self.target(), True))
        self.assertIsNotNone(p.tick(1.0 + sa.AFTER_SPEECH_S, self.target(), True))

    def test_off_and_no_direction(self):
        p = sa.PingPacer(enabled=False)
        self.assertFalse(any(p.tick(t / 10, self.target(), True) for t in range(100)))
        p = sa.PingPacer()
        self.assertFalse(any(p.tick(t / 10, None, True) for t in range(100)))

    def test_first_sighting_pings_at_once(self):
        p = sa.PingPacer()
        t = 0.0
        while not p.tick(t, self.target(mode="memory"), True):
            t += 1 / 30
        first = t
        t += 0.4    # memory interval is 1.6 s, but now it is SEEN
        self.assertIsNotNone(p.tick(t, self.target(mode="guide"), True))
        self.assertLess(t - first, sa.MEMORY_INTERVAL_S)

    def test_output_fields(self):
        p = sa.PingPacer()
        p.tick(0, self.target(angle=400), True)
        out = p.tick(1, self.target(angle=400), True)
        self.assertAlmostEqual(out["az"], 40)
        self.assertEqual(out["mode"], "guide")


class TestGuideTarget(unittest.TestCase):
    def test_nothing_known(self):
        g = guidance.FindGuide()
        g.start("your bottle", 0.0)
        self.assertIsNone(g.ping_target(0.0, 0.0))

    def test_memory_then_seen_then_lost(self):
        g = guidance.FindGuide()
        g.start("your bottle", 0.0, {"world_angle": -90.0, "age_text": "a minute ago", "where": "on your left",
                                     "relation": None, "turn": "turn about 90 degrees to your left"})
        t = g.ping_target(0.1, 0.0)
        self.assertEqual(t["mode"], "memory")
        self.assertAlmostEqual(t["rel_angle"], -90)
        self.assertAlmostEqual(g.ping_target(0.1, -60.0)["rel_angle"], -30)   # turned left 60
        g.observe(1.0, [{"angle": -5.0, "dist_m": 2.0, "max_m": None}], -85.0)
        t = g.ping_target(1.0, -85.0)
        self.assertEqual(t["mode"], "guide")
        self.assertAlmostEqual(t["rel_angle"], -5)
        self.assertAlmostEqual(t["dist_m"], 2.0)
        self.assertAlmostEqual(g.ping_target(1.1, -95.0)["rel_angle"], 5)     # overshot: now on the right
        self.assertEqual(g.ping_target(1.0 + guidance.LOST_S + 0.1, -85.0)["mode"], "memory")

    def test_filled_view_is_reach(self):
        g = guidance.FindGuide()
        g.start("the door", 0.0)
        g.observe(0.5, [{"angle": 0.0, "dist_m": None, "max_m": None, "filled": True}], 0.0)
        t = g.ping_target(0.5, 0.0)
        self.assertEqual(t["band"], "reach")

    def test_idle(self):
        self.assertIsNone(guidance.FindGuide().ping_target(0, 0))


class TestVoice(unittest.TestCase):
    def test_commands(self):
        for text in ("Pings off.", "turn off the beeps", "stop the pings please", "spatial sound off"):
            self.assertEqual(sa.sound_command(text), "off", text)
        for text in ("pings on", "Turn the pings back on!", "enable spatial sound", "use beeps"):
            self.assertEqual(sa.sound_command(text), "on", text)
        for text in ("find my phone", "stop looking", "turn on the light", "stop", "", None):
            self.assertIsNone(sa.sound_command(text), text)


class FakeBackend:
    def __init__(self):
        self.plays, self.stops = [], 0

    def play(self, stereo):
        self.plays.append(stereo)

    def stop(self):
        self.stops += 1

    def close(self):
        pass


class TestPlayer(unittest.TestCase):
    def test_cache_and_quantisation(self):
        b = FakeBackend()
        pl = sa.PingPlayer(backend=b, cache_size=4)
        pl.play({"az": 31.0, "volume": 0.5, "mode": "guide"})
        pl.play({"az": 29.0, "volume": 0.5, "mode": "guide"})       # same 5-degree step
        self.assertIs(b.plays[0], b.plays[1])
        for az in range(0, 100, 10):
            pl.play({"az": az, "volume": 0.5, "mode": "guide"})
        self.assertLessEqual(len(pl._cache), 4)
        self.assertEqual(pl.key({"az": -180, "volume": 0.5})[0], 180.0)

    def test_pyaudio_callback(self):
        fake = types.ModuleType("pyaudio")
        fake.paContinue, fake.paInt16 = 0, 8
        holder = {}

        class Stream:
            def start_stream(self):
                pass

            def stop_stream(self):
                pass

            def close(self):
                pass

        class PyAudio:
            def open(self, **kw):
                holder.update(kw)
                return Stream()

            def terminate(self):
                pass
        fake.PyAudio = PyAudio
        sys.modules["pyaudio"] = fake
        try:
            out = sa._PyAudioOut()
            cb = holder["stream_callback"]
            silent, _ = cb(None, 512, None, 0)
            self.assertEqual(silent, bytes(512 * 4))
            ping = sa.render_ping(45, 0.6)
            out.play(ping)
            got = b"".join(cb(None, 512, None, 0)[0] for _ in range(len(ping) // 512 + 2))
            pcm = np.frombuffer(got, dtype="<i2").reshape(-1, 2)
            self.assertTrue(np.array_equal(pcm[:len(ping)], sa.to_int16(ping)))
            self.assertFalse(pcm[len(ping):].any())
            out.close()
        finally:
            del sys.modules["pyaudio"]

    def test_no_audio_is_harmless(self):
        pl = sa.PingPlayer()
        pl._tried, pl._backend = True, None
        self.assertFalse(pl.play({"az": 0, "volume": 0.5, "mode": "guide"}))
        pl.stop()
        pl.close()


class TenThousandCaseFindings(unittest.TestCase):
    """Mistakes tools/stress_spatial_audio.py found on 24 Dec."""

    def test_rounding_keeps_the_meaning(self):
        p = sa.PingPlayer(backend=FakeBackend())
        ping = lambda az: {"az": az, "volume": 0.5, "mode": sa.GUIDE}          # noqa: E731
        self.assertGreater(abs(p.key(ping(11.0))[0]), sa.AHEAD_DEG)     # not "straight ahead"
        self.assertTrue(sa.is_behind(p.key(ping(92.0))[0]))             # behind, not beside

    def test_output_that_went_away_is_opened_again(self):
        gone, fresh = FakeBackend(), FakeBackend()
        gone.alive, gone.close = (lambda: False), (lambda: None)
        p = sa.PingPlayer(backend=gone)
        p._open = lambda: setattr(p, "_backend", fresh)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertTrue(p.play({"az": 30.0, "volume": 0.5, "mode": sa.GUIDE}))
        self.assertIs(p._backend, fresh)

    def test_hindi_orders_and_things_that_are_not_orders(self):
        for text in ("ping band karo", "पिंग बंद करो", "turn off the beeps"):
            self.assertEqual(sa.sound_command(text), "off", text)
        for text in ("don't turn off the pings", "why are the pings off"):
            self.assertIsNone(sa.sound_command(text), text)


class TestWiring(unittest.TestCase):
    def test_sense_master_uses_pings_safely(self):
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sense_master.py")
        with open(path, encoding="utf-8") as f:
            src = f.read()
        self.assertIn("ping_pacer.tick(", src)
        # pings obey the same "safe to talk" rule as spoken guidance
        self.assertIn("can_ping=can_guide and not cue", src)
        self.assertIn("spatial_audio.sound_command(user_text)", src)


if __name__ == "__main__":
    unittest.main()
