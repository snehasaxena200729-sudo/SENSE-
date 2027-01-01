"""Warns about the corner of a table before the user walks into it.

SENSE's object finder says where a table is. Inside that box this looks for the place where two edges of
the table top meet with the table behind it: the corner that points at the user. How far away it is comes
from how far below the horizon it lies: the phone hangs on the chest, higher than a table, and knows how it is
tilted. A corner counts when it is seen in a few pictures in a row, so one wrong line in a picture says nothing.

Some corners do not show: a round table, a cloth, a dark room. Then the end of the table that reaches into the
user's way is used, and SENSE says "table edge".
"""
import math

import numpy as np

TABLES = {"dining table": 0.75, "table": 0.75, "kitchen & dining room table": 0.75, "desk": 0.75,
          "coffee table": 0.45, "nightstand": 0.55}            # how high they are, in metres
MIN_SCORE = 0.40
CAMERA_M = 1.25                      # the phone on the chest
NEAR_M = 1.6                         # about two steps
STOP_M = 0.9
ASIDE_M = 0.6                        # further to the side the user walks past it
SEEN = 3                             # pictures with the corner in the same place...
WITHIN_S = 1.6                       # ...in this time
QUIET_S = 8.0                        # not again about the same corner, unless it is much closer
EVEN, OTHER = 28, 11                 # differences in colour: on the table top, and beside it
SIZE = 360                           # the longest side of the table's picture when lines are looked for


