"""
multilingual_commands.py - Hindi and Hinglish voice commands -> SENSE's English commands

SENSE understands spoken questions with the rule-based English matcher in
answers.py / interactive/ / mapping/. This module sits IN FRONT of that matcher:
it rewrites a Hindi (Devanagari) or Hinglish (Roman Hindi) transcript into the
English sentence SENSE already understands, and then the normal English path
runs. There is no second execution path, so tracking, memory lookup, personal
items ("my bottle") and SOS all behave exactly as they do for English.

    "मेरा फोन कहाँ है?"        -> "where is my phone"
    "Meri chabi kahan hai?"    -> "where is my keys"   (fuzzy-matched later, as in English)
    "Mujhe madad chahiye."     -> "i need help"        (SOS, as "I need help")
    "Ye kya hai?"              -> "what is this"

Rules
  * English is never changed: text with no Devanagari and no Hindi marker word
    is returned exactly as it came in (status "passthrough").
  * Whole words only (no substring matching): "kitab" is never "kit".
  * Object names are mapped to the English words SENSE already uses for its
    objects. Database names are never translated or renamed; the English
    matcher still decides which remembered item is meant.
  * "mera / meri / mere / apna" become "my", so personal items keep working.
  * If the words are clearly Hindi but do not form a command SENSE knows,
    the result is "ambiguous" and SENSE asks the user to say it again instead
    of guessing.
  * Pure Python, no network, no model: a few microseconds per sentence.

Mode switching ("hindi mode", "english mode", "hinglish mode", "हिंदी मोड") is
detected in any language and returned as Result.mode.
"""

import difflib
import re
import unicodedata
from dataclasses import dataclass

LANG_EN, LANG_HI, LANG_HINGLISH = "en", "hi", "hinglish"

PASSTHROUGH, TRANSLATED, AMBIGUOUS, MODE = "passthrough", "translated", "ambiguous", "mode"


@dataclass
class Result:
    text: str                 # what the English matcher should see
    status: str               # passthrough / translated / ambiguous / mode
    language: str = LANG_EN   # language the user spoke: en / hi / hinglish
    mode: str = None          # "english" / "hindi" / "hinglish" for a mode switch


# ----------------------------------------------------------------------
# Spelling normalisation
# ----------------------------------------------------------------------
_DEVANAGARI = re.compile("[\u0900-\u0963\u0966-\u097f]")   # letters, not the full stops '।' '॥'
_PUNCT = re.compile(r"[\s?!.,;:\"“”‘’'()\[\]।॥\-–—]+")   # । = '।'


def has_devanagari(text):
    return bool(_DEVANAGARI.search(text or ""))


def _key(token):
    """One spelling key per word, so spelling variants meet in the lexicon.

    Devanagari: drop the nukta (ज़ = ज) and treat chandrabindu as anusvara
    (कहाँ = कहां). Roman: phone/fone, darwaza/darvaja, kahaan/kahan, chabbi/chabi.
    """
    t = unicodedata.normalize("NFD", token.lower())
    t = t.replace("़", "").replace("ँ", "ं").replace("‌", "").replace("‍", "")
    t = unicodedata.normalize("NFC", t)
    if has_devanagari(t):
        return t
    t = t.replace("ph", "f").replace("w", "v").replace("z", "j")
    t = t.replace("aa", "a").replace("ee", "i").replace("ii", "i").replace("oo", "u").replace("uu", "u")
    t = re.sub(r"(.)\1+", r"\1", t)            # chabbi -> chabi
    return t


def tokens(text):
    return [t for t in _PUNCT.split((text or "").strip()) if t]


def _keys(*words):
    return {_key(w) for w in words}


# ----------------------------------------------------------------------
# Lexicon (spelling variants -> one meaning)
# ----------------------------------------------------------------------
# English object word SENSE already uses -> Hindi / Hinglish spellings.
OBJECTS = {
    "phone":   ("phone", "fone", "phon", "mobile", "mobail", "फोन", "फ़ोन", "मोबाइल"),
    "bottle":  ("bottle", "botal", "botel", "bottal", "बोतल", "बॉटल", "बोटल"),
    "keys":    ("chabi", "chabhi", "chabiyan", "chabiya", "chabiyaan", "chaabi", "chaabiyan",
                "keys", "key", "चाबी", "चाबियाँ", "चाबियां", "चाभी", "चाबियों"),
    "chair":   ("kursi", "kursiyan", "kursiya", "chair", "chairs", "कुर्सी", "कुर्सियाँ", "कुर्सियां"),
    "table":   ("mez", "mej", "meza", "table", "मेज", "मेज़", "टेबल"),
    "door":    ("darwaza", "darwaja", "darvaza", "darvaja", "darwaze", "darwazaa", "door",
                "दरवाज़ा", "दरवाजा", "दरवाज़े", "दरवाजे"),
    "bag":     ("bag", "baig", "jhola", "thaila", "बैग", "थैला", "झोला"),
    "bed":     ("bistar", "bistara", "bisatar", "palang", "bed", "बिस्तर", "बेड", "पलंग"),
    "shoes":   ("joote", "jute", "joota", "juta", "jutte", "shoes", "shoe", "जूते", "जूता"),
    "glasses": ("chashma", "chasma", "chashme", "glasses", "ainak", "चश्मा", "चश्मे", "ऐनक"),
    "cup":     ("cup", "kap", "कप"),
    "book":    ("kitab", "kitaab", "kitaben", "book", "किताब", "किताबें", "पुस्तक"),
    "laptop":  ("laptop", "लैपटॉप", "लैपटाप"),
    "remote":  ("remote", "rimot", "रिमोट"),
    "mouse":   ("mouse", "माउस"),
    "stairs":  ("seedhi", "sidhi", "seedhiyan", "sidhiyan", "stairs", "सीढ़ी", "सीढ़ियाँ", "सीढ़ियां"),
    "couch":   ("sofa", "सोफ़ा", "सोफा"),
    "tv":      ("tv", "टीवी"),
    "dog":     ("kutta", "कुत्ता"),
    "cat":     ("billi", "बिल्ली"),
    "plant":   ("paudha", "पौधा"),
    "wallet":  ("wallet", "purse", "batua", "वॉलेट", "पर्स", "बटुआ"),
    "charger": ("charger", "चार्जर"),
    "umbrella": ("umbrella", "chhata", "chhatri", "chata", "छाता", "छतरी"),
    "watch":   ("ghadi", "घड़ी"),
}
PEOPLE_WORDS = _keys("log", "logon", "aadmi", "admi", "vyakti", "insaan", "insan", "people", "person",
                     "लोग", "लोगों", "आदमी", "व्यक्ति", "इंसान")
