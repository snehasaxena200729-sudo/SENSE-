"""
navigate.py - "Take me to the kitchen": spoken, step-by-step directions from the floor plan.

    nav = Navigator(plan)
    nav.go(match, start, heading, now)      -> first instruction (or a question)
    nav.control(text, heading, now)         -> reply while guiding ("next", "repeat", "stop", ...)
                                               None = not for us, SENSE carries on as before
    nav.observe(heading, now, room_seen)    -> a cue to speak, or None (call every frame)

How a walk goes. The route is a few straight legs. SENSE says one leg at a
time: "Walk straight about 6 steps. After 4 steps the pillar is on your right.
Then turn right." You count the steps. The camera's turn tracking (the same
heading SENSE already keeps for "on your left") notices the turn and gives the
next leg by itself: "Good. Now walk about 7 steps, through the kitchen door."
Saying "next" or "I'm here" also moves on, and "repeat" says it again. When the
destination is a room SENSE has learned by sight, it confirms on arrival.

The Mac has no compass or step counter, so step counts are the user's own and
the first instruction anchors the direction to something they can touch ("stand
with your back to the main gate", "stand in the kitchen doorway, facing out").
No thread, no camera access, no storage: the main loop calls in.
"""

import difflib
import re

from .floorplan import DIRS, side_words, steps_words, turn_words, wrap

NEXT_WORDS = {
    "next", "next step", "done", "ok", "okay", "ok done", "okay done", "i'm here", "im here",
    "i am here", "here", "reached", "i reached", "i have reached", "i've reached", "arrived",
    "i arrived", "i have arrived", "i've arrived", "i'm there", "im there", "i am there", "yes",
    "go on", "continue", "what next", "what's next", "whats next", "then what", "and then",
    "what now", "now what", "i did it", "i turned", "turned", "i have turned", "i've turned",
    "agla", "aage", "ho gaya", "pahunch gayi", "pahunch gaya",
    "ready", "i'm ready", "im ready", "i am ready", "ready now", "i'm there now", "start", "let's go",
    "lets go", "go", "haan", "ha", "theek hai", "thik hai",
    "yeah", "yep", "yup", "sure", "alright", "all right", "got it", "already", "ready ready",
}
# Short answers Whisper often misspells ("reddy", "radi", "nex"): one of these,
# close enough, in a reply of a few words is taken as "next".
_FUZZY_NEXT = ("ready", "next", "done", "okay")
FUZZY_CUTOFF = 0.8          # "reddy"/"readi" match "ready"; "red"/"head" do not
FUZZY_MAX_WORDS = 3
# Real words one letter away from "ready" / "next" / "done": "read this" is a
# SENSE command (read text aloud) and must never move the directions on.
_NOT_NEXT = {"read", "red", "reed", "head", "bed", "dead", "need", "text", "nest", "none", "gone", "bone",
             "dune", "dome", "nose", "note", "kay", "key"}
# While guiding, a reply this long is not "ready" or "next": Whisper made up a
# sentence from noise (Mac, 18 Dec: 'ahhhhh, he is at a easy spot like this...'
# for "ready"). Ask again instead of answering it as a question.
GARBLED_WORDS = 10
# Words that make a short reply a real SENSE command or question, which must still
# go through while directions run ("read this", "who is here", "where is my phone").
CHATTER_MAX_WORDS = 3
COMMAND_WORDS = {
    "where", "what", "what's", "whats", "who", "who's", "whose", "which", "how", "when", "why",
    "read", "find", "show", "tell", "describe", "colour", "color", "count", "remind", "reminder",
    "reminders", "time", "date", "day", "call", "help", "look", "see", "take", "lead", "guide",
    "navigate", "remember", "learn", "teach", "save", "forget", "mode", "hindi", "english",
    "hinglish", "louder", "softer", "slower", "faster", "volume", "speed", "dismiss", "snooze",
    "this", "is", "my", "sos", "emergency", "bachao", "kahan", "kya", "kaun", "kitna", "kitne",
}
REPEAT_WORDS = {
    "repeat", "again", "say again", "say it again", "say that again", "repeat that", "what",
    "pardon", "sorry", "what did you say", "come again", "one more time", "repeat please",
    "dobara", "phir se",
}
STOP_WORDS = {
    "stop", "cancel", "stop navigation", "stop guiding", "stop navigating", "cancel navigation",
    "never mind", "nevermind", "end navigation", "exit", "quit", "stop directions",
    "cancel directions", "forget it", "bas", "ruko",
    "stop looking",            # Hindi "ruko" / "bas" arrive rewritten as this (multilingual_commands)
}
# "It's on the right, idiot." (Sneha, 20 Dec): the user knows the way better than the
# plan. Was passed on to the question code, which described a bed. Now SENSE agrees,
# says which way to turn, and waits for "next".
_SIDE_FIX = re.compile(r"^(?:no |nope |wrong |that's wrong |thats wrong )*(?:it's |its |it is |it should be |"
                       r"you mean |i mean |no it's |the room is |my room is |it's on |its on )?"
                       r"(?:on (?:the |my )?|to (?:the |my )?|turn |go )?(?P<side>right|left)"
                       r"(?: side| hand side| not (?:right|left))?(?: \w+)?$")
