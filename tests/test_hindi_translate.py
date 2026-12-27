"""Freely worded Hindi and Hinglish (hindi_translate.py).

    python -m unittest tests.test_hindi_translate -v

No model is needed: a stand-in translator answers. With the real models downloaded
(python -m hindi_translate prepare) RealModel also runs.
"""
import ast
import contextlib
import io
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import answers  # noqa: E402
import hindi_translate as ht  # noqa: E402
import multilingual_commands as mc  # noqa: E402
import multilingual_tts as tts  # noqa: E402


class Done:
    def __init__(self, text, done=True):
        self._text, self._done = ht.tidy(text), done

    def done(self):
        return self._done

    def text(self):
        return self._text


class StandIn:
    """A translator that knows a few sentences."""

    def __init__(self, table, done=True):
        self.table, self.ready, self.asked, self._done, self.failed = table, True, [], done, None

    def warm(self):
        return True

    def start(self, text):
        self.asked.append(text)
        return Done(self.table.get(text, "?"), self._done)

    def __call__(self, text):
        self.asked.append(text)
        return self.table.get(text, "?")


def quiet():
    return contextlib.redirect_stdout(io.StringIO())


class Emergencies(unittest.TestCase):
    CALLS = ("मैं गिर गई हूँ", "main gir gayi hoon", "मैं नीचे गिर गया", "gir gayi", "मुझे चोट लगी है", "mujhe chot lag gayi",
             "pair mein chot lagi hai", "sar se khoon nikal raha hai", "मुझे साँस नहीं आ रही", "kisi ko bulao",
             "doctor ko bulao", "मदत करो")
    NOT_CALLS = ("phone gir gaya", "मेरा चश्मा गिर गया", "chamach gir gaya", "main nahi giri", "kal main gir gayi thi",
                 "main gir jaungi kya", "chot nahi lagi", "mujhe kal chot lagi thi", "agar main gir gayi to",
                 "kisi ko mat bulao", "sneha ko bulao", "aage koi khatra hai")

    def test_a_fall_or_an_injury_is_an_sos(self):
        for t in self.CALLS:
            self.assertTrue(answers.is_sos_command(mc.normalise(t).text), t)

    PAIRS = (   # the same call for help in both scripts, with no translator
        ("मैं खतरे में हूँ", "main khatre mein hoon"), ("मेरी जान ख़तरे में है", "meri jaan khatre mein hai"),
        ("मुझे खतरा है", "mujhe khatra hai"), ("मुझे बचा लो", "mujhe bacha lo"), ("बचाइए", "bachaiye"),
        ("मुझे बचा लीजिए", "mujhe bacha lijiye"), ("मुझे हेल्प चाहिए", "mujhe help chahiye"),
        ("यह आपातकाल है", "ye aapatkaal hai"), ("एसओएस भेजो", "SOS bhejo"), ("मैं गिर पड़ी", "main gir padi"),
        ("पुलिस को बुलाओ", "police ko bulao"), ("मुझे सहायता चाहिए", "mujhe sahayata chahiye"))
    ONLY_ASKING = (
        ("आगे कोई खतरा है", "aage koi khatra hai"), ("सामने कुछ खतरनाक है क्या", "saamne kuch khatarnak hai kya"),
        ("क्या मैं खतरे में हूँ", "kya main khatre mein hoon"), ("मैं खतरे में नहीं हूँ", "main khatre mein nahi hoon"),
        ("खतरा नहीं है", "khatra nahi hai"))

    def test_both_scripts_call_for_help_alike(self):
        for pair in self.PAIRS:
            for t in pair:
                self.assertTrue(answers.is_sos_command(mc.normalise(t).text), t)
        for pair in self.ONLY_ASKING:
            for t in pair:
                self.assertEqual(mc.normalise(t).text, "is the path clear", t)
        for t in ("थोड़ा खाना बचा दो", "thoda khana bacha do", "police ko mat bulao", "mera phone khatre mein hai"):
            self.assertFalse(answers.is_sos_command(mc.normalise(t).text), t)

    def test_other_falls_send_nothing(self):
        for t in self.NOT_CALLS:
            self.assertFalse(answers.is_sos_command(mc.normalise(t).text), t)

    def test_an_emergency_never_waits_for_the_translator(self):
        t = StandIn({})
        with mock.patch.object(ht, "to_english", t):
            for s in self.CALLS:
                ht.prepare_question(s)
                self.assertEqual(ht.question(s).text, "i need help")
        self.assertEqual(t.asked, [])