PLURAL = {"phone": "phones", "bottle": "bottles", "keys": "keys", "chair": "chairs", "table": "tables",
          "door": "doors", "bag": "bags", "bed": "beds", "shoes": "shoes", "glasses": "glasses",
          "cup": "cups", "book": "books", "laptop": "laptops", "remote": "remotes", "mouse": "mice",
          "stairs": "stairs", "couch": "couches", "tv": "tvs", "dog": "dogs", "cat": "cats",
          "plant": "plants", "wallet": "wallets", "charger": "chargers", "umbrella": "umbrellas",
          "watch": "watches"}
# compound names Whisper hears often: "paani ki botal" = "water bottle"
QUALIFIERS = {"water": _keys("pani", "paani", "पानी"), "medicine": _keys("dawai", "davai", "dava", "dawa",
                                                                          "दवाई", "दवा")}

OBJECT_KEYS = {}
for _en, _variants in OBJECTS.items():
    for _v in _variants:
        OBJECT_KEYS[_key(_v)] = _en

MY = _keys("mera", "meri", "mere", "apna", "apni", "apne", "my", "मेरा", "मेरी", "मेरे", "अपना", "अपनी", "अपने")
WHERE = _keys("kahan", "kaha", "kahaan", "kidhar", "kaha", "where", "कहाँ", "कहां", "कहा", "किधर")
FIND = _keys("dhundo", "dhoondo", "dhundho", "dhoondho", "dhundh", "dhundna", "dhoondhna", "dhundhna",
             "dhundiye", "dhundne", "dhoondhne", "dhundhne", "dhoondne", "dhoond", "khojo", "khoj", "talaash", "talash", "find",
             "ढूंढो", "ढूँढो", "ढूंढ", "ढूंढिए", "ढूंढना", "ढूंढने", "खोजो", "खोज", "तलाश")
HELP = _keys("madad", "maddad", "madat", "sahayata", "sahayta", "help", "मदद", "मदत", "सहायता", "हेल्प")
SOS_ALWAYS = _keys("bachao", "bachaao", "bachaiye", "khatra", "emergency", "sos",
                   "aapatkaal", "aapatkal", "बचाओ", "बचाइए", "बचाइये", "ख़तरा", "खतरा", "इमरजेंसी", "इमर्जेंसी",
                   "एमरजेंसी", "आपातकाल", "एसओएस")
# "main khatre mein hoon" / "meri jaan khatre mein hai": see _in_danger()
IN_DANGER = _keys("khatre", "खतरे", "ख़तरे")
DANGER = IN_DANGER | _keys("khatra", "khatarnak", "ख़तरा", "खतरा", "खतरनाक", "ख़तरनाक")
WE = _keys("main", "mai", "hum", "mujhe", "hame", "hamein", "jaan", "jan", "मैं", "हम", "मुझे", "हमें", "जान")
SAVE = _keys("bacha", "बचा")
SAVE_ME = _keys("lo", "lijiye", "lijie", "dijiye", "do", "लो", "लीजिए", "लीजिये", "दीजिए", "दीजिये", "दो")
WHAT = _keys("kya", "kyaa", "what", "क्या")
THIS = _keys("ye", "yeh", "yah", "ise", "isko", "iska", "iski", "iske", "isme", "is ka", "इसकी", "इसके", "इसमें", "this", "यह", "ये", "इसे", "इसको", "इसका", "इस")
HOW_MANY = _keys("kitne", "kitni", "kitna", "कितने", "कितनी", "कितना")
CHANGED = _keys("badla", "badli", "badal", "badle", "बदला", "बदली", "बदल", "बदले")
# change awareness (changes/): "kuch hila?" / "subah se kya badla?" / "कल से कुछ हटाया?"
MOVED = _keys("hila", "hili", "hile", "khiska", "khiski", "khiske", "hataya", "hatayi", "hataye",
              "हिला", "हिली", "हिले", "खिसका", "खिसकी", "खिसके", "हटाया", "हटाई", "हटाए")
SINCE_WORDS = [  # checked in order: "kal raat" before "kal"
    (_keys("raat", "रात"), _keys("kal", "कल"), "since last night"),
    (_keys("subah", "सुबह"), None, "since this morning"),
    (_keys("dopahar", "dopehar", "दोपहर"), None, "since this afternoon"),
    (_keys("shaam", "sham", "शाम"), None, "since this evening"),
    (_keys("kal", "कल"), None, "since yesterday"),
    (_keys("aaj", "आज"), None, "today"),
]
TELL = _keys("batao", "bataiye", "bataye", "bata", "बताओ", "बताइए", "बताइये", "बता")
REMEMBER = _keys("yaad", "याद")
DESCRIBE = _keys("kaisa", "kaisi", "kaise", "कैसा", "कैसी", "कैसे")
SEE = _keys("dikh", "dikhta", "dikhai", "dikhayi", "dekh", "dekho", "dekhte", "दिख", "दिखता", "दिखाई", "देख", "देखो")
AROUND = _keys("aaspaas", "aas", "paas", "aaspas", "saamne", "samne", "saamane", "आसपास", "आस", "पास", "सामने")
# "time kya hua hai?" / "kitne baje hain?" / "समय क्या है?" -> "what time is it"
# Everyday questions ("bottle kis rang ki hai?", "darwaza kitni door hai?", "mere left mein kya hai?")
COLOUR = _keys("rang", "colour", "color", "रंग", "कलर")
COLOUR_NAMES = {"red": _keys("laal", "lal", "लाल"), "blue": _keys("neela", "neeli", "नीला", "नीली"),
                "green": _keys("hara", "hari", "हरा", "हरी"), "yellow": _keys("peela", "peeli", "पीला", "पीली"),
                "black": _keys("kaala", "kaali", "काला", "काली"), "white": _keys("safed", "सफेद", "सफ़ेद")}
