"""
interactive/vision.py - an offline PICTURE model (Ollama: moondream, llava ...)
for "describe in detail".

Same plumbing as local_llm.py: curl in a separate process, polled once per
frame, so no thread is added and the main loop never waits. The camera picture
(shrunk to VISION_IMAGE_PX, JPEG) goes to http://127.0.0.1:11434 on this
computer only.

What the model may say is limited, because it can be wrong:
  * hazards always come from YOLO and are said FIRST (scene.py), whatever
    the picture model says;
  * the model's text is cut to two or three short sentences;
  * sentences about who someone is, reading text, or telling the user it is
    safe are removed (SENSE never guesses names and never says "safe");
  * when it fails, is missing, or takes longer than VISION_TIMEOUT_S, SENSE
    says the YOLO description instead.

    ollama pull moondream          # 1.7 GB, about 1-3 s per picture on an M1/M2
    SENSE_VISION=on python sense_master.py
"""
import base64
import re

from . import config as C
from .local_llm import OllamaLLM

PROMPT = ("You are the eyes of a blind person. Describe this camera picture in at most three short "
          "sentences: the main objects, where they are (left, right, in front), and anything they "
          "could trip over. Do not guess who people are. Do not read text. Plain words only.")

_DROP = re.compile(r"\b(safe|no obstacles?|clear path|nothing to worry|named|whose name|"
                   r"the (text|sign|label) (says|reads)|reads?\b.*\")", re.I)
_LEAD = re.compile(r"^(the|this) (image|picture|photo|scene)( shows| depicts| features| contains)?\s*:?\s*", re.I)


class OllamaVision(OllamaLLM):
    def __init__(self, model=None, timeout_s=None, **kw):
        super().__init__(model=model or C.VISION_MODEL, timeout_s=timeout_s or C.VISION_TIMEOUT_S, **kw)
        self.label = "Picture model"

    def options(self):
        return {"temperature": 0, "num_predict": C.VISION_MAX_TOKENS, "num_ctx": 2048}

    def describe(self, frame, prompt=PROMPT):
        """Start describing a BGR frame. Returns a Job (see local_llm.Job)."""
        return self._curl("/api/generate", {
            "model": self.model, "prompt": prompt, "images": [encode(frame)], "stream": False,
            "keep_alive": C.LLM_KEEP_ALIVE, "options": self.options(),
        })


def encode(frame, px=None):
    """BGR numpy image -> base64 JPEG, longest side px."""
    import cv2
    px = px or C.VISION_IMAGE_PX
    h, w = frame.shape[:2]
    s = min(1.0, px / float(max(h, w)))
    if s < 1.0:
        frame = cv2.resize(frame, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
    if not ok:
        raise ValueError("could not encode the picture")
    return base64.b64encode(buf.tobytes()).decode("ascii")


def clean(text, max_words=None):
    """The model's words, made safe to speak (see the module notes). '' if nothing is left."""
    max_words = max_words or C.VISION_MAX_WORDS
    t = re.sub(r"\s+", " ", (text or "").replace("*", "").replace("#", "")).strip()
    t = _LEAD.sub("", t)
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", t) if s.strip()]
    keep, words = [], 0
    for s in sentences:
        if _DROP.search(s):
            continue
        n = len(s.split())
        if words + n > max_words:
            if not keep:                       # one long sentence: cut it at a comma
                cut = " ".join(s.split()[:max_words])
                keep.append(cut.rsplit(",", 1)[0].rstrip(",;") + ".")
            break
        keep.append(s if s[-1] in ".!?" else s + ".")
        words += n
        if len(keep) == 3:
            break
    out = " ".join(keep).strip()
    return out[:1].upper() + out[1:] if out else ""
