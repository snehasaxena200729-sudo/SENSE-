"""Voice side of "how much is this note?" and "when does this expire?":
Hindi / Hinglish rewrites, SOS stays SOS, other features keep their questions,
and the Hindi voice says the answers."""
import sqlite3
import unittest

import answers
import multilingual_commands as mc
import multilingual_tts as tts
from ocr.config import OCRConfig
from ocr.ocr_controller import OCRController


def rewrite(t):
    return mc.normalise(t).text


class HindiQuestions(unittest.TestCase):
    def test_money(self):
        for t in ("yeh kitne ka note hai", "ye kaun sa note hai", "यह कितने का नोट है", "kitne rupaye ka note hai",
                  "yeh kitne rupaye hai", "yeh नोट कितने का है", "ये कौनसा नोट है", "note pehchanne mein madad karo"):
            self.assertEqual(rewrite(t), "how much is this note", t)

    def test_expiry_and_medicine(self):
        for t in ("इस दवाई की एक्सपायरी कब है", "expiry kab hai", "yeh dawai expire ho gayi kya"):
            self.assertEqual(rewrite(t), "when does this expire", t)
        for t in ("yeh dawai kaun si hai", "yeh konsi dawai hai", "ये कौन सी दवाई है"):
            self.assertEqual(rewrite(t), "what medicine is this", t)

    def test_old_questions_unchanged(self):
        for t, en in (("ye kaun hai", "who is here"), ("kaun aaya tha", "who was here"), ("yeh kya hai", "what is this"),
                      ("meri dawai kahan hai", "where is my medicine"), ("dawai padho", "read this"),
                      ("मुझे मदद चाहिए", "i need help"), ("bachao", "i need help"), ("kitne log hain", "how many people"),
                      ("meri chabi kahan hai", "where is my keys"), ("yeh padho", "read this"),
                      ("yeh note padho", "read this")):
            self.assertEqual(rewrite(t), en, t)

    def test_where_is_my_money_is_not_a_note_check(self):
        self.assertNotEqual(rewrite("mera paisa kahan hai"), "how much is this note")


class EnglishRouting(unittest.TestCase):
    def setUp(self):
        self.ocr = OCRController(config=OCRConfig(use_text_detection=False), log=lambda *_: None)

    def test_help_me_check_is_not_sos_but_help_still_is(self):
        for t in ("help me check this note", "help me identify this note", "help me read this"):
            self.assertFalse(answers.is_sos_command(t), t)
        for t in ("help", "help me", "help me please", "i need help", "help me i fell", "emergency"):
            self.assertTrue(answers.is_sos_command(t), t)

    def test_other_features_keep_their_questions(self):
        for t in ("where is my phone", "what do you see", "what is this", "how many people", "what changed",
                  "where is my cash", "find my wallet", "take me to the kitchen", "is the gas on",
                  "who was here today", "this is my water bottle", "be quiet", "what colour is my bottle",
                  "remind me to take my medicine at 9 pm", "what are my reminders"):
            self.assertIsNone(self.ocr.match_command(t), t)

    def test_reminder_requests_win_over_ocr(self):
        # sense_master asks reminders (requests only) BEFORE ocr
        from reminders.manager import Reminders
        rem = Reminders(sqlite3.connect(":memory:"))
        self.assertIsNotNone(rem.handle("remind me to check the expiry tomorrow at 9 am", 0, requests_only=True))


class HindiAnswers(unittest.TestCase):
    def test_spoken_in_hindi(self):
        for en, hi in (("This is a 500 rupee note.", "यह 500 रुपये का नोट है।"),
                       ("It expires in March 2027, in about 3 months.", "यह मार्च 2027 में एक्सपायर होगी, लगभग 3 महीने में।"),
                       ("Careful, this medicine has expired. The expiry date is June 2026.",
                        "सावधान, यह दवाई एक्सपायर हो चुकी है। एक्सपायरी की तारीख जून 2026 है।")):
            self.assertEqual(tts.translate(en, tts.HINDI), hi)

    def test_unknown_sentences_stay_english(self):
        self.assertIsNone(tts.translate("I can see the number 200, but this doesn't look like a rupee note.", tts.HINDI))


if __name__ == "__main__":
    unittest.main()
