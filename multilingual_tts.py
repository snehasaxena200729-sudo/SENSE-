"""
multilingual_tts.py - Speaking SENSE's replies in Hindi or Hinglish (offline)

SENSE builds every sentence in English (answers.py, notifier.py, door_distance.py,
...). This module does NOT replace that, and it does not replace the existing
`say` speech. It only decides, just before `say` starts, whether a sentence can
be said in the user's language:

    english  -> exactly the old command:  say -r <rate> <English text>
    hindi    -> say -v Lekha -r <rate> <Devanagari text>   (when Lekha is installed)
    hinglish -> say -v Lekha -r <rate> <Devanagari text, everyday English words kept>

Safety rules (the most important part of this file)
  * Translation is a table lookup plus a few regular expressions: pure Python,
    in memory, well under a millisecond. Nothing waits for a network, a model
    or a file, so a hazard warning is never delayed by the language setting.
  * A sentence is translated only when EVERY part of it is known (object,
    direction, distance...). Anything else is spoken in English, unchanged, so
    a warning is never dropped, shortened or guessed.
  * If the Hindi voice is missing, not yet confirmed, or anything here raises,
    the English text is spoken with the English voice (say_command never raises).
  * The voice list (`say -v ?`) is read by a background PROCESS (not a thread)
    and polled without blocking; until it has answered, English is used.

Priority, cooldowns, duplicate suppression and "no talking over" all stay in
notifier.py and speak(); this module only changes the words and the voice.
"""

import os
import re
import subprocess
import tempfile

import platform_audio

HINDI, HINGLISH, ENGLISH = "hindi", "hinglish", "english"

HINDI_VOICE = os.environ.get("SENSE_HINDI_VOICE", "Lekha")



# ----------------------------------------------------------------------
# Installed voices: `say -v ?`, read without blocking the camera loop
# ----------------------------------------------------------------------
# Names are padded to a column, but a long name such as 'Lekha (Hindi (India))'
# leaves only ONE space before the locale, so accept any run of spaces.
_VOICE_LINE = re.compile(r"^(?P<name>\S.*?)\s+(?P<locale>[a-z]{2,3}[_-][A-Za-z0-9]+)(?:\s+#|\s*$)")


def parse_voice_list(output, platform="darwin"):
    """Parse voice list output -> {voice name: locale}."""
    return platform_audio.parse_voices(output, platform=platform)


class VoiceCatalog:
    """Knows which TTS voices exist. start() launches the platform voice list
    as a short background process; lookup() polls it and never waits."""

    def __init__(self, popen=subprocess.Popen, platform=None):
        self._popen = popen
        self._platform = platform
        self._proc = None
        self._out = None
        self.voices = None          # None = not known yet; {} = none found / unavailable
        self.error = None

    def start(self):
        if self._proc is not None or self.voices is not None:
            return
        try:
            # a temporary file, not a pipe: a full pipe could stall forever
            # binary: a voice sample in an odd encoding must not make the whole list unreadable
            self._out = tempfile.TemporaryFile(mode="w+b")
            self._proc = self._popen(platform_audio.voice_list_command(self._platform),
                                     stdout=self._out, stderr=subprocess.DEVNULL)
        except Exception as e:      # noqa: BLE001
            self.voices, self.error = {}, str(e)
            if self._out is not None:
                self._out.close()

    def ready(self):
        if self.voices is not None:
            return True
        if self._proc is None:
            self.start()
            if self._proc is None:
                return self.voices is not None
        if self._proc.poll() is None:
            return False            # still running: do not wait
        try:
            self._out.seek(0)
            out = self._out.read().decode("utf-8", errors="replace")
            self._out.close()
        except Exception:           # noqa: BLE001
            out = ""
        self.voices = parse_voice_list(out, platform=self._platform)
        return True

    def find(self, wanted):
        """Exact installed name for 'Lekha' ('Lekha' or 'Lekha (Enhanced)'), or None.
        Returns None while the list is still being read."""
        if not wanted or not self.ready():
            return None
        w = wanted.lower()
        # the better-sounding downloads first: 'Lekha (Premium)', 'Lekha (Enhanced)', then 'Lekha'
        for suffix in (" (premium)", " (enhanced)", ""):
            for n in self.voices:
                if n.lower() == w + suffix:
                    return n
        for n in sorted(self.voices, key=len):
            if n.lower().startswith(w + " ("):
                return n
        return None

    def find_hindi(self, wanted=HINDI_VOICE):
        """Find a Hindi voice: preferred on macOS, or any installed hi-* voice on Windows."""
        if not self.ready():
            return None
        return platform_audio.find_hindi_voice(self.voices, preferred=wanted, platform=self._platform)


catalog = VoiceCatalog()


# ----------------------------------------------------------------------
# Vocabulary: English word -> (Hindi, Hinglish, gender)
# gender: m / f (singular), mp / fp (plural) - for है/हैं and देखा/देखी/देखे
# ----------------------------------------------------------------------
NOUNS = {
    "phone": ("फोन", "phone", "m"), "bottle": ("बोतल", "botal", "f"),
    "water bottle": ("पानी की बोतल", "paani ki botal", "f"),
    "medicine bottle": ("दवाई की बोतल", "dawai ki botal", "f"), "medicine": ("दवाई", "dawai", "f"),
    "keys": ("चाबी", "chabi", "f"), "key": ("चाबी", "chabi", "f"),
    "chair": ("कुर्सी", "kursi", "f"), "table": ("मेज़", "table", "f"),
    "door": ("दरवाज़ा", "darwaza", "m"), "bag": ("बैग", "bag", "m"), "bed": ("बिस्तर", "bistar", "m"),
    "shoes": ("जूते", "joote", "mp"), "glasses": ("चश्मा", "chashma", "m"), "cup": ("कप", "cup", "m"),
    "book": ("किताब", "kitaab", "f"), "laptop": ("लैपटॉप", "laptop", "m"), "remote": ("रिमोट", "remote", "m"),
    "mouse": ("माउस", "mouse", "m"), "stairs": ("सीढ़ियाँ", "seedhiyan", "fp"),
    "couch": ("सोफ़ा", "sofa", "m"), "plant": ("पौधा", "paudha", "m"), "tv": ("टीवी", "TV", "m"),
    "dog": ("कुत्ता", "kutta", "m"), "cat": ("बिल्ली", "billi", "f"), "suitcase": ("सूटकेस", "suitcase", "m"),
    "bench": ("बेंच", "bench", "f"), "bicycle": ("साइकिल", "cycle", "f"), "person": ("व्यक्ति", "vyakti", "m"),
    "door handle": ("दरवाज़े का हैंडल", "darwaze ka handle", "m"), "obstacle": ("बाधा", "rukawat", "f"),
}
# oblique Hindi forms (before का / के पास): दरवाज़ा -> दरवाज़े
OBLIQUE_HI = {"दरवाज़ा": "दरवाज़े", "चश्मा": "चश्मे", "पौधा": "पौधे", "सोफ़ा": "सोफ़े", "कुत्ता": "कुत्ते"}
OBLIQUE_HINGLISH = {"darwaza": "darwaze", "chashma": "chashme", "paudha": "paudhe", "kutta": "kutte"}
ROOMS = {"kitchen": ("रसोई", "kitchen"), "bedroom": ("बेडरूम", "bedroom"),
         "living room": ("लिविंग रूम", "living room"), "bathroom": ("बाथरूम", "bathroom"),
         "hall": ("हॉल", "hall"), "dining room": ("डाइनिंग रूम", "dining room"), "your room": ("आपका कमरा", "aapka kamra")}

DIRS = {
    "in front of you": ("आपके सामने", "aapke saamne"),
    "on your left": ("आपकी बाईं ओर", "aapki baayin taraf"),
    "on your right": ("आपकी दाईं ओर", "aapki daayin taraf"),
    "behind you": ("आपके पीछे", "aapke peeche"),
    "ahead": ("आगे", "aage"),
    "ahead on your left": ("आगे, आपकी बाईं ओर", "aage, aapki baayin taraf"),
    "ahead on your right": ("आगे, आपकी दाईं ओर", "aage, aapki daayin taraf"),
    "to your left": ("आपकी बाईं ओर", "aapki baayin taraf"),
    "to your right": ("आपकी दाईं ओर", "aapki daayin taraf"),
}
_DIR_RE = "|".join(sorted((re.escape(d) for d in DIRS), key=len, reverse=True))

# Hinglish never writes "door" for दूर (far): an English voice would say the word
# "door", which is dangerous next to real door warnings. It uses "doori par".

