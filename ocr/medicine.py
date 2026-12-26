"""
ocr/medicine.py - find the expiry (and manufacturing) date in what Tesseract read.

Medicine strips and boxes in India print dates in a handful of ways:

    EXP. 03/2027      Exp.Date: MAR.2027     EXPIRY 03-27      USE BEFORE 03 2027
    MFG. 04/2025      Mfd: APR 2025          M.Date 04/25      BEST BEFORE 24 MONTHS FROM MFG

Only a date that comes right after an EXP / MFG word is used. A date on its own
is never called an expiry date: on a strip that also has a batch number, a
licence number and a price, guessing which number is the date is how a wrong
answer gets spoken as fact.

A month-and-year expiry means "use until the end of that month", which is how
Indian labels are meant (Drugs and Cosmetics Rules: "Expiry: month and year").

Everything is pure Python on the words OCR already returned: no extra
Tesseract run, nothing that could slow the camera loop.
"""

import calendar
import re
from collections import namedtuple
from datetime import date

MedDate = namedtuple("MedDate", "kind year month day raw sure")   # kind: "expiry" | "mfg"

MONTHS = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "jul": 7, "aug": 8,
          "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dec": 12}
_MONTH_RE = r"(jan|feb|mar|apr|may|jun|jul|aug|sept|sep|oct|nov|dec)[a-z]*"

# The label words. OCR often reads "EXP." as "EXP,", "EXR", "Exp:" or glues it to
# the date ("EXP03/2027"), so the label may be followed by anything but a digit.
_EXP_LABEL = (r"(?:(?:\b|(?<=\d))exp(?:iry|iration|ires|ire|y)?(?!ort|ert|ect|ens|lai|res|and|eri|los|ose|edi|ec)|\bex\.?p|\bexd|\bexr|\be\.\s?d\.|\buse\s*(?:before|by)|"
              r"\bdo\s*not\s*use\s*after|\bvalid\s*(?:up\s?to|till|until)|"
              r"\bbest\s*before|\bb\.?\s*b\.?(?=\s*[:\-.]))")
_MFG_LABEL = (r"(?:(?:\b|(?<=\d))mfg|\bmfd|\bmf\.?g|\bm\.?\s*date|\bmanufactur(?:ed|ing)?(?:\s*on)?|"
              r"\bdate\s*of\s*(?:mfg|manufactur\w*)|\bpkd|\bpacked(?:\s*on)?)")
# Only punctuation and "date" / "dt" / "on" may stand between a label and its date:
# "Mfg. Lic. No. 12/2019" is a licence number, not a manufacturing date.
_GAP_RE = re.compile(r"^[\s.:\-/,|;]*(?:date|dt|on|d)?[\s.:\-/,|;]*$")

# A date right after the label (allow up to 14 characters of noise like "Date:")
_SEP = r"(?:\s?[./\-]\s?|[./\-\s]{1,2})"
_YEAR = r"(?P<y>\d{4}|\d{2})(?:(?!\d)|(?=exp|mf))"        # "04/2025EXP": the next label is glued on
_DMY = r"(?P<d>\d{1,2})" + _SEP + r"(?P<m>\d{1,2})" + _SEP + _YEAR
_MY = r"(?P<m>\d{1,2})" + _SEP + _YEAR
_YMD = r"(?P<y>20\d\d)[./\-](?P<m>\d{1,2})(?:[./\-](?P<d>\d{1,2}))?(?!\d)"
_NAME_Y = r"(?:(?P<d>\d{1,2})[\s.\-/]*)?(?P<mn>" + _MONTH_RE + r")[\s.\-/,']*" + _YEAR
_DATE_FORMS = [re.compile(p) for p in (_DMY, _MY, _NAME_Y, _YMD)]
_ALONE_FORMS = [re.compile(r"(?<![\w./\-])" + p) for p in (_DMY, _MY, _NAME_Y, _YMD)]    # not the end of "AB12"
# "03/20 28" may be 03/2028 with a gap in it, or 03/20 followed by "28 tablets": SENSE says it isn't sure.
_SPLIT_YEAR = re.compile(r"(\d{1,2}[./\-]|" + _MONTH_RE + r"[\s.\-/,']*)20 (\d\d)(?![\d./\-])")

_LABEL_RE = re.compile(r"(?P<exp>" + _EXP_LABEL + r")|(?P<mfg>" + _MFG_LABEL + r")")
_SHELF_RE = re.compile(r"(?:within|upto|up\s*to|before)?\s*(?P<n>\d{1,2})\s*(?P<unit>month|year)s?\s*(?:from|after|of)\s*"
                       r"(?:the\s*)?(?:date\s*of\s*)?(?:mfg|mfd|manufactur\w*|pack\w*|pkd)")

# Letters OCR confuses with digits, fixed only inside number-like tokens.
_DIGIT_FIX = str.maketrans({"O": "0", "o": "0", "Q": "0", "D": "0", "I": "1", "l": "1", "|": "1",
                            "i": "1", "S": "5", "s": "5", "B": "8", "Z": "2", "z": "2"})


