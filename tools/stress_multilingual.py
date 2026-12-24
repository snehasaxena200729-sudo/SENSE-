"""
tools/stress_multilingual.py - 10,000 random Hindi / Hinglish / English cases

    python tools/stress_multilingual.py            # 10,000 cases
    python tools/stress_multilingual.py 2000 --seed 7

Each case is one of six kinds, built at random from the same words and sentence
formats SENSE really uses:

    COMMAND   a Hindi or Hinglish question with random spelling variants,
              possessives, fillers, punctuation, letter case and nukta forms
              must become exactly the English command SENSE already runs
    NAME      "<name> kahan hai" with a known name in Devanagari or Roman,
              and an unknown Devanagari name must never be invented
    ENGLISH   an English command (with noise) must come back byte for byte
    SOS       every Hindi/Hinglish help phrase must reach the SOS check;
              "help me find/read ..." in any language must not
    ALERT     a real hazard warning in Hindi/Hinglish mode must be spoken in
              full (all parts translated) or in the original English, never
              half-translated, never dropped; English mode must be unchanged
    FUZZ      random text (any script) never raises, and every function
              answers well under a millisecond

Pure Python, no Whisper, camera or Mac needed.
"""

import argparse
import os
import random
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import answers  # noqa: E402
import distance  # noqa: E402
import language_config as lc  # noqa: E402
import multilingual_commands as mc  # noqa: E402
import multilingual_tts as tts  # noqa: E402

# ---------------------------------------------------------------- vocabulary
OBJ = {   # English -> (Devanagari spellings, Roman spellings)
    "phone": (["फोन", "फ़ोन", "मोबाइल"], ["phone", "fone", "mobile"]),
    "bottle": (["बोतल"], ["botal", "bottle", "botel"]),
    "keys": (["चाबी", "चाभी", "चाबियाँ", "चाबियां"], ["chabi", "chaabi", "chabhi", "chabiyan"]),
    "chair": (["कुर्सी"], ["kursi"]),
    "table": (["मेज", "मेज़", "टेबल"], ["mez", "mej", "table"]),
    "door": (["दरवाज़ा", "दरवाजा"], ["darwaza", "darwaja", "darvaza"]),
    "bag": (["बैग"], ["bag", "jhola"]),
    "bed": (["बिस्तर", "पलंग"], ["bistar", "palang"]),
    "shoes": (["जूते"], ["joote", "jute"]),
    "glasses": (["चश्मा"], ["chashma", "chasma"]),
    "book": (["किताब"], ["kitab", "kitaab"]),
    "cup": (["कप"], ["cup"]),
    "laptop": (["लैपटॉप"], ["laptop"]),
}
MY = (["मेरा", "मेरी", "मेरे", "अपना"], ["mera", "meri", "mere", "apna", "apni"])
WHERE = (["कहाँ", "कहां", "कहा", "किधर"], ["kahan", "kahaan", "kaha", "kidhar"])
IS = (["है", "हैं", ""], ["hai", "hain", "he", ""])
FIND = (["ढूंढो", "ढूँढो", "खोजो"], ["dhundo", "dhoondo", "dhundho", "khojo"])
FILL_BEFORE = (["", "", "जी", "अभी"], ["", "", "please", "abhi", "ji", "sense"])
FILL_AFTER = (["", "", "जी"], ["", "", "please", "ji", "na"])
PUNCT = ["", "?", "।", ".", "??", "!"]
PEOPLE = {"sneha": ["स्नेहा", "शनेहा", "स्नेहा"], "rahul": ["राहुल"], "krish": ["कृष"], "priya": ["प्रिया"]}
UNKNOWN_DEVANAGARI = ["मोहन", "गीता", "अर्जुन", "कमला", "दीपक"]
PLURAL = {"phone": "phones", "bottle": "bottles", "keys": "keys", "chair": "chairs", "table": "tables",
          "door": "doors", "bag": "bags", "bed": "beds", "shoes": "shoes", "glasses": "glasses",
          "book": "books", "cup": "cups", "laptop": "laptops"}


