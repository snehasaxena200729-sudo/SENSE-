"""
phrases.py - is this sentence "take me to my <item>" or "take me there"? (pure functions)

    parse("take me to my phone")                -> (GO, "my phone")
    parse("guide me back to where I left my keys") -> (GO, "my keys")
    parse("take me there") / ("take me to it")  -> (THERE, None)
    parse("yes please")                         -> (YES, None)   only means something
                                                                  right after an offer
    parse("mere phone tak le chalo")            -> (GO, "my phone")
    parse("wahan le chalo")                     -> (THERE, None)
    parse("what time is it")                    -> None

The caller decides whether the item is something SENSE remembers. Rooms and
places on the floor plan ("take me to the kitchen") are answered earlier by
mapping/ and never reach this code in SENSE; parse() still returns them as GO,
and LostFound.handle() lets them go.
"""

import re

import multilingual_commands as mc

GO, THERE, YES = "go", "there", "yes"

_LEAD = (r"^(?:(?:ok|okay|hey|sense|please|now|so|and|then|yes|yeah|yep|haan|alright|right|good|great)[\s,]+)*"
         r"(?:(?:can|could|would|will) you\s+(?:please\s+)?)?(?:please\s+)?")
_TAIL = r"(?:\s+(?:please|now|again|right now|for me))*$"
_GO = re.compile(_LEAD + r"(?:take|guide|lead|walk|bring|get|show|help|navigate|direct) me(?: back| again)?"
                 r"(?: the way)?(?:\s+(?:to|towards?|till|until|up to|over to|back to|near|next to))\s+"
                 r"(?P<rest>.+?)" + _TAIL)
_GO2 = re.compile(_LEAD + r"(?:how (?:do|can|should) i (?:get|go|walk) (?:back )?to|show me the way to|"
                  r"show me how to get to|navigate to|help me (?:get|go|walk) (?:back )?to|i want to go (?:back )?to|"
                  r"i need to go (?:back )?to|go back to|let's go to|lets go to|walk to|go to)\s+"
                  r"(?P<rest>.+?)" + _TAIL)
_THERE_SOLO = re.compile(_LEAD + r"(?:(?:take|guide|lead|walk|bring|get) me (?:there|over there|to it|to that|back there)"
                         r"|go there|let's go there|lets go there|let's go|lets go|take me|show me the way|show me where)"
                         + _TAIL)
_YES = re.compile(r"^(?:yes|yeah|yep|yup|sure|ok|okay|please|haan|ha|ji|haan ji|ji haan|theek hai|thik hai|do it|"
                  r"yes please|please do|yes do it|okay please|ok please|sure please|go ahead|yes go ahead|"
                  r"of course|haan please|yes take me)[.!]*$")
THERE_WORDS = {"it", "there", "that", "that place", "that room", "that spot", "the place", "its place",
               "where it is", "where it was", "where it's", "where its", "where i left it", "where i put it",
               "where i kept it", "where you saw it", "where you last saw it", "over there", "it please"}
_LEFT = re.compile(r"^(?:the (?:place|spot|room) )?where (?:i |you )?(?:last )?"
                   r"(?:left|put|kept|keep|placed|dropped|set|forgot|saw|seen|had|last saw|last left|last put)"
                   r"(?: down)? (?P<item>.+?)(?: down| last| before| earlier)?$")
_WHERE_IS = re.compile(r"^(?:the (?:place|spot|room) )?where (?P<item>.+?) (?:is|was|are|were|is kept|was kept|"
                       r"is lying|was lying|is now)$")
_PUNCT = re.compile(r"[?!.,;:\"“”]+")


def clean(text):
    t = (text or "").lower().replace("’", "'")
    t = _PUNCT.sub(" ", t)
    return re.sub(r"\s+", " ", t).strip()


def _item_words(rest):
    """'where I left my phone' -> 'my phone'; 'it' -> None (THERE); 'my phone' -> 'my phone'."""
    r = rest.strip()
    r = re.sub(r"^(?:back to |to )", "", r)
    if r in THERE_WORDS:
        return THERE, None
    for rx in (_LEFT, _WHERE_IS):
        m = rx.match(r)
        if m:
            item = m.group("item").strip()
            if item in THERE_WORDS or item in ("it", "them", "that"):
                return THERE, None
            return GO, item
    return GO, r


# ---------------------------------------------------------------- Hinglish / Hindi
_LE = mc._keys("le", "lekar", "ले", "लेकर", "leke", "lejao", "lechalo")
_THERE_HI = mc._keys("vahan", "wahan", "vaha", "waha", "vahaan", "wahaan", "udhar", "udher", "vahin", "wahin",
                     "वहाँ", "वहां", "वहा", "उधर", "वहीं")
_TO_HI = mc._keys("tak", "pas", "paas", "taraf", "तक", "पास", "तरफ")
_PLACE_HI = mc._keys("jagah", "jaga", "जगह")


def _hinglish(text):
    toks = [mc._key(t) for t in mc.tokens(text)]
    if not toks or not (set(toks) & mc.GO):
        return None
    if not (set(toks) & (_LE | _TO_HI)) and "pahunchao" not in toks and "pahuchao" not in toks \
            and "पहुंचाओ" not in toks and "पहुँचाओ" not in toks:
        return None
    obj = None
    for i, t in enumerate(toks):
        en = mc.OBJECT_KEYS.get(t)
        if en:
            obj = en
            before = toks[max(0, i - 2):i]
            qual = [q for q, keys in mc.QUALIFIERS.items() if set(before) & keys]
            if qual:
                obj = f"{qual[0]} {en}"
            break
    if obj:
        mine = bool(set(toks) & mc.MY)
        return GO, (f"my {obj}" if mine else obj)
    if set(toks) & _THERE_HI or set(toks) & _PLACE_HI:
        return THERE, None
    return None


def parse(text):
    """(GO, item words) | (THERE, None) | (YES, None) | None. Never raises."""
    try:
        t = clean(text)
        if not t:
            return None
        if _YES.match(t):
            return YES, None
        if _THERE_SOLO.match(t):
            return THERE, None
        m = _GO.match(t) or _GO2.match(t)
        if m:
            kind, item = _item_words(m.group("rest"))
            if kind == GO and (not item or len(item.split()) > 6):
                return None
            return kind, item
        if mc.has_devanagari(text) or not t.isascii() or re.search(r"\b(?:le|chalo|pahunchao|tak|wahan|vahan)\b", t):
            return _hinglish(text)
        return None
    except Exception:   # noqa: BLE001  never block a command
        return None
