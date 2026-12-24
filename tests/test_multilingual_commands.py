"""Hindi / Hinglish command normalisation (multilingual_commands.py).

    python -m unittest tests.test_multilingual_commands -v

Pure Python: no microphone, Whisper or camera needed.
"""
import ast
import glob
import os
import sys
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import answers  # noqa: E402
import multilingual_commands as mc  # noqa: E402


def norm(text):
    return mc.normalise(text)


def norm_known(text, known):
    return mc.normalise(text, known_names=known)


class SpecPhrases(unittest.TestCase):
    """The exact phrases from the feature request (section 7)."""

    CASES = [
        ("मेरा फोन कहाँ है?", "where is my phone", "hi"),
        ("मेरी चाबी कहाँ है?", "where is my keys", "hi"),
        ("दरवाज़ा कहाँ है?", "where is the door", "hi"),
        ("मुझे मदद चाहिए।", "i need help", "hi"),
        ("Mera phone kahan hai?", "where is my phone", "hinglish"),
        ("Meri chabi kahan hai?", "where is my keys", "hinglish"),
        ("Darwaza kahan hai?", "where is the door", "hinglish"),
        ("Mujhe madad chahiye.", "i need help", "hinglish"),
    ]

    def test_spec_phrases(self):
        for text, english, lang in self.CASES:
            with self.subTest(text=text):
                r = norm(text)
                self.assertEqual(r.status, mc.TRANSLATED)
                self.assertEqual(r.text, english)
                self.assertEqual(r.language, lang)

    def test_help_phrases_reach_the_existing_sos_check(self):
        for text in ("मुझे मदद चाहिए।", "Mujhe madad chahiye.", "मेरी मदद करो", "meri madad karo",
                     "bachao", "बचाओ!", "meri help karo"):
            with self.subTest(text=text):
                self.assertTrue(answers.is_sos_command(norm(text).text))

    def test_where_answers_go_to_the_existing_where_intent(self):
        for text in ("मेरा फोन कहाँ है?", "Darwaza kahan hai?"):
            self.assertEqual(answers.classify_intent(norm(text).text), "WHERE")


class IntentTable(unittest.TestCase):
    """Section 2's intent table, in both scripts."""

    CASES = [
        ("बोतल कहाँ है", "where is the bottle"), ("botal kahan hai", "where is the bottle"),
        ("मेरा फोन ढूंढो", "find my phone"), ("mera phone dhundo", "find my phone"),
        ("मेरी मदद करो", "i need help"), ("meri madad karo", "i need help"),
        ("यह क्या है", "what is this"), ("ye kya hai", "what is this"),
        ("कितनी कुर्सियाँ हैं", "how many chairs"), ("kitne log hain", "how many people"),
        ("क्या बदला", "what changed"), ("kya badla", "what changed"),
        ("बताओ यह कैसा है", "describe this"), ("batao ye kaisa hai", "describe this"),
        ("यह मेरी बोतल है, याद रखना", "this is my bottle"), ("ye mera phone hai yaad rakhna", "this is my phone"),
        ("kya dikh raha hai", "what do you see"), ("आसपास क्या है", "what do you see"),
        ("main kahan hoon", "where am i"),
        ("dheere bolo", "speak slower"), ("ruko", "stop looking"),
        ("kaun aaya tha", "who was here"), ("ye padho", "read this"),
    ]

    def test_intents(self):
        for text, english in self.CASES:
            with self.subTest(text=text):
                r = norm(text)
                self.assertEqual((r.status, r.text), (mc.TRANSLATED, english))


