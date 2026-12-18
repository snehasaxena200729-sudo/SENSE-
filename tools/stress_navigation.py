"""
tools/stress_navigation.py - 10,000 random cases for "take me to the kitchen" (mapping/navigate.py)

    python tools/stress_navigation.py            # 10,000 cases
    python tools/stress_navigation.py 2000 --seed 7

Kinds of case:

    WALK      A simulated person asks for a random room or place, from a random
              start (said, asked for, or the room SENSE thinks they are in), in a
              random wording (English, Hinglish or Hindi). They do ONLY what the
              spoken words say: stand where told, turn, count steps. The camera
              heading SENSE sees is their real turning plus noise, drift and
              wobbles, and they sometimes say "next", "repeat" or "how many steps
              left" instead of waiting. Must hold: they end exactly on the goal
              spot; every "X is on your right/left" and "X will be on your right"
              is true where it is said; the walk finishes with "You have arrived".
    EXISTING  A sentence for one of SENSE's other commands ("take me to my phone",
              "where is the door", a known person or thing) gives exactly the
              same reply with the floor plan as without it.
    GUIDING   While directions run, unrelated sentences pass through untouched
              and do not end the directions; stop / cancel always end them.
    FUZZ      Random text never raises and answers in well under a millisecond.

Pure Python: no camera, Whisper or Mac needed.
"""

import argparse
import os
import random
import re
import sqlite3
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import mapping  # noqa: E402
import multilingual_commands as mc  # noqa: E402
from mapping.floorplan import DIRS, FloorPlan, wrap  # noqa: E402

PLAN = FloorPlan.load()


class Clock:
    def __init__(self):
        self.t = 1_000_000.0

    def __call__(self):
        return self.t


# ---------------------------------------------------------------- wordings
GO_EN = ["take me to {}", "guide me to {}", "how do i get to {}", "lead me to {}", "i want to go to {}",
         "navigate to {}", "please take me to {}", "ok take me to {}", "can you take me to {}",
         "Take me to {}.", "how can I go to {}?", "show me the way to {}", "walk me to {}"]
FROM_EN = [" from {}", " from {} please"]
ANSWER_START = ["{}", "at {}", "i'm at {}", "I am near {}", "near {}", "i'm standing at {}", "by {}"]
HINDI_GOALS = {   # Hinglish / Hindi request -> the plan name it must reach
    "kitchen": ["kitchen le chalo", "mujhe kitchen le chalo", "रसोई में ले चलो", "मुझे किचन ले चलो",
                "rasoi mein le chalo"],
    "my room": ["mere kamre mein le chalo", "मेरे कमरे में ले चलो", "apne kamre le chalo"],
    "parents' room": ["mummy papa ke kamre mein le chalo", "मम्मी पापा के कमरे में ले चलो"],
    "mandir": ["mandir le chalo", "मंदिर कैसे जाऊं", "मुझे मंदिर ले चलो"],
    "main gate": ["gate le chalo", "मेन गेट ले चलो"],
    "stove": ["chulha le chalo", "चूल्हे तक ले चलो"],
    "pillar": ["khamba le chalo"],
}
NEXT_SAY = ["next", "okay", "done", "I'm here", "ok", "what next", "aage", "next step"]
REPEAT_SAY = ["repeat", "say that again", "again", "dobara bolo"]
HOW_FAR = ["how many steps left", "how far is it", "how many more steps"]
UNRELATED = ["what is in front of me", "where is my phone", "read this", "who is here", "what time is it",
             "describe the room", "is anyone here", "what colour is this", "how many people",
             "find my bottle", "where is the door", "this is my bottle", "be quiet"]
EXISTING = ["take me to my phone", "take me to the door", "take me to the bed", "take me to the chair",
            "take me to my keys", "take me to the table", "take me to the couch", "take me to the tv",
            "take me to my bag", "guide me to the door", "take me to my bottle", "take me to {person}",
            "take me to {thing}", "where is my phone", "where am i", "which rooms do you know",
            "this room is the study", "take me to the garage", "take me to the balcony room",
            "what is in front of me", "help me get to the door", "find my glasses", "take me to the fridge",
            "where is my bed", "where is the kitchen sink", "where is the corner table", "where is the bed",
            "take me to the sink", "take me to the sofa", "how do i get to the terrace"]
PEOPLE = ["sneha", "mummy", "papa", "rahul", "dadi"]
THINGS = ["mandir", "stove", "pillar", "kitchen sink", "red bottle"]   # names a user gave to objects