# Whole sentences (lower case, no final full stop) -> (Hindi, Hinglish)
FIXED = {
    # money and medicine labels (ocr/money.py, ocr/medicine.py)
    "checking the note": ("मैं नोट देख रही हूँ", "Main note dekh rahi hoon"),
    "hold it flat and steady in front of the camera": ("इसे कैमरे के सामने सीधा और स्थिर पकड़िए",
                                                       "Ise camera ke saamne seedha aur sthir pakadiye"),
    "hold up one note at a time": ("एक बार में एक ही नोट दिखाइए", "Ek baar mein ek hi note dikhaiye"),
    "i can't see a rupee note": ("मुझे कोई रुपये का नोट नहीं दिख रहा", "Mujhe koi rupaye ka note nahin dikh raha"),
    "i can see a note, but i can't read the amount": ("मुझे नोट दिख रहा है, लेकिन मैं रकम नहीं पढ़ पा रही",
                                                       "Mujhe note dikh raha hai, lekin main amount nahin padh pa rahi"),
    "hold the note flat, about 30 centimetres from the camera, in good light, with the big number facing it": (
        "नोट को कैमरे से लगभग 30 सेंटीमीटर दूर, अच्छी रोशनी में सीधा पकड़िए, बड़ा नंबर कैमरे की तरफ़ रखिए",
        "Note ko camera se lagbhag 30 centimetre door, achhi roshni mein seedha pakadiye, bada number camera ki taraf rakhiye"),
    "looking for the expiry date": ("मैं एक्सपायरी की तारीख ढूँढ रही हूँ", "Main expiry ki tareekh dhoondh rahi hoon"),
    "hold it steady, printed side to the camera": ("इसे स्थिर पकड़िए, छपी हुई तरफ़ कैमरे की ओर",
                                                   "Ise sthir pakadiye, chhapi hui taraf camera ki or"),
    "careful, this medicine has expired": ("सावधान, यह दवाई एक्सपायर हो चुकी है", "Savdhaan, yeh dawai expire ho chuki hai"),
    # routine reminders (reminders/)
    "okay": ("ठीक है", "Theek hai"),
    "say done when you have": ("हो जाए तो 'हो गया' कहिए", "Ho jaaye to 'ho gaya' kahiye"),
    "say done to dismiss it, or snooze for 10 minutes": ("हो जाए तो 'हो गया' कहिए, या 10 मिनट के लिए 'बाद में' कहिए",
                                                         "Ho jaaye to 'ho gaya' kahiye, ya 10 minute ke liye 'baad mein' kahiye"),
    "say done, or snooze": ("'हो गया' या 'बाद में' कहिए", "'Ho gaya' ya 'baad mein' kahiye"),
    "you have no reminders": ("आपका कोई रिमाइंडर नहीं है", "Aapka koi reminder nahin hai"),
    "say: what are my reminders": ("सुनने के लिए कहिए: मेरे रिमाइंडर", "Sunne ke liye kahiye: mere reminders"),
    "okay, i cancelled your reminder": ("ठीक है, मैंने आपका रिमाइंडर रद्द कर दिया", "Theek hai, maine aapka reminder cancel kar diya"),
    # safety (spec, section 5)
    "obstacle ahead": ("आगे बाधा है", "Aage rukawat hai"),
    "person detected": ("सामने एक व्यक्ति है", "Saamne ek vyakti hai"),
    "stop": ("रुकिए", "Rukiye"),
    "something is right in front of you": ("ठीक आपके सामने कुछ है", "Theek aapke saamne kuch hai"),
    # gas_watch.py
    "careful, the gas is still on": ("सावधान, गैस अभी भी चालू है", "Savdhaan, gas abhi bhi chalu hai"),
    "careful, a gas knob is still on": ("सावधान, गैस का एक नॉब अभी भी चालू है", "Savdhaan, gas ka ek knob abhi bhi chalu hai"),
    "good, the gas is off now": ("अच्छा, अब गैस बंद है", "Achha, ab gas band hai"),
    "no, the gas is off": ("नहीं, गैस बंद है", "Nahin, gas band hai"),
    # emergency (sos/trigger.py)
    "emergency alert triggered": ("आपातकालीन अलर्ट चालू हो गया है", "Emergency alert chalu ho gaya hai"),
    "sending an alert to your guardian now": ("आपके अभिभावक को अभी अलर्ट भेजा जा रहा है",
                                              "Aapke guardian ko abhi alert bheja ja raha hai"),
    "your emergency alert is already active, and your guardian has been told": (
        "आपका आपातकालीन अलर्ट पहले से चालू है, और आपके अभिभावक को बता दिया गया है",
        "Aapka emergency alert pehle se chalu hai, aur aapke guardian ko bata diya gaya hai"),
    "your emergency alert is already active": ("आपका आपातकालीन अलर्ट पहले से चालू है",
                                               "Aapka emergency alert pehle se chalu hai"),
    "i'm trying to reach your guardian again": ("मैं आपके अभिभावक से फिर से संपर्क करने की कोशिश कर रही हूँ",
                                                "Main aapke guardian se phir se contact karne ki koshish kar rahi hoon"),
    "emergency alert triggered, but no guardian contact is set up yet, so i could not send a message": (
        "आपातकालीन अलर्ट चालू हो गया है, लेकिन अभिभावक का संपर्क अभी सेट नहीं है, इसलिए मैं संदेश नहीं भेज पाई",
        "Emergency alert chalu ho gaya hai, lekin guardian ka contact abhi set nahin hai, isliye main message nahin bhej paayi"),
    "the alert is showing on the dashboard": ("अलर्ट डैशबोर्ड पर दिख रहा है", "Alert dashboard par dikh raha hai"),
    "if you can, call someone for help": ("हो सके तो किसी को मदद के लिए फ़ोन कीजिए",
                                          "Ho sake to kisi ko madad ke liye phone kijiye"),
    "emergency alert triggered, but i could not send it": ("आपातकालीन अलर्ट चालू हो गया है, लेकिन मैं उसे भेज नहीं पाई",
                                                           "Emergency alert chalu ho gaya hai, lekin main use bhej nahin paayi"),
    "your guardian has been alerted": ("आपके अभिभावक को सूचना दे दी गई है", "Aapke guardian ko alert kar diya gaya hai"),
    "i could not send the emergency message": ("मैं आपातकालीन संदेश नहीं भेज पाई", "Main emergency message nahin bhej paayi"),
    "check the internet connection": ("इंटरनेट कनेक्शन जाँचिए", "Internet connection check kijiye"),
    # listening
    "i didn't hear anything": ("मुझे कुछ सुनाई नहीं दिया", "Mujhe kuch sunaai nahin diya"),
    "i didn't hear a question": ("मुझे कोई सवाल सुनाई नहीं दिया", "Mujhe koi sawaal sunaai nahin diya"),
    "press space and speak after the beep": ("स्पेस दबाइए और बीप के बाद बोलिए", "Space dabaiye aur beep ke baad boliye"),
    "sorry, i had trouble hearing that": ("माफ़ कीजिए, मैं ठीक से सुन नहीं पाई", "Maaf kijiye, main theek se sun nahin paayi"),
    # listening failures (ear_errors.py)
    "sorry, i had trouble understanding that": ("माफ़ कीजिए, मैं ठीक से समझ नहीं पाई", "Maaf kijiye, main theek se samajh nahin paayi"),
    "please try again": ("कृपया फिर से कोशिश कीजिए", "Kripya phir se koshish kijiye"),
    "sorry, i couldn't use the microphone": ("माफ़ कीजिए, मैं माइक्रोफ़ोन इस्तेमाल नहीं कर पाई",
                                             "Maaf kijiye, main microphone istemaal nahin kar paayi"),
    "press space to try again": ("फिर से कोशिश करने के लिए स्पेस दबाइए", "Phir se koshish karne ke liye space dabaiye"),
    "i still can't use the microphone": ("मैं अब भी माइक्रोफ़ोन इस्तेमाल नहीं कर पा रही",
                                         "Main ab bhi microphone istemaal nahin kar pa rahi"),
    "check that it is connected, and that terminal is allowed to use it in system settings, privacy and security, microphone": (
        "देखिए कि माइक्रोफ़ोन जुड़ा है, और System Settings में Privacy and Security, Microphone में Terminal को अनुमति है",
        "Check kijiye ki microphone juda hai, aur System Settings mein Privacy and Security, Microphone mein Terminal ko permission hai"),
    "check that it is connected, and that desktop apps are allowed to use it in windows settings, privacy and security, microphone": (
        "देखिए कि माइक्रोफ़ोन जुड़ा है, और Windows Settings में Privacy and Security, Microphone में desktop apps को अनुमति है",
        "Check kijiye ki microphone juda hai, aur Windows Settings mein Privacy and Security, Microphone mein desktop apps ko permission hai"),
    "obstacle warnings still work": ("रुकावट की चेतावनी अब भी काम कर रही है", "Rukawat ki chetavani ab bhi kaam kar rahi hai"),
    "sorry, i did not understand": ("माफ़ कीजिए, मैं समझ नहीं पाई", "Maaf kijiye, main samajh nahin paayi"),
    "please say it again": ("कृपया फिर से बोलिए", "Kripya phir se boliye"),
    "voice language is hindi": ("आवाज़ की भाषा हिंदी है", "Awaaz ki bhasha Hindi hai"),
    "voice language is hinglish": ("आवाज़ की भाषा हिंग्लिश है", "Awaaz ki bhasha Hinglish hai"),
    "say english mode to switch": ("अंग्रेज़ी के लिए 'English mode' कहिए", "English ke liye 'English mode' kahiye"),
    "i heard you, but i did not catch which item or person you asked about": (
        "मैंने सुना, लेकिन समझ नहीं पाई कि आप किस चीज़ या व्यक्ति के बारे में पूछ रहे हैं",
        "Maine suna, lekin samajh nahin paayi ki aap kis cheez ya vyakti ke baare mein pooch rahe hain"),
    "i do not see any familiar objects or people right now": (
        "मुझे अभी कोई जानी-पहचानी चीज़ या व्यक्ति नहीं दिख रहा", "Mujhe abhi koi jaani-pehchaani cheez ya vyakti nahin dikh raha"),
    "nothing has changed that i noticed": ("मैंने कोई बदलाव नहीं देखा", "Maine koi badlaav nahin dekha"),
    "i wasn't looking for anything": ("मैं कुछ नहीं ढूँढ रही थी", "Main kuch nahin dhoondh rahi thi"),
    "it is probably still there": ("शायद वह अभी भी वहीं है", "Shayad woh abhi bhi wahin hai"),
    "i can't see them now": ("वे अभी मुझे नहीं दिख रहे", "Woh abhi mujhe nahin dikh rahe"),
    # preferences
    "quiet mode": ("शांत मोड", "Quiet mode"),
    "i will only warn you about obstacles": ("मैं सिर्फ़ रुकावटों के बारे में चेतावनी दूँगी",
                                             "Main sirf rukawaton ke baare mein warning doongi"),
    "okay, i will tell you about every change i notice": ("ठीक है, मैं हर बदलाव के बारे में बताऊँगी",
                                                          "Theek hai, main har badlaav ke baare mein bataungi"),
    "normal mode": ("सामान्य मोड", "Normal mode"),
    "i will tell you about your items and people you know": ("मैं आपकी चीज़ों और जान-पहचान के लोगों के बारे में बताऊँगी",
                                                              "Main aapki cheezon aur jaan-pehchaan ke logon ke baare mein bataungi"),
    "okay, i will speak slower": ("ठीक है, मैं धीरे बोलूँगी", "Theek hai, main dheere boloongi"),
    "okay, i will speak faster": ("ठीक है, मैं तेज़ बोलूँगी", "Theek hai, main tez boloongi"),
    # language switch (language_config.py)
    "hindi mode on": ("हिंदी मोड चालू", "Hindi mode chalu"),
    "i will answer in hindi": ("अब मैं हिंदी में जवाब दूँगी", "Ab main Hindi mein jawab doongi"),
    "hinglish mode on": ("हिंग्लिश मोड चालू", "Hinglish mode chalu"),
    "i will answer in hinglish": ("अब मैं हिंग्लिश में जवाब दूँगी", "Ab main Hinglish mein jawab doongi"),
    "the first question may take a little longer": ("पहले सवाल में थोड़ा ज़्यादा समय लग सकता है",
                                                    "Pehle sawaal mein thoda zyada time lag sakta hai"),
}
REASONS = {
    "but it disappeared while i was watching, so it may have been moved": (
        "लेकिन वह मेरे देखते-देखते गायब हो गया, शायद उसे हटाया गया है",
        "lekin woh mere dekhte-dekhte gayab ho gaya, shayad use hataya gaya hai"),
    "but i have not looked there since, so i am not sure it is still there": (
        "लेकिन उसके बाद मैंने वहाँ नहीं देखा, इसलिए पक्का नहीं कि वह अभी भी वहीं है",
        "lekin uske baad maine wahan nahin dekha, isliye pakka nahin ki woh abhi bhi wahin hai"),
    "but that was before i was restarted, so please check": (
        "लेकिन वह मेरे दोबारा शुरू होने से पहले की बात है, कृपया जाँच लीजिए",
        "lekin woh mere restart hone se pehle ki baat hai, kripya check kar lijiye"),
    "but that was a while ago, so it may have moved": (
        "लेकिन वह कुछ समय पहले की बात है, शायद वह हट गया हो",
        "lekin woh kuch samay pehle ki baat hai, shayad woh hat gaya ho"),
}


