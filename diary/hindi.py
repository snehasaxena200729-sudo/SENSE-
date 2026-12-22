"""diary/hindi.py - the diary's sentences in Hindi / Hinglish, for multilingual_tts.py.

multilingual_tts translates a reply only when EVERY sentence is known; these are the diary's
sentence shapes (diary/words.py, diary/manager.py). Names, tasks and notes are kept as the
user said them, as the reminder sentences do. Pure regular expressions, no imports from
multilingual_tts (it imports this file).

Each builder gets the match and the language ("hindi" / "hinglish") and returns the text,
or None (then the whole reply is said in English).
"""

import re

_CLOCK = r"(?P<h>\d{1,2})(?::(?P<m>\d{2}))? (?P<ap>am|pm)"


def _i(lang):
    return 0 if lang == "hindi" else 1


def _clock(m, lang):
    """'9 pm' -> 'रात 9 बजे' / 'raat 9 baje' (as multilingual_tts says reminder times)."""
    h, mins, ap = int(m["h"]), m["m"], m["ap"]
    h24 = h % 12 + (12 if ap == "pm" else 0)
    part = ("सुबह", "subah") if 4 <= h24 < 12 else ("दोपहर", "dopahar") if 12 <= h24 < 16 else \
        ("शाम", "shaam") if 16 <= h24 < 19 else ("रात", "raat")
    t = f"{h}:{mins}" if mins else f"{h}"
    return f"{part[_i(lang)]} {t} {'बजे' if lang == 'hindi' else 'baje'}"


_AMOUNT = re.compile(r"^(?:(?P<r>[\d,]+) rupees?)?(?: ?(?P<p>\d+) paise)?$")


def _amount(text, lang):
    """'250 rupees' -> '250 रुपये'; '99 rupees 50 paise' -> '99 रुपये 50 पैसे'; None if not an amount."""
    m = _AMOUNT.match((text or "").strip())
    if not m or not (m["r"] or m["p"]):
        return None
    out = []
    if m["r"]:
        one = m["r"] == "1"
        out.append(f"{m['r']} " + (("रुपया" if one else "रुपये") if lang == "hindi" else ("rupaya" if one else "rupaye")))
    if m["p"]:
        out.append(f"{m['p']} " + ("पैसे" if lang == "hindi" else "paise"))
    return " ".join(out)


def _two(hi, en, lang):
    return hi if lang == "hindi" else en[:1].upper() + en[1:]


# "took your medicine" back to the task as set ("take your medicine")
def _base_task(past_task):
    from .words import BASE
    w = past_task.split()
    if w and w[0] in BASE:
        return " ".join([BASE[w[0]]] + w[1:])
    return past_task


def _medicine(text):
    from .words import is_medicine
    return is_medicine(text)


def _done(m, lang):            # "At 9 AM, you took your medicine" / "At 6 PM, you called mom"
    c = _clock(m, lang)
    task = m["task"]
    if _medicine(task):
        return _two(f"{c} आपने दवाई ली", f"{c} aapne dawai li", lang)
    task = _base_task(task)
    return _two(f"{c}: {task}, यह हो गया", f"{c}: {task}, yeh ho gaya", lang)


def _marked(m, lang):          # "At 9 AM, you marked done: dawai lena"
    c = _clock(m, lang)
    return _two(f"{c}: {m['task']}, यह हो गया", f"{c}: {m['task']}, yeh ho gaya", lang)


def _no_answer(m, lang):
    c = _clock(m, lang)
    return _two(f"{c} {m['task']} वाले रिमाइंडर का कोई जवाब नहीं मिला",
                f"{c} {m['task']} wale reminder ka koi jawab nahin mila", lang)


def _missed(m, lang):
    c = _clock(m, lang)
    return _two(f"{c} का {m['task']} वाला रिमाइंडर छूट गया, क्योंकि मैं बंद थी",
                f"{c} ka {m['task']} wala reminder chhoot gaya, kyunki main band thi", lang)


def _visit(m, lang):
    c = _clock(m, lang)
    return _two(f"{c} {m['name']} यहाँ थे", f"{c} {m['name']} yahan the", lang)


def _regular(m, lang):
    c = _clock(m, lang)
    return _two(f"{c} से {m['name']} बीच-बीच में यहाँ थे", f"{c} se {m['name']} beech-beech mein yahan the", lang)


