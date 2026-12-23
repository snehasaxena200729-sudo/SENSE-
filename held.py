"""
held.py - things you hold up to the camera. Pure functions, no camera, no model.

Sneha's test (20 Dec), with the standard (COCO) model on her Mac:

  * the back of her phone in a white case scored 0.31 as "cell phone", far
    under the 0.55 SENSE needs for a phone, so it never got a box and
    "this is my phone" could not find it;
  * a pencil scored 0.48 as "toothbrush" (COCO has no pen or pencil class),
    and the box grew as she brought it closer: "Careful, a toothbrush...";
  * a small Vicks jar scored 0.51 as "cell phone": called her phone.

What a held thing looks like in the boxes: a small-object box that touches or
overlaps a person's box and is big in the picture (close to the camera). For
those boxes only:

  * the confidence needed for a box is lower (HELD_MIN_CONF): you are showing
    it on purpose, and the false phones of the field test were small boxes
    lying around the room, not things in a hand;
  * a "phone" must be phone shaped: a flat rectangle about twice as long as it
    is wide (PHONE_MIN_RATIO). A squat box (a jar, a tin, a fist) is not
    called a phone; it becomes "bottle" (the nearest SENSE word for a jar);
  * a long thin "toothbrush" in the hand is called "pen": COCO says toothbrush
    for every pen and pencil, and a pen is what people hold up to a camera.
  * held things never trigger "Careful, X right in front of you": they are
    in your hand, not in your way.

Nothing here changes boxes that are not held.
"""

HELD_MIN_AREA = 0.015       # box covers at least 1.5% of the picture (close to the camera)
HELD_MAX_AREA = 0.60        # ...and not most of it (that is furniture right in front of you)
HELD_TOUCH_PX = 0.03        # boxes this close (fraction of frame width) count as touching
HELD_MIN_CONF = 0.28        # smoothed score a held phone / remote / bottle needs for a box
PHONE_MIN_RATIO = 1.75      # long side / short side. Phone back 1.89, Vicks jar 1.61 (20 Dec)
PEN_MIN_RATIO = 2.6         # a "toothbrush" this thin in a hand is a pen or pencil (pencil 3.25)

# Small things people hold. Others (chair, couch, tv...) are never "held".
HAND_ITEMS = {"cell phone", "phone", "remote", "bottle", "cup", "book", "mouse", "toothbrush",
              "pen", "scissors", "spoon", "fork", "knife", "banana", "apple", "orange", "wallet",
              "keys", "glasses", "medicine", "medicine box", "medicine strip", "pill bottle",
              "inhaler", "charger", "earbuds", "thermometer", "remote control", "jug", "spacer",
              "handbag", "teddy bear", "hair drier", "sports ball", "wine glass", "donut",
              "sandwich", "cake", "carrot", "hot dog", "pizza", "broccoli", "clock", "vase"}


def _touch(a, b, pad):
    return not (a[2] + pad < b[0] or b[2] + pad < a[0] or a[3] + pad < b[1] or b[3] + pad < a[1])


def is_held(name, box, person_boxes, frame_w, frame_h):
    """True when a small-object box looks like something held up to the camera."""
    if name not in HAND_ITEMS or not person_boxes or frame_w <= 0 or frame_h <= 0:
        return False
    x1, y1, x2, y2 = box
    area = max(0, x2 - x1) * max(0, y2 - y1) / float(frame_w * frame_h)
    if not HELD_MIN_AREA <= area <= HELD_MAX_AREA:
        return False
    pad = HELD_TOUCH_PX * frame_w
    return any(_touch(box, p, pad) for p in person_boxes)


def ratio(box):
    w, h = max(1, box[2] - box[0]), max(1, box[3] - box[1])
    return max(w, h) / float(min(w, h))


FLAT_IOU = 0.5              # a "toothbrush" box this much on a "book" box is flat and printed


def _iou(a, b):
    ix1, iy1, ix2, iy2 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    inter = max(0, ix2 - ix1) * max(0, iy2 - iy1)
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def held_name(name, box, book_boxes=()):
    """The name to use for a held box: 'cell phone' on a squat box -> 'bottle',
    a thin 'toothbrush' -> 'pen'; anything else unchanged.

    Field test 21 Dec: a Pantoprazole blister strip held up was "White Pen". COCO
    gave the same box "toothbrush" 0.23 AND "book" 0.20: a long, flat, printed
    thing. A pen never gets a book box on it, so that one is a "medicine strip".
    book_boxes: this frame's COCO "book" boxes (any score)."""
    if name in ("cell phone", "phone") and ratio(box) < PHONE_MIN_RATIO:
        return "bottle"
    if name == "toothbrush" and ratio(box) >= PEN_MIN_RATIO:
        if any(_iou(box, b) >= FLAT_IOU for b in book_boxes):
            return "medicine strip"
        return "pen"
    return name