# ----------------------------------------------------------------------
# Small translators (each returns None when it does not know a part)
# ----------------------------------------------------------------------
# Colour words SENSE uses in names (sense_master colour reader, interactive/text.py).
# (Hindi (m, f, oblique/plural m), Hinglish (m, f, oblique/plural m))
COLOURS = {
    "red": (("लाल",) * 3, ("laal",) * 3),
    "white": (("सफ़ेद",) * 3, ("safed",) * 3),
    "black": (("काला", "काली", "काले"), ("kaala", "kaali", "kaale")),
    "gray": (("स्लेटी",) * 3, ("sleti",) * 3),
    "grey": (("स्लेटी",) * 3, ("sleti",) * 3),
    "blue": (("नीला", "नीली", "नीले"), ("neela", "neeli", "neele")),
    "green": (("हरा", "हरी", "हरे"), ("hara", "hari", "hare")),
    "yellow": (("पीला", "पीली", "पीले"), ("peela", "peeli", "peele")),
    "orange": (("नारंगी",) * 3, ("narangi",) * 3),
    "purple": (("बैंगनी",) * 3, ("baingani",) * 3),
    "cyan": (("आसमानी",) * 3, ("aasmaani",) * 3),
    "brown": (("भूरा", "भूरी", "भूरे"), ("bhoora", "bhoori", "bhoore")),
    "pink": (("गुलाबी",) * 3, ("gulaabi",) * 3),
}


def _ix(lang):
    return 0 if lang == HINDI else 1


def _noun(phrase, lang, oblique=False):
    """'your phone' / 'the bottle' / 'a chair' / 'My Bottle' -> (words, gender) or (None, None)."""
    p = (phrase or "").strip().lower()
    poss = False
    for art in ("your ", "my "):
        if p.startswith(art):
            p, poss = p[len(art):], True
            break
    else:
        for art in ("the ", "a ", "an "):
            if p.startswith(art):
                p = p[len(art):]
                break
    if phrase and phrase.strip().lower().startswith(("a ", "an ")) and p == "person":
        return ("एक व्यक्ति", "ek vyakti")[_ix(lang)], "m"
    # identity.py names things by colour, and numbers a second one:
    # "the white bottle", "the chair 2". The number is never spoken.
    p = re.sub(r"\s+\d+$", "", p)
    colour = None
    first, _, rest = p.partition(" ")
    if rest and first in COLOURS and rest in NOUNS:
        colour, p = COLOURS[first], rest
    entry = NOUNS.get(p)
    if entry is None:
        return None, None
    word, gender = entry[_ix(lang)], entry[2]
    if oblique:
        word = (OBLIQUE_HI if lang == HINDI else OBLIQUE_HINGLISH).get(word, word)
    if colour:
        forms = colour[0] if lang == HINDI else colour[1]
        adj = forms[1] if gender in ("f", "fp") else forms[2] if (oblique or gender == "mp") else forms[0]
        word = f"{adj} {word}"
    if poss:
        if lang == HINDI:
            own = {"m": "आपके" if oblique else "आपका", "f": "आपकी", "mp": "आपके", "fp": "आपकी"}[gender]
        else:
            own = {"m": "aapke" if oblique else "aapka", "f": "aapki", "mp": "aapke", "fp": "aapki"}[gender]
        word = f"{own} {word}"
    return word, gender


def _is(gender, lang):
    plural = gender in ("mp", "fp")
    if lang == HINDI:
        return "हैं" if plural else "है"
    return "hain" if plural else "hai"


def _saw(gender, lang):
    if lang == HINDI:
        return {"m": "देखा था", "f": "देखी थी", "mp": "देखे थे", "fp": "देखी थीं"}[gender]
    return {"m": "dekha tha", "f": "dekhi thi", "mp": "dekhe the", "fp": "dekhi thin"}[gender]


def _dir(text, lang):
    entry = DIRS.get((text or "").strip().lower())
    return entry[_ix(lang)] if entry else None


_TIME_RE = re.compile(r"^(\d+) (second|seconds|minute|minutes|hour|hours|days?) ago$")


def _time_ago(text, lang):
    m = _TIME_RE.match((text or "").strip().lower())
    if not m:
        return None
    n, unit = m.group(1), m.group(2).rstrip("s")
    hi = {"second": "सेकंड", "minute": "मिनट", "hour": "घंटा" if n == "1" else "घंटे", "day": "दिन"}
    en = {"second": "second", "minute": "minute", "hour": "ghanta" if n == "1" else "ghante", "day": "din"}
    return f"{n} {hi[unit]} पहले" if lang == HINDI else f"{n} {en[unit]} pehle"


_DIST = [
    (re.compile(r"^within arm's reach$"), ("हाथ की पहुँच में", "haath ki pahunch mein")),
    (re.compile(r"^very close$"), ("बहुत पास", "bahut paas")),
    (re.compile(r"^close ahead$"), ("आगे, बहुत पास", "aage, bahut paas")),
    (re.compile(r"^far away$"), ("दूर", "kaafi doori par")),
    (re.compile(r"^distance unclear$"), ("दूरी साफ़ नहीं है", "doori saaf nahin hai")),
    (re.compile(r"^about (\d+) feet away$"), ("लगभग {0} फ़ुट दूर", "lagbhag {0} feet ki doori par")),
    (re.compile(r"^about (\d+) to (\d+) feet away$"), ("लगभग {0} से {1} फ़ुट दूर", "lagbhag {0} se {1} feet ki doori par")),
    (re.compile(r"^closer than about (\d+) feet$"), ("लगभग {0} फ़ुट से कम दूरी पर", "lagbhag {0} feet se kam doori par")),
]


