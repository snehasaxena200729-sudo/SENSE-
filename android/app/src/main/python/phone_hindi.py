"""Hindi and Hinglish for the sentences that only the phone says: what stands in the way, and the way through the home."""
import re

SIDE = {"right": ("दाईं", "daayin"), "left": ("बाईं", "baayin")}
WHAT = {"wall": ("दीवार", "deewar", "f"), "something": ("कुछ", "kuch", "m"),
        "maybe something small on the floor": ("फ़र्श पर शायद कोई छोटी चीज़", "farsh par shayad koi chhoti cheez", "f"),
        "something low on the floor": ("फ़र्श पर कोई नीची चीज़", "farsh par koi neechi cheez", "f"),
        "something low": ("कोई नीची चीज़", "koi neechi cheez", "f"),
        "something at chest height": ("छाती की ऊँचाई पर कुछ", "chhaati ki oonchai par kuch", "m"),
        "something at head height": ("सिर की ऊँचाई पर कुछ", "sir ki oonchai par kuch", "m")}
TURNS = {"turn right": ("दाईं ओर मुड़िए", "Daayin taraf mudiye"), "turn left": ("बाईं ओर मुड़िए", "Baayin taraf mudiye"),
         "turn around": ("पीछे घूम जाइए", "Peeche ghoom jaiye"),
         "turn halfway to your right": ("थोड़ा दाईं ओर मुड़िए", "Thoda daayin taraf mudiye"),
         "turn halfway to your left": ("थोड़ा बाईं ओर मुड़िए", "Thoda baayin taraf mudiye"),
         "turn sharp right, between right and turning around": ("दाईं ओर ज़्यादा मुड़िए", "Daayin taraf zyada mudiye"),
         "turn sharp left, between left and turning around": ("बाईं ओर ज़्यादा मुड़िए", "Baayin taraf zyada mudiye")}
OTHERS = {
    "turn slowly in a circle so that i can look around, or double tap and say where you are, for example: i am at the main gate":
        ("धीरे-धीरे गोल घूमिए ताकि मैं देख सकूँ, या दो बार टैप करके बताइए कि आप कहाँ हैं",
         "Dheere dheere gol ghoomiye taaki main dekh sakoon, ya do baar tap karke bataiye ki aap kahan hain"),
    "turn slowly in a circle so that i can see where exactly":
        ("धीरे-धीरे गोल घूमिए ताकि मैं ठीक जगह देख सकूँ", "Dheere dheere gol ghoomiye taaki main theek jagah dekh sakoon"),
    "i don't know yet where we are": ("मुझे अभी नहीं पता कि हम कहाँ हैं", "Mujhe abhi nahi pata ki hum kahan hain"),
    "now i know where we are": ("अब मुझे पता है कि हम कहाँ हैं", "Ab mujhe pata hai ki hum kahan hain"),
    "i still can't tell where we are": ("मुझे अब भी नहीं पता कि हम कहाँ हैं", "Mujhe ab bhi nahi pata ki hum kahan hain"),
    "turn slowly, or double tap and say where you are, for example: i am at the main gate":
        ("धीरे-धीरे घूमिए, या दो बार टैप करके बताइए कि आप कहाँ हैं", "Dheere dheere ghoomiye, ya do baar tap karke bataiye ki aap kahan hain"),
    "i am not sure where we are any more": ("अब मुझे पक्का नहीं पता कि हम कहाँ हैं", "Ab mujhe pakka nahi pata ki hum kahan hain"),
    "please stand still and turn slowly, so that i can look around":
        ("रुक जाइए और धीरे-धीरे घूमिए, ताकि मैं देख सकूँ", "Ruk jaiye aur dheere dheere ghoomiye, taaki main dekh sakoon"),
}


def _ix(lang):
    from multilingual_tts import HINDI
    return 0 if lang == HINDI else 1


def _what(text, lang):
    import multilingual_tts as t
    text = text.strip()
    if text in WHAT:
        return WHAT[text][_ix(lang)], WHAT[text][2]
    m = re.match(r"^corner of the (.+)$", text)
    if m:
        noun, _ = t._noun(m[1], lang)
        return noun and noun + (" का कोना", " ka kona")[_ix(lang)], "m"
    return t._noun(text, lang)


