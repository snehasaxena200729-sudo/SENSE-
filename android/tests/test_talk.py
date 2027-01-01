"""An answer is spoken to its end (phone_talk.py), and what is never there is never said.

    python -m unittest test_talk
"""
import queue
import tempfile
import time
import types
import unittest

import stand_in
import phone_help
import phone_path
import phone_talk

LONG = "First you go to the hall. Then you turn to the left side. The kitchen is behind the second door on your right."


class Talk(unittest.TestCase):
    def setUp(self):
        self.phone = stand_in.Phone()
        self.phone.pace = 0.1
        self.talk = phone_talk.Talk(lambda: self.phone)

    def speak(self, text):                             # as sense_master.speak does it
        self.talk.hush()
        return self.talk.start(text, "en", 1.0)

    def test_sentences(self):
        self.assertEqual(len(phone_talk.sentences(LONG)), 3)
        self.assertEqual(phone_talk.sentences("Yes. The bottle costs Rs. 200 and is 1.5 metres away. Take it."),
                         ["Yes. The bottle costs Rs. 200 and is 1.5 metres away.", "Take it."])

    def test_goes_on_after_a_warning(self):
        self.talk.asked()
        self.speak(LONG)
        time.sleep(0.8)                                # the first sentence is over
        with self.talk.saying("warning"):
            now = self.speak("Stop. Stairs in front of you")
        self.assertEqual(self.phone.texts()[-1], "Stop. Stairs in front of you " + LONG.split(". ", 1)[1])
        with self.talk.saying("warning"):              # and once more, the first warning is not repeated
            now = self.speak("Door on your left")
        self.assertEqual(self.phone.texts()[-1], "Door on your left " + LONG.split(". ", 1)[1])
        self.assertIsNone(now.poll())

    def test_stop_talking_means_stop(self):
        self.talk.asked()
        self.speak(LONG)
        self.talk.hush()                               # the user taps or says "stop"
        with self.talk.saying("warning"):
            self.speak("Door on your left")
        self.assertEqual(self.phone.texts()[-1], "Door on your left")

    def test_guidance_is_not_repeated(self):
        self.talk.cue()
        self.speak("A little to the left. Go on.")
        with self.talk.saying("warning"):
            self.speak("Stop. Wall right in front of you")
        self.assertEqual(self.phone.texts()[-1], "Stop. Wall right in front of you")

    def test_an_instruction_on_the_way_is_said_again(self):
        with self.talk.saying("way"):
            self.speak("Turn left at the fridge.")
        program = types.SimpleNamespace(is_listening=False, voice_queue=queue.Queue())
        self.assertFalse(self.talk.busy(program))      # but it does not hold back other warnings
        with self.talk.saying("warning"):
            self.speak("Stop. Chair right in front of you.")
        self.assertEqual(self.phone.texts()[-1], "Stop. Chair right in front of you. Turn left at the fridge.")

    def test_close(self):
        for text, close in (("Careful, a bottle in front of you, about 9 feet away", False), ("Careful, chair 5 feet ahead", True),
                            ("Careful, a chair in front of you, about 4 to 6 feet away", True), ("Careful, a bed, very close", True)):
            self.assertEqual(phone_talk.is_close(text), close, text)

    def test_what_cannot_wait(self):
        for key, text, walking, now in (("seen:stairs", "Stairs in front of you", False, True), ("seen:door", "Door detected very close in front of you, less than about 4 feet away", False, True),
                                        ("seen:door", "Door detected approximately 5 feet in front of you", False, True),
                                        ("seen:door", "Door detected approximately 12 feet in front of you", False, False),
                                        ("seen:door", "Door detected in front of you, but I cannot estimate its distance reliably", False, False),
                                        ("gas:on", "The stove is on", False, True), ("way:", "Stop. Chair right in front of you", True, True),
                                        ("way:", "Stop. Chair right in front of you", False, False),
                                        ("approach:bottle", "Careful, a bottle right in front of you", True, False)):
            self.assertEqual(phone_talk.Talk.cannot_wait(key, text, walking), now, text)