_HOW_FAR = re.compile(r"\bhow (?:much )?(?:far|many (?:more )?steps|long)\b|\bsteps left\b|\bkitna (?:door|dur)\b")
_START_LEAD = re.compile(
    r"^\s*(?:(?:i'm|im|i am|we are|we're|right now|currently|now|standing|i'm standing|i am standing)\s+)*"
    r"(?:(?:at|near|by|in|inside|from|next to|beside|in front of|on|close to)\s+)?")

# A turn counts once you have turned at least half of it the right way (the camera
# heading often UNDER-reads a real turn) and held it for TURN_HOLD_S. Tested on
# Sneha's Mac: waiting for the full 90 degrees was "very slow to notice turns".
TURN_MIN_FRACTION = 0.5
TURN_MIN_DEG = 25.0      # never less than this, so a small glance to the side (under ~20) is not a turn
TURN_HOLD_S = 0.4
MIN_STEP_S = 0.5         # never take a turn in the first half second of an instruction
SETTLE_S = 1.2           # steady this long between turns: re-measure from here (drift)
SETTLE_NEAR_DEG = 25.0   # ...only when within this of where you should be facing
SETTLE_TOWARD_DEG = 8.0   # ...or this, if it is already turned toward the next turn
SETTLE_STEADY_DEG = 10.0  # ...and every reading stayed this close to their average
# A turn counts at half of it, so the person is often still turning when the next
# instruction starts. For this long, more turning the same way finishes that turn
# (the reference follows it) instead of reading as the wrong way for the next one.
# Sneha's test (18 Dec): "Other way. Turn left." right after "... Then turn left."
FINISH_TURN_S = 1.5
FINISH_MARGIN_DEG = 0.0   # ...and at most the part of it still to go, plus this
WRONG_GRACE_S = 2.0      # never say "other way" this soon after an instruction or a turn
IDLE_END_S = 300.0       # guidance ends quietly after 5 minutes with no progress


# Whisper sometimes writes short English answers in Devanagari ("ready" -> "रेडी",
# Sneha's log 16 Dec). Spell the guidance words back in Roman letters.
_DEVANAGARI_WORDS = {
    "रेडी": "ready", "रेडि": "ready", "नेक्स्ट": "next", "नेक्स": "next",
    "ओके": "okay", "ओकै": "okay", "डन": "done", "हाँ": "haan", "हां": "haan", "हा": "haan",
    "आगे": "aage", "अगला": "agla", "स्टॉप": "stop", "स्टोप": "stop", "बस": "bas", "रुको": "ruko",
    "रिपीट": "repeat", "दोबारा": "dobara", "फिर से": "phir se", "हो गया": "ho gaya",
    "ठीक है": "theek hai", "पहुंच गई": "pahunch gayi", "पहुँच गई": "pahunch gayi",
    "पहुंच गया": "pahunch gaya", "पहुँच गया": "pahunch gaya",
}


_FILLERS = re.compile(r"^(?:ok|okay|alright|all right|yes|yeah|haan|ha|so|and|now|right|good|fine)\s+")


def _without_fillers(t):
    """'okay, start' / 'okay i'm here' / 'yes next' -> 'start' / "i'm here" / 'next'.
    Field test (17 Dec): 'Okay, start.' fell out of the directions to the question code."""
    for _ in range(3):
        new = _FILLERS.sub("", t)
        if new == t:
            break
        t = new
    return t


