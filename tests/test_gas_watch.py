"""gas_watch.py: 'Careful, the gas is still on' from the household model's stove classes."""
import unittest

import answers
import gas_watch
import multilingual_tts
from gas_watch import GasWatch, NOW_OFF, WARN_FLAME, WARN_KNOB


def feed(g, frames, start=0.0, step=0.1):
    """frames: list of detection lists; returns the non-None sentences with their times."""
    out = []
    for i, dets in enumerate(frames):
        t = start + i * step
        msg = g.update(dets, t)
        if msg:
            out.append((round(t, 2), msg))
    return out


FLAME = [("flame on", 0.8), ("gas stove", 0.9)]
KNOB = [("knob on", 0.7)]
OFF = [("flame off", 0.8), ("knob off", 0.8)]


class WarningTests(unittest.TestCase):
    def test_one_stray_box_says_nothing(self):
        g = GasWatch()
        self.assertEqual(feed(g, [FLAME, [], [], [], [], []]), [])
        self.assertIsNone(g.state)

    def test_low_confidence_is_ignored(self):
        self.assertEqual(feed(GasWatch(), [[("flame on", 0.3)]] * 10), [])

    def test_flame_warns_once_after_three_frames(self):
        out = feed(GasWatch(), [FLAME] * 20)
        self.assertEqual(out, [(0.2, WARN_FLAME)])

    def test_knob_only(self):
        self.assertEqual(feed(GasWatch(), [KNOB] * 5), [(0.2, WARN_KNOB)])

    def test_knob_then_flame_warns_again_with_flame_words(self):
        out = feed(GasWatch(), [KNOB] * 5 + [FLAME] * 5)
        self.assertEqual([m for _, m in out], [WARN_KNOB, WARN_FLAME])

    def test_repeats_while_still_on(self):
        g = GasWatch()
        out = feed(g, [FLAME] * 1000, step=0.1)        # 100 seconds
        self.assertEqual([t for t, _ in out], [0.2, 45.2, 90.2])

    def test_turning_it_off_is_confirmed_once(self):
        g = GasWatch()
        out = feed(g, [FLAME] * 5 + [OFF] * 60)
        self.assertEqual([m for _, m in out], [WARN_FLAME, NOW_OFF])
        self.assertEqual(g.state, "off")

    def test_off_needs_a_few_seconds_without_on(self):
        g = GasWatch()
        out = feed(g, [FLAME] * 5 + [OFF] * 20)          # only 2 seconds of "off"
        self.assertEqual([m for _, m in out], [WARN_FLAME])

    def test_off_without_a_warning_says_nothing(self):
        self.assertEqual(feed(GasWatch(), [OFF] * 50), [])

    def test_looking_away_keeps_it_on(self):
        g = GasWatch()
        feed(g, [FLAME] * 5 + [[]] * 100)
        self.assertEqual(g.state, "on")

    def test_back_on_after_off_warns_again(self):
        g = GasWatch()
        out = feed(g, [FLAME] * 5 + [OFF] * 60 + [FLAME] * 5)
        self.assertEqual([m for _, m in out], [WARN_FLAME, NOW_OFF, WARN_FLAME])


class AnswerTests(unittest.TestCase):
    def ask(self, g, now):
        return g.answer(now, answers.format_time_ago)

    def test_never_seen(self):
        self.assertIn("haven't seen the stove", self.ask(GasWatch(), 0))

    def test_on_now_and_on_earlier(self):
        g = GasWatch()
        feed(g, [FLAME] * 5)
        self.assertTrue(self.ask(g, 1.0).startswith("Yes, the gas is on: the flame is lit."))
        self.assertIn("3 minutes ago, the gas was on", self.ask(g, 180.4))

    def test_off(self):
        g = GasWatch()
        feed(g, [OFF] * 50)
        self.assertEqual(self.ask(g, 5.0), "No, the gas is off.")
        self.assertIn("off when I last saw the stove, 2 minutes ago", self.ask(g, 125))

    def test_questions(self):
        for q in ("is the gas on", "is the gas still on?", "did I turn off the stove",
                  "is the flame still burning", "are the knobs off", "is the stove off"):
            self.assertTrue(gas_watch.is_gas_question(q), q)
        for q in ("take me to the stove", "where is the gas stove", "find my phone", "what do you see",
                  "is my phone on the table", "how far is the stove", "what is on the stove", "turn on hindi mode"):
            self.assertFalse(gas_watch.is_gas_question(q), q)


class HindiTests(unittest.TestCase):
    def test_warnings_translate(self):
        for text in (WARN_FLAME, WARN_KNOB, NOW_OFF):
            self.assertIsNotNone(multilingual_tts.translate(text, multilingual_tts.HINGLISH), text)
            self.assertIsNotNone(multilingual_tts.translate(text, multilingual_tts.HINDI), text)


if __name__ == "__main__":
    unittest.main()
