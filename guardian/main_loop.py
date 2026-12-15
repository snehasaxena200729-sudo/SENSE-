"""The few calls sense_master.py makes into guardian/ (kept here so the main
loop only gains a handful of lines).

    hooks = GuardianHooks.create(conn, SESSION_ID, face_ident, person_gate,
                                 refresh_people, known_people, home_map)
    ...after each face check of a person track:
    hooks.on_face_check(tid, result, emb, eye_px, raw_frame, box, now)
    ...once per frame, after the HUD is drawn:
    hooks.per_frame(now, raw_frame, status_fn)

Everything runs on the main thread. Every call is wrapped so a problem here
can never stop the camera, detection, safety warnings or voice.
"""

from guardian import live_status, store
from guardian.sync import SettingsWatcher
from guardian.unknown_tracker import UnknownPersonTracker


class GuardianHooks:
    def __init__(self, conn, session_id, face_ident, person_gate, refresh_people, known_people,
                 home_map=None, private_base=None, extra_keys=()):
        self.conn = conn
        self.face_ident = face_ident
        self.gate = person_gate
        self.refresh_people = refresh_people
        self.known_people = known_people
        self.home_map = home_map
        store.migrate(conn)
        self.tracker = UnknownPersonTracker(conn, session_id, private_base,
                                            enabled=face_ident is not None)
        self.status = live_status.StatusWriter(conn, private_base)
        self.watcher = SettingsWatcher(conn, (store.PROFILES_VERSION_KEY, live_status.LIVE_KEY) + tuple(extra_keys))
        self.status.set_live_enabled(self.watcher.get(live_status.LIVE_KEY) == "1")
        self._room, self._room_at = None, -1e9
        self.listeners = {}      # settings key -> callable(new_value), for other features (SOS)

    @classmethod
    def create(cls, *args, **kwargs):
        try:
            return cls(*args, **kwargs)
        except Exception as e:  # noqa: BLE001
            print(f"🛡️ Guardian features off ({e})")
            return None

    def on(self, key, fn):
        self.listeners[key] = fn

    # ------------------------------------------------------------------
    def room_name(self, now):
        """Current room name (cached for a second: asked on every face check)."""
        if now - self._room_at < 1.0:
            return self._room
        self._room_at, self._room = now, None
        hm = self.home_map
        if hm is None or not getattr(hm, "enabled", False) or not hasattr(hm, "current_room"):
            return None
        try:
            room = hm.current_room(now)
        except Exception:  # noqa: BLE001
            return None
        self._room = room["name"].title() if room and room.get("name") else None
        return self._room

    def on_face_check(self, tid, result, embedding, eye_px, frame, box, now):
        try:
            self.tracker.observe(tid, result, embedding, eye_px, frame, box, now,
                                 room=self.room_name(now), gate_label=self.gate.label(tid),
                                 profiles=self.face_ident.profiles if self.face_ident is not None else None)
        except Exception as e:  # noqa: BLE001
            print(f"👤 Unknown-person tracking error: {e}")

    def per_frame(self, now, frame, status_fn):
        try:
            self.tracker.prune(now)
            changed = self.watcher.poll(now)
            if store.PROFILES_VERSION_KEY in changed:
                self._reload_faces()
            if live_status.LIVE_KEY in changed:
                self.status.set_live_enabled(self.watcher.get(live_status.LIVE_KEY) == "1")
            for key in changed:
                if key in self.listeners:
                    self.listeners[key](self.watcher.get(key))
            self.status.tick(now, frame, status_fn)
        except Exception as e:  # noqa: BLE001
            print(f"🛡️ Guardian per-frame error: {e}")

    def unknown_in_view(self, now):
        return len(self.tracker.present_records(now))

    def _reload_faces(self):
        """The guardian named, renamed, merged or deleted someone on the dashboard."""
        self.refresh_people()
        known = {n.lower() for n in self.known_people}
        for name in {n for n in self.gate.locked.values()}:
            if name.lower() not in known:          # renamed or deleted: verify again from scratch
                self.gate.forget_name(name)
        print("👥 Registered people reloaded from the dashboard.")