# A month or label glued to its number ("OCT.2026", "EXP03/2027"): the word part
# must stay letters, or "OCT" becomes "0CT" and "FEB" becomes "FE8".
_WORD_PREFIX = re.compile(r"^([A-Za-z]{3,9}\.?)(?=[\s.\-/:]*[0-9OoQIl|])")


def _fix_token(tok):
    """'O3/2O27' -> '03/2027'. Only for tokens that are mostly digits already,
    so words like 'DEC' or 'SOS' are never turned into numbers."""
    pre = _WORD_PREFIX.match(tok)
    word = pre.group(1).rstrip(".").lower() if pre else ""
    if pre and (re.fullmatch(_MONTH_RE, word) or re.fullmatch(_EXP_LABEL + "|" + _MFG_LABEL, word)):
        return pre.group(1) + _fix_token(tok[pre.end():])
    if re.fullmatch(r"[0-3][OoIl|]|[OoIl|]\d", tok):         # a day or month on its own: "O3 DEC 2026"
        return tok.translate(_DIGIT_FIX)
    digits = sum(c.isdigit() for c in tok)
    letters = sum(c.isalpha() for c in tok)
    if digits >= 2 and digits >= letters:
        return tok.translate(_DIGIT_FIX)
    return tok


def _text_with_spans(words, min_conf):
    """Words (reading order) -> one lower-case string, plus (start, end, conf) per word
    (start == end for a word left out because it was hardly readable)."""
    ordered = sorted(words, key=lambda w: (w.block, w.par, w.line, w.word_num))
    parts, spans, pos, key = [], [], 0, None
    for w in ordered:
        if w.conf < min_conf or not w.text.strip():
            if w.text.strip():
                spans.append((pos, pos, w.conf))       # something unreadable was printed here
            continue
        sep = " " if key in (None, (w.block, w.par, w.line)) else " | "
        if parts:
            parts.append(sep)
            pos += len(sep)
        key = (w.block, w.par, w.line)
        tok = _fix_token(w.text.strip()).lower()
        parts.append(tok)
        spans.append((pos, pos + len(tok), w.conf))
        pos += len(tok)
    return "".join(parts), spans


def _valid(y, m, d):
    if y < 100:
        y += 2000
    if not (2010 <= y <= 2050 and 1 <= m <= 12):
        return None
    if d is not None and not (1 <= d <= calendar.monthrange(y, m)[1]):
        return None
    return y, m, d


def _date_after(text, start):
    """The date right after a label, or None. A ' | ' (new line) is allowed:
    many strips print 'EXP.' above '03/2027'."""
    window = text[start:start + 30]
    best = None
    for form in _DATE_FORMS:
        for m in form.finditer(window):
            if not _GAP_RE.match(window[:m.start()]):
                break                      # later matches are even further away
            g = m.groupdict()
            month = MONTHS[g["mn"][:3]] if g.get("mn") else int(g["m"])
            day = int(g["d"]) if g.get("d") else None
            ok = _valid(int(g["y"]), month, day)
            if ok is None:
                continue
            cand = (m.start(), -(m.end() - m.start()), ok, start + m.start(), start + m.end())
            if best is None or cand[:2] < best[:2]:
                best = cand
            break
    return None if best is None else best[2:]


def _dates_in(text, a, b):
    """Every date in text[a:b], left to right: [((year, month, day), start, end)]."""
    out, pos = [], a
    while pos < b:
        best = None
        for form in _ALONE_FORMS:
            for m in form.finditer(text, pos, b):
                g = m.groupdict()
                ok = _valid(int(g["y"]), MONTHS[g["mn"][:3]] if g.get("mn") else int(g["m"]),
                            int(g["d"]) if g.get("d") else None)
                if ok and (best is None or (m.start(), -m.end()) < (best[1], -best[2])):
                    best = (ok, m.start(), m.end())
                if ok:
                    break
        if best is None:
            break
        out.append(best)
        pos = best[2]
    return out


def _table_dates(text, labels):
    """Dates printed as a table: the headings side by side, the dates underneath.

        MFG.     EXP.
        04/2025  03/2028

    Read in order this is "MFG. EXP. 04/2025 03/2028", and the date after EXP is the
    MANUFACTURING date: a good medicine would be called expired. So when an EXP and an
    MFG word follow each other with no date between, the first date belongs to the first
    word and the second to the second.

    Returns ({label index: (date, start, end)}, set of label indexes whose date is a guess)."""
    given, unsure, i = {}, set(), 0
    while i < len(labels):
        j = i
        while j + 1 < len(labels) and not re.search(r"\d{2}", text[labels[j].end():labels[j + 1].start()]) \
                and len(text[labels[j].end():labels[j + 1].start()]) <= 12:
            j += 1
        run = list(range(i, j + 1))
        kinds = {bool(labels[k].group("exp")) for k in run}
        if len(run) == 2 and len(kinds) == 2:
            end = labels[j + 1].start() if j + 1 < len(labels) else len(text)
            dates = _dates_in(text, labels[j].end(), min(end, labels[j].end() + 70))
            if len(dates) >= 2:
                given.update(zip(run, dates))
            elif dates and "|" in text[labels[j].end():dates[0][1]]:
                unsure.add(j)                  # one date under two headings: whose is it?
        i = j + 1
    return given, unsure