def say_place(rng, name):
    m = PLAN.find(name)
    aliases = [name]
    entry = PLAN.rooms.get(name.lower()) or PLAN.places.get(name.lower())
    if entry:
        aliases += entry.get("aliases", [])
    w = rng.choice(aliases)
    if rng.random() < 0.6 and not w.startswith(("my ", "parents")):
        w = "the " + w
    if rng.random() < 0.2:
        w = w.upper() if rng.random() < 0.3 else w.title()
    return w, m


def pick_goal(rng):
    names = [r["name"] for r in PLAN.rooms.values()] + [p["name"] for p in PLAN.places.values()]
    return rng.choice(names)


# ---------------------------------------------------------------- the walker
class Walker:
    """A person who does only what they hear. Tracked on the plan's walks (spot + facing),
    so a plan whose distances don't add up like a perfect drawing still works."""

    def __init__(self, rng):
        self.rng = rng
        self.spot = None              # None once they walk where no walk goes (= lost)
        self.facing = None
        self.cam_offset = rng.uniform(-180, 180)       # SENSE's heading starts anywhere
        self.drift = 0.0

    def heading(self):
        return self.cam_offset + self.facing + self.drift + self.rng.gauss(0, 4)

    def place_at(self, spot, facing):
        self.spot, self.facing = spot, facing

    def walk(self, n, stops=None):
        """Walk n steps straight on, through spots on walks in this direction.
        stops: dict filled with {steps so far: spot}."""
        done = 0.0
        while self.spot is not None and done < n - 1e-9:
            nxt = [(b, k) for b, deg, k in PLAN.adj[self.spot] if deg == self.facing]
            if not nxt:
                self.spot = None
                break
            b, k = nxt[0]
            done += k
            self.spot = b
            if stops is not None:
                stops[round(done, 3)] = b
        if abs(done - n) > 1e-6:
            self.spot = None
        self.drift += self.rng.uniform(-6, 6)          # the camera heading drifts as you walk

    def face_toward(self, stand, side):
        """'Turn right until the pillar is in front of you': face the straight walk that
        reaches `stand`, turning the way said ('right' / 'left')."""
        for _b, deg, _k in PLAN.adj[self.spot]:
            spot, seen = self.spot, set()
            while spot is not None and spot not in seen:
                seen.add(spot)
                nxt = [b for b, d, k in PLAN.adj[spot] if d == deg]
                spot = nxt[0] if nxt else None
                if spot == stand:
                    d = ((deg - self.facing + 180) % 360) - 180
                    if (d > 0) == (side == "right"):
                        self.facing = deg
                        return
                    break
        self.spot = None                          # cannot do what was said: lost

    def turn(self, words):
        m = re.match(r"turn (right|left) until (?:the |your )?(.+?) is in front of you", words)
        if m:
            return self.face_toward(plan_name(m.group(2)).stand, m.group(1))
        m = re.match(r"turn (halfway to your|sharp) (right|left)", words)
        if m:
            d = (45 if m.group(1) == "halfway to your" else 135) * (1 if m.group(2) == "right" else -1)
        else:
            d = {"turn right": 90, "turn left": -90, "turn around": 180}[words]
        self.facing = (self.facing + d) % 360


SIDE = {"on your right": 90, "on your left": -90, "in front of you": 0, "behind you": 180,
        "ahead on your right": 45, "ahead on your left": -45,
        "behind you on your right": 135, "behind you on your left": -135}
_SIDES = "(ahead on your right|ahead on your left|behind you on your right|behind you on your left|" \
         "on your right|on your left|in front of you|behind you)"
_ANCHOR_BACK = re.compile(r"Stand with your back to (?:the |your )?(.+?)\.")
_ANCHOR_NEXT = re.compile(r"Stand next to (?:the |your )?(.+?), with it " + _SIDES + r"\.")
_ANCHOR_FACE = re.compile(r"Stand facing (?:the |your )?(.+?)\.")
_ANCHOR_DOOR = re.compile(r"Go to the door of (?:the |your )?(.+?) and stand in the doorway, facing (into|out of) the room\.")
_TOKENS = re.compile(r"(Stand with your back to [^.]+\.|Stand next to [^.]+\.|Stand facing [^.]+\.|Go to the door of [^.]+\."
                     r"|Turn (?:right|left)\.|Turn around\.|Turn halfway to your (?:right|left)\.|"
                     r"Turn sharp (?:right|left), between (?:right|left) and turning around\.|"
                     r"Turn (?:right|left) until [^.]+ is in front of you\.|"
                     r"(?:Then walk|Walk straight|Good\. Now walk) (?:about )?(\d+) steps?(?:, through [^.,]+)?(?:, to [^.]+)?\.|"
                     r"After (\d+) steps?, (?:the |your )?(.+?) is " + _SIDES + r"\.|"
                     r"Then (turn (?:right|left)|turn around|turn halfway to your (?:right|left)|"
                     r"turn sharp (?:right|left), between (?:right|left) and turning around)\.|"
                     r"(?:The |Your )?([^.]+?) will be " + _SIDES + r"\.)")