class Questions(unittest.TestCase):
    def ask(self, text, english, names=()):
        with mock.patch.object(ht, "to_english", StandIn({ht.to_devanagari(text): english})), quiet():
            ht._heard.clear()
            ht.prepare_question(text)
            return ht.question(text.lower(), known_names=set(names))

    def test_any_wording_becomes_the_english_question(self):
        r = self.ask("मुझे अपना फोन कहीं नहीं मिल रहा", "I can't find my phone anywhere.")
        self.assertEqual((r.status, r.text), (mc.TRANSLATED, "i can't find my phone anywhere"))
        r = self.ask("Zara time bata do", "Tell me the time.")
        self.assertEqual(r.text, "tell me the time")

    def test_word_list_answers_when_the_translation_says_nothing_known(self):
        self.assertEqual(self.ask("मेरा फोन कहाँ है", "Hmm, well.").text, "where is my phone")

    def test_known_names_are_matched_by_sound(self):
        self.assertEqual(self.ask("शनेहा कहाँ है", "Where is Shaneha?", {"sneha"}).text, "where is sneha")

    def test_a_slip_never_deletes_or_renames(self):
        self.assertNotIn("forget", self.ask("मेरी बोतल रख दो", "Forget my bottle").text)
        self.assertEqual(self.ask("मेरी बोतल को भूल जाओ", "Forget my bottle").text, "forget my bottle")

    def test_a_question_never_teaches_a_name(self):
        for hindi in ("यह कितने का नोट है", "ye kitne ka note hai"):
            r = self.ask(hindi, "This is a note of how much")
            self.assertEqual(r.text, "how much is this note")
        # the word list does not know this one: still no name is learned
        r = self.ask("यह किस तरह का पौधा है", "This is what kind of plant")
        self.assertNotEqual((r.status, answers.classify_intent(r.text)), (mc.TRANSLATED, "LEARN"))

    def test_teaching_still_teaches(self):
        for hindi, english in (("यह मेरा फोन है", "That's my phone"), ("ye mera phone hai", "It's my phone.")):
            self.assertEqual(self.ask(hindi, english).text, "this is my phone")

    def test_asking_about_danger_is_not_an_sos(self):
        for hindi, english in (("aage koi khatra hai", "There's a danger ahead"),
                               ("kya aage khatra hai", "Is there danger ahead?")):
            self.assertEqual(self.ask(hindi, english).text, "is the path clear")

    def test_word_list_wins_where_the_translation_lost_the_question(self):
        """Real translations of sentences the word list has right."""
        for hindi, english, want in (
                ("paani kahan hai", "Where's the water?", "where is the water bottle"),
                ("darvaza kahan he", "Where is darvaza", "where is the door"),
                ("kya dikh raha hai", "What's it look like?", "what do you see"),
                ("kamre mein koi hai", "There's someone in the room.", "how many people"),
                ("koi hai kya", "Is there anybody?", "how many people"),
                ("ye aadmi kaun hai", "Who is this man?", "who is here"),
                ("mere haath mein kitne ka note hai", "How many notes do I have on hand?", "how much is this note"),
                ("apne kamre le chalo", "Let's take your room.", "take me to my room"),
                ("kya ye mera phone hai", "Is this my phone?", "what is this")):
            with self.subTest(hindi=hindi):
                self.assertEqual(self.ask(hindi, english).text, want)

    def test_translation_wins_where_the_word_list_misread(self):
        for hindi, english in (("table par kitni bottles rakhi hain", "How many bottles are on the table"),
                               ("ye neela hai ya hara", "Is it blue or green"),
                               ("mera bag kahan rakha hua tha", "Where was my bag kept"),
                               ("mujhe darwaze tak le chalo", "Take me to the door")):
            with self.subTest(hindi=hindi):
                self.assertEqual(self.ask(hindi, english).text, english.lower())

    def test_without_the_model_the_word_list_still_works(self):
        t = ht.Translator("hi-en", ht.Worker(["/no/such/program"]))
        with mock.patch.object(ht, "to_english", t), mock.patch.object(ht, "downloaded", return_value=True):
            ht._heard.clear()
            ht.prepare_question("मेरा फोन कहाँ है")
            self.assertEqual(ht.question("मेरा फोन कहाँ है").text, "where is my phone")

    def test_english_and_mode_words_are_left_alone(self):
        from tests.test_multilingual_commands import _english_phrases
        t = StandIn({})
        with mock.patch.object(ht, "to_english", t):
            for p in _english_phrases():
                self.assertFalse(ht.is_hindi(p), p)
                ht.prepare_question(p)
            ht.prepare_question("हिंदी मोड")
            self.assertEqual(ht.question("हिंदी मोड").mode, "hindi")
        self.assertEqual(t.asked, [])

    def test_roman_letters(self):
        self.assertEqual(ht.to_devanagari("mera phone kahan hai?"), "मेरा phone कहाँ है?")
        self.assertEqual(ht.to_devanagari("kursi kitni door hai"), "कुर्सी कितनी दूर है")
        self.assertEqual(ht.to_devanagari("door kahan hai"), "door कहाँ है")


