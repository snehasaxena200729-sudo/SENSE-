""""Find my bottle" on a phone that hangs on the chest (guidance.py was made for a computer's camera).

It searched for the couch without an end: a couch is lower than the picture once the user stands before it, so SENSE
"lost sight" of it, looked for it, found it and lost it again. Here
- the distance comes from the depth picture;
- what was close and straight ahead when it left the picture has been reached;
- after one whole turn without seeing it, or after losing it three times, SENSE says so and stops.
"""
import guidance

NEAR_M = 1.7               # nearer than this it can leave the picture at the bottom
BIG = {"couch", "bed", "table", "chair", "bench", "tv", "door"}
BIG_REACH_M = 1.25         # the front of a piece of furniture this near can be touched with one more step
FULL_TURN = 330.0
LOST_TIMES = 3
GIVE_UP_S = 25.0


class PhoneFind(guidance.FindGuide):
    turned = staticmethod(lambda: float("nan"))             # degrees turned, from the gyroscope
    metres = staticmethod(lambda cls, angle: None)          # from the depth picture

    def start(self, label, now, memory=None):
        self.times_lost, self.near, self.around = 0, None, None
        return super().start(label, now, memory)

    def observe(self, now, candidates, heading):
        if self.active and candidates:
            better = []
            for c in candidates:
                m = self.metres(c.get("cls"), c["angle"])
                if m is not None:
                    big = c.get("cls") in BIG
                    c = dict(c, max_m=None, filled=bool(c.get("filled")) and m < BIG_REACH_M,
                             dist_m=min(m, guidance.REACH_M) if big and m <= BIG_REACH_M else m)
                better.append(c)
            pick = min(better, key=lambda c: abs(c["angle"]))
            self.near = (pick["dist_m"], pick["angle"]) if pick.get("dist_m") is not None else None
            self.around, candidates = None, better
        super().observe(now, candidates, heading)

    def poll(self, now, heading, can_speak=True, force=False):
        if not self.active:
            return None
        label = self.label[0].upper() + self.label[1:]
        if self.state == guidance.GUIDING and now - self.last_seen > guidance.LOST_S:
            if self.near and self.near[0] < NEAR_M and abs(self.near[1]) < guidance.LITTLE_DEG:
                if not can_speak:
                    return None
                self.stop()
                return f"{label} should be right in front of you, one or two steps. Reach out slowly."
            self.times_lost += 1
            if self.times_lost >= LOST_TIMES:
                self.state, self._lost_msg = guidance.SEARCHING, None
        if self.state == guidance.SEARCHING:
            if self.times_lost >= LOST_TIMES:
                if not can_speak:
                    return None
                self.stop()
                return f"I keep losing sight of {label[0].lower() + label[1:]}, so I stopped looking. Go a little closer and ask me again."
            turned = self.turned()
            if turned == turned:
                low, high = self.around or (turned, turned)
                self.around = min(low, turned), max(high, turned)
            whole = self.around is not None and self.around[1] - self.around[0] >= FULL_TURN
            if (whole or now - self.search_since > GIVE_UP_S) and can_speak and now - self.last_cue_at > guidance.MIN_GAP_S:
                self.stop()
                looked = "I looked all around and" if whole else "I"
                return f"{looked} can't see {label[0].lower() + label[1:]} here. I stopped looking. Go to another place and ask me again."
        return super().poll(now, heading, can_speak, force)
