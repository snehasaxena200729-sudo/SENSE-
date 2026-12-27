"""
hindi_translate.py - freely worded Hindi and Hinglish <-> English, offline

multilingual_commands.py knows a fixed list of Hindi words, so only the sentences somebody
thought of worked. This module translates the WHOLE sentence into English, and the English
sentence then takes exactly the path an English question takes. Answers with no hand-written
Hindi in multilingual_tts.py are translated back the same way.

    "मुझे अपना फोन कहीं नहीं मिल रहा"      -> "i can't find my phone anywhere"
    "mere baayein haath ki taraf kuch hai" -> "is there something on my left"

Models: IndicTrans2 (AI4Bharat, MIT licence), converted for CTranslate2. They run on the
processor, need no internet after the one download, and leave the graphics card to the camera:

    python -m hindi_translate prepare        (once, about 1.3 GB)

Rules
  * An emergency never waits for a translation: the fixed SOS words are checked first.
  * Safety warnings are never machine translated (see safe_to_translate).
  * A reply whose numbers, directions or "not" do not survive the translation is said in
    English (see faithful).
  * Without the models, or on any error, SENSE works as before with its word list.
"""

import hashlib
import json
import os
import re
import subprocess
import sys
import threading

import answers
import gas_watch
import multilingual_commands as mc
import multilingual_tts
from interactive import parser as qa_parser
from interactive import text as qa_text

FOLDER = os.environ.get("SENSE_TRANSLATE_DIR") or os.path.join(os.path.expanduser("~"), ".cache", "sense_translate")
_URL = "https://huggingface.co/{repo}/resolve/{revision}/{path}"
# local name -> (file in the repository, sha256). The version is pinned and every file is checked.
MODELS = {
    "hi-en": {"repo": "AI-pro11/indictrans2-indic-en-ct2-int8",
              "revision": "1caf7aa808aca6cc3daa776c9ab9c340ee3dd686",
              "files": {
                  "model.bin": ("model.bin",
                      "939b67321795b73df4b58b2a2f42ebd0bec76123d0764e8347b9d3f846306ad2"),
                  "config.json": ("config.json",
                      "531f7f8d8bf8b73a1580b73c04b58bf134ac490284f4f7af6c20ad238499ae37"),
                  "source_vocabulary.txt": ("source_vocabulary.txt",
                      "e9f939a7c8c2bcf4d10ad8b992a26d557d0389a763c09b707bed479f9b50fde0"),
                  "target_vocabulary.txt": ("target_vocabulary.txt",
                      "b4087be777a19b028de20d4c1d428e52a79bf4fcf1fa4bf9481f1d0a7cccfe9d"),
                  "source.model": ("vocab/model.SRC",
                      "ac9257c8e76b8b607705b959cc3d075656ea33032f7a974e467b8941df6e98d4"),
              }},
    "en-hi": {"repo": "zaidwhys/indictrans2-en-indic-dist-200M-ct2-int8",
              "revision": "abf8512c45febe9cc9fbb30ee781bb3be4f18956",
              "files": {
                  "model.bin": ("model.bin",
                      "c2cbf665f6a11655291641f6cf4bf047bd86bdec0c7ea368f948bc8a01b27c8d"),
                  "config.json": ("config.json",
                      "fd782624788113fe180ddc1b8973919be65a77aa5654ef6edf96b6910b20b1a9"),
                  "source_vocabulary.json": ("source_vocabulary.json",
                      "db69a05542e4af09355a524cd9dd421b5276d99a00e6cb29f0ff330dd4c2c9b6"),
                  "target_vocabulary.json": ("target_vocabulary.json",
                      "2f0150b3d759c0fd58cbbcf17ee7caf34d3f19e59fc0ec5d7d7fb7508eddfa0b"),
                  "source.model": ("model.SRC",
                      "3cedc5cbcc740369b76201942a0f096fec7287fee039b55bdb956f301235b914"),
              }},
}
TAGS = {"hi-en": ["hin_Deva", "eng_Latn"], "en-hi": ["eng_Latn", "hin_Deva"]}
MAX_WORDS = 40            # a spoken question or answer, never a page of text
LOAD_WAIT_S = 60.0        # the first load from a slow disk
QUESTION_WAIT_S = 4.0     # a question that is not translated by then uses the word list
REPLY_WAIT_S = 2.0        # a reply that is not translated by then is said in English