class Replies(unittest.TestCase):
    def reply(self, english, hindi, done=True, now=0.0, later=0.0):
        with mock.patch.object(ht, "to_hindi", StandIn({english: hindi}, done)), quiet():
            r = ht.start_reply(english, now)
            return r and (r.done(later), r.hindi())

    def test_translated_in_her_voice(self):
        self.assertEqual(self.reply("The bottle looks blue.", "बोतल नीली लगती है ।"), (True, "बोतल नीली लगती है।"))
        self.assertEqual(self.reply("I can see one person.", "मैं एक व्यक्ति को देख सकता हूँ ।")[1],
                         "मैं एक व्यक्ति को देख सकती हूँ।")

    def test_a_lost_fact_is_said_in_english(self):
        for en, hi in (("There is a door on your right.", "आपकी बाईं ओर एक दरवाज़ा है।"),
                       ("It is 5:30 PM.", "शाम के 5 बज रहे हैं।"),
                       ("I don't see any chairs.", "मुझे कुर्सियाँ दिख रही हैं।"),
                       ("I can see three bottles.", "मुझे दो बोतलें दिख रही हैं।"),
                       ("There is a chair in front of you.", "आपके पास एक कुर्सी है।"),
                       ("The bottle looks blue.", "The bottle")):
            self.assertIsNone(self.reply(en, hi)[1], en)
        self.assertTrue(ht.faithful("I saw your phone.", "मैंने आपका फोन देखा।"))      # फोन ends in न, that is not "not"

    def test_warnings_are_never_machine_translated(self):
        for s in ("Careful, Sneha in front of you, about 3 feet away.", "Stop. Something is there.",
                  "Emergency alert sent.", "I can't promise the way is clear.", "It expires on Monday.",
                  "Point the camera at the door.", "Reach out."):
            t = StandIn({})
            with mock.patch.object(ht, "to_hindi", t):
                self.assertIsNone(ht.start_reply(s, 0.0), s)
            self.assertEqual(t.asked, [], s)

    def test_a_slow_translation_is_given_up(self):
        self.assertEqual(self.reply("The bottle looks blue.", "बोतल नीली है।", done=False, later=0.5), (False, None))
        self.assertEqual(self.reply("The bottle looks blue.", "बोतल नीली है।", done=False, later=5.0), (True, None))

    def test_checked_sentences_are_used_first(self):
        with mock.patch.object(ht, "to_hindi", StandIn({"It was red.": "वह लाल था ।"})):
            r = ht.start_reply("Turn slowly. It was red.", 0.0)
            self.assertEqual(r.hindi(), "धीरे-धीरे मुड़िए। वह लाल था।")

    def test_find_cues_have_hand_written_hindi(self):
        import guidance
        for zone in guidance.ZONE_WORDS.values():
            for band in [""] + [", " + b for b in guidance.BAND_WORDS.values()]:
                for s in (f"{zone[0].upper()}{zone[1:]}{band}.", f"Found your bottle, {zone}{band}."):
                    for lang in (tts.HINDI, tts.HINGLISH):
                        out = tts.translate(s, lang)
                        self.assertTrue(out, s)
                    self.assertTrue(ht.faithful(s, tts.translate(s, tts.HINDI)), s)

    def test_say_command_uses_the_translation(self):
        class Voices:
            def find_hindi(self, _w):
                return "Lekha"

            find = find_hindi
        _, spoken, used = tts.say_command("Qwerty.", "190", tts.HINDI, voices=Voices(), translated="नमस्ते।")
        self.assertEqual((spoken, used), ("नमस्ते।", tts.HINDI))
        self.assertEqual(tts.say_command("Qwerty.", "190", tts.HINDI, voices=Voices(), translated="")[2], tts.ENGLISH)