def _distance(text, lang):
    t = (text or "").strip().lower()
    for rx, out in _DIST:
        m = rx.match(t)
        if m:
            return out[_ix(lang)].format(*m.groups())
    return None


_REL_RE = re.compile(r"^(next to|to the left of|to the right of) (.+)$")


def _relation(text, lang):
    m = _REL_RE.match((text or "").strip().lower())
    if not m:
        return None
    noun, _ = _noun(m.group(2), lang, oblique=True)
    if noun is None:
        return None
    if lang == HINDI:
        return {"next to": f"{noun} के पास", "to the left of": f"{noun} की बाईं ओर",
                "to the right of": f"{noun} की दाईं ओर"}[m.group(1)]
    return {"next to": f"{noun} ke paas", "to the left of": f"{noun} ke baayin taraf",
            "to the right of": f"{noun} ke daayin taraf"}[m.group(1)]


def _place(text, lang):
    """'on your left' or 'on your left, next to the laptop'."""
    parts = [p.strip() for p in (text or "").split(",")]
    d = _dir(parts[0], lang)
    if d is None or len(parts) > 2:
        return None
    if len(parts) == 2:
        rel = _relation(parts[1], lang)
        return None if rel is None else f"{d}, {rel}"
    return d


def _room(text, lang):
    t = (text or "").strip().lower()
    t = t[4:] if t.startswith("the ") else t
    entry = ROOMS.get(t)
    return entry[_ix(lang)] if entry else None


# ----------------------------------------------------------------------
# Sentence patterns (lower case, final full stop removed)
# ----------------------------------------------------------------------
def _careful(m, lang):          # "Careful, a chair on your left, about 3 feet away"
    noun, g = _noun(m["obj"], lang)
    d, dist = _dir(m["dir"], lang), _distance(m["dist"], lang)
    if None in (noun, d, dist):
        return None
    return (f"सावधान, {d} {noun} {_is(g, lang)}, {dist}" if lang == HINDI
            else f"Saavdhaan, {d} {noun} {_is(g, lang)}, {dist}")


def _careful_front(m, lang):    # "Careful, a chair right in front of you"
    noun, g = _noun(m["obj"], lang)
    if noun is None:
        return None
    return (f"सावधान, ठीक आपके सामने {noun} {_is(g, lang)}" if lang == HINDI
            else f"Saavdhaan, theek aapke saamne {noun} {_is(g, lang)}")


def _thing_at(m, lang):         # "Stairs in front of you" / "Chair on your left, very close"
    noun, g = _noun(m["obj"], lang)
    d = _dir(m["dir"], lang)
    if None in (noun, d):
        return None
    out = f"{d} {noun} {_is(g, lang)}"
    if m["close"]:
        out += ", बहुत पास" if lang == HINDI else ", bahut paas"
    return out if lang == HINDI else out[0].upper() + out[1:]


def _door_detected(m, lang):
    d = _dir(m["dir"], lang)
    if d is None:
        return None
    return f"{d} दरवाज़ा है" if lang == HINDI else f"{d[0].upper() + d[1:]} darwaza hai"


def _door_far(m, lang):
    d = _dir(m["dir"], lang)
    if d is None:
        return None
    return f"{d} दूर एक दरवाज़ा है" if lang == HINDI else f"{d[0].upper() + d[1:]} kaafi doori par ek darwaza hai"


def _door_feet(m, lang):
    d = _dir(m["dir"], lang)
    if d is None:
        return None
    return (f"{d} लगभग {m['n']} फ़ुट पर दरवाज़ा है" if lang == HINDI
            else f"{d[0].upper() + d[1:]} lagbhag {m['n']} feet par darwaza hai")


def _door_very_close(m, lang):
    d = _dir(m["dir"], lang)
    if d is None:
        return None
    return (f"{d} दरवाज़ा है, बहुत पास, लगभग {m['n']} फ़ुट से कम दूर" if lang == HINDI
            else f"{d[0].upper() + d[1:]} darwaza hai, bahut paas, lagbhag {m['n']} feet se kam doori par")


def _door_unsure(m, lang):
    d = _dir(m["dir"], lang)
    if d is None:
        return None
    return (f"{d} दरवाज़ा है, लेकिन मैं उसकी दूरी ठीक से नहीं बता सकती" if lang == HINDI
            else f"{d[0].upper() + d[1:]} darwaza hai, lekin main uski doori theek se nahin bata sakti")


def _door_update(m, lang):      # "The door is approximately 6 feet away, ahead on your left"
    d = _dir(m["dir"], lang) if m["dir"] else ""
    if d is None:
        return None
    where = f", {d}" if d else ""
    if m["close"]:
        return (f"दरवाज़ा बहुत पास है, लगभग {m['n']} फ़ुट से कम दूर{where}" if lang == HINDI
                else f"Darwaza bahut paas hai, lagbhag {m['n']} feet se kam doori par{where}")
    return (f"दरवाज़ा लगभग {m['n']} फ़ुट दूर है{where}" if lang == HINDI
            else f"Darwaza lagbhag {m['n']} feet ki doori par hai{where}")


def _can_see(m, lang):          # "I can see your phone on your left"
    noun, g = _noun(m["obj"], lang)
    place = _place(m["place"], lang)
    if None in (noun, place):
        return None
    return (f"{noun} {place} {_is(g, lang)}" if lang == HINDI
            else f"{noun[0].upper() + noun[1:]} {place} {_is(g, lang)}")


def _saw_at(m, lang):           # "I saw your phone on your left 3 minutes ago"
    noun, g = _noun(m["obj"], lang)
    place, when = _place(m["place"], lang), _time_ago(m["when"], lang)
    if None in (noun, place, when):
        return None
    return (f"मैंने {when} {noun} {place} {_saw(g, lang)}" if lang == HINDI
            else f"Maine {noun} {when} {place} {_saw(g, lang)}")


def _last_saw(m, lang):         # "I last saw your phone on your left 2 hours ago, but ..."
    noun, g = _noun(m["obj"], lang)
    place, when = _place(m["place"], lang), _time_ago(m["when"], lang)
    reason = REASONS.get(m["reason"])
    if None in (noun, place, when, reason):
        return None
    reason = reason[_ix(lang)]
    return (f"मैंने आख़िरी बार {when} {noun} {place} {_saw(g, lang)}, {reason}" if lang == HINDI
            else f"Maine aakhri baar {noun} {when} {place} {_saw(g, lang)}, {reason}")


def _live(m, lang):             # "I see your phone on your left, about 3 feet away and ..."
    items = []
    for part in m["items"].split(" and "):
        im = re.match(rf"^(?P<obj>.+?) (?P<dir>{_DIR_RE}), (?P<dist>[^,]+)(?:, (?P<rel>.+))?$", part)
        if not im:
            return None
        noun, _ = _noun(im["obj"], lang)
        d, dist = _dir(im["dir"], lang), _distance(im["dist"], lang)
        rel = _relation(im["rel"], lang) if im["rel"] else ""
        if None in (noun, d, dist, rel):
            return None
        items.append(f"{d} {noun}, {dist}" + (f", {rel}" if rel else ""))
    joiner = " और " if lang == HINDI else " aur "
    head = {("hindi", "now"): "अभी मुझे दिख रहा है: ", ("hindi", ""): "मुझे दिख रहा है: ",
            ("hinglish", "now"): "Abhi mujhe dikh raha hai: ", ("hinglish", ""): "Mujhe dikh raha hai: "}
    return head[(lang, "now" if m["now"] else "")] + joiner.join(items)


def _no_record(m, lang):        # "I have no record of My Bottle in my memory database"
    noun, _ = _noun(m["obj"], lang, oblique=True)
    if noun is None:
        return None
    return (f"मेरी याददाश्त में {noun} का कोई रिकॉर्ड नहीं है" if lang == HINDI
            else f"Meri memory mein {noun} ka koi record nahin hai")


def _turn(m, lang):             # "To face it, turn about 90 degrees to your right"
    if m["around"]:
        return ("उसकी ओर मुड़ने के लिए, पीछे मुड़िए" if lang == HINDI
                else "Uski taraf mudne ke liye, peeche mudiye")
    side = {"right": ("दाईं", "daayin"), "left": ("बाईं", "baayin")}[m["side"]][_ix(lang)]
    return (f"उसकी ओर मुड़ने के लिए, लगभग {m['n']} डिग्री {side} ओर मुड़िए" if lang == HINDI
            else f"Uski taraf mudne ke liye, lagbhag {m['n']} degree {side} taraf mudiye")


def _now_in_room(m, lang):      # "You are currently in the kitchen"
    room = _room(m["room"], lang)
    if room is None:
        return None
    return f"आप अभी {room} में हैं" if lang == HINDI else f"Aap abhi {room} mein hain"


# Routine reminders (reminders/): the task is said as the user said it (Hindi or English).
_CLOCK = r"(?P<h>\d{1,2})(?::(?P<m>\d{2}))? (?P<ap>am|pm)"