class ObjectsAndSpelling(unittest.TestCase):
    def test_object_table_all_scripts(self):
        table = {"phone": ["फोन", "phone"], "bottle": ["बोतल", "botal"], "keys": ["चाबियाँ", "chabiyan", "chabi"],
                 "chair": ["कुर्सी", "kursi"], "table": ["मेज", "mez"], "door": ["दरवाज़ा", "darwaza"],
                 "bag": ["बैग", "bag"], "bed": ["बिस्तर", "bistar"], "shoes": ["जूते", "joote"],
                 "glasses": ["चश्मा", "chashma"]}
        for english, words in table.items():
            for w in words:
                with self.subTest(word=w):
                    q = f"{w} कहाँ है" if mc.has_devanagari(w) else f"{w} kahan hai"
                    self.assertEqual(norm(q).text, f"where is the {english}")

    def test_spelling_variants(self):
        for text in ("mera phone kahaan hai", "mera fone kaha hai", "mera phone kidhar hai", "मेरा फ़ोन कहां है",
                     "MERA PHONE KAHAN HAI??", "mera mobile kahan hai"):
            with self.subTest(text=text):
                self.assertEqual(norm(text).text, "where is my phone")
        for text in ("darwaja kahan hai", "darvaza kahan he", "दरवाजा कहाँ है", "दरवाज़ा कहां है"):
            with self.subTest(text=text):
                self.assertEqual(norm(text).text, "where is the door")
        for text in ("meri chaabi kahan hai", "meri chabhi kahan hai", "मेरी चाभी कहाँ है"):
            with self.subTest(text=text):
                self.assertEqual(norm(text).text, "where is my keys")

    def test_nukta_and_chandrabindu_variants_are_equal(self):
        self.assertEqual(mc._key("ज़"), mc._key("ज"))
        self.assertEqual(mc._key("कहाँ"), mc._key("कहां"))
        self.assertEqual(mc._key("ज़"), mc._key("ज़"))   # precomposed vs combining nukta

    def test_personal_labels_are_kept(self):
        self.assertEqual(norm("meri botal kahan hai").text, "where is my bottle")
        self.assertEqual(norm("botal kahan hai").text, "where is the bottle")
        self.assertEqual(norm("apna phone kahan hai").text, "where is my phone")

    def test_whole_words_only(self):
        # 'kitab' must not become 'kit'; 'bagicha' (garden) is not 'bag'; 'phonebook' is not 'phone'
        self.assertEqual(norm("meri kitab kahan hai").text, "where is my book")
        self.assertNotIn("bag", norm("bagicha kahan hai").text.split())
        self.assertNotEqual(norm("phonebook kahan hai").text, "where is the phone")

    def test_compound_names(self):
        self.assertEqual(norm("paani ki botal kahan hai").text, "where is the water bottle")
        self.assertEqual(norm("meri dawai ki botal kahan hai").text, "where is my medicine bottle")

    def test_names(self):
        self.assertEqual(norm("Sneha kahan hai").text, "where is sneha")
        self.assertEqual(norm("ye Sneha hai").text, "this is sneha")

    def test_names_in_devanagari(self):
        # Mac test, 15 Dec: Whisper wrote "Sneha" as "शनेहा" and "kahan" as "कहा"
        known = {"sneha", "krish", "rahul", "my bottle"}
        cases = {"शनेहा कहा है?": "where is sneha", "स्नेहा कहाँ है": "where is sneha",
                 "राहुल कहाँ है": "where is rahul", "कृष कहाँ है": "where is krish",
                 "स्नेहा को ढूंढो": "find sneha", "यह स्नेहा है": "this is sneha"}
        for text, english in cases.items():
            with self.subTest(text=text):
                self.assertEqual(norm_known(text, known).text, english)
        # a name SENSE does not know is never invented: ask again
        self.assertEqual(norm_known("मोहन कहाँ है", known).status, mc.AMBIGUOUS)
        self.assertEqual(norm("शनेहा कहा है?").status, mc.AMBIGUOUS)        # no known names given
        self.assertEqual(mc.transliterate("स्नेहा"), "snehaa")

    def test_help_with_an_object_is_find_not_sos(self):
        r = norm("phone dhundne mein madad karo")
        self.assertEqual(r.text, "find the phone")
        self.assertFalse(answers.is_sos_command(r.text))
        self.assertFalse(answers.is_sos_command(norm("ye padhne mein madad karo").text))


class AmbiguityAndModes(unittest.TestCase):
    def test_unclear_hindi_asks_again(self):
        for text in ("कहाँ है", "kya", "batao", "yaad rakhna", "धन्यवाद", "mujhe dhundne mein madad karo"):
            with self.subTest(text=text):
                self.assertEqual(norm(text).status, mc.AMBIGUOUS)

    def test_mode_switch(self):
        cases = {"hindi mode": "hindi", "Hindi mode.": "hindi", "switch to hindi mode": "hindi",
                 "हिंदी मोड": "hindi", "हिंदी में बोलो": "hindi", "hindi mein bolo": "hindi",
                 "english mode": "english", "English mode please": "english", "इंग्लिश मोड": "english",
                 "angrezi mein baat karo": "english", "hinglish mode": "hinglish", "speak in hindi": "hindi"}
        for text, lang in cases.items():
            with self.subTest(text=text):
                r = norm(text)
                self.assertEqual((r.status, r.mode), (mc.MODE, lang))

    def test_not_a_mode_switch(self):
        for text in ("read the english book", "where is my hindi book", "normal mode", "quiet mode",
                     "what is the mode of transport here in hindi and english"):
            with self.subTest(text=text):
                self.assertNotEqual(norm(text).status, mc.MODE)

    def test_danda_alone_is_not_hindi(self):
        # stress test: an English sentence ending in '।' was read as Hindi and became SOS
        self.assertEqual(norm("help me read this।").status, mc.PASSTHROUGH)
        self.assertEqual(norm("laptop kaha he").text, "where is the laptop")    # 'kaha' alone is Hinglish

    def test_junk(self):
        self.assertTrue(mc.is_junk("यह " + "पर " * 70))          # Mac test, 15 Dec
        self.assertTrue(mc.is_junk("the the the the the"))
        self.assertFalse(mc.is_junk("help help help help"))        # an emergency is never junk
        self.assertFalse(mc.is_junk("बचाओ बचाओ बचाओ बचाओ"))
        self.assertFalse(mc.is_junk("no no no"))
        self.assertTrue(mc.is_junk("धन्यवाद।"))
        self.assertTrue(mc.is_junk("Shukriya"))
        self.assertFalse(mc.is_junk("मेरा फोन कहाँ है"))
        self.assertFalse(mc.is_junk(""))

    def test_never_raises(self):
        for bad in (None, "", "   ", "।।।", "???", 123, "़ँ"):
            r = mc.normalise(bad)
            self.assertIn(r.status, (mc.PASSTHROUGH, mc.AMBIGUOUS))


