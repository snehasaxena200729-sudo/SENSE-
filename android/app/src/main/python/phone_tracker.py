"""Keeps one number per object from picture to picture (ByteTrack, the method SENSE uses on the
computer, with the same settings), written with NumPy only because PyTorch does not run in the app.

tests: android/tests/test_phone_python.py compares it with the Ultralytics tracker.
"""
import numpy as np

HIGH, LOW, NEW = 0.25, 0.10, 0.25          # scores: first match, second match, start a new track
MATCH, MATCH_LOW, MATCH_NEW = 0.8, 0.5, 0.7
KEEP_LOST = 30                             # pictures a hidden object keeps its number
TRACKED, LOST = 1, 2


def assign(cost):
    """Cheapest pairing of rows and columns (Hungarian method). Returns [(row, column)]."""
    cost = np.asarray(cost, np.float64)
    if cost.shape[0] > cost.shape[1]:
        return sorted((r, c) for c, r in assign(cost.T))
    n, m = cost.shape
    u, v = np.zeros(n + 1), np.zeros(m + 1)
    row_of = np.zeros(m + 1, int)
    for i in range(1, n + 1):
        row_of[0], j = i, 0
        least, used, way = np.full(m + 1, np.inf), np.zeros(m + 1, bool), np.zeros(m + 1, int)
        while True:
            used[j] = True
            r = row_of[j]
            now = np.r_[np.inf, cost[r - 1] - u[r] - v[1:]]
            better = ~used & (now < least)
            least[better], way[better] = now[better], j
            nxt = int(np.argmin(np.where(used, np.inf, least)))
            step = least[nxt]
            u[row_of[used]] += step
            v[used] -= step
            least[~used] -= step
            j = nxt
            if row_of[j] == 0:
                break
        while j:
            row_of[j], j = row_of[way[j]], way[j]
    return sorted((int(row_of[c]) - 1, c - 1) for c in range(1, m + 1) if row_of[c])


def overlap(a, b):
    """How much each box of a and each box of b share, 0 to 1."""
    a, b = np.asarray(a, np.float64).reshape(-1, 4), np.asarray(b, np.float64).reshape(-1, 4)
    side = np.clip(np.minimum(a[:, None, 2:], b[None, :, 2:]) - np.maximum(a[:, None, :2], b[None, :, :2]), 0, None)
    both = side.prod(2)
    area = (a[:, 2:] - a[:, :2]).prod(1)[:, None] + (b[:, 2:] - b[:, :2]).prod(1)[None, :]
    return both / (area - both + 1e-7)


def match(tracks, dets, limit, use_score):
    """[(track, detection)], tracks left over, detections left over."""
    if not tracks or not dets:
        return [], list(tracks), list(dets)
    cost = 1 - overlap([t.box() for t in tracks], [d.start for d in dets])
    if use_score:
        cost = 1 - (1 - cost) * np.array([d.score for d in dets])
    capped = np.minimum(cost, np.nextafter(limit, np.inf))
    pairs = [(r, c) for r, c in assign(capped) if capped[r, c] <= limit]
    rows, cols = {r for r, _ in pairs}, {c for _, c in pairs}
    return ([(tracks[r], dets[c]) for r, c in pairs],
            [t for i, t in enumerate(tracks) if i not in rows], [d for i, d in enumerate(dets) if i not in cols])


class Track:
    """One object: middle x, middle y, width / height, height, and how fast each changes."""
    MOVE = np.eye(8) + np.eye(8, k=4)

    def __init__(self, box, score, cls):
        self.start, self.score, self.cls = box, score, cls
        self.mean = self.cov = None
        self.state, self.confirmed, self.id = TRACKED, False, 0
        self.last = self.first = 0

    def _measured(self):
        x1, y1, x2, y2 = self.start
        return np.array([(x1 + x2) / 2, (y1 + y2) / 2, (x2 - x1) / (y2 - y1), y2 - y1])

    def begin(self, number, picture):
        z = self._measured()
        p, s = z[3] / 20, z[3] / 160
        self.mean = np.r_[z, np.zeros(4)]
        self.cov = np.diag(np.square([2 * p, 2 * p, 1e-2, 2 * p, 10 * s, 10 * s, 1e-5, 10 * s]))
        self.id, self.first, self.last, self.confirmed = number, picture, picture, picture == 1

    def predict(self):
        if self.state != TRACKED:
            self.mean[7] = 0
        p, s = self.mean[3] / 20, self.mean[3] / 160
        self.mean = self.MOVE @ self.mean
        self.cov = self.MOVE @ self.cov @ self.MOVE.T + np.diag(np.square([p, p, 1e-2, p, s, s, 1e-5, s]))

    def see(self, det, picture):
        p = self.mean[3] / 20
        spread = self.cov[:4, :4] + np.diag(np.square([p, p, 1e-1, p]))
        gain = np.linalg.solve(spread, self.cov[:4]).T
        self.mean = self.mean + gain @ (det._measured() - self.mean[:4])
        self.cov = self.cov - gain @ spread @ gain.T
        self.score, self.cls, self.last = det.score, det.cls, picture
        self.state, self.confirmed = TRACKED, True

    def box(self):
        if self.mean is None:
            return self.start
        x, y, a, h = self.mean[:4]
        return (x - a * h / 2, y - h / 2, x + a * h / 2, y + h / 2)


class Tracker:
    def __init__(self):
        self.tracks, self.lost = [], []
        self.picture = self.made = 0

    def update(self, boxes):
        """boxes: rows of x1, y1, x2, y2, score, class. Returns the same with the number before the score."""
        self.picture += 1
        dets = [Track(tuple(float(v) for v in b[:4]), float(b[4]), int(b[5])) for b in boxes
                if b[2] > b[0] and b[3] > b[1]]
        strong = [d for d in dets if d.score >= HIGH]
        weak = [d for d in dets if LOW < d.score < HIGH]
        sure = [t for t in self.tracks if t.confirmed]
        unsure = [t for t in self.tracks if not t.confirmed]
        for t in sure + self.lost:
            t.predict()

        pairs, left, strong = match(sure + self.lost, strong, MATCH, True)
        more, missed, _ = match([t for t in left if t.state == TRACKED], weak, MATCH_LOW, False)
        first_time, dropped, strong = match(unsure, strong, MATCH_NEW, True)
        for t, d in pairs + more + first_time:
            t.see(d, self.picture)
        for t in missed:
            t.state = LOST
        fresh = [d for d in strong if d.score >= NEW]
        for d in fresh:
            self.made += 1
            d.begin(self.made, self.picture)

        known = [t for t in sure + self.lost + unsure if t not in dropped]
        self.tracks = [t for t in known if t.state == TRACKED] + fresh
        self.lost = [t for t in known if t.state == LOST and self.picture - t.last <= KEEP_LOST]
        self._drop_doubles()
        return [(*t.box(), t.id, t.score, t.cls) for t in self.tracks if t.confirmed]

    def _drop_doubles(self):
        """A hidden object and a visible one in the same place are one object: keep the older."""
        if not self.tracks or not self.lost:
            return
        same = np.argwhere(1 - overlap([t.box() for t in self.tracks], [t.box() for t in self.lost]) < 0.15)
        out_a, out_b = set(), set()
        for a, b in same:
            ta, tb = self.tracks[a], self.lost[b]
            (out_b if ta.last - ta.first > tb.last - tb.first else out_a).add(int(b if ta.last - ta.first >
                                                                                 tb.last - tb.first else a))
        self.tracks = [t for i, t in enumerate(self.tracks) if i not in out_a]
        self.lost = [t for i, t in enumerate(self.lost) if i not in out_b]