class InSense(unittest.TestCase):
    def test_bottle_waits_stairs_do_not(self):
        phone = stand_in.Phone()
        with tempfile.TemporaryDirectory() as folder, stand_in.Session(phone, folder) as s:
            import numpy as np
            blank, p = np.full((960, 720, 3), 127, np.uint8), s.program
            s.until(lambda: s.picture(blank) or not p.is_speaking(), 10)
            phone.pace = 0.12
            s.sense.heard("what can you do")
            self.assertTrue(s.until(lambda: s.picture(blank) or p.is_speaking(), 8))
            answer = phone.texts()[-1]
            p.notifier.push(p.P1, "approach:bottle", "Careful, a bottle right in front of you")
            s.until(lambda: s.picture(blank), 0.8)
            self.assertEqual(phone.texts()[-1], answer)
            p.notifier.push(p.P1, "seen:stairs", "Stairs in front of you")
            self.assertTrue(s.until(lambda: s.picture(blank) or "Stairs" in phone.texts()[-1], 3), phone.texts())
            time.sleep(0.05)
            self.assertTrue(phone.texts()[-1].startswith("Stairs in front of you. "), phone.texts())
            self.assertTrue(phone.texts()[-1].endswith(answer[-25:]), phone.texts())
            # after the answer the bottle is said, and warnings are as always
            self.assertTrue(s.until(lambda: s.picture(blank) or not p.is_speaking(), 40))
            p.notifier.push(p.P1, "approach:bottle", "Careful, a bottle right in front of you")
            self.assertTrue(s.until(lambda: s.picture(blank) or "bottle right" in phone.texts()[-1], 3), phone.texts())

    def test_on_the_way_only_what_is_close(self):
        phone = stand_in.Phone()
        with tempfile.TemporaryDirectory() as folder, stand_in.Session(phone, folder) as s:
            p, leading = s.program, s.sense._leading
            s.sense._leading = lambda: True
            try:
                for priority, key, text, said in (
                        (p.P2, "keys:changed", "Your keys moved", False),
                        (p.P1, "approach:bottle", "Careful, a bottle in front of you, about 9 feet away", False),
                        (p.P1, "seen:door", "Door detected approximately 12 feet in front of you", False),
                        (p.P1, "near:coco:1", "Careful, a chair in front of you, about 4 to 5 feet away", True),
                        (p.P1, "seen:stairs", "Stairs in front of you", True)):
                    self.assertEqual(bool(p.notifier.push(priority, key, text)), said, text)
            finally:
                s.sense._leading = leading

    def test_help(self):
        phone = stand_in.Phone()
        with tempfile.TemporaryDirectory() as folder, stand_in.Session(phone, folder) as s:
            import numpy as np
            blank = np.full((960, 720, 3), 127, np.uint8)
            s.until(lambda: s.picture(blank) or not s.program.is_speaking(), 10)
            self.assertIn("Do you need help?", s.ask("Hell", blank))
            self.assertIn("mergency alert", s.ask("yes", blank))
            self.assertIn("I heard: purple window", s.ask("purple window", blank))

    def test_nothing_there(self):
        """The picture seems to come closer, but the depth picture shows a free way."""
        phone = stand_in.Phone()
        with tempfile.TemporaryDirectory() as folder, stand_in.Session(phone, folder) as s:
            p, way = s.program, s.sense._way
            text = "Stop. Something is right in front of you"
            way.seen_at, way.free = time.time() + 5, True
            self.assertFalse(p.notifier.push(p.P1, "looming", text))
            way.free = False
            self.assertTrue(p.notifier.push(p.P1, "looming", text))

    def test_no_cat(self):
        seen = [("cat", 0.95, 200, 300, 520, 900), ("dog", 0.7, 200, 300, 520, 900), ("suitcase", 0.6, 200, 300, 520, 900)]
        phone = stand_in.Phone(lambda kind, _: seen if kind == "objects" else [])
        with tempfile.TemporaryDirectory() as folder, stand_in.Session(phone, folder) as s:
            import numpy as np
            picture = np.random.default_rng(0).integers(0, 255, (960, 720, 3), np.uint8)
            s.until(lambda: s.picture(picture), 6)
            self.assertFalse([t for t in phone.texts() if any(w in t.lower() for w in ("cat", "dog", "suitcase"))], phone.texts())
            seen[:] = [("chair", 0.8, 200, 300, 520, 900)]
            self.assertTrue(s.until(lambda: s.picture(picture) or "hair" in phone.texts()[-1], 8), phone.texts())