def _sounds_like_next(t):
    """'reddy' / 'ready ready ready' / 'i am reddy' -> True. Only a short reply, and
    only one of a few words, so a question is never mistaken for 'next'."""
    words = _without_fillers(t).split()
    if not words or len(words) > FUZZY_MAX_WORDS or {"not", "no", "wait", "don't", "dont"} & set(words):
        return False
    return any(difflib.get_close_matches(w, _FUZZY_NEXT, n=1, cutoff=FUZZY_CUTOFF)
               for w in words if w not in _NOT_NEXT)


def clean(text):
    t = (text or "").lower().replace("’", "'")
    if re.search(r"[\u0900-\u097f]", t):
        t = " " + re.sub(r"[।॥,.!?]+", " ", t) + " "
        for dev, rom in sorted(_DEVANAGARI_WORDS.items(), key=lambda kv: -len(kv[0])):
            t = t.replace(f" {dev} ", f" {rom} ")     # whole words only ("यहाँ" is not "हा")
    t = re.sub(r"[^a-z0-9' ]+", " ", t)
    t = re.sub(r"\s+", " ", t).strip(" '")
    t = re.sub(r"^(?:sense|hey sense|okay sense|ok sense|please)\s+", "", t)
    t = re.sub(r"\s+(?:please|sense|now)$", "", t)
    return t


def about(n):
    n = int(round(n))
    return steps_words(n) if n <= 2 else f"about {steps_words(n)}"


def the(name):
    if name.startswith(("my ", "your ", "parents'")):
        return name.replace("my ", "your ", 1) if name.startswith("my ") else "your " + name
    return "the " + name


class Step:
    def __init__(self, text, targets, arrive=False, anchor=False):
        self.text = text
        self.targets = targets        # turn targets (degrees from the heading when spoken), in order
        self.arrive = arrive          # the last leg: "I'm here" finishes
        self.anchor = anchor          # "stand with your back to the main gate ... say ready"


