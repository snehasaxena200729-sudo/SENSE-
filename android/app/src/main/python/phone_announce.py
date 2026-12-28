"""Says by itself who and what comes into view, at once, also while the user walks.

SENSE on a computer waits for a steady camera before it says who is there. A phone on the chest of somebody who
walks is never steady, and a blind user can't see that SENSE is silent. So here everything new is said as soon as
SENSE is sure of it: first what stands in the way, then people, by name when SENSE knows them.
"Careful" and "Stop" warnings go before all of this and are not changed.
"""
from people import UNKNOWN

WAY_DEG = 20.0             # what stands in the way
WAY_M = 4.0
FAR_M = 2.0                # not said soon after a warning about something nearer
AGAIN_S = 30.0             # the same thing in the same place is not said again before this
SAME_PLACE_DEG = 30.0
BETWEEN_S = 3.0            # between two things in the way, so that a furnished room is not one long list
SURE = 3                   # pictures in which it was seen
NAME_WAIT_S = 1.5          # this long a face may take to get its name, before "Person" is said
WAIT = object()
GONE_S = 8.0               # who was away this long is announced again


class Announcer:
    def __init__(self, program, way=None, home=None, talk=None):
        self.p, self.way, self.home = program, way, home      # phone_sense.WayAhead, phone_sense.AtHome
        self.talk = talk           # phone_talk.Talk
        self.things = []           # (class, world angle, when it was said)
        self.last_thing = -1e9
        self.people = {}           # name -> last seen
        self.unnamed = {}          # track -> (first seen, last seen)
        self.said = set()          # tracks of people who were said without a name
        self.counted, self.counted_at = 0, -1e9
        program.MIN_FRAMES_TO_CONFIRM = SURE        # a phone sees fewer pictures a second than a computer

    def look(self, now):
        """Called once for each picture."""
        people = self._people(now)
        waiting = any(now - first < 5 for first, _ in self.unnamed.values())
        self.p.FACE_EVERY_N = 1 if waiting else 3                       # who is it? looked at in every picture
        if not self._may_speak(now):
            return
        message = self._thing(now) or people()
        if message and message is not WAIT:
            self.p.speak(message + ".")
            self.p.notifier.last_spoken_at = now

    def _may_speak(self, now):
        p = self.p
        return not (p.is_listening or not p.voice_queue.empty() or p.guide.active or p.enrolment is not None or p.is_speaking()
                    or p.ocr is not None and p.ocr.active or p.notifier.level == "quiet"
                    or self.talk is not None and self.talk.busy(p)) \
            and now - p.notifier.last_spoken_at >= 0.8 and p.notifier.safety_clear(1.0)

    def _measured(self, box, table=False):
        """Metres from the depth picture, which is much nearer to the truth than the size of the box."""
        w, h = self.p.frame_width, self.p.frame_height
        part = (box[0] / w, box[1] / h, box[2] / w, box[3] / h)
        if table and self.way:
            edge = self.way.edge(part)                   # its nearest side, not its middle or what stands on it
            if edge:
                return edge[0]
        return self.way and self.way.metres(part)

    def _where(self, box):
        angle = self.p.spatial.pixel_to_angle((box[0] + box[2]) / 2, self.p.frame_width)
        return angle, self.p.spatial.direction_phrase(angle)

    # ---------------------------------------------------------------- things in the way
    def _thing(self, now):
        self.things = [t for t in self.things if now - t[2] < AGAIN_S]
        if self.home and self.home.leading and self.way is not None and self.way.works():
            return WAIT                                  # on the way somewhere only close dangers count: phone_path.py
        near, coming = [], False
        for obj in self.p.coco_objects.visible(now):
            angle, where = self._where(obj.box)
            metres = self._measured(obj.box, obj.cls == "table") or obj.current_distance(now)
            if obj.cls == "person" or abs(angle) > WAY_DEG or \
                    not (obj.filled or metres is not None and metres <= WAY_M):
                continue
            world = self.p.cumulative_camera_heading + angle
            known = [i for i, (cls, at, _) in enumerate(self.things)
                     if cls == obj.cls and abs(self.p.spatial.wrap_angle(world - at)) < SAME_PLACE_DEG]
            if known:                                    # still there: it isn't said again while it stays in sight
                self.things[known[0]] = (obj.cls, world, now)
            elif obj.hits < SURE:
                coming = True                            # people wait for it: what is in the way goes first
            else:
                near.append((metres or 0.0, obj.cls, where, world, getattr(obj, "bt_id", None)))
        if not near or now - self.last_thing < BETWEEN_S:
            return WAIT if coming else None
        metres, cls, where, world, track = min(near, key=lambda n: n[0])
        if self.home and self.home.leading and metres > FAR_M:
            return None
        if self.way is not None:
            in_the_way = self.way.watch.metres
            if metres > FAR_M and now - self.way.said_at < 6 or in_the_way and metres > in_the_way + 0.8:
                return None                              # first what is right in front, a chair 9 feet away can wait
        self.things.append((cls, world, now))
        self.last_thing = now
        name = "TV" if cls == "tv" else cls.capitalize()
        own = self.home and self.home.mine and self.home.mine.of(track)
        if own:
            name = own[0].upper() + own[1:]
        return f"{name} {where}{_away(metres)}"

    # ---------------------------------------------------------------- people
    def _people(self, now):
        """Keeps up with who is there. Returns what makes the sentence, for when SENSE may speak."""
        new, unnamed, named = [], [], set()
        for track, person in self.p.active_people_crops.items():
            name = person["current_label"]
            if name != "Person":
                self.unnamed.pop(track, None)
                named.add(name)
                if now - self.people.get(name, -1e9) > GONE_S:
                    new.append((name, person["box"]))
                else:
                    self.people[name] = now
            else:
                first, _ = self.unnamed.get(track, (now, now))
                self.unnamed[track] = (first, now)
                unnamed.append((first, track, person["box"]))
        self.unnamed = {t: v for t, v in self.unnamed.items() if now - v[1] < 1.0}
        if unnamed and len(unnamed) >= self.counted:
            self.counted_at = now
        elif now - self.counted_at > GONE_S:                            # fewer people for a while
            self.counted, self.counted_at = len(unnamed), now

        def sentence():
            if new:
                name, box = new[0]
                self.people[name] = now
                return f"{self.p.spoken_name(name)} is here, {self._where(box)[1]}"
            wait = NAME_WAIT_S if self.p.known_people and self.p.face_ident is not None else 0.0
            ready = [u for u in unnamed if now - u[0] >= wait]
            # somebody just named who turned away or left the picture for a moment is no new person
            turned = sum(1 for n, seen in self.people.items() if now - seen < GONE_S and n not in named)
            if len(ready) <= self.counted + turned:
                return None
            self.counted, self.counted_at = len(ready), now
            _, track, box = max(ready, key=lambda u: (u[1] not in self.said, u[2][3] - u[2][1]))    # new, and nearest
            self.said = {t for _, t, _ in ready}
            checks = list(self.p.person_gate.history.get(track, ()))
            who = "Unknown person" if checks.count(UNKNOWN) >= 2 else "Person"
            return f"{who} {self._where(box)[1]}{_away(self._metres(box, now))}"
        return sentence

    def _metres(self, box, now):
        measured = self._measured(box)
        if measured:
            return measured
        same = [o for o in self.p.coco_objects.visible(now) if o.cls == "person"
                and abs((o.box[0] + o.box[2]) - (box[0] + box[2])) < 0.5 * (box[2] - box[0])]
        return same[0].current_distance(now) if same else None


def _away(metres):
    if metres is None:
        return ""
    feet = max(1, round(metres * 3.28))
    return ", very close" if feet <= 2 else f", about {feet} feet away"