def _stranger(m, lang):
    c = _clock(m, lang)
    if m["n"]:
        return _two(f"{c} {m['n']} अनजान लोग यहाँ थे", f"{c} {m['n']} anjaan log yahan the", lang)
    return _two(f"{c} कोई अनजान व्यक्ति यहाँ था", f"{c} koi anjaan vyakti yahan tha", lang)


def _money_line(m, lang, hi_with, hi_without, en_with, en_without):
    c, amt = _clock(m, lang), _amount(m["amt"], lang)
    if amt is None:
        return None
    who = m.groupdict().get("who")
    if who:
        return _two(hi_with.format(c=c, amt=amt, who=who), en_with.format(c=c, amt=amt, who=who), lang)
    return _two(hi_without.format(c=c, amt=amt), en_without.format(c=c, amt=amt), lang)


def _paid(m, lang):
    return _money_line(m, lang, "{c} आपने {who} को {amt} दिए", "{c} आपने {amt} दिए",
                       "{c} aapne {who} ko {amt} diye", "{c} aapne {amt} diye")


def _received(m, lang):
    return _money_line(m, lang, "{c} आपको {who} से {amt} मिले", "{c} आपको {amt} मिले",
                       "{c} aapko {who} se {amt} mile", "{c} aapko {amt} mile")


def _refund(m, lang):
    return _money_line(m, lang, "{c} आपको {who} से {amt} का रिफ़ंड मिला", "{c} आपको {amt} का रिफ़ंड मिला",
                       "{c} aapko {who} se {amt} ka refund mila", "{c} aapko {amt} ka refund mila")


def _failed(m, lang):
    return _money_line(m, lang, "{c} {who} को {amt} का पेमेंट नहीं हो पाया", "{c} {amt} का पेमेंट नहीं हो पाया",
                       "{c} {who} ko {amt} ka payment nahin ho paaya", "{c} {amt} ka payment nahin ho paaya")


def _request(m, lang):
    c = _clock(m, lang)
    amt = _amount(m["amt"], lang) if m["amt"] else ""
    if m["amt"] and amt is None:
        return None
    what = (f"{amt} " if amt else "")
    if m["who"]:
        return _two(f"{c} {m['who']} ने आपसे {what}पैसे माँगे", f"{c} {m['who']} ne aapse {what}paise maange", lang)
    return _two(f"{c} आपसे {what}पैसे माँगे गए", f"{c} aapse {what}paise maange gaye", lang)


def _opened(m, lang):
    c = _clock(m, lang)
    amt = _amount(m["amt"], lang) if m["amt"] else None
    if m["amt"] and amt is None:
        return None
    what = _two(f"{amt} का पेमेंट" if amt else "एक पेमेंट", f"{amt} ka payment" if amt else "ek payment", lang)
    to = (_two(f"{m['who']} को ", f"{m['who']} ko ", lang) if m["who"] else "")
    return _two(f"{c} आपने फ़ोन पर {to}{what} खोला, पर उसके हो जाने का कोई मैसेज नहीं आया",
                f"{c} aapne phone par {to}{what} khola, par uske ho jaane ka koi message nahin aaya", lang)


def _sos(m, lang):
    c = _clock(m, lang)
    tail = m["tail"] or ""
    hi = {"": "", ", and your guardian was told": ", और आपके गार्डियन को बता दिया गया",
          ", but the alert could not be sent": ", पर अलर्ट नहीं भेजा जा सका"}
    en = {"": "", ", and your guardian was told": ", aur aapke guardian ko bata diya gaya",
          ", but the alert could not be sent": ", par alert nahin bheja ja saka"}
    return _two(f"{c} आपने मदद माँगी{hi[tail]}", f"{c} aapne madad maangi{en[tail]}", lang)


def _sos_dash(m, lang):
    c = _clock(m, lang)
    return _two(f"{c} डैशबोर्ड से इमरजेंसी अलर्ट भेजा गया", f"{c} dashboard se emergency alert bheja gaya", lang)


def _note(m, lang):
    c = _clock(m, lang)
    if m["g"]:
        return _two(f"{c} आपके गार्डियन ने लिखा: {m['text']}", f"{c} aapke guardian ne likha: {m['text']}", lang)
    return _two(f"{c} आपने लिखवाया: {m['text']}", f"{c} aapne likhwaya: {m['text']}", lang)


def _wrote(m, lang):
    return _two(f"ठीक है, मैंने आपकी डायरी में लिख लिया: {m['text']}",
                f"Theek hai, maine aapki diary mein likh liya: {m['text']}", lang)