class HelpHeardBadly(unittest.TestCase):
    """What SENSE's own speech recognition made of "help me" and "help" in a test with four voices."""
    def test_calls(self):
        for t in ("Hath me", "Hal me", "Ha me.", "Sense hud me", "Sons help me.", "help command", "send help", "हेल्प मी", "हेल्थ मी",
                  "Emma Dani", "एमरजेन्सी", "इमरजेंसी", "Halp"):
            self.assertEqual(phone_help.Help().heard(t), "help me" if t != "Ha me." else t, t)

    def test_other_questions_stay(self):
        for t in ("help me read this", "can you help me find my phone", "hello", "take me to the hall", "stop", "yes", "where is my bottle",
                  "मेरी बोतल कहाँ है", "help me", "find me a chair", "tell me the time"):
            self.assertEqual(phone_help.Help().heard(t), t)

    def test_one_short_word(self):
        h = phone_help.Help()
        self.assertIs(h.heard("Hell"), phone_help.ASK)
        self.assertEqual(h.heard("Yes."), "help me")
        self.assertIs(h.heard("है"), phone_help.ASK)
        self.assertEqual(h.heard("H"), "help me")
        self.assertIs(h.heard("H"), phone_help.ASK)
        self.assertEqual(h.heard("no"), "no")
        self.assertEqual(h.heard("yes"), "yes")


class Low(unittest.TestCase):
    @staticmethod
    def way(metres, top=0.28, free=1.0):
        w = phone_path.Way()
        w.metres, w.top, w.floor, w.free_m, w.box = metres, top, True, free, (0.4, 0.8, 0.6, 0.95)
        return w

    def test_one_or_two_mistakes_say_nothing(self):
        watch, said = phone_path.Watch(), []
        for i, w in enumerate([self.way(1.3), self.way(1.3)] + [self.way(None)] * 5):
            said.append(watch.look(w, i * 0.4, steps=i // 2))
        self.assertEqual([x for x in said if x], [])
        self.assertIsNone(watch.low)

    def test_a_small_box_is_a_maybe(self):
        """Lower than 20 cm: said when it is there each time, but never "stop"."""
        watch, said = phone_path.Watch(), []
        for i in range(8):
            said.append(watch.look(self.way(2.6 - 0.16 * i, 0.16 + 0.02 * (i % 2)), i * 0.4, steps=i // 4 + 1))
        self.assertEqual([x[0] for x in said if x], [1])
        self.assertIn("maybe something small on the floor", [x for x in said if x][0][1])

    def test_taken_away(self):
        """Seen, but then there is only floor in its place: no "at your feet"."""
        watch, said = phone_path.Watch(), []
        for i in range(4):
            said.append(watch.look(self.way(2.9), i * 0.4, steps=1))
        self.assertIsNotNone(watch.low)
        for i in range(4, 14):
            said.append(watch.look(self.way(None), i * 0.4, steps=1 + (i - 4) // 2))
        self.assertFalse([x for x in said if x and x[0] == 2], said)

    def test_real_one_is_still_said(self):
        watch, said = phone_path.Watch(), []
        for i in range(12):
            away = 3.0 - 0.325 * i
            said.append(watch.look(self.way(away if away > 1.5 else None, free=1.5), i * 0.4, steps=i // 2))
        self.assertIn((2, "Stop. Something low at your feet"), said)


if __name__ == "__main__":
    unittest.main()