def plan_name(spoken):
    """'room' / 'parents' room' / 'kitchen' as spoken after 'the'/'your' -> plan Match."""
    s = spoken.strip()
    for cand in (s, "my " + s if not s.startswith(("my ", "parents")) else s):
        m = PLAN.find(cand)
        if m is not None and m.kind != "ambiguous":
            return m
    if s == "room":
        return PLAN.find("my room")
    return PLAN.find(s)


def follow(walker, text, problems, expect_turn_end=True):
    """Act out one spoken instruction. Returns the turn to make at the end (or None)."""
    pending_turn = None
    stops = {}
    for m in _TOKENS.finditer(text):
        tok = m.group(0)
        if tok.startswith("Stand with your back"):
            pm = plan_name(_ANCHOR_BACK.match(tok).group(1))
            walker.place_at(pm.stand, (pm.side + 180) % 360)
        elif tok.startswith("Stand next to"):
            g = _ANCHOR_NEXT.match(tok)
            pm = plan_name(g.group(1))
            walker.place_at(pm.stand, (pm.side - SIDE[g.group(2)]) % 360)
        elif tok.startswith("Stand facing"):
            pm = plan_name(_ANCHOR_FACE.match(tok).group(1))
            walker.place_at(pm.stand, pm.side)
        elif tok.startswith("Go to the door of"):
            g = _ANCHOR_DOOR.match(tok)
            room = plan_name(g.group(1))
            door = PLAN.rooms[room.name.lower()]["door"]
            walker.place_at(door, PLAN.door_facing(door, g.group(2) == "into"))
        elif tok.startswith("Turn"):
            walker.turn(tok[:-1].lower())
        elif m.group(2):
            stops = {}
            walker.walk(int(m.group(2)), stops)
            lm = re.search(r", to (?:the |your )?([^.]+)\.", tok)
            if lm and walker.spot is not None and plan_name(lm.group(1)).stand != walker.spot:
                problems.append(f"'{tok}' but you are not at {lm.group(1)}")
        elif m.group(3):
            after, name, side = int(m.group(3)), m.group(4), m.group(5)
            spot = stops.get(round(float(after), 3))
            pm = plan_name(name)
            if spot is None or pm is None or pm.stand != spot:
                problems.append(f"'{tok}' but after {after} steps you are not at {name}")
            elif abs(wrap(wrap(pm.side - walker.facing) - SIDE[side])) > 30:
                problems.append(f"'{tok}' but it is not {side}")
        elif m.group(6):
            pending_turn = m.group(6)
        elif m.group(7):
            pm = plan_name(m.group(7))
            if pm is not None and pm.side is not None:
                rel = wrap(pm.side - walker.facing)
                if abs(wrap(rel - SIDE[m.group(8)])) > 30:
                    problems.append(f"'{tok}' but it is {rel} degrees from ahead")
    return pending_turn


def hear(text):
    """What SENSE passes on after its Hindi/Hinglish step (English comes back unchanged)."""
    return mc.normalise(text).text