def _total(m, lang):
    amt = _amount(m["amt"], lang)
    if amt is None:
        return None
    day = _two("आज" if m["d"] == "today" else "कल", "aaj" if m["d"] == "today" else "kal", lang)
    return _two(f"{day} आपने कुल {amt} दिए", f"{day} aapne kul {amt} diye", lang)


def _more(m, lang):
    n = m["n"]
    return _two(f"अभी {n} बातें और हैं" if n != "1" else "अभी एक बात और है",
                f"Abhi {n} baatein aur hain" if n != "1" else "Abhi ek baat aur hai", lang)


def _and_more(m, lang):
    return _two(f"और {m['n']} भी", f"Aur {m['n']} bhi", lang)


def _night_on(m, lang):
    return _two(f"रोज़ {_clock(m, lang)} मैं आपको आपके दिन का हाल सुनाऊँगी",
                f"Roz {_clock(m, lang)} main aapko aapke din ka haal sunaungi", lang)


def _not_yet(m, lang):
    return _two(f"{m['task']} का रिमाइंडर {_clock(m, lang)} है", f"{m['task']} ka reminder {_clock(m, lang)} hai", lang)


def _no_record(m, lang):
    day = _two("आज" if m["d"] == "today" else "कल", "aaj" if m["d"] == "today" else "kal", lang)
    return _two(f"मेरे पास {day} दवाई लेने का कोई रिकॉर्ड नहीं है", f"Mere paas {day} dawai lene ka koi record nahin hai", lang)


def _deleted(m, lang):
    n = m["n"]
    return _two(f"ठीक है, मैंने आज के {n} डायरी नोट मिटा दिए", f"Theek hai, maine aaj ke {n} diary note mita diye", lang)


_AT = r"^at " + _CLOCK + r", "
PATTERNS = [
    (re.compile(_AT + r"you marked done: (?P<task>.+)$"), _marked),
    (re.compile(_AT + r"the reminder to (?P<task>.+) got no answer$"), _no_answer),
    (re.compile(_AT + r"you missed the reminder to (?P<task>.+), because i was off$"), _missed),
    (re.compile(_AT + r"someone i didn't recognise was here$"), lambda m, l: _stranger(dict(m.groupdict(), n=None), l)),
    (re.compile(_AT + r"(?P<n>\d+) people i didn't recognise were here$"), _stranger),
    (re.compile(_AT + r"you paid (?P<amt>.+?)(?: to (?P<who>.+))?$"), _paid),
    (re.compile(_AT + r"you received (?P<amt>.+?)(?: from (?P<who>.+))?$"), _received),
    (re.compile(_AT + r"you got a refund of (?P<amt>.+?)(?: from (?P<who>.+))?$"), _refund),
    (re.compile(_AT + r"a payment of (?P<amt>.+?)(?: to (?P<who>.+))? failed$"), _failed),
    (re.compile(_AT + r"(?:(?P<who>.+) asked you for money|you got a request for money)(?:, (?P<amt>.+))?$"), _request),
    (re.compile(_AT + r"you opened (?:a payment of (?P<amt>.+?)|a payment)(?: to (?P<who>.+?))? on your phone, "
                r"but i got no message that it went through$"), _opened),
    (re.compile(_AT + r"an emergency alert was raised from the dashboard$"), _sos_dash),
    (re.compile(_AT + r"you asked for help(?P<tail>, and your guardian was told|, but the alert could not be sent)?$"), _sos),
    (re.compile(_AT + r"(?:(?P<g>your guardian)|you) noted: (?P<text>.+)$"), _note),
    (re.compile(_AT + r"you (?P<task>(?:took|drank|ate|had|went|did|gave|bought|paid|fed|put|got|made|read|sent|brought|"
                r"met|slept|wore|wrote|swept|shut|set|kept|left|ran|swam|sang|prayed|[a-z]+ed|[a-z]+ied)\b.*)$"), _done),
    (re.compile(_AT + r"(?P<name>.+) was here$"), _visit),
    (re.compile(r"^from " + _CLOCK + r", (?P<name>.+) was here on and off$"), _regular),
    (re.compile(r"^okay, i wrote it in your diary: (?P<text>.+)$"), _wrote),
    (re.compile(r"^altogether, you paid (?P<amt>.+) (?P<d>today|yesterday)$"), _total),
    (re.compile(r"^there (?:is|are) (?P<n>\d+) more$"), _more),
    (re.compile(r"^and (?P<n>\d+) more$"), _and_more),
    (re.compile(r"^okay\. every night at " + _CLOCK + r", i'll tell you about your day$"), _night_on),
    (re.compile(r"^every night at " + _CLOCK + r", i'll tell you about your day$"), _night_on),
    (re.compile(r"^your reminder to (?P<task>.+) is at " + _CLOCK + r"$"), _not_yet),
    (re.compile(r"^i have no record that you took your medicine (?P<d>today|yesterday)$"), _no_record),
    (re.compile(r"^okay, i deleted today's (?P<n>\d+) diary notes$"), _deleted),
]