FAR_ROMAN = _keys("door", "dur", "duur")       # दूर; "door" can also be the English word, see _far()
FAR = FAR_ROMAN | _keys("duri", "doori", "दूर", "दूरी")
SIDES = {"on my left": _keys("left", "baayin", "baayi", "baayen", "baaye", "bayen", "बाईं", "बाएँ", "बाएं", "बायीं", "बाई",
                             "बाये", "बायें", "लेफ्ट"),
         "on my right": _keys("right", "daayin", "daayi", "daayen", "daaye", "dayen", "दाईं", "दाएँ", "दाएं", "दायीं", "दाई",
                              "दाये", "दायें", "राइट"),
         "behind me": _keys("peeche", "piche", "पीछे"),
         "in front of me": _keys("aage", "आगे", "saamne", "samne", "saamane", "सामने")}
SIDE_FILLER = _keys("side", "taraf", "tarf", "or", "साइड", "तरफ", "तरफ़", "ओर")
ANYONE = _keys("koi", "कोई")
PATH = _keys("rasta", "raasta", "रास्ता")
CLEAR = _keys("saaf", "saf", "clear", "khaali", "khali", "साफ", "साफ़", "क्लियर", "खाली")
HAND = _keys("haath", "hath", "हाथ")
DAY = _keys("din", "taareekh", "tareekh", "tarikh", "date", "दिन", "तारीख", "तारीख़", "डेट", "vaar", "वार")
TODAY = _keys("aaj", "आज")
GAS = _keys("gas", "chulha", "गैस", "चूल्हा")
SHUT = _keys("band", "बंद")                    # "gas band hai kya" is a question, "band karo" an order
ON = _keys("chalu", "on", "jal", "चालू", "ऑन", "जल")
SA = _keys("sa", "si", "se", "सा", "सी", "से")          # "kaun sa" = which, "kaun" = who
NOT = _keys("nahi", "nahin", "nai", "mat", "नहीं", "नही", "मत")
GET = _keys("mil", "mila", "mili", "mile", "milta", "मिल", "मिला", "मिली", "मिले", "मिलता")
WANT = _keys("chahiye", "चाहिए", "चाहिये")
CALL = _keys("bulao", "bulaao", "bulaiye", "bula", "बुलाओ", "बुलाइए", "बुला")
CALL_WHO = _keys("kisi", "किसी", "doctor", "डॉक्टर", "ambulance", "एंबुलेंस", "एम्बुलेंस", "police", "पुलिस")
# A fall or an injury that has HAPPENED ("main gir gayi hoon", "mujhe chot lagi hai"): see _hurt()
FALL = _keys("gir", "giri", "gira", "गिर", "गिरी", "गिरा")
DONE = _keys("gaya", "gayi", "gayee", "gai", "gaye", "padi", "pada", "पड़ी", "पड़ा", "गया", "गई", "गयी", "गए", "गये")
INJURY = _keys("chot", "चोट")
GOT_HURT = _keys("lagi", "lag", "laggayi", "लगी", "लग", "aayi", "आई", "आयी")
BLOOD = _keys("khoon", "khun", "खून", "ख़ून")
BLEEDS = _keys("nikal", "beh", "bah", "निकल", "बह")
BREATH = _keys("saans", "sans", "साँस", "सांस")
PAST_WORDS = _keys("kal", "tha", "thi", "the", "कल", "था", "थी", "थे", "pehle", "पहले", "parson", "परसों")
UNSURE = _keys("agar", "jaungi", "jaunga", "jaaungi", "jaaunga", "sakti", "sakta", "अगर", "जाऊंगी", "जाऊँगी",
               "जाऊंगा", "जाऊँगा", "सकती", "सकता")
TIME_WORDS = _keys("time", "samay", "samaya", "baje", "baja", "टाइम", "समय", "बजे", "बजा")
STOP = _keys("ruk", "रुक", "ruko", "roko", "band", "bas", "रुको", "रोको", "बंद", "बस")
QUIET = _keys("chup", "चुप")
READ = _keys("read", "padho", "padh", "padhna", "padhne", "padhiye", "padhke", "padhkar", "likha", "likhi",
              "पढ़कर", "पढ़के", "लिखा", "लिखी", "पढ़ो", "पढ़", "पढ़िए", "पढ़ना", "पढ़ने")
SLOW = _keys("dheere", "dhire", "धीरे")
FAST = _keys("tez", "tej", "jaldi", "तेज़", "तेज", "जल्दी")
WHO = _keys("kaun", "कौन")
CAME = _keys("aaya", "aayi", "aaye", "aya", "aye", "tha", "thi", "the", "आया", "आई", "आए", "आये", "था", "थी", "थे")
AM_I = _keys("hoon", "hun", "hu", "हूँ", "हूं", "हू")
IS = _keys("hai", "hain", "he", "h", "है", "हैं")
# Field test 20 Dec: "English mode" was heard as "English mood" and nothing switched,
# so the usual mishearings of "mode" and of the language names count too.
MODE_WORDS = _keys("mode", "mood", "mod", "moad", "mowed", "modes", "moods", "मोड", "मूड", "मॉड", "मोड़",
                   "bolo", "boliye", "baat", "mein", "me", "में", "बोलो", "बोलिए", "बात")