def _clock_hi(m, lang):
    """'9 pm' -> 'रात 9 बजे' / 'raat 9 baje'."""
    h, mins, ap = int(m["h"]), m["m"], m["ap"]
    h24 = h % 12 + (12 if ap == "pm" else 0)
    part = ("सुबह", "subah") if 4 <= h24 < 12 else ("दोपहर", "dopahar") if 12 <= h24 < 16 else \
        ("शाम", "shaam") if 16 <= h24 < 19 else ("रात", "raat")
    t = f"{h}:{mins}" if mins else f"{h}"
    return f"{part[_ix(lang)]} {t} {'बजे' if lang == HINDI else 'baje'}"


_WHEN = re.compile(r"^(?:in (?P<n>\d+) minutes?|(?P<tom>tomorrow )?at " + _CLOCK + r")$")


def _when_hi(when, lang):
    m = _WHEN.match(when)
    if not m:
        return None
    if m["n"]:
        return f"{m['n']} मिनट बाद" if lang == HINDI else f"{m['n']} minute baad"
    day = ("कल ", "kal ")[_ix(lang)] if m["tom"] else ""
    return day + _clock_hi(m, lang)


def _remind_once(m, lang):      # "I'll remind you to take your medicine at 9 PM"
    when = _when_hi(m["when"], lang)
    if when is None:
        return None
    task = m["task"]
    return (f"मैं आपको {when} {task} की याद दिलाऊँगी" if lang == HINDI
            else f"Main aapko {when} {task} ki yaad dilaungi")


def _remind_daily(m, lang):     # "Every day at 8 AM, I'll remind you to take your tablet"
    return (f"रोज़ {_clock_hi(m, lang)} मैं आपको {m['task']} की याद दिलाऊँगी" if lang == HINDI
            else f"Roz {_clock_hi(m, lang)} main aapko {m['task']} ki yaad dilaungi")


def _remind_now(m, lang):       # "Reminder: take your medicine"
    return f"याद दिला रही हूँ: {m['task']}" if lang == HINDI else f"Yaad dila rahi hoon: {m['task']}"


def _remind_snooze(m, lang):    # "Okay, I'll remind you in 10 minutes"
    when = _when_hi(m["when"], lang)
    if when is None:
        return None
    return (f"ठीक है, मैं आपको {when} फिर याद दिलाऊँगी" if lang == HINDI
            else f"Theek hai, main aapko {when} phir yaad dilaungi")


def _remind_cancelled(m, lang):  # "Okay, I cancelled the reminder to take your medicine"
    return (f"ठीक है, मैंने {m['task']} वाला रिमाइंडर रद्द कर दिया" if lang == HINDI
            else f"Theek hai, maine {m['task']} wala reminder cancel kar diya")


def _remind_guardian(m, lang):  # "Your guardian added a reminder: X, every day at 9 PM"
    if m["daily"]:
        cm = re.match(_CLOCK + "$", m["daily"])
        when = ("रोज़ " if lang == HINDI else "Roz ") + _clock_hi(cm, lang) if cm else None
    else:
        when = _when_hi(m["when"], lang)
    if when is None:
        return None
    return (f"आपके गार्डियन ने एक रिमाइंडर जोड़ा है: {when}, {m['task']}" if lang == HINDI
            else f"Aapke guardian ne ek reminder joda hai: {when}, {m['task']}")


def _remind_missed(m, lang):    # "You missed a reminder at 9 PM: take your medicine"
    cm = re.match(_CLOCK + "$", m["clock"])
    if cm is None:
        return None
    return (f"{_clock_hi(cm, lang)} का एक रिमाइंडर छूट गया: {m['task']}" if lang == HINDI
            else f"{_clock_hi(cm, lang)} ka ek reminder chhoot gaya: {m['task']}")


# ---- change awareness (changes/watch.py) --------------------------------
# "Careful, the chair has been moved since this morning: it was next to the
#  bed, now it is to the left of the table."
_WEEKDAYS = {"monday": ("सोमवार", "somvaar"), "tuesday": ("मंगलवार", "mangalvaar"),
             "wednesday": ("बुधवार", "budhvaar"), "thursday": ("गुरुवार", "guruvaar"),
             "friday": ("शुक्रवार", "shukravaar"), "saturday": ("शनिवार", "shanivaar"),
             "sunday": ("रविवार", "ravivaar")}
_SINCE = {"since this morning": ("आज सुबह से", "aaj subah se"),
          "since this afternoon": ("आज दोपहर से", "aaj dopahar se"),
          "since this evening": ("आज शाम से", "aaj shaam se"),
          "since earlier tonight": ("आज रात से", "aaj raat se"),
          "since last night": ("कल रात से", "kal raat se"),
          "since yesterday": ("कल से", "kal se"),
          "since yesterday morning": ("कल सुबह से", "kal subah se"),
          "since yesterday afternoon": ("कल दोपहर से", "kal dopahar se"),
          "since yesterday evening": ("कल शाम से", "kal shaam se")}


def _since(text, lang):
    t = (text or "").strip().lower()
    if t in _SINCE:
        return _SINCE[t][_ix(lang)]
    if t.startswith("since ") and t[6:] in _WEEKDAYS:
        day = _WEEKDAYS[t[6:]][_ix(lang)]
        return f"{day} से" if lang == HINDI else f"{day} se"
    m = re.match(r"^in the last (\d+) (minute|minutes|days)$", t)
    if m:
        n, unit = m.groups()
        if unit == "days":
            return f"पिछले {n} दिनों में" if lang == HINDI else f"pichhle {n} dinon mein"
        return f"पिछले {n} मिनट में" if lang == HINDI else f"pichhle {n} minute mein"
    return None


def _spot(text, lang):
    """'on the table, to the left of the laptop' / 'here in the kitchen' / 'on your left'."""
    out = []
    for part in (text or "").strip().lower().split(", "):
        rm = re.match(r"^(here )?in (.+)$", part)
        if part.startswith("on the "):
            noun, _ = _noun(part[3:], lang, oblique=True)
            words = None if noun is None else (f"{noun} पर" if lang == HINDI else f"{noun} par")
        elif rm and not part.startswith("in front"):
            room = ("आपके कमरे", "aapke kamre")[_ix(lang)] if rm.group(2) == "your room" \
                else _room(rm.group(2), lang)
            here = ("यहाँ " if lang == HINDI else "yahan ") if rm.group(1) else ""
            words = None if room is None else (f"{here}{room} में" if lang == HINDI else f"{here}{room} mein")
        else:
            words = _relation(part, lang) or _dir(part, lang)
        if words is None:
            return None
        out.append(words)
    return ", ".join(out) or None


def _moved(m, lang):
    noun, g = _noun(m["obj"], lang)
    when = _since(m["when"], lang)
    if None in (noun, when):
        return None
    if lang == HINDI:
        verb = {"m": "हटाया गया है", "f": "हटाई गई है", "mp": "हटाए गए हैं", "fp": "हटाई गई हैं"}[g]
        out = f"{when} {noun} अपनी जगह से {verb}"
        was = {"m": "था", "f": "थी", "mp": "थे", "fp": "थीं"}[g]
    else:
        verb = {"m": "hataya gaya hai", "f": "hatayi gayi hai", "mp": "hataye gaye hain",
                "fp": "hatayi gayi hain"}[g]
        out = f"{when} {noun} apni jagah se {verb}"
        was = {"m": "tha", "f": "thi", "mp": "the", "fp": "thin"}[g]
    if m["old"]:
        old, new = _spot(m["old"], lang), _spot(m["new"], lang)
        if None in (old, new):
            return None
        out += (f": पहले वह {old} {was}, अब {new} {_is(g, lang)}" if lang == HINDI
                else f": pehle woh {old} {was}, ab {new} {_is(g, lang)}")
    elif m["gone"]:
        gone = _spot(m["gone"], lang)
        if gone is None:
            return None
        out += (f": अब वह {gone} नहीं {_is(g, lang)}" if lang == HINDI
                else f": ab woh {gone} nahin {_is(g, lang)}")
    if m["careful"]:
        out = ("सावधान, " if lang == HINDI else "Saavdhaan, ") + out
    return out if lang == HINDI else out[0].upper() + out[1:]


# ---- "looks like yours" (changes/watch.py, a taught item after a restart) --
_EARLIER = {"this morning": ("आज सुबह", "aaj subah"), "this afternoon": ("आज दोपहर", "aaj dopahar"),
            "this evening": ("आज शाम", "aaj shaam"), "earlier tonight": ("आज रात", "aaj raat"),
            "last night": ("कल रात", "kal raat"), "yesterday morning": ("कल सुबह", "kal subah"),
            "yesterday afternoon": ("कल दोपहर", "kal dopahar"), "yesterday evening": ("कल शाम", "kal shaam")}


def _earlier(text, lang):
    t = (text or "").strip().lower()
    if t in _EARLIER:
        return _EARLIER[t][_ix(lang)]
    if t in _WEEKDAYS:
        day = _WEEKDAYS[t][_ix(lang)]
        return f"{day} को" if lang == HINDI else f"{day} ko"
    return _time_ago(t, lang)