# (Hindi, Hinglish) for whole sentences, lower case, no final full stop
FIXED = {
    "here is your day so far": ("आज का अब तक का हाल सुनिए", "Aaj ka ab tak ka haal suniye"),
    "here is your day": ("आज का हाल सुनिए", "Aaj ka haal suniye"),
    "good evening": ("शुभ संध्या", "Good evening"),
    "here is yesterday": ("कल का हाल सुनिए", "Kal ka haal suniye"),
    "say: tell me more": ("और सुनने के लिए कहिए: और बताओ", "Aur sunne ke liye kahiye: aur batao"),
    "that's all": ("बस इतना ही", "Bas itna hi"),
    "yes": ("हाँ", "Haan"),
    "not yet": ("अभी नहीं", "Abhi nahin"),
    "i have nothing in your diary for today yet": ("आज की डायरी में अभी कुछ नहीं है", "Aaj ki diary mein abhi kuch nahin hai"),
    "i have nothing in your diary for yesterday": ("कल की डायरी में कुछ नहीं है", "Kal ki diary mein kuch nahin hai"),
    "i write down reminders you finish, people i recognise, payments, and notes you ask me to keep": (
        "मैं पूरे हुए रिमाइंडर, पहचाने हुए लोग, पेमेंट, और आपके कहे नोट लिखती हूँ",
        "Main poore hue reminder, pehchaane hue log, payment, aur aapke kahe note likhti hoon"),
    "i have no payments in your diary for today": ("आज की डायरी में कोई पेमेंट नहीं है", "Aaj ki diary mein koi payment nahin hai"),
    "i have no payments in your diary for yesterday": ("कल की डायरी में कोई पेमेंट नहीं है", "Kal ki diary mein koi payment nahin hai"),
    "i have no record of medicine today": ("आज दवाई का कोई रिकॉर्ड नहीं है", "Aaj dawai ka koi record nahin hai"),
    "i have no record of medicine yesterday": ("कल दवाई का कोई रिकॉर्ड नहीं है", "Kal dawai ka koi record nahin hai"),
    "i only know when you say done to a medicine reminder, or ask me to note it": (
        "मुझे तभी पता चलता है जब आप दवाई के रिमाइंडर पर 'हो गया' कहें, या मुझसे लिखवाएँ",
        "Mujhe tabhi pata chalta hai jab aap dawai ke reminder par 'ho gaya' kahein, ya mujhse likhwayein"),
    "what should i write in your diary?": ("आपकी डायरी में क्या लिखूँ", "Aapki diary mein kya likhoon"),
    "say for example: i paid the milkman 60 rupees": ("जैसे कहिए: मैंने दूधवाले को 60 रुपये दिए",
                                                      "Jaise kahiye: maine doodhwale ko 60 rupaye diye"),
    "okay, i didn't write anything": ("ठीक है, मैंने कुछ नहीं लिखा", "Theek hai, maine kuch nahin likha"),
    "okay, i won't read your diary at night": ("ठीक है, मैं रात को आपकी डायरी नहीं सुनाऊँगी",
                                               "Theek hai, main raat ko aapki diary nahin sunaungi"),
    "i can read your diary at night between 5 pm and midnight": ("मैं शाम 5 बजे से आधी रात तक आपकी डायरी सुना सकती हूँ",
                                                                  "Main shaam 5 baje se aadhi raat tak aapki diary suna sakti hoon"),
    "say for example: every night at 9 pm": ("जैसे कहिए: रोज़ रात 9 बजे मेरी डायरी सुनाना",
                                              "Jaise kahiye: roz raat 9 baje meri diary sunana"),
    "there are no diary notes today": ("आज कोई डायरी नोट नहीं है", "Aaj koi diary note nahin hai"),
    "okay, i deleted today's diary note": ("ठीक है, मैंने आज का डायरी नोट मिटा दिया", "Theek hai, maine aaj ka diary note mita diya"),
}