MODE_LANGS = {
    "hindi": _keys("hindi", "hindee", "hindhi", "indi", "हिंदी", "हिन्दी", "हिंडी"),
    "english": _keys("english", "inglish", "englis", "anglish", "angrezi", "angreji",
                     "इंग्लिश", "इंगलिश", "इंग्लिस", "अंग्रेज़ी", "अंग्रेजी"),
    "hinglish": _keys("hinglish", "हिंग्लिश"),
}
# Home navigation (mapping/navigate.py): "kitchen le chalo", "मुझे मंदिर ले चलो".
GO = _keys("chalo", "chalie", "chaliye", "jao", "jaao", "jaana", "jana", "jaun", "jaaun", "pahunchao",
           "pahuchao", "rasta", "raasta", "चलो", "चलिए", "जाओ", "जाना", "जाऊं", "जाऊँ", "पहुंचाओ",
           "पहुँचाओ", "रास्ता")
ROOM_WORD = _keys("kamra", "kamre", "kamrey", "room", "कमरा", "कमरे")
PARENTS = _keys("mummy", "mumma", "mammi", "papa", "mata", "pita", "maa", "parents", "parent",
                "मम्मी", "पापा", "माता", "पिता", "माँ", "मां")
PLACE_WORDS = {
    "kitchen": _keys("kitchen", "rasoi", "रसोई", "किचन", "रसोईघर"),
    "mandir": _keys("mandir", "मंदिर", "temple", "pooja", "puja", "पूजा"),
    "hall": _keys("hall", "हॉल", "हाल", "baithak", "बैठक"),
    "balcony door": _keys("balcony", "बालकनी"),
    "main gate": _keys("gate", "गेट", "darwaze", "दरवाज़े"),
    "washroom": _keys("bathroom", "washroom", "toilet", "बाथरूम", "वॉशरूम", "वाशरूम", "टॉयलेट", "शौचालय"),
    "stove": _keys("chulha", "chulhe", "gas", "चूल्हा", "चूल्हे", "गैस"),
    "pillar": _keys("pillar", "khamba", "खंभा", "खम्भा"),
}
# Money and medicines (ocr/money.py, ocr/medicine.py): "yeh kitne ka note hai?",
# "इस दवाई की एक्सपायरी कब है?", "yeh kaun si dawai hai?"
MONEY_WORDS = _keys("note", "noat", "nott", "notu", "नोट", "rupaye", "rupaiye", "rupay", "rupaye", "rupee",
                    "rupees", "rupya", "rupaya", "rupiya", "रुपये", "रुपए", "रुपया", "रूपये", "रूपए", "रुपय",
                    "paisa", "paise", "pese", "paise", "पैसे", "पैसा", "currency", "करेंसी")
EXPIRY_WORDS = _keys("expiry", "expire", "expired", "expiri", "expairy", "expiration", "एक्सपायरी",
                     "एक्सपायर", "एक्सपाइरी", "एक्सपायरि", "एक्सपायर्ड")
WHICH = _keys("kaunsa", "kaunsi", "kaunse", "konsa", "konsi", "kaun", "kon", "कौनसा", "कौनसी", "कौन")
AGAIN = _keys("dobara", "dubara", "phir", "fir", "दोबारा", "फिर")
NEXT = _keys("agla", "agle", "aage", "आगे", "अगला", "अगले", "pahunch", "pahuch", "पहुंच", "पहुँच")


def _place_fuzzy(toks):
    """Misheard Devanagari place words: Whisper wrote 'किषन' for 'किचन' (kitchen)."""
    for t in toks:
        if not has_devanagari(t) or len(t) < 3 or t in _ALL_KNOWN:
            continue                  # 'कहाँ', 'मेरा' ... are words we already know
        heard = _sound_key(transliterate(t))
        if len(heard) < 4:
            continue
        for place, words in PLACE_WORDS.items():
            for w in words:
                key = _sound_key(transliterate(w) if has_devanagari(w) else w)
                if len(key) >= 4 and heard[0] == key[0] \
                        and difflib.SequenceMatcher(None, heard, key).ratio() >= 0.7:
                    return place
    return None


def _place(toks, fuzzy=True):
    """English plan place for Hindi words ('मेरा कमरा' -> 'my room'), or None."""
    has_my = any(t in MY for t in toks)
    if any(t in ROOM_WORD for t in toks):
        if any(t in PARENTS for t in toks):
            return "parents' room"
        if any(t in PLACE_WORDS["kitchen"] for t in toks):
            return "kitchen"
        return "my room" if has_my else None
    for place, words in PLACE_WORDS.items():
        if any(t in words for t in toks):
            if place == "washroom" and any(t in PARENTS for t in toks):
                return "parents' washroom"
            if place == "washroom" and has_my:
                return "my washroom"
            return place
    return _place_fuzzy(toks) if fuzzy else None


# Words that carry grammar but no meaning for a command.
FILLER = _keys("hai", "hain", "he", "h", "ka", "ki", "ke", "ko", "se", "me", "mein", "main", "mai", "par",
               "pe", "ne", "tha", "thi", "the", "raha", "rahi", "rahe", "karo", "kar", "kariye", "kijiye",
               "karna", "karen", "do", "de", "dena", "dijiye", "chahiye", "please", "plz", "ji", "aap", "tum",
               "abhi", "sense", "hey", "ok", "okay", "na", "toh", "to", "bhi", "ek", "vala", "vali", "rakhna",
               "rakho", "rakhiye", "lo", "kuch", "mujhe", "muje", "hamein", "is", "us", "sakte", "sakti", "ho",
               "है", "हैं", "का", "की", "के", "को", "से", "में", "मैं", "पर", "पे", "ने", "रहा", "रही", "रहे",
               "करो", "कर", "करिए", "कीजिए", "करना", "दो", "दे", "देना", "दीजिए", "चाहिए", "जी", "आप", "तुम",
               "अभी", "भी", "एक", "वाला", "वाली", "रखना", "रखो", "रखिए", "लो", "कुछ", "मुझे", "हमें", "हो",
               "सकते", "सकती")
