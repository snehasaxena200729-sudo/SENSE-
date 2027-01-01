"""An answer is spoken to its end.

On a computer every warning cuts off what SENSE is saying, and the rest of the answer is lost. On the phone, while the
user asks something and while SENSE answers, only what can't wait may come in between: stairs, a close door, gas, an
emergency, and "Stop" while the user walks. SENSE then goes on with the sentence that was cut off. Every other warning is only felt
(the phone vibrates) and is said after the answer, if it is still true then.

While SENSE leads the user somewhere, only dangers and what is close is said, and an instruction that a warning cut off
is said again after it.

An answer is given to the voice sentence by sentence, so SENSE knows how far it came.
"""
import re
import threading
import time
from contextlib import contextmanager

NO_WAIT = re.compile(r"\b(stairs?|staircase|escalator|gas|fire|smoke|emergency)\b", re.I)
DOOR = re.compile(r"\bdoor\b", re.I)
CLOSE = re.compile(r"\b(very close|within arm|right in front)\b", re.I)
FEET = re.compile(r"(\d+)(?: to (\d+))? (?:feet|foot)")
CLOSE_FEET = 6
SENTENCE = re.compile(r"(?<=[.!?।])(?<!\bRs\.)(?<!\bDr\.)(?<!\bMr\.)(?<!\bMs\.)(?<!\bMrs\.)\s+")
SHORT = 12                 # letters: shorter pieces stay with the next one
THINKS_S = 6.0             # this long after a question SENSE stays quiet for its answer
ASKED_S = 60.0             # what is said this long after a question belongs to the answer


def is_close(text):
    """Does a warning say that something is close? True also when it says no distance at all, except for doors."""
    if CLOSE.search(text):
        return True
    feet = FEET.search(text)
    if feet is None:
        return not DOOR.search(text)
    low, high = float(feet[1]), float(feet[2] or feet[1])
    return (low + high) / 2 <= CLOSE_FEET


def sentences(text):
    out = []
    for piece in SENTENCE.split(text.strip()):
        if out and len(out[-1]) < SHORT:
            out[-1] += " " + piece
        else:
            out.append(piece)
    return out


class Spoken:
    """One thing SENSE says. Looks like the `say` process: poll() is None while it is being spoken."""

    def __init__(self, talk, parts, kind, voice):
        self.talk, self.parts, self.kind, self.voice = talk, parts, kind, voice      # parts: [(number, text, warning)]

    def poll(self):
        return None if any(self.talk.bridge().talking(number) for number, _, _ in self.parts) else 0

    def left(self):
        return [text for number, text, warning in self.parts if not warning and self.talk.bridge().talking(number)]

    def terminate(self):
        self.talk.hush()

    kill = terminate


class Talk:
    def __init__(self, bridge):
        self.bridge = bridge                         # gives phone_sense.bridge, which is new for each run
        self._kind = threading.local()
        self.reset()

    def reset(self):
        self.now, self.rest = None, None             # what is spoken, and what a warning cut off
        self.asked_at, self.answered = -1e9, True
        self.cue_at = -1e9

    @contextmanager
    def saying(self, kind):
        """kind: "warning" (goes on with what it cuts off), "way" (an instruction on the way) or "news"."""
        self._kind.now = kind
        try:
            yield
        finally:
            self._kind.now = None

    def _is(self):
        return getattr(self._kind, "now", None) or "answer"

    def asked(self):
        self.asked_at, self.answered = time.time(), False

    def cue(self):
        """The next words only help at this moment."""
        self.cue_at = time.time()

    def busy(self, program):
        """Is the user asking, or is SENSE answering?"""
        if program.is_listening or not program.voice_queue.empty():
            return True
        now = time.time()
        if not self.answered and now - self.asked_at < THINKS_S:
            return True
        spoken = self.now
        return bool(spoken and spoken.kind == "answer" and spoken.asked and spoken.poll() is None)

    @staticmethod
    def cannot_wait(key, text, walking):
        return key.startswith(("gas", "sos")) or bool(NO_WAIT.search(text)) or \
            bool(DOOR.search(text)) and is_close(text) or walking and text.startswith("Stop")

    def hush(self):
        spoken, self.now = self.now, None
        self.rest = None
        if spoken and spoken.kind in ("answer", "way") and self._is() == "warning":
            left = spoken.left()
            self.rest = (left, spoken.voice, spoken.asked, spoken.kind) if left else None
        self.bridge().hush()

    def start(self, text, language, rate):
        kind, voice, rest, self.rest = self._is(), (language, rate), self.rest, None
        if kind == "answer" and time.time() - self.cue_at < 0.3:
            kind = "news"
        self.cue_at = -1e9
        say = self.bridge().say
        if kind in ("answer", "way"):
            parts = [(say(part, *voice), part, False) for part in sentences(text)]
        else:
            parts = [(say(text, *voice), text, True)]
        asked = kind == "answer" and time.time() - self.asked_at < ASKED_S
        if asked:
            self.answered = True
        if kind == "warning" and rest:               # then on with the answer
            left, voice, asked, kind = rest
            parts += [(say(part, *voice), part, False) for part in left]
        self.now = Spoken(self, parts, kind, voice)
        self.now.asked = asked
        return self.now