def case_walk(rng):
    clock = Clock()
    home = mapping.HomeMap(sqlite3.connect(":memory:"), "s", clock=clock, plan=PLAN)
    walker = Walker(rng)
    problems = []
    goal_name = pick_goal(rng)
    goal = PLAN.find(goal_name)
    mode = rng.choice(["from", "ask", "room", "hindi"])
    start_name = None
    if mode == "hindi":
        options = [g for g in HINDI_GOALS if PLAN.find(g) is not None]
        goal_name = rng.choice(options)
        goal = PLAN.find(goal_name)
        request = mc.normalise(rng.choice(HINDI_GOALS[goal_name])).text
        mode = "ask"
    else:
        spoken_goal, _ = say_place(rng, goal_name)
        request = rng.choice(GO_EN).format(spoken_goal)
    if mode == "from":
        start_name = pick_goal(rng)
        while PLAN.find(start_name).kind == "room" and not PLAN.rooms[start_name.lower()].get("door"):
            start_name = pick_goal(rng)
        request += rng.choice(FROM_EN).format(say_place(rng, start_name)[0])
    if mode == "room":
        rooms = [r for r in PLAN.rooms.values() if r.get("door")]
        r = rng.choice(rooms)
        home.rooms.register(r["name"], "s", clock())
    log = [request]
    reply = home.handle(request, clock(), known_names=set(), heading=walker.cam_offset)
    log.append(f"-> {reply}")
    if reply is None:
        return False, f"not understood: {log}"
    if reply.startswith("Which "):
        reply = home.guide(rng.choice(["mine", "my one", "the first one"]), clock(), 0.0)
        log.append(f"-> {reply}")
        if not reply:
            return False, f"which-question broke: {log}"
        goal = PLAN.find(home.nav.goal.name) if home.nav.goal else goal
    if "Where in it?" in reply:                   # SENSE saw the room: at its door, or a place in it
        room = home.nav.room_hint
        inside = [p["name"] for p in PLAN.places.values() if PLAN.room_of(p["stand"]) == room]
        if inside and rng.random() < 0.5:
            reply = home.guide(rng.choice(ANSWER_START).format(say_place(rng, rng.choice(inside))[0]),
                               clock(), 0.0)
        else:
            reply = home.guide(rng.choice(["the door", "at the door", "door", "I am at the door"]),
                               clock(), 0.0)
        log.append(f"-> {reply}")
        if reply and reply.startswith("Which "):
            reply = home.guide("mine", clock(), 0.0)
            log.append(f"-> {reply}")
    if reply and "Where are you now?" in reply:
        start_name = pick_goal(rng)
        while PLAN.find(start_name).kind == "room" and not PLAN.rooms[start_name.lower()].get("door"):
            start_name = pick_goal(rng)
        reply = home.guide(rng.choice(ANSWER_START).format(say_place(rng, start_name)[0]), clock(), 0.0)
        log.append(f"-> {reply}")
        if reply and reply.startswith("Which "):
            reply = home.guide("mine", clock(), 0.0)
            log.append(f"-> {reply}")
    if reply is None:
        return False, f"start not understood: {log}"
    if reply.startswith("You are already"):
        return True, ""
    if not home.nav.busy:
        return False, f"directions did not start: {log}"
    goal = home.nav.goal
    text = reply
    for _ in range(12):
        turn = follow(walker, text, problems)
        step = home.nav.steps[home.nav.i]
        if step.anchor:                           # they get into place, then say ready
            clock.t += rng.uniform(1, 8)
            text = home.guide(hear(rng.choice(["ready", "I'm ready", "okay", "next", "haan"])), clock(),
                              walker.heading())
            log.append(f"-> {text}")
            if not text:
                return False, f"ready not understood {log}"
            continue
        if step.arrive:
            if rng.random() < 0.2:
                r = home.guide(rng.choice(HOW_FAR), clock(), walker.heading())
                if not r or "left to" not in r:
                    problems.append(f"how far -> {r}")
            clock.t += 1
            r = home.guide(rng.choice(["I'm here", "next", "done", "i have reached"]), clock(), walker.heading())
            log.append(f"-> {r}")
            if not r or "arrived" not in r:
                problems.append(f"no arrival: {r}")
            break
        if not turn:
            problems.append(f"no turn at the end of a middle step: {text}")
            break
        choice = rng.random()
        if choice < 0.12:
            r = home.guide(hear(rng.choice(REPEAT_SAY)), clock(), walker.heading())
            if r != step.text:
                problems.append(f"repeat gave {r!r}")
        if choice < 0.25:                         # says "next" instead of waiting for the turn
            walker.turn(turn)
            clock.t += 1.5
            text = home.guide(hear(rng.choice(NEXT_SAY)), clock(), walker.heading())
        else:                                     # turns, and SENSE notices
            for _ in range(rng.randint(7, 20)):   # walking 2 or more steps (after any first turn): 2-6 s
                clock.t += 0.3
                early = home.observe(None, None, None, walker.heading(), False, clock(), can_speak=True)
                if early:
                    return False, f"spoke while walking straight: {early!r} {log}"
            if rng.random() < 0.3:                # a glance to the side first (a wobble)
                walker.cam_offset += 18
                for _ in range(2):
                    clock.t += 0.2
                    home.observe(None, None, None, walker.heading(), False, clock(), can_speak=True)
                walker.cam_offset -= 18
            walker.turn(turn)
            text = None
            for _ in range(30):
                clock.t += rng.uniform(0.15, 0.35)
                text = home.observe(None, None, None, walker.heading(), False, clock(),
                                    can_speak=rng.random() < 0.8)
                if text:
                    break
            if not text:
                nav = home.nav
                return False, (f"turn not noticed ({turn}) [targets {nav.steps[nav.i].targets} "
                               f"done {nav.target_i}, turned {wrap(walker.heading() - nav.ref):.0f}] {log}")
        log.append(f"-> {text}")
        if not text:
            return False, f"no next instruction {log}"
    if home.nav.busy:
        problems.append("still guiding after arrival")
    if walker.spot != goal.stand:
        problems.append(f"ended at {walker.spot}, goal {goal.stand}")
    if problems:
        return False, f"{problems[:3]} {log}"
    return True, ""