def pick(rng, pair, script):
    return rng.choice(pair[script])


def join(*words):
    return " ".join(w for w in words if w)


def vary_case(rng, text):
    r = rng.random()
    return text.upper() if r < 0.1 else text.capitalize() if r < 0.4 else text


# ---------------------------------------------------------------- generators
def case_command(rng):
    script = rng.randrange(2)                    # 0 = Devanagari, 1 = Roman
    obj = rng.choice(sorted(OBJ))
    word = rng.choice(OBJ[obj][script])
    mine = rng.random() < 0.6
    poss = pick(rng, MY, script) if mine else ""
    the = "my" if mine else "the"
    kind = rng.choice(["where", "find", "teach", "count"])
    pre, post, p = pick(rng, FILL_BEFORE, script), pick(rng, FILL_AFTER, script), rng.choice(PUNCT)
    if kind == "where":
        text, want = join(pre, poss, word, pick(rng, WHERE, script), pick(rng, IS, script), post), f"where is {the} {obj}"
    elif kind == "find":
        text, want = join(pre, poss, word, pick(rng, FIND, script), post), f"find {the} {obj}"
    elif kind == "teach":
        this = rng.choice(["यह", "ये"]) if script == 0 else rng.choice(["ye", "yeh"])
        poss = pick(rng, MY, script)
        hai = "है" if script == 0 else "hai"
        text, want = join(this, poss, word, hai), f"this is my {obj}"
    else:
        how = rng.choice(["कितने", "कितनी"]) if script == 0 else rng.choice(["kitne", "kitni"])
        hai = rng.choice(["हैं", "है"]) if script == 0 else rng.choice(["hain", "hai"])
        text, want = join(how, word, hai), f"how many {PLURAL[obj]}"
    text = vary_case(rng, text) + p
    r = mc.normalise(text)
    return (r.status == mc.TRANSLATED and r.text == want), f"{text!r} -> {r.text!r} ({r.status}), want {want!r}"


def case_name(rng):
    known = set(PEOPLE) | {"my bottle"}
    if rng.random() < 0.25:
        name = rng.choice(UNKNOWN_DEVANAGARI)
        text = join(name, pick(rng, WHERE, 0), "है") + rng.choice(PUNCT)
        r = mc.normalise(text, known_names=known)
        return r.status == mc.AMBIGUOUS, f"unknown {text!r} -> {r}"
    person = rng.choice(sorted(PEOPLE))
    if rng.random() < 0.6:
        text, script = join(rng.choice(PEOPLE[person]), pick(rng, WHERE, 0), "है"), 0
    else:
        text, script = join(person.capitalize(), pick(rng, WHERE, 1), "hai"), 1
    text += rng.choice(PUNCT)
    r = mc.normalise(text, known_names=known)
    return r.text == f"where is {person}", f"{text!r} -> {r.text!r} ({r.status})"


ENGLISH_ITEMS = ["phone", "bottle", "keys", "cup", "remote", "book", "laptop", "bag", "my medicine",
                 "white cup", "sneha", "the door", "stairs"]
ENGLISH_FORMS = ["where is my {}", "where is the {}", "find my {}", "help me find my {}", "when did you last see {}",
                 "where was the {} before", "this is my {}", "forget my {}", "how many {}s are there",
                 "what colour is my {}", "is my {} on my left", "take me to the {}", "rename my {} to my mug"]
ENGLISH_FIXED = [p for _, ps in answers.INTENT_PATTERNS for p in ps] + [
    "what do you see", "read this", "keep reading", "where am i", "which rooms do you know",
    "this room is the kitchen", "is the path clear", "anything in my way", "help me", "i need help", "sos",
    "Hi, where is my phone?", "Hey Sense, what is in front of me?", "Thank you.", "what is this"]