def _add_months(y, m, n):
    k = y * 12 + (m - 1) + n
    return k // 12, k % 12 + 1


def find_dates(words, config):
    """All labelled dates in a reading: [MedDate], expiry dates first.

    `sure` is False when any character of the date (or its label) came from a
    word Tesseract scored below config.sure_word_conf, so SENSE can say so."""
    text, spans = _text_with_spans(words, config.unclear_floor_conf)

    def sure(a, b):
        return all(c >= config.sure_word_conf for s, e, c in spans if s < b and e > a)

    guessed_year = {m.start() for m in _SPLIT_YEAR.finditer(text)}
    found = []
    labels = list(_LABEL_RE.finditer(text))
    table, unsure = _table_dates(text, labels)
    for k, lab in enumerate(labels):
        kind = "expiry" if lab.group("exp") else "mfg"
        hit = table.get(k) or _date_after(text, lab.end())
        if hit is None:
            continue
        (y, m, d), a, b = hit
        clear = sure(lab.start(), b) and k not in unsure and a not in guessed_year
        if k not in table and "|" in text[lab.end():a]:
            # EXP at the end of a line and two dates under it: was there a heading that
            # Tesseract missed, and is this the manufacturing date?
            nxt = labels[k + 1].start() if k + 1 < len(labels) else len(text)
            clear = clear and not _dates_in(text, b, min(nxt, b + 25))
        found.append(MedDate(kind, y, m, d, text[lab.start():b].strip(), clear))
    # "Best before 24 months from manufacture" + a manufacturing date = an expiry date
    if not any(f.kind == "expiry" for f in found):
        shelf = _SHELF_RE.search(text)
        mfgs = [f for f in found if f.kind == "mfg"]
        if shelf and mfgs:
            n = int(shelf.group("n")) * (12 if shelf.group("unit") == "year" else 1)
            y, m = _add_months(mfgs[0].year, mfgs[0].month, n - 1)   # 24 months from 04/2025 -> end of 03/2027
            found.append(MedDate("expiry", y, m, None, shelf.group(0).strip(),
                                 mfgs[0].sure and sure(shelf.start(), shelf.end())))
    # Nothing expires before it was made: one of the two was misread.
    made = max(((f.year, f.month) for f in found if f.kind == "mfg"), default=None)
    if made is not None:
        found = [f._replace(sure=False) if f.kind == "expiry" and (f.year, f.month) <= made else f for f in found]
    found.sort(key=lambda f: f.kind != "expiry")
    return found


def spoken_date(md):
    month = calendar.month_name[md.month]
    return f"{md.day} {month} {md.year}" if md.day else f"{month} {md.year}"


def _months_word(n):
    return "1 month" if n == 1 else f"{n} months"


def expiry_sentence(dates, today):
    """One or two sentences about the expiry date, or None when there is none.

    Returns (sentence, expired). expired=True means SENSE says it FIRST, as a warning."""
    exps = [d for d in dates if d.kind == "expiry"]
    if not exps:
        mfg = next((d for d in dates if d.kind == "mfg"), None)
        if mfg is None:
            return None, False
        return (f"I can see the manufacturing date, {spoken_date(mfg)}, but not the expiry date. "
                "Turn it a little to find the date after EXP."), False
    distinct = {(d.year, d.month, d.day) for d in exps}
    e = max(exps, key=lambda d: d.sure)
    unsure = not e.sure or len(distinct) > 1
    when = spoken_date(e)
    if e.day:
        left_days = (date(e.year, e.month, e.day) - today).days
        expired, this_month = left_days < 0, 0 <= left_days <= 31
        months_left = max(0, (e.year - today.year) * 12 + e.month - today.month)
    else:
        months_left = (e.year - today.year) * 12 + e.month - today.month
        expired, this_month = months_left < 0, months_left == 0
    if expired:
        if unsure:
            return (f"Careful, this may have expired. I read the expiry date as {when}, "
                    "but I'm not sure, so please check it."), True
        return f"Careful, this medicine has expired. The expiry date is {when}.", True
    on = "on" if e.day else "in"
    if this_month:
        s = (f"It expires soon, on {when}." if e.day
             else f"It expires at the end of this month, {when}.")
    elif months_left <= 3:
        s = f"It expires {on} {when}, in about {_months_word(months_left)}."
    else:
        s = f"It expires {on} {when}."
    if unsure:
        s = s.rstrip(".") + ". I'm not sure I read the date right, so please check it."
    return s, False


NO_EXPIRY_REPLY = ("I can read some text, but I can't find an expiry date on this side. It is often "
                   "printed on the back or along the edge of a strip, after EXP. Turn it over and ask again.")
NO_TEXT_EXPIRY_REPLY = ("I can't read any text yet. Hold the strip or box about 20 centimetres from the "
                        "camera, printed side facing it, in good light, and ask again.")
