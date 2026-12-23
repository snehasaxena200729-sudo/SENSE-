"""Voice routing fixes from Sneha's Mac log (16 Dec 2026).

    "Help."             reached the naming code ("this is Help") instead of SOS
    "where is kitchen?" got "I did not catch which item or person"
    "किषन, काब है?"     (kitchen kahan hai, misheard) was "Sorry, I did not understand"
    English speech written in Devanagari: English mode did not tell Whisper the language
"""

import os
import re
import sqlite3
import unittest

import answers
import mapping
import multilingual_commands as mc

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class LoneHelpIsSOS(unittest.TestCase):
    def test_calls_for_help(self):
        for t in ("help", "Help.", "Help!", "help help", "Help. Help.", "please help", "somebody help me",
                  "help me", "help us", "i need help", "emergency", "SOS", "help please"):
            self.assertTrue(answers.is_sos_command(t), t)

    def test_other_meanings_of_help_are_not_sos(self):
        for t in ("help me find my phone", "help me read this", "help me get to the kitchen", "helpful",
                  "what does help mean", "read this help sign", "can you help me look for my keys"):
            self.assertFalse(answers.is_sos_command(t), t)

    def test_sos_is_checked_before_naming(self):
        src = open(os.path.join(ROOT, "sense_master.py"), encoding="utf-8").read()
        body = src[src.index("def answer_voice_query"):]
        self.assertLess(body.index("answers.is_sos_command(user_text)"), body.index("parse_introduction"))


class WhereIsAPlace(unittest.TestCase):
    def say(self, text, known=()):
        home = mapping.HomeMap(sqlite3.connect(":memory:"), "s")
        return home.handle(text, known_names=set(known))

    def test_where_is_the_kitchen_gives_directions(self):
        for t in ("where is kitchen?", "Where is the kitchen", "where's the mandir", "which way is the kitchen",
                  "where is the stove"):
            self.assertIn("Where are you now?", self.say(t) or "", t)

    def test_where_is_still_finds_things_and_people(self):
        for t in ("where is my phone", "where is the door", "where is my bed", "where is the bed",
                  "where is the corner table", "where is the tv cabinet", "where is the kitchen sink"):
            self.assertIsNone(self.say(t), t)
        self.assertIsNone(self.say("where is sneha", known={"sneha"}))
        self.assertIsNone(self.say("where is the mandir", known={"mandir"}))     # a thing she named


class HindiPlaceQuestions(unittest.TestCase):
    def test_kitchen_kahan_hai(self):
        for t, en in (("kitchen kahan hai", "where is kitchen"), ("रसोई कहाँ है", "where is kitchen"),
                      ("मंदिर कहां है", "where is mandir"), ("किषन, काब है?", "where is kitchen"),
                      ("किषन कहाँ है", "where is kitchen"), ("मंडिर कहाँ है", "where is mandir")):
            self.assertEqual(mc.normalise(t).text, en, t)

    def test_names_and_objects_still_win(self):
        self.assertEqual(mc.normalise("किशन कहाँ है", known_names={"kishan"}).text, "where is kishan")
        self.assertEqual(mc.normalise("मेरा फोन कहाँ है").text, "where is my phone")
        self.assertEqual(mc.normalise("मोहन कहाँ है").status, mc.AMBIGUOUS)
        self.assertEqual(mc.normalise("कहाँ है").status, mc.AMBIGUOUS)


class EnglishModeListensInEnglish(unittest.TestCase):
    def test_english_call_names_the_language(self):
        src = open(os.path.join(ROOT, "sense_master.py"), encoding="utf-8").read()
        call = src[src.index("result = recognizer.recognize_whisper("):]
        call = call[:call.index("\n                )")]
        self.assertTrue(re.search(r'language="english"', call), call)


if __name__ == "__main__":
    unittest.main()


class AnotherSideOfAnItem(unittest.TestCase):
    """Field test 17 Dec: 'My phone from the back.' was answered as 'where is my phone'."""

    def test_extra_view_phrasings(self):
        for t in ("My phone from the back.", "My phone from the backside.", "my phone back side",
                  "This is the other side of my phone", "the back of my phone", "this is my phone's back side",
                  "my phone from the other side", "okay, my phone from the front"):
            self.assertEqual(answers.parse_extra_view(t), "my phone", t)
        self.assertEqual(answers.parse_extra_view("my water bottle from the side"), "my water bottle")

    def test_not_an_extra_view(self):
        for t in ("where is my phone", "my phone", "this is my phone", "what is on the back of my phone",
                  "is my phone at the back", "find my phone"):
            self.assertIsNone(answers.parse_extra_view(t), t)