# ----------------------------------------------------------------------
# Hinglish in Roman letters -> Devanagari (the model reads Hindi only in Devanagari).
# Everyday grammar words; every other word (names, "phone", "kitchen") stays as it is,
# which the model understands inside a Hindi sentence.
# ----------------------------------------------------------------------
_ROMAN = """
main mai:मैं|mein me:में|mujhe muje:मुझे|mujhse:मुझसे|mera:मेरा|meri:मेरी|mere:मेरे|maine:मैंने|hum:हम|hamara:हमारा|apna:अपना|apni:अपनी|
apne:अपने|tum:तुम|tumhe tumhein:तुम्हें|tumne:तुमने|aap:आप|aapko:आपको|aapne:आपने|ye yeh yah:यह|wo woh vo:वह|is:इस|us:उस|iska:इसका|iski:इसकी|
iske:इसके|isko ise:इसे|isme ismein:इसमें|uska:उसका|uski:उसकी|usko use:उसे|kya:क्या|kyaa:क्या|kahan kahaan kaha:कहाँ|kidhar:किधर|kahin kahi:कहीं|
kaun kon:कौन|kaunsa konsa:कौन सा|kaunsi konsi:कौन सी|kaunse konse:कौन से|sa:सा|si:सी|kis:किस|kisi:किसी|kisne:किसने|kiska:किसका|kiski:किसकी|kab:कब|
kaise:कैसे|kaisa:कैसा|kaisi:कैसी|kitna:कितना|kitni:कितनी|kitne:कितने|kyon kyun kyu:क्यों|hai he:है|hain:हैं|hoon hun hu:हूँ|ho:हो|tha:था|thi:थी|the:थे|
hoga:होगा|hogi:होगी|hua:हुआ|hui:हुई|hue:हुए|ka:का|ki:की|ke:के|ko:को|se:से|par pe:पर|tak:तक|ne:ने|aur:और|ya:या|bhi:भी|hi:ही|to toh:तो|na:ना|
nahi nahin nai:नहीं|mat:मत|koi:कोई|kuch kuchh:कुछ|sab:सब|ek:एक|do:दो|teen:तीन|raha:रहा|rahi:रही|rahe:रहे|gaya:गया|gayi gai:गई|gaye:गए|chala:चला|
chali:चली|karo:करो|kar:कर|kare karein:करें|karna:करना|karke:करके|kiya:किया|kijiye:कीजिए|diya:दिया|di:दी|de:दे|dena:देना|dijiye:दीजिए|lo:लो|le:ले|lena:लेना|
batao:बताओ|bata:बता|bataiye:बताइए|bolo:बोलो|bol:बोल|boliye:बोलिए|bolna:बोलना|suno:सुनो|suna:सुना|sunao:सुनाओ|dekho:देखो|dekh:देख|dikh:दिख|dikha:दिखा|
dikhai:दिखाई|dikhao:दिखाओ|padho:पढ़ो|padh:पढ़|padhkar padhke:पढ़कर|padhna:पढ़ना|likha:लिखा|likhi:लिखी|rakha:रखा|rakhi:रखी|rakhe:रखे|rakh:रख|rakhna:रखना|
rakho:रखो|chhod chod:छोड़|mil:मिल|mila:मिला|mili:मिली|dhoondh dhundh dhoond dhund:ढूंढ|dhoondho dhundho dhoondo dhundo:ढूंढो|dhoondhne dhundhne dhundne:ढूंढने|
khojo:खोजो|khojne:खोजने|talash talaash:तलाश|jaana jana:जाना|jao jaao:जाओ|ja jaa:जा|jaun jaaun:जाऊँ|chalo:चलो|chal:चल|chalna:चलना|pahuncha pahucha:पहुँचा|
pahunchao:पहुँचाओ|aao:आओ|aa:आ|aaya aya:आया|aayi:आई|aaye:आए|chahiye:चाहिए|chahta:चाहता|chahti:चाहती|sakta:सकता|sakti:सकती|sakte:सकते|lag:लग|laga:लगा|lagi:लगी|
madad:मदद|bachao:बचाओ|saamne samne:सामने|aage:आगे|peeche piche:पीछे|baayein baayen baaye bayen:बाएँ|baayin baayi:बाईं|daayein daayen daaye dayen:दाएँ|
daayin daayi:दाईं|dahini:दाहिनी|dahine:दाहिने|taraf tarf:तरफ़|paas pas:पास|aaspaas aspas:आसपास|charon:चारों|upar:ऊपर|neeche niche:नीचे|andar:अंदर|bahar baahar:बाहर|
yahan yaha:यहाँ|wahan waha:वहाँ|theek thik:ठीक|seedha sidha:सीधा|haath hath:हाथ|raasta rasta:रास्ता|raaste raste:रास्ते|rukawat:रुकावट|khatra:ख़तरा|khatre:ख़तरे|khatarnak:ख़तरनाक|jaan:जान|bacha:बचा|bachaiye:बचाइए|aapatkaal aapatkal:आपातकाल|zaroorat zarurat jarurat:ज़रूरत|padi:पड़ी|surakshit:सुरक्षित|
saaf saf:साफ़|khaali khali:खाली|khada:खड़ा|khade:खड़े|khadi:खड़ी|baitha:बैठा|baithe:बैठे|baithne:बैठने|log:लोग|logon:लोगों|aadmi admi:आदमी|aurat:औरत|bachcha baccha:बच्चा|
insaan:इंसान|ghar:घर|kamra:कमरा|kamre:कमरे|rasoi:रसोई|mandir:मंदिर|darwaza darwaja:दरवाज़ा|darwaze:दरवाज़े|khidki:खिड़की|kursi:कुर्सी|kursiyan kursiyaan:कुर्सियाँ|
mez mej:मेज़|bistar:बिस्तर|palang:पलंग|chabi chaabi chabhi:चाबी|chabiyan:चाबियाँ|chashma:चश्मा|botal:बोतल|kitab kitaab:किताब|kitabein:किताबें|joote jute:जूते|
ghadi:घड़ी|chhata chata:छाता|batua:बटुआ|dawai davai:दवाई|dawa:दवा|paani pani:पानी|khana khaana:खाना|cheez chij chiz:चीज़|cheezein:चीज़ें|chitthi:चिट्ठी|kagaz:काग़ज़|
rang:रंग|laal lal:लाल|neela:नीला|neeli:नीली|hara:हरा|hari:हरी|peela:पीला|peeli:पीली|kaala kala:काला|kaali kali:काली|safed:सफ़ेद|bada:बड़ा|badi:बड़ी|chhota chota:छोटा|
rupaye rupaiye rupay:रुपये|paise:पैसे|din:दिन|raat:रात|subah:सुबह|shaam sham:शाम|dopahar:दोपहर|aaj aj:आज|kal:कल|abhi:अभी|waqt:वक़्त|samay:समय|baje:बजे|hafte:हफ़्ते|
tareekh tarikh:तारीख|mahina:महीना|der:देर|doori duri:दूरी|dur:दूर|paanch:पाँच|thoda:थोड़ा|thodi:थोड़ी|bahut:बहुत|zyada jyada:ज़्यादा|kam:कम|zara jara:ज़रा|
dheere dhire:धीरे|tez tej:तेज़|jaldi:जल्दी|band:बंद|chalu:चालू|jal:जल|chulha:चूल्हा|pakad:पकड़|pakda:पकड़ा|gino:गिनो|badla:बदला|badal:बदल|hataya:हटाया|hila:हिला|
gir:गिर|gira:गिरा|giri:गिरी|chot:चोट|dard:दर्द|khoon:खून|musibat:मुसीबत|bulao:बुलाओ|bula:बुला|pata:पता|yaad yad:याद|bhool bhul:भूल|dobara dubara:दोबारा|phir fir:फिर|
matlab:मतलब|naam nam:नाम|kaam:काम|baat:बात|disha:दिशा|baare bare:बारे|liye:लिए|saath sath:साथ|wala vala:वाला|wali vali:वाली|wale vale:वाले|walon:वालों|kripya:कृपया|
rehne rahne:रहने|ruko:रुको|ruk:रुक|chup:चुप|raho:रहो|accha achha acha:अच्छा|haan han:हाँ|kahiye:कहिए|kaho:कहो|khol:खोल|khula:खुला|khuli:खुली
"""
ROMAN = {roman: deva for entry in _ROMAN.replace("\n", "").split("|") if entry
         for roman in entry.split(":")[0].split() for deva in [entry.split(":")[1]]}