# Roman words that only appear in Hindi/Hinglish speech. One is enough to treat
# a Roman transcript as Hinglish. Kept free of English words ("me", "to",
# "the", "is", "ho"...) so English sentences can never trigger the rewrite.
HINGLISH_MARKERS = (_keys("kahan", "kahaan", "kaha", "kidhar", "hai", "hain", "mera", "meri", "mere", "mujhe", "kya",
                          "kyaa", "dhundo", "dhoondo", "dhundho", "batao", "bataiye", "madad", "chahiye",
                          "karo", "kitne", "kitni", "badla", "yaad", "kaisa", "kaisi", "dikh", "bolo",
                          "ruko", "bachao", "yeh", "apna", "apni", "kaun", "hoon", "padho", "dheere", "khojo",
                          "rakhna", "kijiye", "chabi", "kursi", "darwaza", "botal", "bistar", "joote",
                          "chashma", "mez", "seedhi", "chalo", "jao", "pahunchao", "rasoi", "kamra", "kamre",
                          "dobara", "agla", "hila", "hili", "khiska", "khiski", "hataya", "subah", "raat",
                          "chup", "raho", "saamne", "samne", "baje", "samay", "kitna",
                          "rupaye", "rupaiye", "kaunsa", "kaunsi", "konsa", "konsi", "dawai",
                          "nahi", "nahin", "padhkar", "sunao", "likha", "peeche", "kisi", "bulao", "gayi", "gaya",
                          "chot", "lagi", "khoon", "saans", "haath", "dhoond", "padi", "khatra", "khatre",
                          "khatarnak", "bachaiye", "aapatkaal", "aapatkal"))
# ('hai' is safe as a marker: Whisper writes the English greeting as "Hi".)

_ALL_KNOWN = (set(OBJECT_KEYS) | PEOPLE_WORDS | MY | WHERE | FIND | HELP | SOS_ALWAYS | WHAT | THIS | HOW_MANY
              | CHANGED | MOVED | set().union(*(w for w, _, _ in SINCE_WORDS)) | TELL | REMEMBER | DESCRIBE | SEE | AROUND | STOP | QUIET | READ | SLOW | FAST | WHO
              | CAME | AM_I | IS | FILLER | TIME_WORDS | set().union(*QUALIFIERS.values())
              | GO | ROOM_WORD | PARENTS | AGAIN | NEXT | set().union(*PLACE_WORDS.values())
              | MONEY_WORDS | EXPIRY_WORDS | WHICH | COLOUR | set().union(*COLOUR_NAMES.values()) | FAR
              | set().union(*SIDES.values()) | SIDE_FILLER | ANYONE | PATH | CLEAR | HAND | DAY | TODAY | GAS | SHUT
              | ON | SA | NOT | GET | WANT | CALL | CALL_WHO | FALL | DONE | INJURY | GOT_HURT | BLOOD | BLEEDS
              | BREATH | PAST_WORDS | UNSURE | DANGER | SAVE | SAVE_ME | WE
              | _keys("rakh", "rakha", "rakhi", "diya", "di", "maine", "sunao", "suna", "cheez", "chij", "yahan", "wahan",
                      "hua", "रख", "रखा", "रखी", "दिया", "दी", "मैंने", "सुनाओ", "सुना", "चीज़", "यहाँ", "वहाँ", "हुआ",
                      "phir", "bolo", "बोलो", "neeche", "niche", "नीचे", "kis", "किस", "ja", "jaa", "जा", "chal", "चल"))

# Short phrases Whisper invents on silence in Hindi (like "thank you" in English).
HINDI_JUNK = {_key(w) for w in ("धन्यवाद", "शुक्रिया", "सब्सक्राइब", "dhanyavaad", "dhanyavad", "shukriya")}


def is_junk(text):
    """True for a transcript that is only a hallucination: Hindi 'thank you' on
    silence, or one word repeated over and over ('यह पर पर पर पर ...')."""
    toks = [_key(t) for t in tokens(text)]
    if not toks:
        return False
    if all(t in HINDI_JUNK for t in toks):
        return True
    run, longest, word = 1, 1, toks[0]
    for a, b in zip(toks, toks[1:]):
        run = run + 1 if a == b else 1
        if run > longest:
            longest, word = run, b
    # "help help help help" / "bachao bachao ..." is a real emergency, never junk
    return longest >= 4 and word not in HELP | SOS_ALWAYS


# ----------------------------------------------------------------------
# Detection
# ----------------------------------------------------------------------
def detect_language(text):
    if has_devanagari(text):
        return LANG_HI
    if any(_key(t) in HINGLISH_MARKERS for t in tokens(text)):
        return LANG_HINGLISH
    return LANG_EN


def detect_mode_switch(text):
    """'hindi mode' / 'switch to english mode' / 'हिंदी में बोलो' -> 'hindi' / 'english' / ...

    Needs a language word AND a mode word, and a short sentence, so
    "read the english book" or "where is my hindi book" never switch."""
    toks = [_key(t) for t in tokens(text)]
    if not toks or len(toks) > 6:
        return None
    if not any(t in MODE_WORDS for t in toks) and "speak in" not in (text or "").lower() \
            and "talk in" not in (text or "").lower():
        return None
    found = [lang for lang, words in MODE_LANGS.items() if any(t in words for t in toks)]
    return found[0] if len(found) == 1 else None


