"""
manager.py - HomeMap, the only class sense_master.py talks to.

    handle(text, now, known_names) -> sentence to speak, or None
        None = not a room command; SENSE's existing voice code carries on
        with the sentence exactly as before.
    observe(frame, boxes, names, heading, camera_stable, now, can_speak) -> sentence or None
        Once per frame (Phase 1). Saves views while you teach a room, and on
        every 10th steady frame checks which room the camera sees. Returns a
        teaching message ("Done. I've learned the kitchen") only when SENSE
        may speak (not listening, not already talking).

Every public method is wrapped: an error is printed once and the method
returns None, so a bug here can never stop SENSE or swallow a command.
"""

import functools
import os
import re
import time

from . import phrases as P
from . import replies as R
from .config import MappingConfig
from .doors import DoorLinks
from .floorplan import FloorPlan, layout_path, local_plan_path
from .home_model import HomeModel
from .navigate import Navigator
from .fingerprint import Embedder, orb_features, pack, sharpness, unpack
from .objects import ObjectRooms
from .photos import RoomPhotos
from .recognise import UNKNOWN, Recogniser, RoomModel
from .rooms import Rooms
from .schema import migrate
from .teaching import TeachSession

STOP_WORDS = {"stop", "done", "i'm done", "im done", "that's enough", "thats enough", "enough",
              "finish", "finished", "stop learning", "stop teaching", "ok stop", "okay stop", "i am done"}
# "Learn every room" (Sneha, 20 Dec: the kitchen was learned from 16 pictures, the other
# rooms not at all, so in her parents' room SENSE said "you seem to be in the kitchen").
_TOUR = re.compile(r"^(?:(?:re ?)?(?:learn|teach|save|scan|remember)(?: you)?|let's learn|lets learn)\s+"
                   r"(?:all|every|each|the other|all the|all of the|the rest of the|my|the whole)\s*"
                   r"(?:the |my )?(?:rooms?|house|home|flat)(?: one by one)?$")
TOUR_GO_WORDS = {"ready", "next", "go", "start", "ok", "okay", "yes", "i'm here", "im here", "i am here",
                 "i'm there", "im there", "here", "done", "haan", "ready now", "i'm ready", "im ready"}
TOUR_SKIP_WORDS = {"skip", "skip it", "skip this room", "next room", "not now", "later"}
TOUR_STOP_WORDS = {"stop", "cancel", "stop learning", "stop learning rooms", "that's enough", "thats enough",
                   "enough", "never mind", "nevermind", "bas", "stop looking"}
# Directions trust the room you NAMED only this long (teaching a room names it; 30 minutes
# later you can be anywhere) and the room SEEN only when two or more rooms are learned:
# with one learned room every room looks most like that one.
DIRECTIONS_DECLARED_S = 3 * 60
DIRECTIONS_MIN_TAUGHT = 2

# "What is in the kitchen?" / "How big is this room?": answered from the home's shapes
# (home_model.py, the 3D map on the dashboard). Only for floor-plan rooms or "this room":
# "what is in front of me" and "describe the scene" stay with SENSE's other answers.
_ROOM_INFO = re.compile(
    r"^(?:what(?:'s| is| all is| do i have| have i got| things are)(?: there)? in(?:side)?|whats in|what's inside|"
    r"describe|how big is|what size is|how large is|tell me about)\s+(?P<n>.+?)(?:\s+like)?$")
THIS_ROOM = {"this room", "the room", "here", "this place", "my current room", "the room i am in",
             "the room i'm in", "this"}

CANCEL_WORDS = {"cancel", "cancel that", "never mind", "nevermind", "forget it", "cancel learning"}


def _safe(fn):
    @functools.wraps(fn)
    def inner(self, *a, **kw):
        if not self.enabled:
            return None
        try:
            return fn(self, *a, **kw)
        except Exception as e:          # never let the home map break SENSE
            if fn.__name__ not in self._errors:
                self._errors.add(fn.__name__)
                print(f"🏠 Home map {fn.__name__} error (ignored): {e!r}")
            return None
    return inner


