"""Names of people: what the phone's speech recognition really wrote for spoken names (1 Jan 2027, two Hindi voices)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import multilingual_commands  # noqa: E402
import multilingual_tts  # noqa: E402
import person_names  # noqa: E402

HEARD = {"Vansh": ["one", "bunch", "Wunch", "once"], "Yash": ["Yes"], "Neha": ["Niha"], "Arjun": ["Arjen"],
         "Varun": ["Veran"], "Harsh": ["Hersch"], "Vihaan": ["Weihan"], "Kunal": ["Conal"], "Gaurav": ["Gorf"],
         "Om": ["home"], "Krish": ["Chrish"], "Ishaan": ["Isan"], "Nitin": ["Nitten"]}


class Resolve(unittest.TestCase):
    def test_names_on_the_list_need_no_question(self):
        for heard, name in (("sneha", "Sneha"), ("Mummy.", "Mummy"), ("Puja", "Pooja"), ("pria", "Priya"), ("Gita", "Geeta"),
                            ("my brother", "Brother"), ("krish sharma", "Krish Sharma"), ("John", "John")):
            self.assertEqual(person_names.resolve(heard), (name, []), heard)

    def test_misheard_names_are_asked_about(self):
        for name, all_heard in HEARD.items():
            for heard in all_heard:
                sure, ask = person_names.resolve(heard)
                self.assertIsNone(sure, heard)
                self.assertIn(name, ask[:2], heard)

    def test_one_is_vansh_first_and_never_one(self):
        ask = person_names.resolve("one", known=["One"])[1]          # also when "One" was saved by mistake before
        self.assertEqual(ask[0], "Vansh")
        self.assertNotIn("One", ask)

    def test_a_rare_name_can_still_be_saved(self):
        self.assertIn("Zorblax", person_names.resolve("zorblax")[1])

    def test_dadi_and_daddy_are_two_people(self):
        self.assertEqual(sorted(person_names.resolve("daddy")[1][:2]), ["Daddy", "Dadi"])


class Asking(unittest.TestCase):
    def setUp(self):
        self.c = person_names.NameCheck()

    def test_yes(self):
        self.assertEqual(self.c.introduce("one", 0.0), (None, "Did you say Vansh? Say yes or no."))
        self.assertEqual(self.c.answer("Yes.", 5.0), ("Vansh", None))
        self.assertIsNone(self.c.answer("yes", 6.0))                 # only once

    def test_hindi_yes(self):
        for yes in ("haan", "हाँ", "haan ji", "yes vansh"):
            self.c.introduce("one", 0.0)
            self.assertEqual(self.c.answer(yes, 5.0), ("Vansh", None), yes)

    def test_no_then_next_then_again(self):
        self.c.introduce("bunch", 0.0)
        first = self.c.answer("no", 1.0)[1]
        self.assertNotIn("Vansh", first)
        self.assertEqual(self.c.answer("no", 2.0)[1], "Did you say Bunch? Say yes or no.")
        self.assertIn("did not get the name", self.c.answer("no", 3.0)[1])

    def test_no_with_the_right_name(self):
        self.c.introduce("bunch", 0.0)
        self.assertEqual(self.c.answer("no, Manish", 1.0), ("Manish", None))

    def test_other_commands_pass(self):
        for text in ("what do you see", "where is my phone", "read this", "take me to the kitchen"):
            self.c.introduce("one", 0.0)
            self.assertIsNone(self.c.answer(text, 1.0), text)
            self.assertIsNone(self.c.answer("yes", 2.0))             # the question is over

    def test_too_late_and_cancel(self):
        self.c.introduce("one", 0.0)
        self.assertIsNone(self.c.answer("yes", 100.0))
        self.c.introduce("one", 200.0)
        self.assertEqual(self.c.answer("cancel", 201.0)[1], "Okay. I did not save anyone.")


class Hindi(unittest.TestCase):
    def test_new_person_in_hindi(self):
        for said, want in (("यह वंश है", "this is vansh"), ("ये आरव है", "this is aarav")):
            self.assertEqual(multilingual_commands.normalise(said).text, want)

    def test_questions_in_hindi(self):
        for s in ("Did you say Vansh? Say yes or no.", "Okay. I did not save anyone.",
                  "Sorry, I did not get the name. Please say: this is, and then the name, slowly. "
                  "The name can also be typed on the guardian page."):
            for part in multilingual_tts._SENTENCE_SPLIT.split(s):
                if part != "Okay.":
                    self.assertTrue(multilingual_tts.translate_sentence(part, multilingual_tts.HINDI), part)


if __name__ == "__main__":
    unittest.main()
