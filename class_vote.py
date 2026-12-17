"""Hold a tracked object's class steady across frames.

YOLO decides the class of each box on every frame by itself, so one object
can flip between two classes (Sneha's Mac, 16 Dec: her phone was "cell phone",
then "remote", then "cell phone" again, without anything moving). ByteTrack
keeps the same track id through the flip, so we can vote per track:

* every fresh detection adds its confidence to its class's score;
* old scores fade (half-life ``half_life_s``);
* the track's class only changes when another class's score beats the
  current one by ``switch_ratio`` (hysteresis), so a single odd frame never
  changes what SENSE says.

Person detections are never voted (safety: a person is always reported at
once), and callers must keep using the raw class for hazard checks.
"""

import math


class ClassVote:
    def __init__(self, half_life_s=1.5, switch_ratio=1.6, forget_s=5.0, settle_votes=4):
        self.half_life_s = half_life_s
        self.settle_votes = settle_votes     # first votes of a track: no hysteresis yet
        self.switch_ratio = switch_ratio
        self.forget_s = forget_s
        self._tracks = {}                # tid -> [scores {cls: w}, current cls, last time, votes]

    def update(self, tid, cls, conf, now, fresh=True):
        """Add one detection and return the class to use for this track."""
        if cls == "person":
            return cls
        st = self._tracks.get(tid)
        if st is None:
            st = self._tracks[tid] = [{}, cls, now, 0]
        scores, current, last, _ = st
        if fresh:
            k = 0.5 ** (max(0.0, now - last) / self.half_life_s)
            for c in scores:
                scores[c] *= k
            scores[cls] = scores.get(cls, 0.0) + max(0.05, float(conf))
            st[2] = now
            st[3] += 1
            best = max(scores, key=scores.get)
            if st[3] <= self.settle_votes:
                st[1] = best         # a new track: the best so far (its first frame may be the odd one)
            elif current not in scores or (best != current and
                                           scores[best] >= self.switch_ratio * scores.get(current, 0.0)):
                st[1] = best
        self._prune(now)
        return st[1]

    def current(self, tid):
        st = self._tracks.get(tid)
        return st[1] if st else None

    def _prune(self, now):
        if len(self._tracks) < 64:
            return
        for tid in [t for t, st in self._tracks.items() if now - st[2] > self.forget_s]:
            del self._tracks[tid]


def _selftest():
    v = ClassVote()
    t = 0.0
    seq = ["cell phone"] * 5 + ["remote"] + ["cell phone"] * 3 + ["remote"] * 2 + ["cell phone"]
    out = []
    for c in seq:
        out.append(v.update(1, c, 0.6, t))
        t += 0.1
    assert set(out) == {"cell phone"}, out
    # a real change of class wins after a few frames
    for _ in range(12):
        last = v.update(1, "cup", 0.7, t)
        t += 0.1
    assert last == "cup", last
    assert not math.isnan(t)
    return True


if __name__ == "__main__":
    print("ok" if _selftest() else "fail")