def _english_phrases():
    """Every English command phrase the project already knows, plus every
    sentence-like string literal in the existing tests and stress tools."""
    phrases = {p for _, ps in answers.INTENT_PATTERNS for p in ps}
    objects = ["phone", "bottle", "cup", "remote", "book", "laptop", "mouse", "bag", "chair", "table",
               "door", "stairs", "my bottle", "my medicine", "white cup", "sneha", "krish"]
    for o in objects:
        phrases |= {f"where is my {o}", f"where is the {o}", f"find my {o}", f"where was the {o}",
                    f"when did you last see {o}", f"this is my {o}", f"forget my {o}",
                    f"how many {o}s are there", f"what colour is my {o}", f"is my {o} on my left"}
    phrases |= {"what do you see", "what changed", "who was here", "help me", "i need help", "sos",
                "emergency", "read this", "keep reading", "stop reading", "what is this", "describe this",
                "where am i", "this room is the kitchen", "take me to the bedroom", "which rooms do you know",
                "is the path clear", "anything in my way", "speak slower", "be quiet", "talk more",
                "Hi, where is my phone?", "Hey Sense, what is in front of me?", "Thank you."}
    files = glob.glob(os.path.join(ROOT, "tests", "*.py")) + glob.glob(os.path.join(ROOT, "tools", "stress_*.py"))
    for path in files:
        if os.path.basename(path).startswith(("test_multilingual_", "stress_multilingual", "stress_navigation", "stress_reminders",
                                              "test_voice_routing", "stress_wide", "stress_lostfound", "stress_upi_",
                                              "stress_diary", "stress_spatial_audio", "test_spatial_audio")):  # Hindi on purpose
            continue
        try:
            with open(path, encoding="utf-8") as f:
                tree = ast.parse(f.read())
        except Exception:   # noqa: BLE001
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                s = node.value
                if 4 <= len(s) <= 80 and " " in s and s.isascii() and "\n" not in s \
                        and sum(c.isalpha() for c in s) >= 0.7 * len(s.replace(" ", "")):
                    phrases.add(s)
    return sorted(phrases)


class HomeDirections(unittest.TestCase):
    """'kitchen le chalo' -> 'take me to kitchen' (mapping/navigate.py)."""
    CASES = {
        "kitchen le chalo": "take me to kitchen",
        "mujhe kitchen le chalo": "take me to kitchen",
        "रसोई में ले चलो": "take me to kitchen",
        "मुझे किचन ले चलो": "take me to kitchen",
        "mere kamre mein le chalo": "take me to my room",
        "मम्मी पापा के कमरे में ले चलो": "take me to parents' room",
        "मंदिर कैसे जाऊं": "take me to mandir",
        "bathroom jana hai": "take me to washroom",
        "मेरे बाथरूम ले चलो": "take me to my washroom",
        "main gate par hoon": "i am at main gate",
        "मैं मंदिर के पास हूँ": "i am at mandir",
        "dobara bolo": "repeat",
        "आगे": "next",
    }

    def test_directions(self):
        for hi, en in self.CASES.items():
            with self.subTest(hi):
                self.assertEqual(norm(hi).text, en)

    def test_safety_words_still_win(self):
        self.assertEqual(norm("bachao kitchen le chalo").text, "i need help")
        self.assertEqual(norm("ruko").text, "stop looking")
        self.assertEqual(norm("मेरा फोन कहाँ है").text, "where is my phone")


class EnglishIsUnchanged(unittest.TestCase):
    def test_every_english_phrase_passes_through_identically(self):
        phrases = _english_phrases()
        self.assertGreater(len(phrases), 300)     # the corpus really was collected
        changed = []
        for p in phrases:
            for variant in (p, p.lower()):
                r = norm(variant)
                if r.status == mc.MODE:
                    continue
                if r.status != mc.PASSTHROUGH or r.text != variant:
                    changed.append((variant, r))
        self.assertEqual(changed, [])

    def test_fast(self):
        t0 = time.perf_counter()
        for _ in range(2000):
            norm("Mera phone kahan hai?")
            norm("where is my phone")
        per_call_ms = (time.perf_counter() - t0) / 4000 * 1000
        self.assertLess(per_call_ms, 1.0)


if __name__ == "__main__":
    unittest.main()