class Speaking(unittest.TestCase):
    """speak(), say_translated() and is_speaking() from sense_master.py, run with fakes."""

    def setUp(self):
        with open(os.path.join(ROOT, "sense_master.py"), encoding="utf-8") as f:
            tree = ast.parse(f.read())
        self.said = []
        db = mock.Mock(get_setting=lambda k, d=None: "hindi" if k == "voice_language" else d)
        audio = mock.Mock(start_speech=lambda argv, _p: self.said.append(argv[-1]), track_process=lambda _p: None)
        voices = tts.VoiceCatalog(platform="darwin")
        voices.voices = {"Lekha": "hi_IN"}
        import language_config
        self.ns = {"memory_db": db, "answers": answers, "subprocess": mock.Mock(), "multilingual_tts": tts,
                   "platform_audio": audio, "language_config": language_config, "hindi_translate": ht, "speech_rate": 190,
                   "speech_process": None, "waiting_reply": None, "time": time, "print": lambda *a, **k: None}
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and node.name in ("speak", "say_translated", "is_speaking"):
                exec(compile(ast.Module([node], []), "sense_master.py", "exec"), self.ns)  # noqa: S102 - our own source
        self.job = Done("बोतल नीली है ।", done=False)
        for p in (mock.patch.object(ht, "to_hindi", mock.Mock(ready=True, start=lambda _t: self.job)),
                  mock.patch.object(tts, "catalog", voices), mock.patch.object(tts.platform_audio.sys, "platform", "darwin")):
            p.start()
            self.addCleanup(p.stop)

    def test_the_loop_goes_on_and_the_hindi_is_said_when_ready(self):
        self.ns["speak"]("The bottle looks blue.")
        self.ns["say_translated"]()
        self.assertEqual(self.said, [])
        self.assertTrue(self.ns["is_speaking"]())
        self.job._done = True
        self.ns["say_translated"]()
        self.assertEqual(self.said, ["बोतल नीली है।"])
        self.ns["say_translated"]()
        self.assertEqual(len(self.said), 1)

    def test_a_warning_replaces_a_waiting_answer_at_once(self):
        self.ns["speak"]("The bottle looks blue.")
        self.ns["speak"]("Careful, Zorb in front of you, about 3 feet away.")
        self.assertEqual(self.said, ["Careful, Zorb in front of you, about 3 feet away."])
        self.job._done = True
        self.ns["say_translated"]()
        self.assertEqual(len(self.said), 1)


class TheWorker(unittest.TestCase):
    """The other process, played by a few lines of Python."""

    def start(self, code):
        w = ht.Worker([sys.executable, "-c", "import sys, json\n" + code])

        def close():
            with contextlib.suppress(OSError):
                w._process.stdin.close()
            w._process.wait(20)
            w._process.stdout.close()
        self.addCleanup(close)
        return w

    def test_answers_reach_their_own_question(self):
        w = self.start("a, b = (json.loads(sys.stdin.readline()) for _ in 'ab')\n"
                       "for r in (b, a): print(json.dumps({'id': r['id'], 'text': r['text'] + '!'}), flush=True)\n"
                       "sys.stdin.readline()")
        first, second = w.send(text="कहाँ"), w.send(text="two")
        self.assertEqual((first.text(20), second.text(20)), ("कहाँ!", "two!"))
        self.assertTrue(w.alive())

    def test_a_crash_ends_the_waiting_and_nothing_else(self):
        w = self.start("sys.stdin.readline(); sys.exit(3)")
        self.assertIsNone(w.send(text="one").text(20))
        w._process.wait(20)
        self.assertFalse(w.alive())
        self.assertIsNone(w.send(text="two").text(20))

    def test_a_missing_library_is_reported(self):
        out = io.StringIO()
        with mock.patch.dict(sys.modules, {"ctranslate2": None}), mock.patch.object(sys, "stdout", sys.stdout):
            ht.work(['{"id": 1, "way": "hi-en", "load": true}'], out)
        self.assertIn("ctranslate2", out.getvalue())


class Download(unittest.TestCase):
    def test_a_damaged_file_is_not_kept(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(ht, "FOLDER", d), quiet():
            def get(_url, to):
                with open(to, "w") as f:
                    f.write("half a file")
            with self.assertRaises(ValueError):
                ht.download("en-hi", get=get)
            self.assertEqual(os.listdir(ht.folder("en-hi")), [])
            self.assertFalse(ht.downloaded("en-hi"))


@unittest.skipUnless(ht.downloaded("hi-en") and ht.downloaded("en-hi"), "models not downloaded")
class RealModel(unittest.TestCase):
    def test_round_trip(self):
        self.assertTrue(ht.to_english.warm() and ht.to_hindi.warm(), ht.to_english.failed or ht.to_hindi.failed)
        for text, word in (("मुझे अपना फोन कहीं नहीं मिल रहा", "phone"), ("mere baayein haath ki taraf kuch hai kya", "left"),
                           ("क्या मैं सीधा चल सकता हूँ", "straight")):
            ht.prepare_question(text)
            self.assertIn(word, ht.question(text).text)


if __name__ == "__main__":
    unittest.main()