def _was_earlier(m, lang):      # "This morning, your phone was next to the green plant"
    noun, g = _noun(m["obj"], lang)
    when, place = _earlier(m["when"], lang), _spot(m["place"], lang)
    if None in (noun, when, place):
        return None
    if lang == HINDI:
        was = {"m": "था", "f": "थी", "mp": "थे", "fp": "थीं"}[g]
    else:
        was = {"m": "tha", "f": "thi", "mp": "the", "fp": "thin"}[g]
    out = f"{when} {noun} {place} {was}"
    return out if lang == HINDI else out[0].upper() + out[1:]


def _looks_like_yours(m, lang):  # "A phone that looks like yours is now on the table, on your right"
    noun, g = _noun(m["kind"], lang)
    place = _spot(m["place"], lang)
    if None in (noun, place):
        return None
    fem = g in ("f", "fp")
    if lang == HINDI:
        return f"{'आपकी' if fem else 'आपके'} {noun} {'जैसी' if fem else 'जैसा'} एक {noun} अब {place} है"
    return f"{'Aapki' if fem else 'Aapke'} {noun} {'jaisi' if fem else 'jaisa'} ek {noun} ab {place} hai"


def _if_yours(m, lang):         # "If it is yours, say: this is my phone" (the command stays English)
    noun, g = _noun(m["kind"], lang)
    if noun is None:
        return None
    own = ("आपकी" if g in ("f", "fp") else "आपका") if lang == HINDI else ("aapki" if g in ("f", "fp") else "aapka")
    return (f"अगर यह {own} {noun} है, तो बोलिए: this is my {m['kind']}" if lang == HINDI
            else f"Agar yeh {own} {noun} hai, to boliye: this is my {m['kind']}")


# ---- "what changed?" answers (answers.summarise_changes) -----------------
_PERIOD = {"today": ("आज", "aaj"), "this week": ("इस हफ़्ते", "is hafte"),
           "in the last day": ("पिछले एक दिन में", "pichhle ek din mein"),
           "in the last hour": ("पिछले एक घंटे में", "pichhle ek ghante mein")}


def _period(text, lang):
    t = (text or "").strip().lower()
    return _PERIOD[t][_ix(lang)] if t in _PERIOD else _since(t, lang)


def _change_item(text, lang):
    """'the chair was moved, now next to the table' / 'your bottle disappeared' / ..."""
    hi = lang == HINDI
    m = re.match(r"^(?P<obj>.+?) (?P<what>was moved|disappeared|came back|appeared)(?:,? (?:now )?(?P<place>.+))?$", text)
    if not m:
        return None
    noun, g = _noun(m["obj"], lang)
    if noun is None:
        return None
    fem = g in ("f", "fp")
    verbs = {"was moved": ("हटाई गई" if fem else "हटाया गया", "hatayi gayi" if fem else "hataya gaya"),
             "disappeared": ("गायब हो गई" if fem else "गायब हो गया", "gayab ho gayi" if fem else "gayab ho gaya"),
             "came back": ("वापस आ गई" if fem else "वापस आ गया", "wapas aa gayi" if fem else "wapas aa gaya"),
             "appeared": ("दिखी" if fem else "दिखा", "dikhi" if fem else "dikha")}
    verb = verbs[m["what"]][_ix(lang)]
    if not m["place"]:
        return f"{noun} {verb}"
    place = _spot(m["place"], lang)
    if place is None:
        return None
    if m["what"] == "was moved":
        return f"{noun} {verb}, अब {place}" if hi else f"{noun} {verb}, ab {place}"
    return f"{place} {noun} {verb}"


def _changes(m, lang):
    hi = lang == HINDI
    lead = ""
    if m["since"]:
        lead = _period(m["since"], lang)
        if lead is None:
            return None
        lead += " "
    n = 1 if m["head"] == "one" else int(m["head"])
    if n == 1:
        head = "एक बदलाव हुआ" if hi else "ek badlaav hua"
    else:
        head = f"{n} बदलाव हुए" if hi else f"{n} badlaav hue"
    items = [_change_item(p.strip(), lang) for p in m["items"].split("; ")]
    if None in items:
        return None
    out = lead + head + ": " + "; ".join(items)
    if m["more"]:
        out += f", और {m['more']} बदलाव" if hi else f", aur {m['more']} badlaav"
    return out[0].upper() + out[1:]


def _nothing_since(m, lang):
    when = _period(m["since"], lang)
    if when is None:
        return None
    return f"{when} मैंने कोई बदलाव नहीं देखा" if lang == HINDI else f"{when[0].upper() + when[1:]} maine koi badlaav nahin dekha"


# ---- money and medicine labels (ocr/money.py, ocr/medicine.py) ----------
_MONTHS_HI = {"january": ("जनवरी", "January"), "february": ("फ़रवरी", "February"), "march": ("मार्च", "March"),
              "april": ("अप्रैल", "April"), "may": ("मई", "May"), "june": ("जून", "June"),
              "july": ("जुलाई", "July"), "august": ("अगस्त", "August"), "september": ("सितंबर", "September"),
              "october": ("अक्टूबर", "October"), "november": ("नवंबर", "November"), "december": ("दिसंबर", "December")}
_DATE_RE = r"(?P<day>\d{1,2} )?(?P<month>[a-z]+) (?P<year>\d{4})"


def _date_hi(m, lang):
    month = _MONTHS_HI.get(m["month"])
    if month is None:
        return None
    return f"{m['day'] or ''}{month[_ix(lang)]} {m['year']}"


def _note_is(m, lang):          # "This is a 500 rupee note"
    return f"यह {m['v']} रुपये का नोट है" if lang == HINDI else f"Yeh {m['v']} rupaye ka note hai"


def _note_looks(m, lang):       # "This looks like a 500 rupee note[, but ..., so please check it]"
    hi = {None: ("", ""),
          "once": ("लेकिन मैंने नंबर एक ही बार पढ़ा, इसलिए कृपया जाँच लीजिए", "lekin maine number ek hi baar padha, isliye please check kar lijiye"),
          "colour": ("लेकिन इसका रंग उस नोट जैसा नहीं है, इसलिए कृपया जाँच लीजिए", "lekin iska rang us note jaisa nahin hai, isliye please check kar lijiye"),
          "enough": ("लेकिन मुझे नोट पूरा नहीं दिख रहा, इसलिए कृपया जाँच लीजिए", "lekin mujhe note poora nahin dikh raha, isliye please check kar lijiye")}
    why = m["why"]
    extra = hi[why and ("once" if "once" in why else "enough" if "enough" in why else "colour")][_ix(lang)]
    head = f"यह {m['v']} रुपये का नोट लगता है" if lang == HINDI else f"Yeh {m['v']} rupaye ka note lagta hai"
    return head + (", " + extra if extra else "")


def _notes_many(m, lang):       # "I can see more than one note: 100 and 50 rupees"
    vals = m["vals"].replace(" and ", ", ").split(", ")
    if not all(v.isdigit() for v in vals):
        return None
    joined = (", ".join(vals[:-1]) + (" और " if lang == HINDI else " aur ") + vals[-1])
    return (f"मुझे एक से ज़्यादा नोट दिख रहे हैं: {joined} रुपये" if lang == HINDI
            else f"Mujhe ek se zyada note dikh rahe hain: {joined} rupaye")


def _expires(m, lang):          # "It expires in March 2027[, in about 3 months]"
    d = _date_hi(m, lang)
    if d is None:
        return None
    n = m["n"]
    if lang == HINDI:
        return f"यह {d} में एक्सपायर होगी" + (f", लगभग {n} महीने में" if n else "")
    return f"Yeh {d} mein expire hogi" + (f", lagbhag {n} mahine mein" if n else "")


def _expiry_is(m, lang):        # "The expiry date is June 2026"
    d = _date_hi(m, lang)
    return None if d is None else (f"एक्सपायरी की तारीख {d} है" if lang == HINDI else f"Expiry ki tareekh {d} hai")


def _expires_month_end(m, lang):   # "It expires at the end of this month, December 2026"
    d = _date_hi(m, lang)
    return None if d is None else (f"यह इसी महीने के आख़िर में एक्सपायर होगी, {d}" if lang == HINDI
                                   else f"Yeh isi mahine ke aakhir mein expire hogi, {d}")


# ---- "find my bottle" (guidance.py): the user moves on these words, so they are written by hand ----
_ZONES = {"straight ahead": ("सीधे सामने", "seedhe saamne"),
          "a little to your left": ("थोड़ा बाईं ओर", "thoda baayin taraf"),
          "a little to your right": ("थोड़ा दाईं ओर", "thoda daayin taraf"),
          "on your left": ("आपकी बाईं ओर", "aapki baayin taraf"),
          "on your right": ("आपकी दाईं ओर", "aapki daayin taraf")}
_BANDS = {"close": ("पास में", "paas mein"), "a few steps away": ("कुछ कदम दूर", "kuch kadam ki doori par"),
          "more than a few steps away": ("कुछ कदम से ज़्यादा दूर", "kuch kadam se zyada doori par")}