def find(frame, box):
    """The table top's nearest corner as (x, y) in the picture, or None. box: the table, x1 y1 x2 y2."""
    import cv2
    h, w = frame.shape[:2]
    x1, y1, x2, y2 = box
    more = 0.06 * max(x2 - x1, y2 - y1)
    left, top = int(max(0, x1 - more)), int(max(0, y1 - more))
    part = frame[top:int(min(h, y2 + more)), left:int(min(w, x2 + more))]
    if min(part.shape[:2]) < 40:
        return None
    k = min(1.0, SIZE / max(part.shape[:2]))
    grey = cv2.cvtColor(part, cv2.COLOR_BGR2GRAY)
    if k < 1:
        grey = cv2.resize(grey, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    grey = cv2.GaussianBlur(grey, (5, 5), 0)
    middle = float(np.median(grey))
    edges = cv2.Canny(grey, max(15, 0.4 * middle), max(45, 0.9 * middle))
    wide = grey.shape[1]
    lines = cv2.HoughLinesP(edges, 1, np.pi / 180, 24, minLineLength=max(20, 0.13 * wide), maxLineGap=6)
    if lines is None:
        return None
    lines = lines.reshape(-1, 4).astype(np.float64)
    colour = cv2.GaussianBlur(cv2.resize(part, (wide, grey.shape[0]), interpolation=cv2.INTER_AREA), (5, 5), 0)
    colour = cv2.cvtColor(colour, cv2.COLOR_BGR2LAB).astype(np.float32)
    length = np.hypot(lines[:, 2] - lines[:, 0], lines[:, 3] - lines[:, 1])
    order = np.argsort(-length)[:60]
    best, best_score = None, 0.0
    for n, i in enumerate(order):
        for j in order[n + 1:]:
            met = _meet(lines[i], lines[j])
            if met is None:
                continue
            corner = met[0]
            if not (3 <= corner[0] < wide - 3 and 3 <= corner[1] < grey.shape[0] - 3) or \
                    not _top_ends_here(colour, *met, min(length[i], length[j])):
                continue
            # long edges, and the lower in the picture the nearer
            score = math.sqrt(length[i] * length[j]) * (0.3 + corner[1] / grey.shape[0])
            if score > best_score:
                best, best_score = corner, score
    return None if best is None else (left + best[0] / k, top + best[1] / k)


def _meet(a, b):
    """(corner, way along edge a, way along edge b) when two edges end where they meet, else None."""
    d1, d2 = a[2:] - a[:2], b[2:] - b[:2]
    cross = d1[0] * d2[1] - d1[1] * d2[0]
    if abs(cross) < 0.35 * np.hypot(*d1) * np.hypot(*d2):                  # nearly one straight line
        return None
    t = ((b[0] - a[0]) * d2[1] - (b[1] - a[1]) * d2[0]) / cross
    p = a[:2] + t * d1
    ways = []
    for s in (a, b):
        ends = sorted((s[:2], s[2:]), key=lambda e: np.hypot(*(e - p)))
        long = np.hypot(*(s[2:] - s[:2]))
        near, far = np.hypot(*(ends[0] - p)), np.hypot(*(ends[1] - p))
        if near > 7 + 0.10 * long or far < 0.9 * long:                     # the edge does not end here
            return None
        ways.append((ends[1] - p) / far)
    if max(way[1] for way in ways) > 0.65 or ways[0][1] + ways[1][1] > 0.1:     # a leg, or the far side of the table
        return None
    return p, ways[0], ways[1]


def _top_ends_here(colour, corner, way1, way2, length):
    """Is it one even surface between the two edges, and something else on the other side of each?"""
    inward = way1 + way2
    inward /= np.hypot(*inward) + 1e-6
    step = min(14.0, 0.3 * length)

    def at(point):
        x, y = int(round(point[0])), int(round(point[1]))
        h, w = colour.shape[:2]
        return np.median(colour[y - 2:y + 3, x - 2:x + 3].reshape(-1, 3), axis=0) if 2 <= x < w - 2 and 2 <= y < h - 2 \
            else None

    def across(way):                                                           # square to the edge, away from the table
        side = np.array([-way[1], way[0]])
        return -side if side @ inward > 0 else side
    top = at(corner + inward * step * 1.3)
    if top is None:
        return False
    for way in (way1, way2):
        out = across(way)
        here, there = at(corner + way * step * 1.5 - out * 6), at(corner + way * step * 1.5 + out * 6)
        if here is None or there is None or np.abs(here - top).max() > EVEN or np.abs(there - top).max() < OTHER:
            return False
    return True


def place(corner, size, focal, pose=None, table_m=0.75):
    """(metres ahead, metres to the right) of a corner. pose: the phone's rotation matrix, None = held upright."""
    w, h = size
    ray = np.array([(corner[0] - w / 2) / focal, -(corner[1] - h / 2) / focal, -1.0])
    r = np.asarray(pose, np.float64).reshape(3, 3) if pose is not None else \
        np.array([[1.0, 0, 0], [0, 0, -1], [0, 1, 0]])
    look, ray = r @ np.array([0, 0, -1.0]), r @ ray
    flat = np.hypot(look[0], look[1])
    if ray[2] > -0.05 * np.hypot(ray[0], ray[1]) or flat < 0.3:            # at the horizon or above: not a table top
        return None
    ray *= (CAMERA_M - table_m) / -ray[2]
    ahead = look[:2] / flat
    return float(ray[:2] @ ahead), float(ray[0] * ahead[1] - ray[1] * ahead[0])


def _in_the_way(spot):
    return bool(spot) and spot[0] <= NEAR_M and abs(spot[1]) <= ASIDE_M


def end(box, size, focal, pose=None, table_m=0.75):
    """(metres ahead, metres to the right) of the table's side that is nearest to the user's way, or None."""
    w, h = size
    x1, _, x2, y2 = box
    cut = y2 > 0.97 * h                 # its feet are not in the picture: at least the table top is this near
    spots = [place((x, min(y2, h - 1)), size, focal, pose, table_m if cut else 0.0)
             for x in (x1, x2) if 0.03 * w < x < 0.97 * w]
    return min(filter(None, spots), key=lambda s: abs(s[1]), default=None)


class Corners:
    """Tells which sentence to say, if any. look() is called for each picture in which SENSE looked for objects."""

    def __init__(self):
        self.tables, self.seen, self.said_at, self.said_m = [], [], -1e9, 0.0

    def saw(self, name, score, box, now):
        """A table from one of SENSE's two object finders."""
        height = TABLES.get(name.lower())
        if height is not None and score >= MIN_SCORE:
            self.tables = [t for t in self.tables if now - t[2] < 0.5] + [(tuple(box), height, now)]

    def look(self, frame, focal, pose, now, edge=None):
        """edge: phone_sense.WayAhead.edge when distances are measured. On 80 tables in photos of real rooms the
        measured distance was within a quarter of the truth for 86 of 100, the one from the horizon for 33."""
        h, w = frame.shape[:2]
        self.tables = [t for t in self.tables if now - t[2] < 0.5]
        spots = []
        for box, height, _ in self.tables:
            corner = find(frame, box)
            if edge is not None:
                near = edge((box[0] / w, box[1] / h, box[2] / w, box[3] / h))
                if near and _in_the_way(near[:2]):
                    spots.append((*near[:2], "corner" if corner is not None or near[2] else "edge"))
                continue
            spot = corner and place(corner, (w, h), focal, pose, height)
            kind = "corner"
            if corner is None:
                spot, kind = end(box, (w, h), focal, pose, height), "edge"
            if _in_the_way(spot):
                spots.append((*spot, kind))
        self.seen = [s for s in self.seen if now - s[0] <= WITHIN_S]
        if not spots:
            return None
        ahead, right, kind = min(spots, key=lambda s: math.hypot(*s[:2]))
        self.seen.append((now, ahead, right, kind))
        same = [s for s in self.seen if abs(s[1] - ahead) < 0.5 and abs(s[2] - right) < 0.35]
        if len(same) < SEEN:
            return None
        far = math.hypot(ahead, right)
        if now - self.said_at < QUIET_S and not (self.said_m > STOP_M >= far):
            return None
        self.said_at, self.said_m = now, far
        kind = "corner" if any(s[3] == "corner" for s in same) else "edge"
        side = "in front of you" if abs(right) < 0.15 else "on your right" if right > 0 else "on your left"
        away = "very close" if far <= STOP_M else f"about {round(far * 3.28)} feet away"
        return f"Careful, a table {kind} {side}, {away}"
