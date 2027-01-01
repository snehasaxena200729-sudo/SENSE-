"""Main-loop side of guardian-assisted identification.

The existing pipeline is unchanged: YOLO + ByteTrack find a person, face_id.py
checks the face, people.PersonIdentityGate decides whether to speak a name.
This tracker only LISTENS to those results and keeps a private record of
people SENSE saw clearly but could not name, so the guardian can name them
later on the dashboard.

Rules (from the design brief):
* A record needs a clear face: NO_FACE results (back of the head, too dark,
  turned away) never create anything. Clothing and colour are never used.
* A record is created only after UNKNOWN_NEEDED of the last WINDOW clear-face
  checks of a track said UNKNOWN, none of them named someone, the identity
  gate has not named the track, and the face samples look like one person.
  One borderline frame of a registered person therefore creates nothing.
* One record per person while they are being tracked: one photo, replaced
  (same file) only by a clearly better one, never a new photo per frame.
* If ByteTrack renumbers the same person within a few seconds (same run,
  strong face match), the new track continues the same record. Anything
  else, such as a visitor coming back tomorrow, gets a NEW record that is
  only *flagged* as a possible duplicate for the guardian to merge. Two
  detections are never silently assumed to be the same person.
* If the gate later names the track (it was a registered person after all),
  the record is marked MATCHED and its photo and face samples are deleted.
* Nothing is spoken: the user still hears "a person", as before.

All work is on the main thread (two-thread rule), with throttled writes.
"""

import os
from collections import deque

import face_id
from guardian import paths, store
from people import NO_FACE, UNKNOWN