def case_english(rng):
    if rng.random() < 0.5:
        text = rng.choice(ENGLISH_FORMS).format(rng.choice(ENGLISH_ITEMS))
    else:
        text = rng.choice(ENGLISH_FIXED)
    text = vary_case(rng, text) + rng.choice(["", "?", ".", "!"])
    if rng.random() < 0.2:
        text = rng.choice(["Okay, ", "Hey Sense, ", "Um, ", "So "]) + text
    r = mc.normalise(text)
    return (r.status == mc.PASSTHROUGH and r.text == text), f"{text!r} -> {r}"


SOS_PHRASES = ["मुझे मदद चाहिए", "मेरी मदद करो", "मदद करो", "बचाओ", "बचाओ बचाओ", "mujhe madad chahiye",
               "meri madad karo", "madad karo", "bachao", "meri help karo", "khatra hai", "मुझे सहायता चाहिए"]
NOT_SOS = ["phone dhundne mein madad karo", "मेरी बोतल ढूंढने में मदद करो", "ye padhne mein madad karo",
           "help me find my phone", "help me read this", "meri chabi dhundne mein madad karo"]


def case_sos(rng):
    if rng.random() < 0.6:
        text = vary_case(rng, rng.choice(SOS_PHRASES)) + rng.choice(PUNCT)
        r = mc.normalise(text)
        out = r.text
        return answers.is_sos_command(out) and not mc.is_junk(text), f"SOS {text!r} -> {out!r}"
    text = vary_case(rng, rng.choice(NOT_SOS)) + rng.choice(PUNCT)
    out = mc.normalise(text).text
    return not answers.is_sos_command(out), f"not SOS {text!r} -> {out!r}"


HAZARDS = ["chair", "couch", "bed", "table", "plant", "tv", "dog", "cat", "suitcase", "bench", "bicycle",
           "person", "stairs"]
UNTRANSLATED = ["wardrobe", "fridge", "Sneha", "lamp"]
DIRS = ["in front of you", "on your left", "on your right", "behind you"]
DOOR_DIRS = ["ahead", "ahead on your left", "ahead on your right", "to your left", "to your right", "behind you"]


class Voices:
    def __init__(self, names):
        self.names = names

    def find(self, wanted):
        return wanted if wanted in self.names else None


LEKHA, NO_LEKHA = Voices({"Lekha"}), Voices(set())


def random_distance(rng):
    r = rng.random()
    if r < 0.15:
        return "very close"
    if r < 0.25:
        return "close ahead"
    d = rng.uniform(0.2, 9.0)
    return distance.phrase(distance.Estimate(d, d * rng.uniform(0.6, 1.0), d * rng.uniform(1.0, 1.4)))


def random_alert(rng):
    known = rng.random() < 0.85
    name = rng.choice(HAZARDS) if known else rng.choice(UNTRANSLATED)
    label = name if name in ("stairs", "Sneha") else f"a {name}"
    k = rng.randrange(6)
    if k == 0:
        return f"Careful, {label} {rng.choice(DIRS)}, {random_distance(rng)}", known
    if k == 1:
        return f"Careful, {label} right in front of you", known
    if k == 2:
        return f"{name.capitalize()} {rng.choice(DIRS)}" + rng.choice(["", ", very close"]), known
    if k == 3:
        return "Stop. Something is right in front of you", True
    if k == 4:
        n = rng.randint(1, 20)
        return rng.choice([f"Door detected {rng.choice(DOOR_DIRS)}",
                           f"Door detected approximately {n} feet {rng.choice(DOOR_DIRS)}",
                           f"Door detected far {rng.choice(DOOR_DIRS)}",
                           f"Door detected very close {rng.choice(DOOR_DIRS)}, less than about {n} feet away",
                           f"Door detected {rng.choice(DOOR_DIRS)}, but I cannot estimate its distance reliably"]), True
    n = rng.randint(1, 20)
    return (f"The door is approximately {n} feet away"
            + rng.choice(["", f", {rng.choice(DOOR_DIRS)}"])), True