# ----------------------------------------------------------------------
# Rewriting
# ----------------------------------------------------------------------
def _object(toks):
    """('my bottle' style English words, has_my) for the first object word, else (None, has_my)."""
    has_my = any(t in MY for t in toks)
    for i, t in enumerate(toks):
        if t in OBJECT_KEYS:
            word = OBJECT_KEYS[t]
            # "paani ki botal" / "dawai ki botal": qualifier 1-2 words before the object
            for q, keys in QUALIFIERS.items():
                if any(p in keys for p in toks[max(0, i - 2):i]):
                    word = f"{q} {word}"
            return word, has_my
    for q, keys in QUALIFIERS.items():   # "meri dawai kahan hai"
        if any(t in keys for t in toks):
            return "medicine" if q == "medicine" else "water bottle", has_my   # "paani kahan hai"
    return None, has_my


# ----------------------------------------------------------------------
# Names written in Devanagari ("शनेहा कहा है?" -> Sneha)
# ----------------------------------------------------------------------
_CONSONANTS = dict(zip("कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसह",
                       ["k", "kh", "g", "gh", "n", "ch", "chh", "j", "jh", "n", "t", "th", "d", "dh", "n",
                        "t", "th", "d", "dh", "n", "p", "ph", "b", "bh", "m", "y", "r", "l", "v", "sh", "sh",
                        "s", "h"]))
_VOWELS = dict(zip("अआइईउऊऋएऐओऔ", ["a", "aa", "i", "ee", "u", "oo", "ri", "e", "ai", "o", "au"]))
_MATRAS = dict(zip("ािीुूृेैोौ", ["aa", "i", "ee", "u", "oo", "ri", "e", "ai", "o", "au"]))


def transliterate(word):
    """Rough Devanagari -> Roman spelling, only for matching names ('शनेहा' -> 'shaneha')."""
    w = unicodedata.normalize("NFC", unicodedata.normalize("NFD", word).replace("\u093c", ""))
    out = []
    for i, ch in enumerate(w):
        nxt = w[i + 1] if i + 1 < len(w) else ""
        if ch in _CONSONANTS:
            out.append(_CONSONANTS[ch])
            if nxt not in _MATRAS and nxt != "\u094d" and nxt:   # inherent 'a', not at the end
                out.append("a")
        elif ch in _VOWELS:
            out.append(_VOWELS[ch])
        elif ch in _MATRAS:
            out.append(_MATRAS[ch])
        elif ch in "\u0902\u0901":
            out.append("n")
        elif ch.isascii() and ch.isalpha():
            out.append(ch.lower())
    return "".join(out)


def _sound_key(roman):
    """Spelling key for comparing a transliteration with a name: 'shaneha' ~ 'sneha'."""
    k = _key(roman).replace("sh", "s").replace("v", "w")
    return k


def match_name(word, known_names):
    """A Devanagari (or misspelt Roman) word -> the known name it sounds like, or None.

    Only names SENSE already knows can match, so a guess can never create a new name."""
    import difflib
    roman = transliterate(word) if has_devanagari(word) else word.lower()
    if not roman or not known_names:
        return None
    target = _sound_key(roman)
    variants = {target, target.replace("a", "", 1) if len(target) > 4 else target}
    best, best_score = None, 0.0
    for name in known_names:
        for part in str(name).lower().split():
            if part in ("my", "the"):
                continue
            pk = _sound_key(part)
            score = max(difflib.SequenceMatcher(None, v, pk).ratio() for v in variants)
            if score > best_score:
                best, best_score = str(name).lower(), score
    return best if best_score >= 0.75 else None


def _unknown_word(raw_tokens, known_names=None):
    """A single word SENSE has no Hindi meaning for (likely a name: 'Sneha'), else None.

    Roman words are returned as heard (the English matcher fuzzy-matches them, as
    for English). Devanagari words are returned only when they sound like a name
    SENSE already knows: 'शनेहा' -> 'sneha'."""
    left = [t for t in raw_tokens if _key(t) not in _ALL_KNOWN]
    if len(left) != 1 or len(left[0]) < 2:
        return None
    word = left[0]
    if has_devanagari(word):
        return match_name(word, known_names)
    if word.isascii() and word.isalpha():
        return word.lower()
    return None


# Words a near spelling may never become: a mishearing must not send a real alert, and must
# not turn a question into "stop" or "be quiet".
_NEVER_GUESSED = (HELP | SOS_ALWAYS | DANGER | SAVE | SAVE_ME | WE | FALL | INJURY | GOT_HURT | BLOOD | BLEEDS | BREATH | CALL | CALL_WHO | STOP
                  | QUIET | NOT)
_NEAR = {}
for _w in sorted(w for w in _ALL_KNOWN if has_devanagari(w) and len(w) >= 3):
    _NEAR.setdefault(_sound_key(transliterate(_w)), _w)
NEAR_RATIO = 0.8


def _respell(raw_tokens, known_names=None):
    """Whisper is often one letter off in Hindi ('मुबाइल' for 'मोबाइल', 'कुर्सिया', 'एक्सपारी').
    An unknown Devanagari word becomes the known word that sounds nearly the same.
    A name SENSE knows is left alone, and see _NEVER_GUESSED."""
    out = []
    for t in raw_tokens:
        k = _key(t)
        if has_devanagari(t) and len(k) >= 3 and k not in _ALL_KNOWN and not match_name(t, known_names) \
                and _place_fuzzy([k]) is None:
            near = difflib.get_close_matches(_sound_key(transliterate(t)), list(_NEAR), n=1, cutoff=NEAR_RATIO)
            if near and _NEAR[near[0]] not in _NEVER_GUESSED:
                t = _NEAR[near[0]]
        out.append(t)
    return out


def _in_danger(toks, obj):
    """'main khatre mein hoon', 'meri jaan khatre mein hai', 'mujhe bacha lo': the speaker, now."""
    has = lambda words: any(t in words for t in toks)   # noqa: E731
    if obj or has(NOT) or has(PAST_WORDS) or has(UNSURE):
        return False
    return (has(IN_DANGER) and has(WE)) or (
        (has(WE) or len(toks) == 2) and any(a in SAVE and b in SAVE_ME for a, b in zip(toks, toks[1:])))