_ZONE_RE, _BAND_RE = "|".join(_ZONES), "|".join(_BANDS)
FIXED.update({
    "reach out slowly": ("धीरे से हाथ बढ़ाइए", "Dheere se haath badhaiye"),
    "slow down": ("धीरे चलिए", "Dheere chaliye"),
    "keep turning slowly": ("धीरे-धीरे मुड़ते रहिए", "Dheere dheere mudte rahiye"),
    "keep turning left": ("बाईं ओर मुड़ते रहिए", "Baayin taraf mudte rahiye"),
    "keep turning right": ("दाईं ओर मुड़ते रहिए", "Daayin taraf mudte rahiye"),
    "i can't see it right now": ("वह मुझे अभी नहीं दिख रहा", "Woh mujhe abhi nahin dikh raha"),
    "turn slowly in a circle and i will tell you when i see it": (
        "धीरे-धीरे गोल घूमिए, दिखते ही मैं बता दूँगी", "Dheere dheere gol ghoomiye, dikhte hi main bata doongi"),
    "turn slowly and i will tell you when i see it": (
        "धीरे-धीरे मुड़िए, दिखते ही मैं बता दूँगी", "Dheere dheere mudiye, dikhte hi main bata doongi"),
    "turn slowly": ("धीरे-धीरे मुड़िए", "Dheere dheere mudiye"),
    "it should be in front of you": ("वह आपके सामने होना चाहिए", "Woh aapke saamne hona chahiye"),
    "move the camera slowly": ("कैमरा धीरे-धीरे घुमाइए", "Camera dheere dheere ghumaiye"),
    "it may have been moved": ("शायद उसे हटा दिया गया है", "Shayad use hata diya gaya hai"),
    "it may have been moved or be hidden": ("शायद उसे हटा दिया गया है या वह छिपा हुआ है",
                                            "Shayad use hata diya gaya hai ya woh chhipa hua hai"),
    "stopping the search": ("मैं ढूँढना बंद कर रही हूँ", "Main dhoondhna band kar rahi hoon"),
    "ask me again if you need to": ("ज़रूरत हो तो फिर से कहिए", "Zaroorat ho to phir se kahiye"),
    "point the camera at it and ask again": ("कैमरा उसकी ओर कीजिए और फिर से पूछिए", "Camera uski taraf kijiye aur phir se poochhiye"),
    "point the camera at it to check again": ("फिर से देखने के लिए कैमरा उसकी ओर कीजिए",
                                              "Phir se dekhne ke liye camera uski taraf kijiye"),
    "i haven't seen the stove yet": ("मैंने अभी तक चूल्हा नहीं देखा", "Maine abhi tak chulha nahin dekha"),
    "yes, the gas is on: the flame is lit": ("हाँ, गैस चालू है: आँच जल रही है", "Haan, gas chalu hai: aanch jal rahi hai"),
    "yes, the gas is on: a knob is turned on": ("हाँ, गैस चालू है: एक नॉब खुला है", "Haan, gas chalu hai: ek knob khula hai"),
    "please turn it off if you are not cooking": ("अगर आप खाना नहीं बना रहे, तो कृपया इसे बंद कर दीजिए",
                                                  "Agar aap khaana nahin bana rahe, to please ise band kar dijiye"),
    "reading": ("मैं पढ़ रही हूँ", "Main padh rahi hoon"),
    "hold it steady": ("इसे स्थिर पकड़िए", "Ise sthir pakadiye"),
    "hold the camera still and ask again": ("कैमरा स्थिर रखिए और फिर से पूछिए", "Camera sthir rakhiye aur phir se poochhiye"),
    "i haven't had a clear look in the last second": ("मुझे अभी साफ़ नहीं दिखा", "Mujhe abhi saaf nahin dikha"),
})


def _cue(m, lang):              # "Straight ahead, a few steps away" / "Found your bottle, on your left, close"
    i = _ix(lang)
    out = _ZONES[m["zone"]][i] + (f", {_BANDS[m['band']][i]}" if m["band"] else "")
    if m["obj"]:
        noun, g = _noun(m["obj"], lang)
        if noun is None:
            return None
        fem = g in ("f", "fp")
        out = f"{noun} {'मिल गई' if fem else 'मिल गया'}, {out}" if lang == HINDI \
            else f"{noun} {'mil gayi' if fem else 'mil gaya'}, {out}"
    return out[0].upper() + out[1:]


def _within_reach(m, lang):     # "Your bottle should be within reach, straight ahead"
    noun, g = _noun(m["obj"], lang)
    if noun is None:
        return None
    zone = _ZONES[m["zone"]][_ix(lang)]
    return (f"{noun} {zone}, हाथ की पहुँच में {_is(g, lang)}" if lang == HINDI
            else f"{noun[0].upper() + noun[1:]} {zone}, haath ki pahunch mein {_is(g, lang)}")


def _search(m, lang):           # "Looking for your phone" / "I couldn't find ..." / "I lost sight of ..."
    noun, _ = _noun(m["obj"], lang, oblique=True)
    if noun is None:
        return None
    hi, hing = {"looking for": ("मैं {} को ढूँढ रही हूँ", "Main {} ko dhoondh rahi hoon"),
                "i couldn't find": ("मैं {} को नहीं ढूँढ पाई", "Main {} ko nahin dhoondh paayi"),
                "i lost sight of": ("मुझे {} का दिखना बंद हो गया", "Mujhe {} ka dikhna band ho gaya"),
                "okay, i stopped looking for": ("ठीक है, मैंने {} को ढूँढना बंद कर दिया", "Theek hai, maine {} ko dhoondhna band kar diya"),
                "i'm stopping the search for": ("मैं {} को ढूँढना बंद कर रही हूँ", "Main {} ko dhoondhna band kar rahi hoon"),
                }[m["what"]]
    return (hi if lang == HINDI else hing).format(noun)


def _in_front(m, lang):         # "Your bottle is right in front of you"
    noun, g = _noun(m["obj"], lang)
    if noun is None:
        return None
    return (f"{noun} ठीक आपके सामने {_is(g, lang)}" if lang == HINDI
            else f"{noun[0].upper() + noun[1:]} theek aapke saamne {_is(g, lang)}")


def _turn_now(m, lang):         # "Turn about 90 degrees to your left[, slowly]" / "Turn a little to your right"
    side = {"right": ("दाईं", "daayin"), "left": ("बाईं", "baayin")}[m["side"]][_ix(lang)]
    slow = ("धीरे-धीरे ", "dheere dheere ")[_ix(lang)] if m["slow"] else ""
    much = (f"लगभग {m['n']} डिग्री" if lang == HINDI else f"lagbhag {m['n']} degree") if m["n"] else ("थोड़ा", "thoda")[_ix(lang)]
    out = f"{slow}{much} {side} ओर मुड़िए" if lang == HINDI else f"{slow}{much} {side} taraf mudiye"
    return out[0].upper() + out[1:]