class Navigator:
    def __init__(self, plan, hazards=None):
        self.plan = plan
        # {"a|b": ["the stairs", ...]}: hazards the guardian marked near a walk
        # (home_model.HomeModel.hazard_walks). Spoken as "Careful: ..." on that stretch.
        self.hazards = hazards or {}
        self.route = None
        # Name of the goal the last directions reached ("You have arrived" or "You are
        # already at"), None after a stop. lostfound/ reads it to hand over to the camera.
        self.arrived = None
        self.reset()

    def reset(self):
        self.state = None             # None | "which" | "where" | "guiding"
        self.goal = None
        self.options = ()
        self.tries = 0
        self.steps = []
        self.i = 0
        self.ref = 0.0                # heading when the current instruction was spoken
        self.finish_dir = 0           # a turn that counted but may still be going on (+1 right, -1 left)
        self.finish_left = 0.0        # ...and how many degrees of it may still come
        self.turn_at = 0.0            # when the last instruction started or turn counted
        self.target_i = 0
        self.hold_since = None
        self.settle = None            # (since, heading) while you hold still between turns
        self.wrong_since = None
        self.warned_wrong = False
        self.step_at = 0.0
        self.last_activity = 0.0
        self.remaining = []           # steps per leg from the current one on
        self.room_hint = None         # room SENSE recognised by sight while asking "where in it?"

    @property
    def busy(self):
        return self.state is not None

    # ------------------------------------------------------------ starting
    def go(self, goal, start=None, heading=0.0, now=0.0, current_room=None):
        """goal: floorplan Match. start: Match for 'from ...' (or None). current_room:
        name of the room SENSE thinks you are in (or None)."""
        self.reset()
        self.arrived = None
        self.last_activity = now
        if goal.kind == "ambiguous":
            self.state, self.options, self.goal = "which", goal.options, None
            self._pending_start = start
            self._pending_room = current_room
            return f"Which {goal.name}: {self._or([the(o) for o in goal.options])}?"
        self.goal = goal
        self.room_hint = None
        if start is None and current_room:
            cur = self.plan.find(current_room)
            if cur is not None and cur.kind == "room":
                if goal.kind == "room" and cur.name == goal.name:
                    self.reset()
                    self.arrived = goal.name
                    return f"You are already in {the(goal.name)}."
                spots = [p["name"] for p in self.plan.places.values()
                         if self.plan.room_of(p["stand"]) == cur.name and p["stand"] != self._door(cur)]
                if self._door(cur) and spots:
                    # You may be on the bed, not at the door: ask where in the room
                    # (Sneha, 16 Dec). Room words in the answer default to this room.
                    self.state, self.room_hint = "where", cur.name
                    spots.sort(key=lambda n: ("bed" not in n, "sofa" not in n))
                    eg = ["the door", the(spots[0])]
                    return (f"Okay, {the(goal.name)}. You seem to be in {the(cur.name)}. Where in it? "
                            f"Say {self._or(eg)}.")
                start = cur
        if start is None or start.kind == "ambiguous" or (start.kind == "room" and not self._door(start)):
            if goal.kind == "room" and start is not None and start.kind == "room" and start.name == goal.name:
                self.reset()
                self.arrived = goal.name
                return f"You are already in {the(goal.name)}."
            self.state = "where"
            return (f"Okay, {the(goal.name)}. Where are you now? Say a place, "
                    f"for example: the main gate, your bed, or the kitchen.")
        return self._begin(start, heading, now)

    def _door(self, room_match):
        key = room_match.name.lower()
        r = self.plan.rooms.get(key) or next((v for v in self.plan.rooms.values() if v["name"] == room_match.name), None)
        return r.get("door") if r else None

    def _or(self, opts):
        return opts[0] if len(opts) == 1 else ", ".join(opts[:-1]) + " or " + opts[-1]

    def _begin(self, start, heading, now):
        goal, plan = self.goal, self.plan
        self.start = start            # where the directions start from (for tests and reports)
        if start.kind == "room":
            if goal.kind == "room" and start.name == goal.name:
                self.reset()
                self.arrived = goal.name
                return f"You are already in {the(goal.name)}."
            door = self._door(start)
            inward = goal.room == start.name
            facing = plan.door_facing(door, inward)
            spot = door
            way = "into the room" if inward else "out of the room"
            anchor = f"Go to the door of {the(start.name)} and stand in the doorway, facing {way}."
        else:
            spot = start.stand
            if start.back_to_it:
                facing = (start.side + 180) % 360
                anchor = f"Stand with your back to {the(start.name)}."
            elif start.facing is not None:     # e.g. the pillar: "with the pillar on your right"
                facing = start.facing
                anchor = f"Stand next to {the(start.name)}, with it {side_words(start.side - facing)}."
            else:
                facing = start.side
                anchor = f"Stand facing {the(start.name)}."
        if spot == goal.stand:
            self.reset()
            self.arrived = goal.name
            if goal.kind == "place" and goal.side is not None:
                return f"You are already at {the(goal.name)}. It is {side_words(goal.side - facing)}."
            return f"You are already at {the(goal.name)}."
        route = plan.route(spot, goal.stand, facing)
        self.route = route
        self.steps = self._build(route, anchor)
        self.remaining = [0] + [l.steps for l in route.legs]
        self.state = "guiding"
        self.i = 0
        intro = f"Okay, {the(goal.name)}, {about(route.total_steps)} away. "
        return intro + self._start_step(heading, now)

    def _build(self, route, anchor):
        legs = route.legs
        # The camera heading means nothing until the user stands where we said: so the
        # first instruction only places them, and turn tracking starts when they say ready.
        steps = [Step(anchor + " Then say ready.", [], anchor=True)]
        facing = route.start_facing
        for k, leg in enumerate(legs):
            parts = []
            targets = []
            if k == 0:
                t0 = turn_words(leg.dir - facing)
                aim = self._landmark_at(leg.to) if len(legs) > 1 else None
                if t0 and aim and t0.startswith(("turn halfway", "turn sharp")):
                    # an in-between turn is hard to judge: give something to turn towards
                    t0 = f"turn {'right' if wrap(leg.dir - facing) > 0 else 'left'} until {the(aim)} is in front of you"
                if t0:
                    parts.append(t0[0].upper() + t0[1:] + ".")
                    targets.append(wrap(leg.dir - facing))
                verb = "Then walk" if t0 else "Walk straight"
                if t0:
                    parts[-1] = "Okay. " + parts[-1]
                else:
                    verb = "Okay. Walk straight"
            else:
                verb = "Good. Now walk"
            door = self._door_on(leg)
            landmark = self._landmark_at(leg.to) if k < len(legs) - 1 else None
            walk = f"{verb} {about(leg.steps)}" + (f", through {the(door)} door" if door else "") \
                + (f", to {the(landmark)}" if landmark and not door else "")
            parts.append(walk + ".")
            warn = self._hazards_on(route, k)
            if warn:
                parts.append(f"Careful: {self._or(warn)} on the way.")
            for after, name, side in leg.passes[:2]:
                parts.append(f"After {about(after).replace('about ', '')}, {the(name)} is {side_words(side)}.")
            last = k == len(legs) - 1
            if not last:
                nxt = turn_words(legs[k + 1].dir - leg.dir)
                parts.append(f"Then {nxt}.")
                base = targets[-1] if targets else 0.0
                targets.append(wrap(base + wrap(legs[k + 1].dir - leg.dir)))
            else:
                parts.append(self._arrival_hint(leg.dir))
            steps.append(Step(" ".join(parts), targets, arrive=last))
        return steps

    def _hazards_on(self, route, k):
        """Hazards marked near any walk of leg k ('the stairs', 'a wet floor')."""
        if not self.hazards:
            return []
        prev = route.start if k == 0 else route.legs[k - 1].to
        spots = [prev] + list(route.legs[k].through) + [route.legs[k].to]
        out = []
        for a, b in zip(spots, spots[1:]):
            for h in self.hazards.get("|".join(sorted((a, b))), []):
                if h not in out:
                    out.append(h)
        return out[:3]

    def spots(self):
        """Every spot of the route being guided, in order (for the dashboard's live map)."""
        r = self.route
        if r is None:
            return []
        out = [r.start]
        for leg in r.legs:
            out += list(leg.through) + [leg.to]
        return out

    def progress(self):
        """Where the directions are: None when idle."""
        if self.state is None:
            return None
        out = {"state": self.state, "goal": self.goal.name if self.goal else None}
        if self.state == "guiding" and self.route is not None:
            legs = self.route.legs
            leg = max(0, min(self.i - 1, len(legs) - 1))     # step 0 places you at the start
            out.update(route=self.spots(), leg=leg, started=self.i > 0,
                       at=self.route.start if leg == 0 else legs[leg - 1].to,
                       to=legs[leg].to if legs else self.route.start,
                       steps_left=sum(l.steps for l in legs[leg:]),
                       legs=[l.steps for l in legs],            # steps in each stretch
                       say=self.steps[self.i].text)             # the words being said now
        return out

    def _landmark_at(self, spot):
        """A place you can touch where a stretch ends ('to the pillar'), or None."""
        for p in self.plan.places.values():
            if p["stand"] == spot and not p.get("back_to_it") and not self.plan.door_room(spot):
                return p["name"]
        return None

    def _door_on(self, leg):
        for s in leg.through + [leg.to]:
            name = self.plan.door_room(s)
            if name and name.lower() != "hall":
                return name
        return None

    def _arrival_hint(self, facing):
        g = self.goal
        if g.kind == "place" and g.side is not None:
            return f"{the(g.name)[0].upper() + the(g.name)[1:]} will be {side_words(g.side - facing)}. " \
                   f"Then say I'm here."
        return f"That is {the(g.name)}. Then say I'm here."

    def _start_step(self, heading, now, finishing=(0, 0.0)):
        self.ref = heading
        self._finishing(*finishing, now=now)
        self.target_i = 0
        self.hold_since = None
        self.settle = None
        self.wrong_since = None
        self.warned_wrong = False
        self.step_at = now
        self.last_activity = now
        return self.steps[self.i].text

    def _finishing(self, direction, left, now):
        """direction +1/-1: the turn just counted was to the right/left and may not be
        finished; `left` degrees of it may still come."""
        self.finish_dir = direction
        self.finish_left = (left + FINISH_MARGIN_DEG) if direction else 0.0
        self.turn_at = now

    # ------------------------------------------------------------ talking
    def control(self, text, heading=0.0, now=0.0):
        if not self.busy:
            return None
        t = clean(text)
        if not t and not (self.state == "where" and (text or "").strip()):
            return None               # (a Hindi answer to "where are you?" has no Roman letters)
        if t in STOP_WORDS:
            goal = self.goal
            self.reset()
            return f"Okay, I stopped the directions{' to ' + the(goal.name) if goal else ''}."
        if self.state == "which":
            choice = self.plan.pick(self.options, t)
            if choice is None:
                self.tries += 1
                if self.tries >= 2:
                    self.reset()
                    return None
                return f"Please say {self._or([the(o) for o in self.options])}."
            goal = self.plan.find(choice)
            return self.go(goal, self._pending_start, heading, now, self._pending_room)
        if self.state == "where":
            if self.options:          # we asked "Which bed: my bed or parents' bed?"
                choice = self.plan.pick(self.options, t)
                if choice is not None:
                    self.options = ()
                    return self._begin(self.plan.find(choice), heading, now)
            start = self._heard_place(text, t)
            if start is None:
                self.tries += 1
                if self.tries >= 2:
                    goal = self.goal
                    self.reset()
                    return (f"Sorry, I don't know that place, so I stopped the directions to {the(goal.name)}. "
                            f"Ask again when you are at the main gate, the mandir, or a room door.")
                return "Sorry, which place are you at? For example: the main gate, the mandir, or the kitchen."
            if start.kind == "ambiguous" and self.room_hint:
                mine = [o for o in start.options if self.plan.find(o) is not None
                        and self.plan.find(o).room == self.room_hint]
                if len(mine) == 1:            # "bed" while SENSE sees you are in your room
                    start = self.plan.find(mine[0])
            if start.kind == "ambiguous":
                self.options = start.options
                return f"Which {start.name}: {self._or([the(o) for o in start.options])}?"
            if start.kind == "room" and not self._door(start):
                return (f"Where in {the(start.name)}? Say a place there, "
                        f"for example the main gate, the mandir or the pillar.")
            return self._begin(start, heading, now)
        # guiding
        self.last_activity = now
        if t in REPEAT_WORDS:
            return self.steps[self.i].text
        if _HOW_FAR.search(t):
            left = sum(self.remaining[self.i:])
            return f"{about(left).capitalize()} left to {the(self.goal.name)}."
        if t in NEXT_WORDS or _without_fillers(t) in NEXT_WORDS or _sounds_like_next(t):
            return self._advance(heading, now)
        m = _SIDE_FIX.match(t)
        if m and t not in NEXT_WORDS and t != "right":   # a bare "right" is often "okay"
            side = m.group("side")
            print(f"🏠 Directions: you said it is on the {side} (step {self.i}: '{self.steps[self.i].text[:50]}'). "
                  f"If the map is wrong there, fix mapping/home_plan.json.")
            return f"Sorry, my map may be wrong there. Turn {side}, then say next."
        if len(t.split()) > GARBLED_WORDS:
            return "Sorry, I didn't catch that. Say ready, repeat, or stop."
        if self._chatter(t):
            return "I'm still giving directions. Say next, repeat, or stop."
        return None

    def _chatter(self, t):
        """A short reply that is no SENSE command ('then...', 'good idea', 'hmm'):
        while guiding it stays here instead of reaching the question code, which
        answered 'good idea' with 'I can see the chair is orange' (Sneha, 18 Dec)."""
        words = t.split()
        if not words or len(words) > CHATTER_MAX_WORDS or set(words) & COMMAND_WORDS:
            return False
        try:                          # any intent SENSE knows ("be quiet", "speak slower")
            import answers
            if answers.classify_intent(t) != "WHERE":
                return False
        except Exception:             # noqa: BLE001  never let this break directions
            pass
        return not any(re.search(r"\b%s\b" % re.escape(n), t) for n in self.plan.names() if len(n) > 2)

    def _heard_place(self, raw, t):
        """The place in an answer to 'where are you now?'. More forgiving than a
        command, because we know the answer is a place: Whisper's 'Balcony, door',
        'the balkony door', a single word like 'balcony', or Hindi 'बालकनी'."""
        where = _START_LEAD.sub("", t).strip()
        if self.room_hint and re.fullmatch(r"(?:the |at the |in the )?(?:door|doorway|entrance|darwaza|"
                                           r"darwaze|room door)(?: of (?:the |my |this )?room)?", where):
            return self.plan.find(self.room_hint)
        # Whisper can echo its hint list ("kitchen, mandir, pillar, ...") on silence:
        # three or more place names at once is not an answer, so never guess from it.
        named = {n for n in self.plan.names() if len(n) > 3 and re.search(r"\b%s\b" % re.escape(n), t)}
        # "kitchen" inside "kitchen door" is one name, not two
        named = {n for n in named if not any(n != o and re.search(r"\b%s\b" % re.escape(n), o) for o in named)}
        if len({self.plan.find(n).name for n in named if self.plan.find(n) is not None}) >= 3:
            return None
        for cand in (where, t):
            m = self.plan.find(cand)
            if m is not None:
                return m
        m = self._in_words(where)
        if m is not None:
            return m
        m = self.plan.find_loose(where)
        if m is not None:
            return m
        try:                          # Hindi / Hinglish place words (multilingual_commands)
            import multilingual_commands as mc
            place = mc._place([mc._key(w) for w in mc.tokens(raw)])
            if place:
                return self.plan.find(place)
        except Exception:             # noqa: BLE001  never let this break directions
            pass
        return None

    _FILLER = {"the", "a", "an", "my", "on", "in", "at", "near", "by", "of", "and", "i", "am", "im",
               "i'm", "is", "sitting", "lying", "standing", "now", "right", "just", "here", "there"}
    _KIND_RANK = {"place": 0, "ambiguous": 1, "room": 2}

    def _in_words(self, where):
        """A place named somewhere inside a longer answer: 'i am in the room on the bed'
        -> bed (which bed?), 'sitting on my bed in my room' -> my bed.
        A place wins over a room (it says more exactly where you are: "in the hall
        near the temple" is the mandir), then the longer name."""
        words = where.split()
        found = []
        for n in range(min(4, len(words)), 0, -1):
            for i in range(len(words) - n + 1):
                gram = words[i:i + n]
                if (gram[0] in self._FILLER and gram[0] != "my") or gram[-1] in self._FILLER:
                    continue          # "on the cupboard" must not fuzzy-match "mom's cupboard"
                m = self.plan.find(" ".join(gram))
                if m is None and i > 0 and words[i - 1] == "my":
                    m = self.plan.find("my " + " ".join(gram))
                if m is not None:
                    rank = self._KIND_RANK.get(m.kind, 3)
                    if m.kind == "ambiguous" and all(self.plan.find(o) is not None and
                                                     self.plan.find(o).kind == "room" for o in m.options):
                        rank = self._KIND_RANK["room"]     # "room": which room, less exact than "bed"
                    found.append((rank, -n, i, m))
        if not found:
            return None
        found.sort(key=lambda f: f[:3])
        best = found[0][3]
        # "in the hall on the sofa", "parents' room, on the bed": the room says which one
        rooms = {f[3].name for f in found if f[3].kind == "room"} or (
            {self.room_hint} if self.room_hint else set())
        for f in found:
            m = f[3]
            if m.kind != "ambiguous" or not rooms or (best.kind == "place" and m is not best):
                continue
            pick = [o for o in m.options if self.plan.find(o) is not None
                    and self.plan.find(o).kind == "place" and self.plan.find(o).room in rooms]
            if len(pick) == 1:
                return self.plan.find(pick[0])
        return best

    def _advance(self, heading, now):
        step = self.steps[self.i]
        if step.arrive:
            return self._arrive()
        self.i += 1
        return self._start_step(heading, now)

    def _resettle(self, heading, now, moved, prev, want):
        """The camera heading drifts while you walk, and under-reads turns. While you
        walk straight between turns (heading steady, near where it should be), quietly
        move the reference so the next turn is measured from where you really face."""
        # Never absorb part of the turn we are waiting for: only drift away from it
        # (or a few degrees either way) is re-measured. Judged on the average reading,
        # since one reading is noisy.
        if self.settle is not None:
            since, base, total, n = self.settle
            if abs(wrap(heading - (base + total / n))) <= SETTLE_STEADY_DEG:
                total, n = total + wrap(heading - base), n + 1
                self.settle = (since, base, total, n)
                if now - since >= SETTLE_S and n >= 3:
                    mean = base + total / n
                    off = wrap(moved + wrap(mean - heading))       # average distance from `prev`
                    if abs(off) <= SETTLE_NEAR_DEG and not (off * want > 0 and abs(off) > SETTLE_TOWARD_DEG):
                        self.ref = wrap(mean - prev)
                    self.settle = None
                return
        self.settle = (now, heading, 0.0, 1)

    @staticmethod
    def _reached(prev, target, turned):
        """Has a turn from `prev` to `target` (degrees) been made? At least half of it,
        the right way, and not wildly past it."""
        want = wrap(target - prev)
        moved = wrap(turned - prev)
        need = max(TURN_MIN_DEG, TURN_MIN_FRACTION * abs(want))
        if abs(want) >= 150:                       # turn around: either way
            return abs(moved) >= max(need, 100)
        return moved * want > 0 and need <= abs(moved) <= abs(want) + 70

    def _arrive(self, seen=False):
        g = self.goal
        self.reset()
        self.arrived = g.name
        if seen:
            return f"Yes, this looks like {the(g.name)}. You have arrived."
        if g.kind == "place" and g.side is not None:
            return f"You have arrived at {the(g.name)}."
        return f"You have arrived in {the(g.name)}."

    # ------------------------------------------------------------ frames
    def observe(self, heading, now, room_seen=None):
        """Watch the camera heading for the turn we asked for. Returns a cue or None."""
        if self.state is None:
            return None
        if now - self.last_activity > IDLE_END_S:
            self.reset()
            return None
        if self.state != "guiding":
            return None
        step = self.steps[self.i]
        if step.arrive and room_seen and self.goal.kind == "room" \
                and room_seen.lower() == self.goal.name.lower():
            return self._arrive(seen=True)
        if self.target_i >= len(step.targets) or now - self.step_at < MIN_STEP_S:
            return None
        turned = wrap(heading - self.ref)
        # A first turn the camera missed (e.g. made in the dark) must not block the
        # instruction: the final turn also counts on its own, unless it brings you back
        # to where you started (left then right), which looks the same as not moving.
        final = step.targets[-1]
        first = step.targets[self.target_i]
        # ...but not when you pass the final heading on the way to the first turn
        # ("sharp right, then halfway left" ends at a plain right: Sneha's test, 18 Dec)
        on_the_way = first * final > 0 and abs(first) > abs(final)
        if self.target_i < len(step.targets) - 1 and abs(final) > 45 and not on_the_way \
                and self._reached(0.0, final, turned):
            self.target_i = len(step.targets) - 1
        target = step.targets[self.target_i]
        prev = step.targets[self.target_i - 1] if self.target_i else 0.0
        extra = wrap(turned - prev) * self.finish_dir
        if self.finish_dir and now - self.turn_at < FINISH_TURN_S and extra > 0 and self.finish_left > 0:
            take = min(extra, self.finish_left)  # still finishing the last turn: measure from here
            self.finish_left -= take
            self.ref = wrap(self.ref + take * self.finish_dir)
            turned = wrap(heading - self.ref)
        if self._reached(prev, target, turned):
            self.wrong_since = None
            if self.hold_since is None:
                self.hold_since = now
            elif now - self.hold_since >= TURN_HOLD_S:
                self.hold_since = None
                moved = wrap(turned - prev)
                finishing = (1 if moved > 0 else -1, max(0.0, abs(wrap(target - prev)) - abs(moved)))
                self.target_i += 1
                if self.target_i >= len(step.targets) and not step.arrive:
                    self.i += 1
                    return self._start_step(heading, now, finishing=finishing)
                self.ref = wrap(heading - target)   # measure the next turn from where you face now
                self._finishing(*finishing, now=now)
            return None
        self.hold_since = None
        want = wrap(target - prev)
        moved = wrap(turned - prev)
        self._resettle(heading, now, moved, prev, want)
        if abs(want) < 150 and moved * want < 0 and abs(moved) >= 45 \
                and now - max(self.step_at, self.turn_at) >= WRONG_GRACE_S:
            if self.wrong_since is None:
                self.wrong_since = now
            elif now - self.wrong_since >= TURN_HOLD_S and not self.warned_wrong:
                self.warned_wrong = True
                return f"Other way. Turn {'right' if want > 0 else 'left'}."
        else:
            self.wrong_since = None
        return None