_NOPLAN = {}


def case_existing(rng):
    clock = Clock()
    template, thing = rng.choice(EXISTING), rng.choice(THINGS)
    s = template.format(person=rng.choice(PEOPLE), thing=thing)
    if rng.random() < 0.3:
        s = s.capitalize() + rng.choice([".", "?", "", " please"])
    known = set(rng.sample(PEOPLE, 2)) | ({thing} if "{thing}" in template else set())
    a = mapping.HomeMap(sqlite3.connect(":memory:"), "s", clock=clock, plan=PLAN)
    b = mapping.HomeMap(sqlite3.connect(":memory:"), "s", clock=clock, plan=False)
    ra, rb = a.handle(s, clock(), known_names=known), b.handle(s, clock(), known_names=known)
    if ra != rb:
        return False, f"{s!r} (known {sorted(known)}): with plan {ra!r}, without {rb!r}"
    if a.nav.busy:
        return False, f"{s!r} started directions"
    return True, ""


def case_guiding(rng):
    clock = Clock()
    home = mapping.HomeMap(sqlite3.connect(":memory:"), "s", clock=clock, plan=PLAN)
    home.handle("take me to the kitchen from the main gate", clock())
    for _ in range(rng.randint(1, 5)):
        s = rng.choice(UNRELATED)
        if home.guide(s, clock(), 0.0) is not None:
            return False, f"guide took {s!r}"
        if not home.nav.busy:
            return False, f"{s!r} ended the directions"
    stop = rng.choice(["stop", "cancel", "Stop.", "stop navigation", "never mind", mc.normalise("ruko").text])
    r = home.guide(stop, clock(), 0.0)
    if not r or "stopped" not in r or home.nav.busy:
        return False, f"{stop!r} -> {r!r}"
    return True, ""


ALPHABET = "abcdefghijklmnopqrstuvwxyz '.,?!-’कखगचरसमनहािीुेो"


def case_fuzz(rng):
    clock = Clock()
    home = _NOPLAN.setdefault("home", mapping.HomeMap(sqlite3.connect(":memory:"), "s", clock=clock, plan=PLAN))
    s = "".join(rng.choice(ALPHABET) for _ in range(rng.randint(0, 40)))
    if rng.random() < 0.5:
        s = rng.choice(GO_EN).format(s)
    t0 = time.perf_counter()
    home.handle(s, clock())
    home.guide(s, clock())
    PLAN.find(s)
    home.nav.reset()
    ms = (time.perf_counter() - t0) * 1000
    return (ms < 5.0, f"{s!r} took {ms:.2f} ms")


KINDS = [("WALK", case_walk, 45), ("EXISTING", case_existing, 25), ("GUIDING", case_guiding, 15),
         ("FUZZ", case_fuzz, 15)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("n", nargs="?", type=int, default=10000)
    ap.add_argument("--seed", type=int, default=2026)
    a = ap.parse_args()
    rng = random.Random(a.seed)
    stats = {k: [0, 0] for k, _, _ in KINDS}
    failures = []
    t0 = time.time()
    import contextlib
    import io
    with contextlib.redirect_stdout(io.StringIO()):          # the "🏠 Room command" prints
        for _ in range(a.n):
            name, fn, _ = rng.choices(KINDS, [w for _, _, w in KINDS])[0]
            try:
                ok, info = fn(rng)
            except Exception as e:   # noqa: BLE001
                import traceback
                ok, info = False, f"EXCEPTION {type(e).__name__}: {e} {traceback.format_exc()[-400:]}"
            stats[name][0] += 1
            if not ok:
                stats[name][1] += 1
                if len(failures) < 30:
                    failures.append(f"{name}: {info}")
    for name, (n, bad) in stats.items():
        print(f"  {name:8} {n:6,} cases  {bad:4} failed")
    for f in failures:
        print("  FAIL", f[:900])
    total_bad = sum(b for _, b in stats.values())
    print(f"time {time.time() - t0:.1f} s")
    print(f"RESULT: {'PASS' if total_bad == 0 else 'FAIL'} ({a.n:,} cases)")
    return 0 if total_bad == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