PATTERNS = [
    (re.compile(rf"^(?:found (?P<obj>.+?), )?(?P<zone>{_ZONE_RE})(?:, (?P<band>{_BAND_RE}))?$"), _cue),
    (re.compile(rf"^(?P<obj>.+?) should be within reach, (?P<zone>{_ZONE_RE})$"), _within_reach),
    (re.compile(r"^(?P<what>looking for|i couldn't find|i lost sight of|okay, i stopped looking for|"
                r"i'm stopping the search for) (?P<obj>.+)$"), _search),
    (re.compile(r"^(?P<obj>your .+?|the .+?) is right in front of you$"), _in_front),
    (re.compile(r"^turn (?:about (?P<n>\d+) degrees|a little) to your (?P<side>left|right)(?P<slow>, slowly)?$"), _turn_now),
    (re.compile(r"^this is a (?P<v>\d+) rupee note$"), _note_is),
    (re.compile(r"^this looks like a (?P<v>\d+) rupee note(?P<why>, but (?:i read the number only once|its colour "
                r"doesn't look like one|i can't see enough of the note to be sure), so please check it)?$"), _note_looks),
    (re.compile(r"^i can see more than one note: (?P<vals>[\d, and]+) rupees$"), _notes_many),
    (re.compile(r"^it expires in " + _DATE_RE + r"(?:, in about (?P<n>\d+) months?)?$"), _expires),
    (re.compile(r"^the expiry date is " + _DATE_RE + r"$"), _expiry_is),
    (re.compile(r"^it expires at the end of this month, " + _DATE_RE + r"$"), _expires_month_end),
    (re.compile(r"^okay, i cancelled the reminder to (?P<task>.+)$"), _remind_cancelled),
    (re.compile(r"^your guardian added a reminder: (?P<task>.+), (?:every day at (?P<daily>.+)|(?P<when>(?:in \d+ minutes?|"
                r"(?:tomorrow )?at \d{1,2}(?::\d{2})? [ap]m)))$"), _remind_guardian),
    (re.compile(r"^you missed a reminder at (?P<clock>\d{1,2}(?::\d{2})? [ap]m): (?P<task>[^.]+)$"), _remind_missed),
    (re.compile(r"^i'll remind you to (?P<task>.+?) (?P<when>in \d+ minutes?|(?:tomorrow )?at \d{1,2}(?::\d{2})? [ap]m)$"),
     _remind_once),
    (re.compile(r"^every day at " + _CLOCK + r", i'll remind you to (?P<task>.+)$"), _remind_daily),
    (re.compile(r"^reminder: (?P<task>.+)$"), _remind_now),
    (re.compile(r"^okay, i'll remind you (?P<when>.+)$"), _remind_snooze),
    (re.compile(r"^(?:(?P<since>[a-z ]+?), )?(?P<head>one|\d+) things? changed: (?P<items>.+?)"
                r"(?:, and (?P<more>\d+) more)?$"), _changes),
    (re.compile(r"^nothing has changed that i noticed (?P<since>.+)$"), _nothing_since),
    (re.compile(r"^(?P<when>[a-z0-9 ]+?), (?P<obj>(?:your|my) .+?) was (?P<place>.+)$"), _was_earlier),
    (re.compile(r"^a (?P<kind>[a-z ]+?) that looks like yours is now (?P<place>.+)$"), _looks_like_yours),
    (re.compile(r"^if it is yours, say: this is my (?P<kind>[a-z ]+)$"), _if_yours),
    (re.compile(r"^(?P<careful>careful, )?(?P<obj>.+?) (?:has been|was) moved (?P<when>since [a-z ]+|in the last \d+ \w+)"
                r"(?:: (?:it was (?P<old>.+?), now it is (?P<new>.+)|it is no longer (?P<gone>.+)))?$"), _moved),
    (re.compile(rf"^careful, (?P<obj>.+?) (?P<dir>{_DIR_RE}), (?P<dist>.+)$"), _careful),
    (re.compile(r"^careful, (?P<obj>.+?) right in front of you$"), _careful_front),
    (re.compile(r"^door detected very close (?P<dir>.+?), less than about (?P<n>\d+) feet away$"), _door_very_close),
    (re.compile(r"^door detected far (?P<dir>.+)$"), _door_far),
    (re.compile(r"^door detected approximately (?P<n>\d+) feet (?P<dir>.+)$"), _door_feet),
    (re.compile(r"^door detected (?P<dir>.+?), but i cannot estimate its distance reliably$"), _door_unsure),
    (re.compile(r"^door detected (?P<dir>.+)$"), _door_detected),
    (re.compile(r"^the door is (?P<close>very close, less than )?(?:about|approximately) (?P<n>\d+) feet away"
                r"(?:, (?P<dir>.+))?$"), _door_update),
    (re.compile(rf"^(?P<obj>[a-z ]+?) (?P<dir>{_DIR_RE})(?P<close>, very close)?$"), _thing_at),
    (re.compile(r"^i can see (?P<obj>.+?) (?P<place>(?:" + _DIR_RE + r")(?:, .+)?)$"), _can_see),
    (re.compile(r"^i saw (?P<obj>.+?) (?P<place>(?:" + _DIR_RE + r")(?:, [^,]+)?) (?P<when>\d+ \w+ ago)$"), _saw_at),
    (re.compile(r"^i last saw (?P<obj>.+?) (?P<place>(?:" + _DIR_RE + r")(?:, [^,]+)?) (?P<when>\d+ \w+ ago), "
                r"(?P<reason>but .+)$"), _last_saw),
    (re.compile(r"^(?P<now>right now, |currently, )?i see (?P<items>.+)$"), _live),
    (re.compile(r"^i have no record of (?P<obj>.+) in my memory database$"), _no_record),
    (re.compile(r"^to face it, (?:(?P<around>turn around)|turn about (?P<n>\d+) degrees to your (?P<side>left|right))$"),
     _turn),
    (re.compile(r"^you are currently in (?P<room>.+)$"), _now_in_room),
]
# The daily diary's sentences (diary/hindi.py). SENSE speaks as before without them.
try:
    from diary import hindi as _diary_hindi
    PATTERNS += _diary_hindi.PATTERNS
    for _k, _v in _diary_hindi.FIXED.items():
        FIXED.setdefault(_k, _v)
except Exception:  # noqa: BLE001
    pass

_ROOM_PREFIX = re.compile(r"^(?P<here>here )?in (?P<room>the [a-z ]+?|your room), (?P<rest>.+)$")
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")


def translate_sentence(sentence, lang):
    """One English sentence -> Hindi/Hinglish, or None when any part is unknown."""
    s = sentence.strip().rstrip(".!").strip()
    key = s.lower()
    if key in FIXED:
        return FIXED[key][_ix(lang)]
    rm = _ROOM_PREFIX.match(key)
    if rm:
        room, rest = _room(rm["room"], lang), translate_sentence(rm["rest"], lang)
        if room is None or rest is None:
            return None
        if lang == HINDI:
            return f"{'यहाँ ' if rm['here'] else ''}{room} में, {rest}"
        return f"{'Yahan ' if rm['here'] else ''}{room} mein, {rest[0].lower() + rest[1:]}"
    for rx, build in PATTERNS:
        m = rx.match(key)
        if m:
            out = build(m, lang)
            if out is not None:
                return out
    # "Emergency alert triggered. Sending ..." style: comma-separated FIXED parts
    if ", " in key:
        parts = [FIXED.get(p.strip()) for p in key.split(", ")]
        if all(parts):
            return ", ".join(p[_ix(lang)] for p in parts)
    return None


def translate(text, lang):
    """Whole message -> Hindi/Hinglish text, or None (then English is spoken).

    Every sentence must translate; a half-Hindi, half-English warning would be
    harder to follow than plain English."""
    if lang not in (HINDI, HINGLISH) or not text or not text.strip():
        return None
    sentences = [s for s in _SENTENCE_SPLIT.split(text.strip()) if s.strip()]
    out = []
    for s in sentences:
        t = translate_sentence(s, lang)
        if t is None:
            return None
        out.append(t)
    end = "।" if lang == HINDI else "."
    return " ".join(t.rstrip("।.") + end for t in out)


# ----------------------------------------------------------------------
# The speech command
# ----------------------------------------------------------------------
def english_command(text, rate, platform=None):
    """Exactly the command SENSE uses for English speech on the current platform."""
    return platform_audio.speak_command(text, rate, platform=platform)


# Hinglish is SPOKEN with a Hindi voice from Devanagari text: Roman Hinglish read by any
# voice (Lekha or an English one) was hard to understand on the Mac (15 Dec test).
# Spoken Hinglish is Hindi with everyday English words, so a few formal Hindi
# words are swapped for the English ones people actually say.
HINGLISH_SPOKEN = {"अभिभावक": "गार्डियन", "आपातकालीन": "इमरजेंसी", "याददाश्त": "मेमोरी", "बाधा": "रुकावट",
                   "संदेश": "मैसेज", "संपर्क": "कॉन्टैक्ट", "इंटरनेट कनेक्शन जाँचिए": "इंटरनेट कनेक्शन चेक कीजिए"}


def hinglish_spoken(hindi):
    for formal, everyday in HINGLISH_SPOKEN.items():
        hindi = hindi.replace(formal, everyday)
    return hindi


def say_command(text, rate, lang, voices=None, english_voice=None, platform=None, translated=None):
    """(argv, spoken_text, used_language). Never raises: on any problem the
    English command is returned, so speech (and every safety warning) goes on.
    translated: Hindi to use when no hand-written sentence fits.

    english_voice: optional fixed voice for English ('Samantha'); when it is not
    set or not installed, English uses the System voice, as before."""
    try:
        voices = voices or catalog

        def english():
            voice = voices.find(english_voice) if english_voice else None
            return platform_audio.speak_command(text, rate, voice=voice, platform=platform), text, ENGLISH

        if lang not in (HINDI, HINGLISH):
            return english()
        voice = voices.find_hindi(HINDI_VOICE) if hasattr(voices, "find_hindi") else voices.find(HINDI_VOICE)
        if voice is None:           # Hindi voice missing (or list not read yet): English
            return english()
        spoken = translate(text, HINDI) or translated     # translated: made by hindi_translate.py
        if not spoken:              # a part SENSE cannot translate: the English sentence
            return english()
        if lang == HINGLISH:
            spoken = hinglish_spoken(spoken)
        return platform_audio.speak_command(spoken, rate, voice=voice, platform=platform), spoken, lang
    except Exception:   # noqa: BLE001
        return english_command(text, rate, platform=platform), text, ENGLISH


def _main(argv=None):
    """python -m multilingual_tts voices  -> shows which Hindi voice SENSE will use."""
    import sys
    import time
    args = sys.argv[1:] if argv is None else argv
    if args[:1] != ["voices"]:
        print("usage: python -m multilingual_tts voices")
        return 2
    c = VoiceCatalog()
    c.start()
    deadline = time.monotonic() + 10
    while not c.ready() and time.monotonic() < deadline:
        time.sleep(0.05)
    if c.voices is None:
        print("Voice listing did not finish within 10 seconds.")
        return 1
    print(f"{len(c.voices)} voices found." + (f" ({c.error})" if c.error else ""))
    for n, loc in sorted(c.voices.items()):
        if loc.lower().startswith("hi") or n.lower().startswith(HINDI_VOICE.lower()):
            print(f"  {n}  {loc}")
    chosen = c.find_hindi(HINDI_VOICE)
    print(f"Hindi voice SENSE will use: {chosen or 'none (answers stay in English)'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