def _hurt(toks, obj):
    """'main gir gayi hoon' / 'mujhe chot lagi hai' / 'khoon nikal raha hai' / 'saans nahi aa rahi'.

    An SOS sends a real message, so only something that has just happened to a person counts:
    not 'phone gir gaya', 'main nahi giri', 'kal main gir gayi thi' or 'main gir jaungi'."""
    has = lambda words: any(t in words for t in toks)   # noqa: E731
    if has(PAST_WORDS) or has(UNSURE) or len(toks) > 9:
        return False
    if has(BREATH) and has(NOT):
        return True
    if has(NOT):
        return False
    if has(FALL) and has(DONE) and obj is None and not has(MY) and not has(WHAT):
        # only "I" or nobody named: "chamach gir gaya" is a spoon
        return all(t in _FALL_WORDS for t in toks)
    if has(INJURY) and has(GOT_HURT) and not has(WHAT):
        return True
    return has(BLOOD) and has(BLEEDS)


_FALL_WORDS = FALL | DONE | AM_I | IS | HELP | _keys("main", "mai", "mein", "me", "मैं", "में", "sense", "are", "arey", "अरे",
                                                    "neeche", "niche", "नीचे", "please", "abhi", "अभी")


def _far(toks):
    """(is 'how far' asked, tokens without the word for far). Roman 'door' is दूर in
    'kursi kitni door hai' and a door in 'kitne door hain'."""
    if not any(t in HOW_MANY for t in toks):
        return False, toks
    at = [i for i, t in enumerate(toks) if t in FAR]
    if not at:
        return False, toks
    rest = toks[:at[-1]] + toks[at[-1] + 1:]
    if toks[at[-1]] == _key("door") and _object(rest)[0] is None \
            and all(t in HOW_MANY | FILLER | IS | _HERE for t in rest):
        return False, toks
    return True, rest


_HERE = _keys("yahan", "wahan", "यहाँ", "वहाँ")


def _everyday(toks, obj, the, name):
    """Colour, distance, sides, day, gas: questions SENSE answers in English. None = not one of them."""
    has = lambda words: any(t in words for t in toks)   # noqa: E731
    far, rest = _far(toks)
    if far:
        thing = _object(rest)[0]
        if thing:
            return f"how far is {the} {thing}"
        return f"how far is {name}" if name else ""
    if has(COLOUR) and not has(WHERE) and not has(FIND):
        return f"what colour is {the} {obj}" if obj else "what colour is this"
    for colour, words in COLOUR_NAMES.items():
        if has(words) and has(WHAT) and not has(WHERE) and not has(FIND):
            return f"is {the} {obj} {colour}" if obj else f"is this {colour}"
    if has(DAY) and has(TODAY) and (has(WHAT) or has(WHICH) or has(TELL)):
        return "what day is it"
    if (has(PATH) and has(CLEAR)) or (has(AHEAD) and has(_GO_ON) and has(UNSURE)):    # "aage ja sakti hoon?"
        return "is the path clear"
    if has(HAND) and has(WHAT):
        return "what am i holding"
    if has(GAS) and (has(SHUT) or has(ON)):
        return "is the gas on" if has(IS) and not has(_ORDER) and not has(WHERE) else ""
    if obj and has(_KIS) and has(SIDE_FILLER):
        return f"where is {the} {obj}"            # "darwaza kis taraf hai"
    if has(ROOM_WORD) and (has(WHICH) or (has(_KIS) and has(AM_I))):
        return "where am i"
    if has(WHO) and not has(CAME) and not any(a in WHO and b in SA for a, b in zip(toks, toks[1:])):
        for side in ("on my left", "on my right", "behind me"):
            if has(SIDES[side]):
                return f"is there anyone {side}"
    if has(ANYONE) and not has(WHERE) and not has(NOT) and not has(CAME) and not has(CHANGED | MOVED) and not obj:
        for side, words in SIDES.items():
            if has(words):
                return f"is there anyone {side}"
        if has(IS) and all(t in _ALL_KNOWN for t in toks):
            return "how many people"
    if has(WHAT) and not has(WHERE) and not has(CHANGED | MOVED):
        for side, words in SIDES.items():
            # "mere saamne kya hai" keeps its old, fuller answer (what do you see)
            if has(words) and (obj or not has(AROUND)) and not has(SEE):
                return f"is there a {obj} {side}" if obj else f"what is {side}"
    return None


AHEAD = SIDES["in front of me"]
_GO_ON = _keys("ja", "jaa", "chal", "badh", "जा", "चल", "बढ़")
_KIS = _keys("kis", "किस")
_ORDER = _keys("karo", "kar", "karna", "kardo", "kijiye", "करो", "कर", "करना", "कीजिए")