class UnknownPersonTracker:
    WINDOW = 5               # last clear-face checks per track considered
    UNKNOWN_NEEDED = 3       # of which this many must be UNKNOWN
    MAX_TRACK_SAMPLES = 8    # embeddings kept per track (best faces first)
    SAVED_SAMPLES = 5        # embeddings stored with a record
    CONTINUE_GAP_S = 5.0     # ByteTrack renumbering window
    CONTINUE_SIM = 0.50      # likeness needed to treat a new track as the same person (> 0.40)
    PHOTO_BETTER = 1.3       # replace the photo only if the face is this much bigger
    TOUCH_EVERY_S = 1.0      # last_seen write throttle
    TRACK_MAX_AGE_S = 3.0    # forget tracks ByteTrack stopped reporting (people.py uses 3 s)

    def __init__(self, conn, session_id, private_base=None, enabled=True):
        self.conn = conn
        self.session_id = session_id
        self.base = private_base
        self.enabled = enabled
        self.tracks = {}     # tid -> dict(results, samples, record, last_touch, last_seen, photo_q)
        try:
            store.migrate(conn)
            paths.ensure_private_dir(self.base)
        except Exception as e:  # noqa: BLE001  (never stop SENSE for this feature)
            print(f"👤 Unknown-person review off: {e}")
            self.enabled = False

    # ------------------------------------------------------------------ main loop
    def observe(self, tid, result, embedding, eye_px, frame, box, now, room=None,
                gate_label=None, profiles=None):
        """Call after each face check of a person track (same arguments the gate saw)."""
        if not self.enabled:
            return None
        t = self.tracks.setdefault(tid, {"results": deque(maxlen=self.WINDOW), "samples": [],
                                         "record": None, "last_touch": 0.0, "last_seen": now,
                                         "photo_q": 0.0})
        t["last_seen"] = now
        if gate_label is not None:                    # the gate named this track
            if t["record"] is not None:
                self._mark_matched(t["record"], gate_label, now)
                t["record"] = None
            return None
        if result is NO_FACE:
            if t["record"] is not None:
                self._touch(t, now, room)
            return t["record"]
        t["results"].append(result)
        if result == UNKNOWN and embedding is not None:
            q = float(eye_px or 0.0)
            t["samples"].append((q, embedding))
            t["samples"].sort(key=lambda s: -s[0])
            del t["samples"][self.MAX_TRACK_SAMPLES:]

        try:
            if t["record"] is None:
                if self._ready(t):
                    t["record"] = self._continue_or_create(t, frame, box, eye_px, now, room, profiles)
            else:
                self._touch(t, now, room)
                if result == UNKNOWN and embedding is not None:
                    self._maybe_add_sample(t, embedding, eye_px, now)
                    self._maybe_better_photo(t, frame, box, eye_px)
        except Exception as e:  # noqa: BLE001
            print(f"👤 Unknown-person record error: {e}")
        return t["record"]

    def prune(self, now):
        for tid in [k for k, t in self.tracks.items() if now - t["last_seen"] > self.TRACK_MAX_AGE_S]:
            t = self.tracks.pop(tid)
            if t["record"] is not None:
                self._touch(t, t["last_seen"], None, force=True)

    def present_records(self, now, max_age_s=2.0):
        return {t["record"] for t in self.tracks.values()
                if t["record"] is not None and now - t["last_seen"] <= max_age_s}

    # ------------------------------------------------------------------ internals
    def _ready(self, t):
        res = list(t["results"])
        if any(r not in (UNKNOWN, NO_FACE) for r in res):        # a name was seen: not unknown
            return False
        if sum(1 for r in res if r == UNKNOWN) < self.UNKNOWN_NEEDED:
            return False
        embs = [e for _, e in t["samples"]]
        if len(embs) < self.UNKNOWN_NEEDED:
            return False
        return _consistent(embs[: self.SAVED_SAMPLES])

    def _continue_or_create(self, t, frame, box, eye_px, now, room, profiles):
        embs = [e for _, e in t["samples"][: self.SAVED_SAMPLES]]
        # 1) ByteTrack renumbered the same person a moment ago?
        for other in self.tracks.values():
            rec = other["record"]
            if rec is None or other is t or now - other["last_seen"] > self.CONTINUE_GAP_S:
                continue
            if _similarity(embs, [e for _, e in other["samples"]]) >= self.CONTINUE_SIM:
                self._touch(t, now, room, force=True, record=rec)
                return rec
        # 2) a new record
        rec_id = self._create(t, frame, box, eye_px, now, room, embs, profiles)
        return rec_id

    def _create(self, t, frame, box, eye_px, now, room, embs, profiles):
        c = self.conn
        cur = c.execute(
            "INSERT INTO unknown_people (first_seen, last_seen, session_id, track_id, room, photo_quality, "
            "sightings, status) VALUES (?, ?, ?, ?, ?, ?, 1, ?)",
            (now, now, self.session_id, None, room, float(eye_px or 0.0), store.PENDING))
        rec_id = cur.lastrowid
        for q, e in t["samples"][: self.SAVED_SAMPLES]:
            c.execute("INSERT INTO unknown_face_samples (unknown_id, embedding, quality, ts) VALUES (?, ?, ?, ?)",
                      (rec_id, store.to_blob(e), float(q), now))
        c.execute("INSERT INTO unknown_sightings (unknown_id, ts, room, session_id) VALUES (?, ?, ?, ?)",
                  (rec_id, now, room, self.session_id))
        fname = f"unknown_{rec_id}.jpg"
        if self._save_photo(fname, frame, box):
            c.execute("UPDATE unknown_people SET photo_file = ? WHERE id = ?", (fname, rec_id))
        kind, ref, score = self._possible_match(rec_id, embs, profiles)
        if kind:
            c.execute("UPDATE unknown_people SET possible_match_kind = ?, possible_match_ref = ?, "
                      "possible_match_score = ? WHERE id = ?", (kind, ref, score, rec_id))
        c.commit()
        t["last_touch"], t["photo_q"] = now, float(eye_px or 0.0)
        print(f"👤 Unfamiliar person saved for guardian review (#{rec_id}).")
        return rec_id

    def _possible_match(self, rec_id, embs, profiles):
        """Best look-alike among registered people and other pending records (flag only)."""
        best = (None, None, 0.0)
        for name, pe in (profiles or {}).items():
            s = _similarity(embs, list(pe))
            if s >= face_id.MATCH_THRESHOLD and s > best[2]:
                best = ("person", name, s)
        rows = self.conn.execute("SELECT id FROM unknown_people WHERE status = ? AND id != ?",
                                 (store.PENDING, rec_id)).fetchall()
        for (oid,) in rows:
            s = _similarity(embs, store.samples_for(self.conn, oid))
            if s >= face_id.MATCH_THRESHOLD and s > best[2]:
                best = ("unknown", str(oid), s)
        return best if best[0] else (None, None, None)

    def _touch(self, t, now, room, force=False, record=None):
        rec = record if record is not None else t["record"]
        if rec is None or (not force and now - t["last_touch"] < self.TOUCH_EVERY_S):
            return
        if record is not None:      # a renumbered track joins the record: one more sighting
            self.conn.execute("UPDATE unknown_people SET last_seen = MAX(last_seen, ?), "
                              "room = COALESCE(?, room) WHERE id = ?", (now, room, rec))
        else:
            self.conn.execute("UPDATE unknown_people SET last_seen = MAX(last_seen, ?), "
                              "room = COALESCE(?, room) WHERE id = ? AND status = ?",
                              (now, room, rec, store.PENDING))
        self.conn.commit()
        t["last_touch"] = now

    def _maybe_add_sample(self, t, embedding, eye_px, now):
        """Keep collecting face views (up to SAVED_SAMPLES) while the person stays:
        more views make the later registration recognise them more reliably."""
        rec = t["record"]
        if t.get("full") == rec:                     # already has enough: no database read
            return
        have = store.samples_for(self.conn, rec)
        if len(have) >= self.SAVED_SAMPLES:
            t["full"] = rec
            return
        if not _consistent(have + [embedding]):
            return
        self.conn.execute("INSERT INTO unknown_face_samples (unknown_id, embedding, quality, ts) VALUES (?, ?, ?, ?)",
                          (rec, store.to_blob(embedding), float(eye_px or 0.0), now))
        self.conn.commit()

    def _maybe_better_photo(self, t, frame, box, eye_px):
        q = float(eye_px or 0.0)
        if q < t["photo_q"] * self.PHOTO_BETTER or t["record"] is None:
            return
        fname = f"unknown_{t['record']}.jpg"          # same file: replaced, never duplicated
        if self._save_photo(fname, frame, box):
            self.conn.execute("UPDATE unknown_people SET photo_file = ?, photo_quality = ? WHERE id = ?",
                              (fname, q, t["record"]))
            self.conn.commit()
            t["photo_q"] = q

    def _save_photo(self, fname, frame, box):
        if frame is None or box is None:
            return False
        h, w = frame.shape[:2]
        x1, y1, x2, y2 = (int(v) for v in box)
        # head and shoulders: the upper part of the person box, a little wider
        bw = x2 - x1
        y2 = min(y2, y1 + max(int(bw * 1.4), 60))
        x1, x2 = max(0, x1 - bw // 10), min(w, x2 + bw // 10)
        y1 = max(0, y1 - bw // 10)
        crop = frame[y1:y2, x1:x2]
        if crop.size == 0 or crop.shape[0] < 40 or crop.shape[1] < 40:
            return False
        path = os.path.join(paths.subdir(paths.UNKNOWN_FACES, self.base), fname)
        return paths.write_private_jpeg(path, crop, quality=88, max_width=480)

    def _mark_matched(self, rec_id, name, now):
        """The gate verified a registered person: this was not a stranger after all."""
        row = self.conn.execute("SELECT photo_file, status FROM unknown_people WHERE id = ?", (rec_id,)).fetchone()
        if not row or row[1] != store.PENDING:
            return
        if row[0]:
            paths.remove_private(paths.UNKNOWN_FACES, row[0], self.base)
        self.conn.execute("DELETE FROM unknown_face_samples WHERE unknown_id = ?", (rec_id,))
        self.conn.execute("UPDATE unknown_people SET status = ?, identified_name = ?, resolved_at = ?, "
                          "photo_file = NULL WHERE id = ?", (store.MATCHED, name, now, rec_id))
        self.conn.commit()


def _consistent(embs):
    """All samples look like one person (guards against a track jumping between people)."""
    return all(face_id.likeness(embs[i], embs[j]) >= face_id.MATCH_THRESHOLD
               for i in range(len(embs)) for j in range(i + 1, len(embs)))


def _similarity(a, b):
    """Mean of each sample's best match in the other set (0 if either is empty)."""
    if not len(a) or not len(b):
        return 0.0
    return float(sum(max(face_id.likeness(x, y) for y in b) for x in a) / len(a))
