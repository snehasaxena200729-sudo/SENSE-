"""A call for help must not be lost because the phone heard it badly.

"Help" is one short sound. In a test with 4 voices, SENSE's own speech recognition understood "help me" in 19 of 24
tries but "help" alone in only 5: it wrote "Hell", "H", "Hey" or "है". So
  * "help me" that was heard a little wrong ("hal me", "हेल्थ मी") still calls for help,
  * after one short sound that may have been "help", SENSE asks, and "yes" or the same sound again calls for help.
"""
import re
import time

ASK = object()
QUESTION = "I heard only a short word. Do you need help? Double tap and say yes, or help me."
QUESTION_HI = "मैंने सिर्फ़ एक छोटा शब्द सुना। क्या आपको मदद चाहिए? दो बार टैप करके हाँ बोलिए।"
ANSWER_S = 40.0

_CALL = re.compile(
    r"^(?:(?:sense|sens|sons|sunons|please|ss|s) )*(?:"
    r"h(?:e|a)(?:lp|lf|lb|l|ll|lth|th|rt|lped|ld|ll p) me|hug me|hud me|h me|h be|help (?:command|now|mi|may|be|meet|sense)|"
    r"(?:send|call|call for|get|i want|need) help|halp|helb|helf|elp|"
    r"(?:em+a?d?|e?i+mad|emergenc\w*) (?:dani|danti|zani|si|see))$|"
    r"^(?:स\S* )?(?:हेल्प|हैल्प|हल्प|हेल्थ|हल्थ|हेल|हैल)(?: (?:मी|मि|मे|में|म|बी|ब|बे|डे|सेंस))$|^(?:हेल्प|हैल्प|हल्प)$|"
    r"^(?:इ|ए|ई)म(?:र|र्|रज|ा)\S{2,9}सी$")
_MAYBE = re.compile(r"^(?:h|he|hel|hell|hal|hp|kp|p|pe|pet|ppe|ple|pail|hail|l|hey|oh|pa|ह|है|हे|हैल|हेल|हैर|हल|हस|हैस|हप|हओ)$")
_YES = re.compile(r"^(?:yes|yeah|yep|yes please|ya|haan|han|ha|haa|हाँ|हां|हा|जी|जी हाँ|जी हां)$")


class Help:
    def __init__(self):
        self.asked = -1e9

    def heard(self, text):
        """The words SENSE should answer: "help me", the same words, or ASK."""
        t = re.sub(r"\s+", " ", re.sub(r"[^\w\u0900-\u097f' ]+", " ", text.lower())).strip()
        waits, self.asked = time.time() - self.asked < ANSWER_S, -1e9
        if _CALL.match(t) or waits and (_YES.match(t) or _MAYBE.match(t)):
            return "help me"
        if _MAYBE.match(t):
            self.asked = time.time()
            return ASK
        return text
