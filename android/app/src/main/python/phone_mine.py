"""Keeps "my laptop" the user's laptop when the camera turns away and comes back.

SENSE's own check (personal/) wants the same colours in the same direction, and both change when somebody walks around
with the phone on the chest: from another side, in another light, the laptop became just "a laptop". Here SENSE also
learns what the thing looks like, with the picture model that is in the app for rooms. It takes several looks when the
user says "this is my laptop", and more later, each time it is sure.

Measured on videos of 13 laptops, 11 cups and 14 bottles that people filmed with phones while walking around them:
the same thing from another side scores above LIKE in 9 of 10 pictures, another laptop in 2 of 10. So several pictures
decide, a second one of the same kind in view makes SENSE careful, and what it can't tell stays "a laptop".
"""
import io
from collections import deque

import numpy as np

LIKE = 0.72                # as alike as two pictures of one thing
MAYBE = 0.64               # enough when it stands where it was left
WHERE_DEG = 40.0
COLOURS = 0.45             # the colours may differ a lot, but not completely
CLEARLY = 0.04             # so much more alike than another one in view
LOOKS = 12                 # pictures kept for each thing
NEW_LOOK = 0.9             # a picture more alike than this teaches nothing new
TEACH_S = 6.0              # looks are collected this long after "this is my ..."
EVERY_S = 0.25


class Mine:
    def __init__(self, program):
        self.p = program
        self.embed = getattr(getattr(program.home_map, "embedder", None), "embed", None)
        self.looks, self.tracks, self.teaching = {}, {}, None
        items = program.personal_items
        if self.embed is None or not items.enabled:
            return
        self.conn = items.store.conn
        self.conn.execute("CREATE TABLE IF NOT EXISTS phone_looks (name TEXT PRIMARY KEY, looks BLOB)")
        for name, blob in self.conn.execute("SELECT name, looks FROM phone_looks").fetchall():
            if name in items.matcher.items:
                self.looks[name] = list(np.load(io.BytesIO(blob), allow_pickle=False))
        self.known = program.custom_item_for_track
        program.custom_item_for_track = self.name
        self._after(items, "teach", self._taught)
        self._after(items, "forget", lambda _r, name: self._drop(name.lower()))
        self._after(items, "rename", self._renamed)

    @staticmethod
    def _after(thing, method, then):
        before = getattr(thing, method)

        def both(*a, **k):
            result = before(*a, **k)
            then(result, *a)
            return result
        setattr(thing, method, both)

    # ---------------------------------------------------------------- learning
    def _taught(self, _result, name, _category, _sig, tid, *_rest):
        self.looks[name] = []                              # taught again: only the new looks count
        self.teaching = (name, tid, self.p.time.time() + TEACH_S)

    def _drop(self, name):
        self.looks.pop(name, None)
        self.conn.execute("DELETE FROM phone_looks WHERE name = ?", (name,))
        self.conn.commit()

    def _renamed(self, _result, old, new):
        looks = self.looks.get(old.lower())
        self._drop(old.lower())
        if looks:
            self.looks[new.lower()] = looks
            self._save(new.lower())

    def _learn(self, name, look):
        looks = self.looks.setdefault(name, [])
        if looks and max(float(look @ v) for v in looks) > NEW_LOOK:
            return
        looks.append(look)
        if len(looks) > LOOKS:                             # keep the first ones, and drop the one most like the others
            table = np.array(looks) @ np.array(looks).T - 2 * np.eye(len(looks))
            del looks[4 + int(np.argmax(table.max(1)[4:-1]))]
        self._save(name)

    def _save(self, name):
        out = io.BytesIO()
        np.save(out, np.array(self.looks[name], np.float32), allow_pickle=False)
        self.conn.execute("INSERT OR REPLACE INTO phone_looks (name, looks) VALUES (?, ?)", (name, out.getvalue()))
        self.conn.commit()

    # ---------------------------------------------------------------- recognising
    def name(self, tid, crop, category, center_x, now):
        """Takes the place of custom_item_for_track in sense_master.py."""
        name = self.known(tid, crop, category, center_x, now)
        matcher = self.p.personal_items.matcher
        kind = matcher.kind(category)
        mine = [n for n, item in matcher.items.items() if item.category == kind]
        if not mine or crop.size == 0:
            return name
        track = self.tracks.setdefault(tid, {"checks": deque(maxlen=5), "at": -1e9, "name": None, "like": 0.0, "kind": kind})
        due = now - track["at"] >= EVERY_S
        track["seen"] = now
        if due:
            track["at"] = now
            look = self.embed(crop)
            if self.teaching and tid == self.teaching[1] and now < self.teaching[2]:
                self._learn(self.teaching[0], look)
                track["name"] = self.teaching[0]
                return self.teaching[0]
            if name and not self.looks.get(name):
                self._learn(name, look)                    # taught before this version of the app
            self._check(tid, track, mine, look, crop, center_x, now)
        self.tracks = {t: v for t, v in self.tracks.items() if now - v["seen"] < 3}
        if name and track["name"] is None and self.looks.get(name) and len(track["checks"]) >= 4 and track["like"] < 0.5:
            return None                                    # the colours fit, but it is something else
        return track["name"] or name

    def _check(self, tid, track, mine, look, crop, center_x, now):
        p, matcher = self.p, self.p.personal_items.matcher
        angle = p.spatial.world_angle(center_x, p.frame_width, p.cumulative_camera_heading)
        best = max(((max((float(look @ v) for v in self.looks.get(n) or [np.zeros(len(look))]), default=0.0), n)
                    for n in mine))
        like, name = best
        track["like"] = max(like, 0.8 * track["like"])
        item = matcher.items[name]
        there = item.world_angle is not None and item.session_id == matcher.session_id and \
            abs(p.spatial.wrap_angle(angle - item.world_angle)) < WHERE_DEG
        rivals = [t for t, v in self.tracks.items() if t != tid and v["kind"] == track["kind"] and now - v["seen"] < 0.6]
        colours = item.similarity(p.get_unified_chroma_signature(crop))
        fits = like >= (MAYBE if there and not rivals else LIKE) and (colours is None or colours >= COLOURS) and \
            all(like > self.tracks[t]["like"] + CLEARLY for t in rivals)
        track["checks"].append(name if fits else None)
        votes = [c for c in track["checks"] if c == name]
        if track["name"] is None:
            if len(votes) >= 3 or len(votes) >= 2 and like >= 0.8:
                track["name"] = name
        elif not track["checks"] or not any(c == track["name"] for c in track["checks"]):
            track["name"] = None                           # five looks in a row that don't fit
        if track["name"]:
            for t in rivals:                               # one laptop is mine, never two
                if self.tracks[t]["name"] == track["name"]:
                    self.tracks[t]["name"] = None
            item = matcher.items[track["name"]]
            item.world_angle, item.session_id, item.last_seen = angle, matcher.session_id, now
            state = matcher.tracks.get(tid)
            if state is not None:
                state.locked, state.doubt = track["name"], 0
            if like >= MAYBE and len(votes) >= 4 and not rivals:
                self._learn(track["name"], look)

    def of(self, tid):
        """'your laptop' for a track that is the user's, else None."""
        track = self.tracks.get(tid)
        return self.p.spoken_name(track["name"]) if track and track["name"] else None