def _rewrite(raw_tokens, known_names=None):
    """Hindi/Hinglish tokens -> English command, or None when unsure."""
    toks = [_key(t) for t in raw_tokens]
    has = lambda words: any(t in words for t in toks)   # noqa: E731
    obj, has_my = _object(toks)
    the = "my" if has_my else "the"
    name = _unknown_word(raw_tokens, known_names)

    # 1. Emergency first: safety words never wait behind anything else.
    if has(DANGER) and not has(SOS_ALWAYS - DANGER) and (
            has(ANYONE) or has(WHAT) or any(t in DANGER and set(toks[i + 1:i + 3]) & NOT for i, t in enumerate(toks))):
        return "is the path clear"                # "aage koi khatra hai?" asks, it is not a call for help
    if has(SOS_ALWAYS):
        return "i need help"
    if _hurt(toks, obj) or _in_danger(toks, obj) or (has(CALL) and has(CALL_WHO) and not has(NOT) and not has(PAST_WORDS)):
        return "i need help"
    # 1a. Money and medicine labels (before HELP: "note pehchanne mein madad karo" is
    # not an emergency). "mera paisa kahan hai" stays a where-question.
    if has(EXPIRY_WORDS) and not has(FIND) and not has(WHERE):
        return "when does this expire"
    if has(MONEY_WORDS) and not has(WHERE) and not has(FIND) and not has(READ):   # "note padho" = read it
        if has(HOW_MANY) or has(WHICH) or has(WHAT) or has(THIS) or has(TELL) or has(HELP):
            return "how much is this note"
    if any(t in QUALIFIERS["medicine"] for t in toks) and not has(WHERE) and not has(FIND) \
            and not has(REMEMBER) and (has(WHICH) or has(WHAT)) and (has(THIS) or len(toks) <= 4):
        return "what medicine is this"
    if has(HELP):
        if has(READ):
            return "read this"
        if obj and obj not in ("stairs",):
            return f"find {the} {obj}"            # "phone dhundne mein madad karo"
        if has(FIND) or has(WHERE):
            return None                           # "help me find ..." without an object: ask again
        return "i need help"                      # "meri madad karo" / "mujhe madad chahiye"

    # 1b. Home navigation: "kitchen le chalo" / "मैं मंदिर पर हूँ" / "दोबारा" / "आगे"
    # A misheard place word ('किषन' for 'किचन') only when no known name or object fits
    place = _place(toks, fuzzy=name is None and obj is None)
    if has(GO) and place:
        return f"take me to {place}"
    if place and has(AM_I) and not has(WHERE):
        return f"i am at {place}"
    if place and has(WHERE) and not obj and not has(AM_I):
        return f"where is {place}"           # "kitchen kahan hai" -> directions
    if has(AGAIN) and len(toks) <= 3 and not has(WHAT):
        return "repeat"
    if has(NEXT) and len(toks) <= 3 and not has(WHAT) and not obj:
        return "next"

    # 1c. Everyday questions, before the single words below ("gas band hai kya" is not "stop")
    everyday = _everyday(toks, obj, the, name)
    if everyday is not None:
        return everyday or None

    # 2. Stop guidance / be quiet
    if has(QUIET):
        return "be quiet"
    if has(STOP):
        if not has(STOP - SHUT) and (obj or place or any(t not in _ALL_KNOWN for t in toks)):
            return None                           # "darwaza band hai kya": not an order to SENSE
        return "stop looking"

    # 3. Find
    if has(FIND):
        if obj:
            return f"find {the} {obj}"
        if name:
            return f"find {name}"
        return None

    if has(READ):
        return "read this"

    # 4. The time: "kitne baje hain" is not "how many"
    if has(TIME_WORDS) and (has(WHAT) or has(HOW_MANY) or has(TELL)) and not obj:
        return "what time is it"

    # 4b. How many
    if has(HOW_MANY):
        if obj:
            return f"how many {PLURAL.get(obj.split()[-1], obj)}"
        if has(PEOPLE_WORDS) or all(t in _ALL_KNOWN for t in toks):
            return "how many people"
        return None                               # "kitne chamach hain": not a count of people

    # "mera phone kahan hataya?" is still "where is my phone?", not "what changed?"
    if has(CHANGED) or (has(MOVED) and not has(WHERE)):
        for words, also, since in SINCE_WORDS:
            if has(words) and (also is None or has(also)):
                return f"what changed {since}"
        return "what changed"

    if has(WHO) and not any(a in WHO and b in SA for a, b in zip(toks, toks[1:])):   # "kaun sa" = which
        return "who was here" if has(CAME) else "who is here"

    # 5. Teach: "ye meri botal hai" / "mera phone yaad rakhna" / "ye Sneha hai"
    if has(THIS) and not has(WHAT) and not has(WHERE) and not has(DESCRIBE) and has(IS):
        if obj and has_my:
            return f"this is my {obj}"
        if name and not obj:
            return f"this is {name}"
    if has(REMEMBER):
        if obj and has_my:
            return f"this is my {obj}"
        return None

    # "phone nahi mil raha" / "mujhe paani chahiye"
    if has(GET) and has(NOT) and not has(CHANGED):
        if obj or name:
            return f"where is {the} {obj}" if obj else f"where is {name}"
        return None
    if has(WANT) and obj:
        return f"find {the} {obj}"

    # 6. Where
    if has(WHERE):
        if has(AM_I):
            return "where am i"
        if obj:
            return f"where is {the} {obj}"
        if name:
            return f"where is {name}"
        return None

    # 7. Describe / what is this / what do you see
    if has(DESCRIBE) and (has(THIS) or has(TELL)):
        return "describe this"
    if has(WHAT) and has(THIS):
        return "what is this"
    if (has(WHAT) or has(TELL)) and (has(SEE) or has(AROUND)):
        return "what do you see"
    if has(SLOW):
        return "speak slower"
    if has(FAST):
        return "speak faster"

    # 8. "mera phone batao" = where is my phone
    if has(TELL) and obj:
        return f"where is {the} {obj}"
    return None


def normalise(text, known_names=None):
    """Main entry point. Never raises; on any error the text passes through unchanged.

    known_names: people and items SENSE knows (lower case), used only to read names
    written in Devanagari."""
    original = text if isinstance(text, str) else ""
    try:
        mode = detect_mode_switch(original)
        if mode:
            return Result(f"{mode} mode", MODE, detect_language(original), mode)
        language = detect_language(original)
        if language == LANG_EN:
            return Result(original, PASSTHROUGH, LANG_EN)
        english = _rewrite(_respell(tokens(original), known_names), known_names)
        if english is None and "?" in original:
            # a short question that names only a place ("किषन, काब है?" = kitchen kahan hai,
            # with 'kahan' misheard): ask for directions rather than give up
            toks = [_key(t) for t in tokens(original)]
            place = _place(toks)
            if place and len(toks) <= 4 and _object(toks)[0] is None:
                english = f"where is {place}"
        if english is None:
            return Result(original, AMBIGUOUS, language)
        return Result(english, TRANSLATED, language)
    except Exception:   # noqa: BLE001  (multilingual failure must never block a command)
        return Result(original, PASSTHROUGH, LANG_EN)