class HomeMap:
    def __init__(self, conn, session_id, cfg=None, clock=time.time, embedder=None, plan=None):
        self.cfg = cfg or MappingConfig()
        self.session_id = session_id
        self.clock = clock
        self.enabled = True
        self._errors = set()
        migrate(conn)                   # raises SchemaConflict -> create() switches us off
        self.rooms = Rooms(conn, clock)
        self.photos = RoomPhotos(conn, clock)
        self.doors = DoorLinks(conn, clock)
        self.objects = ObjectRooms(conn, clock)
        self.embedder = embedder        # None = corner features + landmarks only
        self.recogniser = Recogniser(self.cfg)
        self.teach = None
        self.tour = []                  # rooms still to learn after "learn every room"
        self.pending = []               # (text, time queued, keep even if old)
        self.frames = 0
        self._last_check = float("-inf")  # last room check by sight
        self.last_frame = None          # last steady frame, for an on-demand check
        self.last_landmarks = set()
        self.reload_rooms()
        self.plan, self.nav = None, None
        self._plan_from_file = plan is None
        self._plan_mtime = self._layout_mtime()
        try:                            # the floor plan (home_plan.json) is optional
            if plan is not False:       # plan=False: no floor plan (tests of the Phase 0 replies)
                self.plan = plan if plan is not None else FloorPlan.load()
                self.nav = Navigator(self.plan, self._hazards(self.plan))
        except Exception as e:          # noqa: BLE001  no plan: room commands work as before
            print(f"🏠 Floor plan off ({e})")

    # ------------------------------------------------------------ data
    def reload_rooms(self):
        models = []
        for room in self.rooms.all():
            views = []
            for row in self.photos.for_room(room["id"]):
                if not row["fingerprint"]:
                    continue
                emb, pts, des = unpack(row["fingerprint"])
                if emb is not None and self.embedder is None:
                    emb = None          # can't compare with no model loaded
                views.append({"emb": emb, "pts": pts, "des": des, "landmarks": row["landmarks"]})
            models.append(RoomModel(room["id"], room["name"], views))
        self.recogniser.set_rooms(models)

    def taught_rooms(self):
        return {rid: m.name for rid, m in self.recogniser.rooms.items()}

    def _features(self, frame):
        emb = self.embedder.embed(frame) if self.embedder is not None else None
        pts, des = orb_features(frame)
        return emb, pts, des

    def _landmarks(self, boxes, names):
        """Set of landmark class names in this frame's YOLO boxes (None if YOLO skipped)."""
        if boxes is None:
            return None
        out = set()
        if hasattr(boxes, "cls"):                         # ultralytics Boxes
            pairs = zip(boxes.cls.tolist(), boxes.conf.tolist())
            pairs = ((names[int(c)], float(s)) for c, s in pairs)
        else:                                              # [(name, conf)] in tests
            pairs = boxes
        for name, conf in pairs:
            if conf >= self.cfg.landmark_min_conf and name in self.cfg.landmark_classes:
                out.add(name)
        return out

    def _say(self, text, now, keep=False):
        self.pending.append((text, now, keep))

    # ------------------------------------------------------------ frames
    @_safe
    def observe(self, frame, boxes, names, heading, camera_stable, now=None, can_speak=True):
        now = self.clock() if now is None else now
        self.frames += 1
        landmarks = self._landmarks(boxes, names)
        if landmarks is not None:
            self.last_landmarks = landmarks
        if self.teach is not None:
            sess = self.teach

            def capture():
                emb, pts, des = self._features(frame)
                return {"emb": emb, "pts": pts, "des": des, "landmarks": sorted(self.last_landmarks)}
            ev = sess.feed(heading, now, sharpness(frame), capture)
            if ev is not None:
                self._teach_event(ev, now)
        elif camera_stable and self.recogniser.rooms and self.frames % self.cfg.recognise_every_n == 0 \
                and now - self._last_check >= self.cfg.recognise_min_interval_s:
            self._last_check = now
            emb, pts, des = self._features(frame)
            self.recogniser.update(emb, pts, des, self.last_landmarks, now)
        if camera_stable:
            self.last_frame = frame
        if self.nav is not None and self.nav.busy:
            cue = self.nav.observe(heading, now, self._seen_room())
            if cue:
                self._say(cue, now, keep=True)
        return self._pop(now, can_speak)

    def _seen_room(self):
        """Room recognised by sight with confidence, else None (never the declared room)."""
        state, p = self.recogniser.best()
        if state is not None and state != UNKNOWN and p >= self.cfg.sure_prob and self.recogniser.verified(state):
            m = self.recogniser.rooms.get(state)
            return m.name if m is not None else None
        return None

    def _pop(self, now, can_speak):
        self.pending = [p for p in self.pending if p[2] or now - p[1] <= 8.0]
        if can_speak and self.pending:
            return self.pending.pop(0)[0]
        return None

    def _teach_event(self, ev, now):
        kind, info = ev
        sess = self.teach
        if kind == "nudge":
            self._say(R.teach_nudge(), now)
        elif kind == "progress":
            self._say(R.teach_halfway(), now)
        elif kind == "done":
            self._say(self._finish_teaching(now), now, keep=True)
        elif kind == "failed":
            self.teach = None
            if self.tour:
                self._say(f"I couldn't see enough of {R.spoken_room(sess.room_name)}. Say ready to try again, "
                          f"or skip.", now, keep=True)
            else:
                self._say(R.teach_failed(sess.room_name), now, keep=True)

    def _finish_teaching(self, now):
        sess, self.teach = self.teach, None
        if sess.relearn:
            self.photos.clear(sess.room_id)
        for v in sess.views:
            self.photos.add(sess.room_id, heading_deg=v["heading_deg"],
                            fingerprint=pack(v["emb"], v["pts"], v["des"]),
                            landmarks=v["landmarks"], session_id=self.session_id, now=now)
        self.reload_rooms()
        self.recogniser.assert_room(sess.room_id)
        self.rooms.register(sess.room_name, self.session_id, now)    # you are here now
        print(f"🏠 Learned {sess.room_name}: {len(sess.views)} views, {sess.coverage_deg():.0f} degrees")
        done = R.teach_done(sess.room_name, len(sess.views))
        if self.tour:
            self.tour = [r for r in self.tour if r.lower() != sess.room_name.lower()]
            return done + " " + self._tour_next()
        return done

    def _start_teaching(self, room, heading, now, relearn=False):
        self.teach = TeachSession(room["id"], room["name"], heading, now, self.cfg, relearn=relearn)
        self.pending = []
        return R.teach_start(room["name"], relearn)

    # ------------------------------------------------------------ voice
    @_safe
    def handle(self, text, now=None, known_names=(), heading=0.0):
        now = self.clock() if now is None else now
        t = P.normalise(text, self.cfg)
        if self.teach is not None and (t in STOP_WORDS or t in CANCEL_WORDS):
            sess = self.teach
            if t in CANCEL_WORDS:
                self.teach = None
                return R.teach_cancelled(sess.room_name)
            kind, _ = sess.stop()
            if kind == "done":
                return self._finish_teaching(now)
            self.teach = None
            return R.teach_failed(sess.room_name)
        reply = self._tour_control(t, now, heading)
        if reply:
            return reply
        self.refresh_plan()
        if self.nav is not None and self.teach is None:
            reply = self.nav.control(text, heading, now)
            if reply:
                return reply
            reply = self._navigate(t, now, known_names, heading)
            if reply:
                return reply
            reply = self._room_info(t, now)
            if reply:
                return reply
        cmd = P.parse(text, self.rooms.names(), known_names, self.cfg)
        if cmd is None:
            return None
        print(f"🏠 Room command: {cmd.kind}" + (f" ({cmd.room})" if cmd.room else ""))
        if self.teach is not None and cmd.kind != P.LIST:
            return R.still_teaching(self.teach.room_name)
        if cmd.kind == P.LIST:
            return R.room_list(self.rooms.names())
        if cmd.kind == P.TEACH:
            if not cmd.room:
                return R.teach_missed(cmd.heard)
            room, is_new = self.rooms.register(cmd.room, self.session_id, now)
            if self.photos.count(room["id"]) > 0:
                self.recogniser.assert_room(room["id"])
                return R.already_taught(room["name"])
            return self._start_teaching(room, heading, now)
        if cmd.kind == P.RELEARN:
            if cmd.room:
                room = self.rooms.get(cmd.room)
                if room is None:
                    return R.relearn_unknown(cmd.room)
            else:
                room = self.current_room(now)
                if room is None:
                    return R.relearn_which()
            return self._start_teaching(room, heading, now, relearn=True)
        if cmd.kind == P.WHERE_AM_I:
            return self._where_am_i(now)
        if cmd.kind == P.GO:
            known = self.rooms.get(cmd.room) is not None
            cur = self.current_room(now)
            return R.go(cmd.room, known, cur["name"] if cur else None)
        return None

    # ------------------------------------------------------------ learn every room
    def _plan_rooms(self):
        if self.plan is not None:
            return [r["name"] for r in self.plan.rooms.values()]
        return list(self.rooms.names())

    def _taught(self, name):
        room = self.rooms.get(name)
        return room is not None and self.photos.count(room["id"]) > 0

    def _where_to_stand(self, name):
        return (f"Go to the middle of {R.spoken_room(name)}" if name.lower() == "hall"
                else f"Go into {R.spoken_room(name)} and stand in the middle")

    def _tour_next(self):
        if not self.tour:
            return "That's every room. Now I can tell the rooms apart."
        name = self.tour[0]
        return f"{self._where_to_stand(name)}, then say ready."

    def _tour_control(self, t, now, heading):
        """'learn every room', then 'ready' / 'skip' / 'stop' between rooms."""
        if self.teach is not None:
            return None
        if _TOUR.match(t):
            again = t.startswith("re")
            names = self._plan_rooms()
            todo = names if again else [n for n in names if not self._taught(n)]
            if not todo:
                return ("I have already learned every room: " + R.join([R.spoken_room(n) for n in names]) +
                        ". Say relearn all rooms to do them again.")
            self.tour = todo
            done = [n for n in names if n not in todo]
            print(f"🏠 Learning every room: {todo}" + (f" (already learned: {done})" if done else ""))
            return (f"Okay, let's learn every room, one at a time. In each one I take about "
                    f"{self.cfg.done_bins} pictures while you turn slowly all the way round. "
                    f"Rooms to learn: {R.join([R.spoken_room(n) for n in todo])}. " + self._tour_next())
        if not self.tour or (self.nav is not None and self.nav.busy):
            return None
        if t in TOUR_STOP_WORDS:
            left, self.tour = self.tour, []
            return f"Okay, I stopped. Still to learn: {R.join([R.spoken_room(n) for n in left])}."
        if t in TOUR_SKIP_WORDS:
            self.tour = self.tour[1:]
            return self._tour_next()
        if t in TOUR_GO_WORDS:
            name = self.tour[0]
            room, _ = self.rooms.register(name, self.session_id, now)
            return self._start_teaching(room, heading, now, relearn=self.photos.count(room["id"]) > 0)
        return None

    def whisper_hints(self):
        """Place names from the floor plan, for Whisper's spelling hints (nouns only)."""
        if self.plan is None:
            return []
        names = [r["name"] for r in self.plan.rooms.values() if r.get("door")]
        names += [p["name"] for p in self.plan.places.values()
                  if not p["name"].startswith(("my ", "parents'"))]
        return [n for n in names if n != "my room"][:12]

    def guiding(self):
        """True while directions are running (SENSE is waiting for 'ready' / 'next')."""
        return bool(self.nav is not None and self.nav.busy and self.teach is None)

    @_safe
    def guide(self, text, now=None, heading=0.0):
        """While directions are running: 'next', 'repeat', 'stop', 'how many steps left',
        or the answer to 'where are you now?'. None otherwise (and always when idle)."""
        now = self.clock() if now is None else now
        if self.tour and self.teach is None and not (self.nav is not None and self.nav.busy):
            reply = self._tour_control(P.normalise(text, self.cfg), now, heading)
            if reply:
                print(f"🏠 Learning rooms: heard '{text}' -> '{reply[:60]}'")
            return reply
        if self.nav is None or not self.nav.busy or self.teach is not None:
            return None
        reply = self.nav.control(text, heading, now)
        print(f"🏠 Directions ({self.nav.state or 'ended'}) heard '{text}' -> "
              + (f"'{reply[:60]}'" if reply else "not for directions, passed on"))
        return reply

    def _navigate(self, t, now, known_names, heading):
        """'take me to the kitchen' / '... the stove from the main gate', using the floor plan."""
        m = P.GO_ANY.match(t)
        asked_where = False
        if not m:
            m = P.WHERE_PLACE.match(t)
            if not m:
                return None
            asked_where = True
        heard = m.group("n")
        start = None
        if " from " in heard:
            heard, src = heard.split(" from ", 1)
            start = self.plan.find(src)
        # bare "sofa" / "cupboard" stay with SENSE's find-the-object guidance, like "bed"
        # (they are only start answers: "where are you now?" "on the sofa")
        exclude = set(self.cfg.not_rooms) | {"sofa", "cupboard"} | {n.lower() for n in known_names}
        goal = self.plan.find(heard, exclude=exclude)
        if goal is None:
            return None
        seen_words = exclude | {"sink", "fridge", "refrigerator", "sofa", "oven", "microwave", "toilet"}
        if asked_where and goal.kind == "place" and set(goal.name.replace("'", " ").split()) & seen_words:
            return None               # "where is my bed / the corner table": existing WHERE answer
        cur = None
        if start is None:
            room = self._room_for_directions(now)
            cur = room["name"] if room else None
        print(f"🏠 Directions: to {goal.name}" + (f" from {start.name}" if start else
                                                 f" (current room: {cur})"))
        return self.nav.go(goal, start, heading, now, current_room=cur)

    def _hazards(self, plan):
        """Hazards marked on the dashboard map, by walk ({} when there is no saved map)."""
        if not self._plan_from_file:
            return {}
        try:
            return HomeModel.load(plan).hazard_walks()
        except Exception as e:         # noqa: BLE001  directions work without them
            print(f"🏠 Hazard markers not loaded ({e})")
            return {}

    def live_route(self):
        """For the dashboard's live map: the directions being given, or None."""
        if self.nav is None or not self.nav.busy:
            return None
        try:
            return self.nav.progress()
        except Exception:              # noqa: BLE001
            return None

    def report_room_size(self, room, width_m, depth_m, source="depth sensor"):
        """Hook for a depth sensor: the real size of a room in metres (home_model.record_room_size).
        The dashboard offers it to the guardian; the map changes only when they apply it."""
        from .home_model import record_room_size
        try:
            record_room_size(room, width_m, depth_m, source)
            return True
        except Exception as e:         # noqa: BLE001
            print(f"🏠 Room size not recorded ({e})")
            return False

    @staticmethod
    def _layout_mtime():
        """Changes when the dashboard saves a map or makes a new plan from a picture."""
        out = []
        for path in (layout_path(), local_plan_path()):
            out.append(os.path.getmtime(path) if os.path.isfile(path) else None)
        return tuple(out)

    def refresh_plan(self):
        """A map saved on the dashboard can MOVE things (a new walking spot for the stove):
        reload the plan between directions, never in the middle of them."""
        mtime = self._layout_mtime()
        if mtime == self._plan_mtime or not self._plan_from_file or self.plan is None:
            return
        if self.nav is not None and self.nav.busy:
            return
        try:
            plan = FloorPlan.load()
        except Exception as e:         # noqa: BLE001  keep the plan we have
            print(f"🏠 New home map not loaded ({e})")
            self._plan_mtime = mtime
            return
        self.plan, self.nav = plan, Navigator(plan, self._hazards(plan))
        self._home = None
        self._plan_mtime = mtime
        print("🏠 Home map updated from the dashboard")

    def home_model(self):
        """The home's shapes (home_model.py), reloaded when the dashboard saves a new layout."""
        self.refresh_plan()
        if self.plan is None:
            return None
        path = HomeModel.layout_path()
        mtime = self._layout_mtime()
        if getattr(self, "_home", None) is None or self._home_mtime != mtime:
            self._home = HomeModel.load(self.plan, path)
            self._home_mtime = mtime
        return self._home

    def _room_info(self, t, now):
        m = _ROOM_INFO.match(t)
        if not m:
            return None
        heard = re.sub(r"^(?:the|a|an)\s+", "", m.group("n")).strip()
        if heard in THIS_ROOM or m.group("n") in THIS_ROOM:
            room = self.current_room(now)
            if room is None:
                return ("I'm not sure which room this is. Ask me about a room by name, "
                        "like: what is in the kitchen?")
            name = room["name"]
        else:
            match = self.plan.find(heard)
            if match is None or match.kind != "room":
                return None
            name = match.name
        model = self.home_model()
        reply = model.describe_room(name) if model else None
        if reply:
            print(f"🏠 Room info: {name}")
        return reply

    def _where_am_i(self, now):
        declared = self.declared_room(now)
        if not self.recogniser.rooms:             # nothing taught by sight yet: Phase 0 answer
            if declared is not None:
                return R.where_am_i(declared["name"], now - declared["last_declared_at"], True)
            return R.where_am_i(None, 0, bool(self.rooms.names()))
        rec = self.recogniser
        if (rec.last_update is None or now - rec.last_update > self.cfg.belief_fresh_s) \
                and self.last_frame is not None:
            emb, pts, des = self._features(self.last_frame)
            rec.update(emb, pts, des, self.last_landmarks, now)
        state, p = rec.best()
        if state is not None and state != UNKNOWN and p >= self.cfg.likely_prob:
            return R.recognised(rec.rooms[state].name, p >= self.cfg.sure_prob and rec.verified(state))
        if state == UNKNOWN and p >= self.cfg.likely_prob and declared is None:
            return R.unknown_place()
        if declared is not None:
            return R.not_sure(declared["name"], now - declared["last_declared_at"])
        if self.last_frame is None:
            return R.no_camera_yet()
        return R.not_sure()

    # ------------------------------------------------------------ state
    def declared_room(self, now):
        """The room the user named in THIS run, if recent enough; else None."""
        room = self.rooms.last_declared(self.session_id)
        if room is None or now - room["last_declared_at"] > self.cfg.declared_room_valid_s:
            return None
        return room

    def _room_for_directions(self, now):
        """The room directions may start from: seen by sight with 2+ rooms learned, or named
        in the last few minutes. Else None, and the directions ask where you are."""
        state, p = self.recogniser.best()
        if len(self.recogniser.rooms) >= DIRECTIONS_MIN_TAUGHT and state is not None and state != UNKNOWN \
                and p >= self.cfg.sure_prob and self.recogniser.verified(state):
            return self.rooms.get_by_id(state)
        room = self.rooms.last_declared(self.session_id)
        if room is not None and now - room["last_declared_at"] <= DIRECTIONS_DECLARED_S:
            return room
        return None

    def current_room(self, now):
        """Recognised room if SENSE is sure, else the room the user last named."""
        state, p = self.recogniser.best()
        if state is not None and state != UNKNOWN and p >= self.cfg.sure_prob and self.recogniser.verified(state):
            return self.rooms.get_by_id(state)
        return self.declared_room(now)


class _Disabled:
    """Stands in when the home map can't start: every call does nothing."""
    enabled = False

    def handle(self, *a, **kw):
        return None

    observe = handle
    guide = handle

    def guiding(self):
        return False


def create(session_id, conn=None, cfg=None, download=True):
    """Make the home map on memory_db's connection; never raises."""
    try:
        if conn is None:
            import memory_db
            conn = memory_db._get_conn()
        embedder = Embedder.create(download=download)
        home = HomeMap(conn, session_id, cfg, embedder=embedder)
        n, taught = len(home.rooms.names()), len(home.recogniser.rooms)
        print(f"🏠 Home map on ({n} room{'s' if n != 1 else ''} registered, {taught} learned by sight).")
        return home
    except Exception as e:
        print(f"🏠 Home map off ({e!r})")
        return _Disabled()