# Spelt like an English word, so they do not show that a sentence is Hindi
_ALSO_ENGLISH = set("main me is us the he to do hi par pe ho so hum sab log din band hue kam sham rang jute pas lo na door "
                    "are ya or an am mat mil gale se fir ne le de di ka ki ke ko sa si tak bare baat han ja chal kali "
                    "bula hare hill use ise pani wale mere tum hui".split())
_WORD = re.compile(r"[a-zA-Z]+|[^a-zA-Z]+")


def to_devanagari(text):
    """'mera phone kahan hai' -> 'मेरा phone कहाँ है'. 'kitni door' is दूर; 'ye door' is a door."""
    out, before = [], ""
    for part in _WORD.findall(text or ""):
        word = part.lower()
        if word == "door" and re.search(r"\b(kitni|kitna|se|bahut)\s*$", before):
            part = "दूर"
        else:
            part = ROMAN.get(word, part)
        before += word
        out.append(part)
    return "".join(out)


# ----------------------------------------------------------------------
# The models
# ----------------------------------------------------------------------
def folder(way):
    return os.path.join(FOLDER, way)


def downloaded(way):
    return all(os.path.exists(os.path.join(folder(way), name)) for name in MODELS[way]["files"])


class Job:
    """One sentence at the worker."""

    def __init__(self):
        self._over, self._text = threading.Event(), None

    def finish(self, text):
        self._text = text
        self._over.set()

    def done(self):
        return self._over.is_set()

    def text(self, wait_s=0.0):
        """The translation, or None: not finished in time, or it failed."""
        return self._text if self._over.wait(wait_s) else None