def case_alert(rng):
    text, translatable = random_alert(rng)
    if rng.random() < 0.5:
        text += "."
    rate = rng.choice(["150", "190", "235"])
    lang = rng.choice([tts.HINDI, tts.HINGLISH, tts.ENGLISH])
    voices = LEKHA if rng.random() < 0.8 else NO_LEKHA
    argv, spoken, used = tts.say_command(text, rate, lang, voices, platform="darwin")
    english = ["say", "-r", rate, text]
    if lang == tts.ENGLISH or voices is NO_LEKHA:
        return argv == english, f"{lang} {text!r}: {argv}"
    if not translatable:
        return argv == english, f"untranslatable {text!r} must stay English: {argv}"
    if argv == english:
        return False, f"translatable {text!r} fell back to English ({lang})"
    leftovers = [w for w in ("careful", "detected", "feet away", "in front", "your left", "your right")
                 if w in spoken.lower()]
    ok = (argv[:3] == ["say", "-v", "Lekha"] and argv[-1] == spoken and spoken.strip() and not leftovers
          and used == lang)
    return ok, f"{lang} {text!r} -> {spoken!r} {leftovers}"


ALPHABET = ("abcdefghijklmnopqrstuvwxyz ?.,!'" + "मेराफोनकहाँहैयहक्याबदलाढूंढोमदद।़ँ्" + "0123456789"
            + "éñüΩж日本")


def case_fuzz(rng):
    text = "".join(rng.choice(ALPHABET) for _ in range(rng.randint(0, 60)))
    t0 = time.perf_counter()
    r = mc.normalise(text, known_names={"sneha", "my bottle"})
    mc.is_junk(text)
    argv, spoken, used = tts.say_command(text or "x", "190", rng.choice([tts.HINDI, tts.HINGLISH]),
                                         LEKHA, platform="darwin")
    lc.current(lambda k, d: text)
    ms = (time.perf_counter() - t0) * 1000
    ok = r.status in (mc.PASSTHROUGH, mc.TRANSLATED, mc.AMBIGUOUS, mc.MODE) and argv[0] == "say" and ms < 5
    if r.status == mc.PASSTHROUGH and r.text != text:
        ok = False
    return ok, f"fuzz {text!r}: {r.status} {ms:.2f} ms"


KINDS = [("COMMAND", case_command, 30), ("NAME", case_name, 10), ("ENGLISH", case_english, 20),
         ("SOS", case_sos, 10), ("ALERT", case_alert, 20), ("FUZZ", case_fuzz, 10)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("n", nargs="?", type=int, default=10000)
    ap.add_argument("--seed", type=int, default=2026)
    a = ap.parse_args()
    rng = random.Random(a.seed)
    weights = [w for _, _, w in KINDS]
    stats = {k: [0, 0] for k, _, _ in KINDS}
    failures = []
    t0 = time.time()
    for _ in range(a.n):
        name, fn, _ = rng.choices(KINDS, weights)[0]
        try:
            ok, info = fn(rng)
        except Exception as e:   # noqa: BLE001
            ok, info = False, f"EXCEPTION {type(e).__name__}: {e}"
        stats[name][0] += 1
        if not ok:
            stats[name][1] += 1
            if len(failures) < 40:
                failures.append(f"{name}: {info}")
    for name, (n, bad) in stats.items():
        print(f"  {name:8} {n:6,} cases  {bad:4} failed")
    for f in failures:
        print("  FAIL", f)
    total_bad = sum(b for _, b in stats.values())
    print(f"time {time.time() - t0:.1f} s")
    print(f"RESULT: {'PASS' if total_bad == 0 else 'FAIL'} ({a.n:,} cases)")
    return 0 if total_bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