def place(text, lang):
    """A place of the home map in Hindi, or its own name."""
    import multilingual_tts as t
    n = re.sub(r"^the ", "", text.strip())
    return t._room(n, lang) or t._noun(n, lang)[0] or re.sub(r"^your ", ("आपका ", "aapka ")[_ix(lang)], n)


def _careful(m, lang):
    noun, g = _what(m["what"], lang)
    if noun is None:
        return None
    side = m["side"] and SIDE[m["side"]][_ix(lang)]
    if _ix(lang) == 0:
        return f"सावधान, {m['n']} फ़ुट आगे{f', थोड़ा {side} ओर,' if side else ''} {noun} है"
    return f"Savdhaan, {m['n']} feet aage{f', thoda {side} taraf,' if side else ''} {noun} hai"


def _in_front(m, lang):
    noun, _ = _what(m["what"], lang)
    return noun and noun + (" ठीक आपके सामने है", " theek aapke saamne hai")[_ix(lang)]


def _at_feet(m, lang):
    noun, _ = _what(m["what"], lang)
    return noun and noun + (" आपके पैरों के पास है", " aapke pairon ke paas hai")[_ix(lang)]


def _walk(m, lang):
    n = m["n"]
    door = m["door"] and place(m["door"], lang)
    if _ix(lang) == 0:
        return f"लगभग {n} कदम सीधे चलिए" + (f", {door} के दरवाज़े तक" if door else "")
    return f"Lagbhag {n} kadam seedhe chaliye" + (f", {door} ke darwaze tak" if door else "")


def _take(m, lang):
    p = place(m["place"], lang)
    return (f"मैं आपको {p} तक ले चलता हूँ, लगभग {m['n']} कदम" if _ix(lang) == 0
            else f"Main aapko {p} tak le chalta hoon, lagbhag {m['n']} kadam")


def _arrived(m, lang):
    p = place(m["place"], lang)
    return f"आप {p} पहुँच गए हैं" if _ix(lang) == 0 else f"Aap {p} pahunch gaye hain"


def _you_are(m, lang):
    p, near = place(m["place"], lang), m["near"] and place(m["near"], lang)
    if _ix(lang) == 0:
        return f"आप {p} में हैं" + (f", {near} के पास" if near else "")
    return f"Aap {p} mein hain" + (f", {near} ke paas" if near else "")


def _okay(m, lang):
    return ("ठीक है, " if _ix(lang) == 0 else "Theek hai, ") + place(m["place"], lang)


def _back(m, lang):
    p = place(m["place"], lang)
    return (f"पहले {p} की ओर पीठ करके सीधे खड़े रहिए" if _ix(lang) == 0
            else f"Pehle {p} ki taraf peeth karke seedhe khade rahiye")


PATTERNS = (
    (r"^careful, (?P<what>.+?) (?P<n>\d+) feet ahead(?:, a little to the (?P<side>left|right))?$", _careful),
    (r"^(?P<what>wall|something.*?|corner of the .+?|[a-z ]+?) right in front of you$", _in_front),
    (r"^(?P<what>[a-z ]+?) at your feet$", _at_feet),
    (r"^walk straight about (?P<n>\d+) steps?(?:, to the door of (?P<door>.+))?$", _walk),
    (r"^i take you to (?P<place>.+), about (?P<n>\d+) steps$", _take),
    (r"^you have arrived at (?P<place>.+)$", _arrived),
    (r"^you are in (?P<place>(?:the|your) .+?)(?:, near (?P<near>.+))?$", _you_are),
    (r"^okay, (?P<place>(?:the|your) .+)$", _okay),
    (r"^first stand with your back to (?P<place>.+), and stand still$", _back),
)


def add():
    import multilingual_tts as t
    t.FIXED.update({k: v for k, v in {**TURNS, **OTHERS}.items() if k not in t.FIXED})
    t.FIXED.setdefault("you have arrived", ("आप पहुँच गए हैं", "Aap pahunch gaye hain"))
    t.PATTERNS.extend((re.compile(rx), build) for rx, build in PATTERNS)