class Worker:
    """The models live in their own process. PyTorch (Whisper, YOLO) and CTranslate2 each bring
    their own copy of Intel's OpenMP library, and on Windows two copies in one process can end the
    program. Apart, a problem in the translator can never stop the obstacle warnings."""

    def __init__(self, command=None, popen=subprocess.Popen):
        self._command = command or [sys.executable, "-m", "hindi_translate", "worker"]
        self._popen, self._lock, self._jobs, self._number, self._process = popen, threading.Lock(), {}, 0, None

    def send(self, **request):
        """A Job; one that has already failed when the worker cannot be reached."""
        job = Job()
        with self._lock:
            try:
                if self._process is None:
                    self._process = self._popen(
                        self._command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8",
                        bufsize=1, cwd=os.path.dirname(os.path.abspath(__file__)),
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                    # sleeps until the worker answers: it takes no time from the camera
                    threading.Thread(target=self._read, args=(self._process,), name="translator", daemon=True).start()
                self._number += 1
                self._jobs[self._number] = job
                self._process.stdin.write(json.dumps(dict(request, id=self._number)) + "\n")
                self._process.stdin.flush()
            except (OSError, ValueError):
                self._jobs.pop(self._number, None)
                job.finish(None)
        return job

    def _read(self, process):
        try:
            for line in process.stdout:
                answer = json.loads(line)
                with self._lock:
                    job = self._jobs.pop(answer["id"], None)
                if job is not None:
                    job.finish(answer["text"])
        except (OSError, ValueError, KeyError):
            pass
        with self._lock:                         # the worker is gone: nobody waits for it
            left, self._jobs = list(self._jobs.values()), {}
        for job in left:
            job.finish(None)

    def alive(self):
        return self._process is not None and self._process.poll() is None


class Translator:
    """One direction, through the worker."""

    def __init__(self, way, worker):
        self.way, self._worker, self._lock, self._loaded, self.failed = way, worker, threading.Lock(), False, None

    def warm(self):
        """Load the model (a few seconds, once). True when it can be used."""
        with self._lock:
            if not self._loaded and self.failed is None:
                if not downloaded(self.way):
                    self.failed = "not downloaded"
                else:
                    said = self._worker.send(way=self.way, load=True).text(LOAD_WAIT_S)
                    self._loaded = said == "ready"
                    self.failed = None if self._loaded else (said or "the translator did not start")
        return self.ready

    @property
    def ready(self):
        return self._loaded and self._worker.alive()

    def start(self, text):
        return self._worker.send(way=self.way, text=text)

    def __call__(self, text):
        return self.start(text).text(QUESTION_WAIT_S)


def tidy(text):
    text = re.sub(r"\s+([,.!?;:।'’])", r"\1", text.replace("▁", " "))      # "who 's here ?" -> "who's here?"
    return re.sub(r"\s+", " ", text).strip()


def work(lines=None, out=None):
    """The worker process: one JSON request per line in, one JSON answer per line out."""
    lines, out = lines or sys.stdin, out or sys.stdout
    sys.stdout = sys.stderr                       # nothing else may be printed between the answers
    models = {}
    for line in lines:
        request = json.loads(line)
        way = request["way"]
        try:
            if way not in models:
                import ctranslate2
                import sentencepiece
                # half the cores at most: the camera loop needs the others
                threads = max(1, min(4, (os.cpu_count() or 2) // 2))
                models[way] = (ctranslate2.Translator(folder(way), device="cpu", compute_type="int8", intra_threads=threads),
                               sentencepiece.SentencePieceProcessor(model_file=os.path.join(folder(way), "source.model")))
            model, pieces = models[way]
            if request.get("load"):
                answer = "ready"
            else:
                tokens = TAGS[way] + pieces.encode(request["text"], out_type=str)
                answer = tidy("".join(model.translate_batch([tokens], beam_size=4, max_decoding_length=120)[0].hypotheses[0]))
        except Exception as e:  # noqa: BLE001
            answer = (str(e) or repr(e)) if request.get("load") else None
        out.write(json.dumps({"id": request["id"], "text": answer}) + "\n")
        out.flush()


_worker = Worker()
to_english = Translator("hi-en", _worker)
to_hindi = Translator("en-hi", _worker)


# ----------------------------------------------------------------------
# Questions: Hindi / Hinglish -> English
# ----------------------------------------------------------------------
_LATER = re.compile(r"\s+at (?:the|this) (?:moment|time)$", re.I)     # "where am i at the moment"
_heard = {}               # the last questions, translated on the listener thread for the main thread


def _slot(text):
    return " ".join((text or "").lower().split())


def is_hindi(text):
    """Devanagari, one sure Hindi word, or two Roman words that are only Hindi ('zara time bata do')."""
    if mc.detect_language(text) != mc.LANG_EN:
        return True
    return len({w for w in re.findall(r"[a-z]+", (text or "").lower()) if w in ROMAN and w not in _ALSO_ENGLISH}) >= 2


def _translated(hindi):
    return _LATER.sub("", (to_english(hindi) or "").strip(" .!?"))


def prepare_question(text):
    """Translate a question before the main loop answers it (listener thread, about 0.4 s).
    The camera never waits for this."""
    try:
        if not is_hindi(text) or mc.detect_mode_switch(text) or len(text.split()) > MAX_WORDS:
            return
        if answers.is_sos_command(mc.normalise(text).text) or not to_english.warm():
            return
        english = _translated(to_devanagari(text))
        if english and not understood(english):
            # Whisper is often one letter off in Hindi. Only now, because "near" can also spoil a right word.
            respelt = " ".join(mc._respell(mc.tokens(to_devanagari(text))))
            again = _translated(respelt) if respelt != text else None
            if again and understood(again):
                english = again
        if english:
            if len(_heard) > 20:
                _heard.clear()
            _heard[_slot(text)] = english
    except Exception as e:  # noqa: BLE001  (the word list still answers)
        print(f"🌐 Translation failed: {e}")


def understood(english):
    """True when SENSE's English side knows what kind of question this is."""
    t = english.lower().strip(" .!?")
    if answers.is_sos_command(t) or gas_watch.is_gas_question(t):
        return True
    intent = answers.classify_intent(t)
    return intent != "WHERE" or qa_parser.parse(t, intent) is not None or bool(re.match(r"(?:where|which way)\b", t)) \
        or qa_text.class_in(t) is not None


_FORGET_HI = re.compile("भूल|हटा|मिटा|डिलीट|delete|forget|bhool|bhul|hata|mita")


# A word that makes a Hindi sentence a question: क्या, कौन, किस, कितना, कब, कहाँ, कैसा, क्यों
_ASKS_HI = re.compile(r"(?<!\S)(?:क्या|कौन|किस(?!ी|ान)|कितन|कब(?!ा)|कहाँ|कहां|किधर|कैस|क्यों|क्यूँ)")
_STATEMENT = re.compile(r"^(?:this|that|it|there|these|those)(?:'s| is| are|'re)\b")
_MINE = re.compile(r"^(?:this|that|it)(?:'s| is) my\b")
_PLACE_Q = re.compile(r"^(?:where|find|take me to)\b")


def list_knows_better(listed, english, text, known_names=None):
    """True when the word list's answer to a sentence it knows beats the translation. Each rule is a
    slip the translator really made on a sentence the word list had right."""
    e, asks = english.lower().strip(" .!?"), bool(_ASKS_HI.search(to_devanagari(text)))
    if listed.text.startswith("this is my "):
        return bool(_MINE.match(e))                   # "ye mera phone hai" teaches; "it's my phone" would not
    if _STATEMENT.match(e):
        return True                                   # the question was lost: "this is a note of how much"
    if listed.text == "how much is this note":
        return "कितन" in to_devanagari(text)          # not "how many notes do I have on hand"
    if listed.text == "is the path clear":
        return answers.is_sos_command(e) or "danger" in e     # "kya aage khatra hai" asks; it is not an SOS
    if listed.text == "what is this":
        return bool(re.match(r"is (?:this|that|it) my\b", e))     # look at it; do not say where the phone is
    if listed.text == "what do you see":
        return bool(re.match(r"what(?:'s| is| does) it looks? like", e))
    if listed.text.startswith("take me to "):         # rooms go by the names SENSE uses, "parents' room"
        return "room" in listed.text and not (asks and "room" not in e)
    if answers.classify_intent(e) != "WHERE" or qa_parser.parse(e, "WHERE") is not None:
        return False
    if listed.text == "how many people":
        return True                                   # "is there anybody"
    if e.startswith("who"):
        return listed.text.startswith("who")
    if _PLACE_Q.match(listed.text):                   # "where is darvaza": a word the translator left alone
        return qa_text.class_in(e) is None and not _has_name(e, known_names)
    return False


def question(text, known_names=None):
    """multilingual_commands.normalise(), for any wording. Same Result."""
    listed = mc.normalise(text, known_names=known_names)
    if listed.status in (mc.MODE, mc.PASSTHROUGH) and not is_hindi(text):
        return listed
    if listed.status == mc.MODE or answers.is_sos_command(listed.text or ""):
        return listed
    english = _heard.get(_slot(text))
    if not english:
        return listed
    if listed.status == mc.TRANSLATED and (not understood(english) or _has_name(listed.text, known_names)):
        return listed             # a name SENSE knows is matched by sound, which a translator cannot do
    if listed.status == mc.TRANSLATED and list_knows_better(listed, english, text, known_names):
        return listed
    if answers.classify_intent(english) == "LEARN" and _ASKS_HI.search(to_devanagari(text)):
        return listed             # a question never teaches a name
    if answers.classify_intent(english) in ("FORGET", "RENAME") and not (
            _FORGET_HI.search(text.lower()) or re.search("नाम|naam|rename", text.lower())):
        return listed             # never delete or rename because of a translation slip
    return mc.Result(english.lower().rstrip(" .!?"), mc.TRANSLATED, mc.detect_language(text))


def _has_name(english, known_names):
    words = set((english or "").lower().split())
    return any(n.lower() in words for n in known_names or () if not n.lower().startswith("my "))


# ----------------------------------------------------------------------
# Replies: English -> Hindi
# ----------------------------------------------------------------------
# A warning, an emergency, money, medicine or "reach out" is spoken from the checked sentences in
# multilingual_tts.py, or in English. A translator may be fluent and still be wrong.
_SAFETY = re.compile(r"^(?:please stop|careful|stop|warning|danger|emergency|caution)\b|\b(?:emergency|guardian|"
                     r"way is clear|go carefully|is safe|expired?|expires|rupees?|"
                     r"reach out|slow down|within reach|lost sight|point the camera|close)\b", re.I)
_LEFT, _RIGHT = re.compile("बाई|बाएँ|बाएं|बाये|बायीं|बायें|बाँई|लेफ्ट"), re.compile("दाई|दाएँ|दाएं|दाये|दायीं|दायें|दाहिन|राइट")
_NOT = re.compile(r"\b(?:no|not|nobody|nothing|never|none|cannot)\b|n't\b", re.I)
_NOT_HI = {"नहीं", "नही", "न", "ना", "मत", "बिना"}
# English word -> what its translation must contain
_KEEP = [(re.compile(r"\b(?:straight|ahead|in front)\b"), re.compile("सीध|सामने|आगे")),
         (re.compile(r"\bbehind\b"), re.compile("पीछे")),
         (re.compile(r"\bturn(?:ing)?\b(?! (?:on|off)\b)"), re.compile("मुड़|मोड़|घूम|घुम|पलट"))]
_NUMBER_WORDS = {"one": "एक", "two": "दो", "three": "तीन", "four": "चार", "five": "पाँच|पांच", "six": "छह|छः|छ:|छे",
                 "seven": "सात", "eight": "आठ", "nine": "नौ", "ten": "दस"}
_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


_ALARM = re.compile(r"^(?:careful|stop|warning|danger|emergency)\b", re.I)


def safe_to_translate(sentence):
    return bool(sentence) and not _SAFETY.search(sentence)


# SENSE speaks as a woman in every hand-written Hindi sentence; the translator says "सकता हूँ"
_FEMININE = [(re.compile(r"ता (हूँ|हूं)"), r"ती \1"), (re.compile(r"(मैं .*)सकता(?!\S)"), r"\1सकती"),
             (re.compile(r"(मैं .*)सकता(?=[।,])"), r"\1सकती"), (re.compile(r"रहा (हूँ|हूं)"), r"रही \1"),
             (re.compile(r"(ूँ|ूं|ऊँ|ऊं)गा(?![ऀ-ॣ])"), r"\1गी"), (re.compile("ः(?=\\s)"), ":")]


def in_senses_voice(hindi):
    for pattern, new in _FEMININE:
        hindi = pattern.sub(new, hindi)
    return hindi


def faithful(english, hindi):
    """Do the facts survive: every number, left and right, and 'not'?"""
    e, h = english.lower(), hindi.translate(_DIGITS)
    if not mc.has_devanagari(h) or sorted(re.findall(r"\d+", e)) != sorted(re.findall(r"\d+", h)):
        return False
    if bool(re.search(r"\bleft\b", e)) != bool(_LEFT.search(h)):
        return False
    if bool(re.search(r"\bright\b(?! now)", e)) != bool(_RIGHT.search(h)):
        return False
    if bool(_NOT.search(e)) != bool(_NOT_HI & set(re.split(r"[\s,।.!?:;]+", h))):
        return False
    if any(en.search(e) and not hi.search(h) for en, hi in _KEEP):
        return False
    return all(re.search(hi, h) for en, hi in _NUMBER_WORDS.items() if en != "one" and re.search(rf"\b{en}\b", e))


class Reply:
    """One reply being translated. The main loop asks done() and never waits."""

    def __init__(self, text, now):
        self.text, self.deadline = text, now + REPLY_WAIT_S
        # (English sentence, its hand-written Hindi or None, the translation being made or None)
        self._parts = []
        for s in re.split(r"(?<=[.!?])\s+", text.strip()):
            known = multilingual_tts.translate_sentence(s, multilingual_tts.HINDI)
            if known is None and not safe_to_translate(s):
                raise ValueError(f"no checked Hindi for '{s}'")
            self._parts.append((s, known, None if known else to_hindi.start(s)))

    def _finished(self):
        return all(job is None or job.done() for _, _, job in self._parts)

    def done(self, now):
        return now > self.deadline or self._finished()

    def hindi(self):
        """The Hindi reply, or None: too slow, or a fact was lost."""
        try:
            if not self._finished():
                return None
            out = []
            for english, known, job in self._parts:
                if known:
                    out.append(known.rstrip("।.") + "।")
                    continue
                hindi = job.text()
                if hindi is None:
                    return None
                if not faithful(english, hindi):
                    print(f"🌐 Said in English, the translation lost a fact: '{english}' -> '{hindi}'")
                    return None
                out.append(in_senses_voice(hindi))
            return " ".join(out)
        except Exception as e:  # noqa: BLE001
            print(f"🌐 Reply translation failed: {e}")
            return None


def start_reply(text, now):
    """A Reply, or None when this message is not for the translator (it is said in English)."""
    try:
        if not to_hindi.ready or not text or len(text.split()) > MAX_WORDS * 2 or _ALARM.match(text):
            return None
        return Reply(text, now)
    except ValueError:
        return None
    except Exception as e:  # noqa: BLE001
        print(f"🌐 Reply translation failed: {e}")
        return None


# ----------------------------------------------------------------------
# Download and check
# ----------------------------------------------------------------------
def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def download(way, get=None):
    """Fetch what is missing. A file whose checksum is wrong is never kept."""
    import urllib.request
    get = get or urllib.request.urlretrieve
    m = MODELS[way]
    os.makedirs(folder(way), exist_ok=True)
    for name, (path, sha) in m["files"].items():
        to = os.path.join(folder(way), name)
        if os.path.exists(to) and _sha256(to) == sha:
            continue
        print(f"Downloading {way} {name} ...")
        get(_URL.format(repo=m["repo"], revision=m["revision"], path=path), to + ".part")
        if _sha256(to + ".part") != sha:
            os.remove(to + ".part")
            raise ValueError(f"{path} did not arrive complete. Please try again.")
        os.replace(to + ".part", to)


def status_note():
    """One line for the terminal when Hindi or Hinglish is on."""
    missing = [t.failed for t in (to_english, to_hindi) if not t.warm()]
    if not missing:
        return "🌐 Hindi translator ready: any wording is understood."
    return (f"🌐 Hindi translator off ({missing[0]}). Only the built-in phrases work. Once, with internet: "
            "pip install ctranslate2 sentencepiece, then python -m hindi_translate prepare")


def _main(argv):
    if argv == ["worker"]:
        work()
        return 0
    if argv == ["prepare"]:
        for way in MODELS:
            download(way)
        print(status_note())
        return 0 if to_english.ready and to_hindi.ready else 1
    if argv:
        prepare_question(" ".join(argv))
        print(question(" ".join(argv)))
        return 0
    print("python -m hindi_translate prepare | <a Hindi or Hinglish sentence>")
    return 2


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))
