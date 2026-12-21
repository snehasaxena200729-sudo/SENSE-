"""
tools/stress_lostfound.py - 10,000 random cases for "where did I leave my keys?" (lostfound/)

    python tools/stress_lostfound.py              # 10,000 cases
    python tools/stress_lostfound.py 2000 --seed 7

Kinds of case:

    WALK      An item is seen a few times around the house (memory_db, the room tags of
              mapping/objects.py and the "on the table" anchors of whereabouts/, all real
              SQLite tables). The person then asks for it, in English, Hinglish or Hindi:
              "take me to my phone", or "where did I leave my phone?" ... "take me there" /
              "yes" / "wahan le chalo". A simulated person who does ONLY what the spoken
              words say walks the floor-plan directions (the same walker as
              stress_navigation.py: noisy, drifting camera heading, "next" instead of
              waiting). Must hold: the walk ends on the goal spot; the goal is in the room
              where the item was LAST seen; a place goal fits the furniture or landmark it
              was seen by; the first sentence names the item, the room and how long ago;
              on arrival SENSE hands over to the camera's "find my <item>" and now knows
              which room you are in.
    REFUSE    Cases where a floor-plan walk would be wrong, so SENSE's existing answers must
              run untouched: the item is in view, in this room with a camera direction, has
              no record, was last seen somewhere SENSE couldn't tell (an older room tag), a
              floor-plan room or place was asked for, or an unrelated sentence.
    TIMING    "take me there" counts for 3 minutes after the offer, a bare "yes" for 45 s.
    STOP      "stop" while walking ends it and never starts the camera search.
    GOALS     Every room x surface x landmark: the goal is in that room, never a door, a
              place only when exactly one place in the room fits.
    FUZZ      Random text never raises and is answered in well under a millisecond.

Pure Python: no camera, Whisper or Mac needed.
"""

import argparse
import contextlib
import io
import os
import random
import re
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import memory_db  # noqa: E402
import mapping  # noqa: E402
import lostfound  # noqa: E402
from lostfound import guide as G  # noqa: E402
from lostfound.places import NEVER, LANDMARK_WORDS, SURFACE_WORDS, goal_for  # noqa: E402
from whereabouts import phrasing  # noqa: E402
from whereabouts.store import AnchorStore  # noqa: E402
import stress_navigation as SN  # noqa: E402

PLAN = SN.PLAN


class Clock:
    def __init__(self):
        self.t = 1_800_000_000.0

    def __call__(self):
        return self.t


ITEMS = ["my phone", "phone", "remote", "my bottle", "white cup", "book", "laptop", "my keys", "wallet",
         "my glasses", "bag", "my medicine", "red bottle", "my spectacles"]
HINDI_ITEM = {"my phone": ["mere phone tak le chalo", "मेरे फोन तक ले चलो", "mujhe mere mobile ke paas le chalo"],
              "my bottle": ["meri botal tak le chalo", "मेरी बोतल तक ले चलो"],
              "my keys": ["meri chabi tak le chalo", "मेरी चाबी के पास ले चलो", "mujhe meri chabiyan tak le chalo"],
              "my glasses": ["mere chashme tak le chalo", "मेरे चश्मे तक ले चलो"]}
SURFACES = [None, None, "table", "bed", "couch", "desk"]
LANDMARKS = [None, None, "laptop", "refrigerator", "sink", "tv", "oven", "bed", "couch", "book", "cup"]
GO_ITEM = ["take me to {}", "guide me to {}", "lead me to {}", "walk me to {}", "take me back to {}",
           "can you take me to {}", "please take me to {}", "how do i get to {}", "help me get to {}",
           "take me to where i left {}", "guide me to where you last saw {}", "take me to where {} is",
           "Take me to {}.", "ok take me to {} please", "show me the way to {}", "bring me to {}",
           "i want to go to {}", "navigate to {}", "lead me back to where i put {}"]
THERE_SAY = ["take me there", "take me to it", "Take me there.", "ok take me there", "yes take me there",
             "go there", "guide me there", "lead me there", "take me to that place", "yes, take me there please",
             "wahan le chalo", "mujhe wahan le chalo", "वहाँ ले चलो", "मुझे वहां ले चलो", "show me the way",
             "take me to where it is", "lets go there"]
YES_SAY = ["yes", "yes please", "okay", "sure", "haan", "please do", "Yes.", "ok please", "go ahead"]
UNRELATED = ["what time is it", "where am i", "read this", "who is here", "what do you see", "be quiet",
             "remind me to take my medicine at 9 pm", "scan the qr code", "what changed", "help",
             "this is my bottle", "forget my bottle", "how much is this note", "what is in the kitchen",
             "which rooms do you know", "describe the room", "is the gas on", "where is the door",
             "speak slower", "hindi mode", "find my phone", "where did i leave my phone", "where is my phone",
             "take me to the kitchen", "kitchen le chalo", "take me to my bed", "take me to the main gate",
             "take me to the stove", "take me to the hall sofa", "guide me to the kitchen sink",
             "take me to the mandir", "how do i get to my room", "take me to the parents' room"]
PLAN_GOALS = ["the kitchen", "my room", "the hall", "parents' room", "the main gate", "the pillar", "the stove",
              "the kitchen slab", "my bed", "the mandir", "the tv cabinet", "the balcony door", "the hall sofa",
              "my study table", "the kitchen sink", "the wardrobe", "my washroom", "the dressing table"]


def room_names():
    """Rooms as a person may have named them ("this room is sneha's room")."""
    out = []
    for r in PLAN.rooms.values():
        out.append((r["name"], [r["name"]] + list(r.get("aliases", []))))
    return out


ROOMS = room_names()


def fresh_world(clock):
    memory_db._conn = None
    memory_db.DB_PATH = ":memory:"
    memory_db.init_database()
    conn = memory_db._get_conn()
    home = mapping.HomeMap(conn, "s", clock=clock, plan=PLAN)
    store = AnchorStore(conn)
    return home, store, lostfound.LostFound(home, clock=clock)


def see(home, store, name, room_label, now, surface=None, landmark=None, status="VISIBLE", session="s",
        angle=None):
    """One sighting, the way sense_master.py's main loop records it."""
    memory_db.save_object_observation(name, "on your left", 100, 200, status=status, world_angle=angle,
                                      session_id=session, seen_at=now)
    if room_label:
        room, _ = home.rooms.register(room_label, "other-run", now - 10_000)   # known room, not "declared" now
        home.objects.set(name, room["id"], session_id=session, now=now)
    if surface or landmark:
        store.save({"item_name": name, "item_category": name.split()[-1], "surface": surface,
                    "landmark": landmark, "landmark_category": landmark,
                    "relation": "next to" if landmark else None, "seen_at": now, "first_seen_at": now,
                    "session_id": session})


def lookup_fn(home, store, visible=()):
    def lookup(words):
        w = re.sub(r"^(?:the|a)\s+", "", words.lower().strip())
        if any(w == v or w in v or v in w for v in visible):
            return lostfound.VISIBLE
        rec = memory_db.find_latest_memory(re.sub(r"^my\s+", "", w))
        if rec is None:
            return None
        anchor = store.get(rec["name"])
        return lostfound.make_sighting(rec, phrasing.thing_name(rec["name"]), home.objects.get(rec["name"]),
                                       anchor, phrasing.relation_text(anchor),
                                       has_direction=rec.get("world_angle") is not None)
    return lookup


def canon_room(label):
    m = PLAN.find(label)
    if m is not None and m.kind == "ambiguous":
        return None
    return m.name if m is not None else None


# ---------------------------------------------------------------- driving the walk
def drive(home, walker, reply, rng, clock, log):
    """Answer SENSE's questions and walk its directions. Returns (ok, problems)."""
    problems = []
    if reply and reply.rstrip().endswith("?") and "Which " in reply:
        reply = home.guide(rng.choice(["mine", "my one", "the first one"]), clock(), 0.0)
        log.append(f"-> {reply}")
    if reply and "Where in it?" in reply:
        room = home.nav.room_hint
        inside = [p["name"] for p in PLAN.places.values() if PLAN.room_of(p["stand"]) == room]
        if inside and rng.random() < 0.5:
            reply = home.guide(rng.choice(SN.ANSWER_START).format(SN.say_place(rng, rng.choice(inside))[0]),
                               clock(), 0.0)
        else:
            reply = home.guide(rng.choice(["the door", "at the door", "door"]), clock(), 0.0)
        log.append(f"-> {reply}")
        if reply and reply.startswith("Which "):
            reply = home.guide("mine", clock(), 0.0)
            log.append(f"-> {reply}")
    if reply and "Where are you now?" in reply:
        start = SN.pick_goal(rng)
        while PLAN.find(start).kind == "room" and not PLAN.rooms[start.lower()].get("door"):
            start = SN.pick_goal(rng)
        reply = home.guide(rng.choice(SN.ANSWER_START).format(SN.say_place(rng, start)[0]), clock(), 0.0)
        log.append(f"-> {reply}")
        if reply and reply.startswith("Which "):
            reply = home.guide("mine", clock(), 0.0)
            log.append(f"-> {reply}")
    if reply is None:
        return False, ["start not understood"]
    if reply.startswith("You are already") or " You are already " in reply:
        return True, []
    if not home.nav.busy:
        return False, ["directions did not start"]
    text = reply
    for _ in range(14):
        turn = SN.follow(walker, text, problems)
        step = home.nav.steps[home.nav.i]
        if step.anchor:
            clock.t += rng.uniform(1, 6)
            text = home.guide(SN.hear(rng.choice(["ready", "I'm ready", "okay", "next", "haan"])), clock(),
                              walker.heading())
            log.append(f"-> {text}")
            if not text:
                return False, ["ready not understood"]
            continue
        if step.arrive:
            clock.t += 1
            r = home.guide(rng.choice(["I'm here", "next", "done", "i have reached"]), clock(), walker.heading())
            log.append(f"-> {r}")
            if not r or "arrived" not in r:
                problems.append(f"no arrival: {r}")
            break
        if not turn:
            problems.append(f"no turn at the end of a middle step: {text}")
            break
        if rng.random() < 0.3:
            walker.turn(turn)
            clock.t += 1.5
            text = home.guide(SN.hear(rng.choice(SN.NEXT_SAY)), clock(), walker.heading())
        else:
            for _ in range(rng.randint(7, 14)):
                clock.t += 0.3
                if home.observe(None, None, None, walker.heading(), False, clock(), can_speak=True):
                    return False, ["spoke while walking straight"]
            walker.turn(turn)
            text = None
            for _ in range(30):
                clock.t += rng.uniform(0.15, 0.35)
                text = home.observe(None, None, None, walker.heading(), False, clock(), can_speak=True)
                if text:
                    break
            if not text:
                return False, [f"turn not noticed ({turn})"]
        log.append(f"-> {text}")
        if not text:
            return False, ["no next instruction"]
    return not problems, problems


def history(rng, home, store, clock, item):
    """A few sightings in rooms; returns the last room label (or None) and the last anchor."""
    last_label, last_surface, last_lm = None, None, None
    for _ in range(rng.randint(1, 4)):
        clock.t += rng.uniform(70, 4000)
        _, labels = rng.choice(ROOMS)
        last_label = rng.choice(labels)
        last_surface = rng.choice(SURFACES)
        last_lm = rng.choice(LANDMARKS)
        see(home, store, item, last_label, clock(), last_surface, last_lm,
            status=rng.choice(["VISIBLE", "VISIBLE", "MOVED", "OUT_OF_VIEW", "GONE"]))
    return last_label, last_surface, last_lm


def ask_words(rng, item):
    w = item
    if item.startswith("my ") and rng.random() < 0.15:
        w = item[3:]
    elif not item.startswith("my ") and rng.random() < 0.6:
        w = "the " + item
    return w


def case_walk(rng):
    clock = Clock()
    home, store, lf = fresh_world(clock)
    item = rng.choice(ITEMS)
    label, surface, lm = history(rng, home, store, clock, item)
    item_room = canon_room(label)
    clock.t += rng.uniform(5, 30000)
    # where the person is: unknown, said a different room, or (rarely) the same room
    cur = None
    r = rng.random()
    others = [n for n, _ in ROOMS if n != item_room]
    if r < 0.45:
        cur = rng.choice(others)
    elif r < 0.55:
        cur = item_room
    if cur:
        home.rooms.register(cur, "s", clock())
    cur_name = (home.current_room(clock()) or {}).get("name")
    lookup = lookup_fn(home, store)
    s = lookup(item)
    expect_goal = lf.goal(s)
    walker = SN.Walker(rng)
    log = [f"item {item} last in {label} ({surface}/{lm}), you in {cur}"]
    mode = rng.random()
    if mode < 0.45:
        req = rng.choice(GO_ITEM).format(ask_words(rng, item))
        if item in HINDI_ITEM and rng.random() < 0.35:
            req = rng.choice(HINDI_ITEM[item])
        log.append(req)
        reply = lf.handle(req, clock(), walker.cam_offset, lookup, cur_room=cur_name)
    else:
        offer = lf.offer(s, cur_name, clock())
        if not lf.can_guide(s, cur_name):
            if offer:
                return False, f"offered but can't guide {log}"
            reply = lf.handle(rng.choice(THERE_SAY), clock(), 0.0, lookup, cur_room=cur_name)
            return (reply is None and not home.nav.busy), f"no offer, but 'there' -> {reply} {log}"
        if "take me there" not in offer:
            return False, f"no offer: {offer!r} {log}"
        if rng.random() < 0.5:
            clock.t += rng.uniform(0.5, 40)
            say = rng.choice(YES_SAY)
        else:
            clock.t += rng.uniform(0.5, 170)
            say = rng.choice(THERE_SAY)
        log.append(say)
        reply = lf.handle(say, clock(), walker.cam_offset, lookup, cur_room=cur_name)
    log.append(f"-> {reply}")
    same = bool(cur_name and item_room and PLAN.find(cur_name).name == item_room)
    should = item_room is not None and expect_goal is not None and \
        (not same or (expect_goal.kind == "place" and not s.has_direction))
    if not should:
        if reply is not None or home.nav.busy:
            return False, f"guided when it should not {log}"
        return True, ""
    if reply is None:
        return False, f"did not guide {log}"
    problems = []
    g = expect_goal
    if g.room != item_room and not (g.kind == "room" and g.name == item_room):
        problems.append(f"goal {g.name} is not in {item_room}")
    spoken = phrasing.thing_name(item)
    if not reply.lower().startswith(spoken.lower()):
        problems.append("does not start with the item")
    if "ago" not in reply.split(".")[0]:
        problems.append("no time")
    if lostfound.guide.answers.spoken_room(item_room).lower() not in reply.lower():
        problems.append("room not named")
    ok, probs = drive(home, walker, reply, rng, clock, log)
    problems += probs
    if home.nav.busy:
        problems.append("still guiding after arrival")
    already = any("already" in x for x in log)
    if not already and walker.spot is not None and walker.spot != g.stand:
        problems.append(f"ended at {walker.spot}, goal {g.stand}")
    if not already and walker.spot is None:
        problems.append("walker got lost")
    clock.t += rng.uniform(0.05, 1.0)        # the next frame
    found = lf.poll(clock())
    if found != memory_db.find_latest_memory(item.replace("my ", "") if item.startswith("my ") else item)["name"]:
        problems.append(f"camera hand-over gave {found!r}")
    now_room = home.current_room(clock())
    if not now_room or PLAN.find(now_room["name"]).name != item_room:
        problems.append(f"after arrival SENSE thinks you are in {now_room and now_room['name']}")
    if problems:
        return False, f"{problems[:3]} {log}"
    return True, ""


def case_refuse(rng):
    clock = Clock()
    home, store, lf = fresh_world(clock)
    item = rng.choice(ITEMS)
    history(rng, home, store, clock, item)
    kind = rng.choice(["visible", "same_room_direction", "no_record", "stale_room", "plan_goal", "unrelated",
                       "unknown_room"])
    visible = ()
    cur = None
    words = ask_words(rng, item)
    if kind == "visible":
        visible = (item.replace("my ", ""),)
    elif kind == "same_room_direction":
        clock.t += 5
        rec = memory_db.find_latest_memory(item)
        room = home.objects.get(rec["name"])
        see(home, store, item, room["room_name"], clock(), angle=rng.uniform(-180, 180))
        home.rooms.register(room["room_name"], "s", clock())
        cur = room["room_name"]
    elif kind == "no_record":
        words = rng.choice(["my umbrella", "the scissors", "my passport", "my watch"])
    elif kind == "stale_room":
        clock.t += rng.uniform(61, 5000)
        see(home, store, item, None, clock())           # seen later where SENSE could not tell the room
    elif kind == "unknown_room":
        memory_db._get_conn().execute("DELETE FROM object_rooms")
    lookup = lookup_fn(home, store, visible)
    if kind == "plan_goal":
        req = rng.choice(GO_ITEM[:8]).format(rng.choice(PLAN_GOALS))
    elif kind == "unrelated":
        req = rng.choice(UNRELATED)
    else:
        req = rng.choice(GO_ITEM).format(words)
    cur_name = (home.current_room(clock()) or {}).get("name") if cur else None
    reply = lf.handle(req, clock(), 0.0, lookup, cur_room=cur_name)
    if reply is not None or home.nav.busy:
        return False, f"{kind}: {req!r} -> {reply!r}"
    if kind in ("stale_room", "unknown_room", "no_record", "visible", "same_room_direction"):
        s = lookup(words)
        off = lf.offer(s, cur_name, clock()) if isinstance(s, lostfound.Sighting) else ""
        if off:
            return False, f"{kind}: offered {off!r}"
        if kind == "stale_room" and s.room is not None:
            return False, "stale room tag used"
    return True, ""


def case_timing(rng):
    clock = Clock()
    home, store, lf = fresh_world(clock)
    item = rng.choice(ITEMS)
    history(rng, home, store, clock, item)
    clock.t += 10
    lookup = lookup_fn(home, store)
    s = lookup(item)
    if not lf.offer(s, None, clock()):
        return True, ""                                   # no plan room: covered by WALK
    yes = rng.random() < 0.5
    wait = rng.uniform(0, 2 * (G.YES_S if yes else G.OFFER_S))
    clock.t += wait
    say = rng.choice(YES_SAY if yes else THERE_SAY)
    reply = lf.handle(say, clock(), 0.0, lookup)
    in_time = wait <= (G.YES_S if yes else G.OFFER_S)
    if in_time != (reply is not None):
        return False, f"{say!r} after {wait:.0f} s -> {reply!r}"
    if in_time:
        home.nav.reset()
        if lf.handle(say, clock(), 0.0, lookup) is not None:
            return False, "the same offer was used twice"
    return True, ""


def case_stop(rng):
    clock = Clock()
    home, store, lf = fresh_world(clock)
    item = rng.choice(ITEMS)
    label, _, _ = history(rng, home, store, clock, item)
    clock.t += 30
    other = [n for n, _ in ROOMS if n != canon_room(label)]
    home.rooms.register(rng.choice(other), "s", clock())
    cur = home.current_room(clock())["name"]
    reply = lf.handle(rng.choice(GO_ITEM).format(ask_words(rng, item)), clock(), 0.0, lookup_fn(home, store),
                      cur_room=cur)
    if reply is None or not home.nav.busy:
        return False, f"did not start: {reply!r}"
    for _ in range(rng.randint(0, 3)):
        home.guide(rng.choice(["next", "ready", "the door", "repeat"]), clock(), 0.0)
        busy = home.nav.busy
        if lf.poll(clock()):
            if busy:
                return False, "hand-over while walking"
            return True, ""                     # those "next"s walked all the way: arrived
    r = home.guide(rng.choice(["stop", "cancel", "never mind", "Stop.", SN.hear("ruko")]), clock(), 0.0)
    if home.nav.busy:
        return False, f"stop -> {r!r}"
    if lf.poll(clock()) is not None:
        return False, "camera search after stop"
    return True, ""


def case_goals(rng):
    name, labels = rng.choice(ROOMS)
    label = rng.choice(labels)
    surface, lm = rng.choice(SURFACES + ["dining table", "sofa"]), rng.choice(LANDMARKS + ["toilet", "microwave"])
    g = goal_for(PLAN, label, surface, lm)
    if g is None:
        return False, f"{label}: no goal"
    if g.kind == "room":
        if g.name != name:
            return False, f"{label} -> room {g.name}"
        # a room goal only when no single place fits
        inside = [p for p in PLAN.places.values() if PLAN.room_of(p["stand"]) == name and not NEVER.search(p["name"])]
        for words in (SURFACE_WORDS.get(surface or ""), LANDMARK_WORDS.get(lm or "")):
            for w in words or ():
                hits = [p for p in inside if re.search(r"\b" + re.escape(w) + r"\b",
                                                       " | ".join([p["name"]] + p.get("aliases", [])).lower())]
                if len(hits) == 1:
                    return False, f"{label}/{surface}/{lm}: room, but {hits[0]['name']} fits '{w}'"
                if len(hits) > 1:
                    break
        return True, ""
    if g.room != name:
        return False, f"{label}/{surface}/{lm}: place {g.name} is in {g.room}"
    if NEVER.search(g.name):
        return False, f"goal {g.name} is a door or landmark spot"
    words = (SURFACE_WORDS.get(surface or "") or ()) + (LANDMARK_WORDS.get(lm or "") or ())
    p = PLAN.places[g.name.lower()]
    if not any(re.search(r"\b" + re.escape(w) + r"\b", " | ".join([p["name"]] + p.get("aliases", [])).lower())
               for w in words):
        return False, f"{label}/{surface}/{lm}: {g.name} fits nothing"
    return True, ""


ALPHABET = "abcdefghijklmnopqrstuvwxyz '.,?!-’कखगचरसमनहािीुेोवले"
_FUZZ = {}


def case_fuzz(rng):
    clock = Clock()
    if "w" not in _FUZZ:
        _FUZZ["w"] = fresh_world(clock)
    home, store, lf = _FUZZ["w"]
    s = "".join(rng.choice(ALPHABET) for _ in range(rng.randint(0, 40)))
    if rng.random() < 0.5:
        s = rng.choice(GO_ITEM + THERE_SAY).replace("{}", s)
    lookup = lookup_fn(home, store)
    t0 = time.perf_counter()
    lostfound.parse(s)
    lf.handle(s, clock(), 0.0, lookup)
    lf.poll(clock())
    home.nav.reset()
    ms = (time.perf_counter() - t0) * 1000
    return ms < 5.0, f"{s!r} took {ms:.2f} ms"


KINDS = [("WALK", case_walk, 45), ("REFUSE", case_refuse, 20), ("TIMING", case_timing, 10),
         ("STOP", case_stop, 10), ("GOALS", case_goals, 7), ("FUZZ", case_fuzz, 8)]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("n", nargs="?", type=int, default=10000)
    ap.add_argument("--seed", type=int, default=2026)
    a = ap.parse_args(argv)
    rng = random.Random(a.seed)
    stats = {k: [0, 0] for k, _, _ in KINDS}
    failures = []
    t0 = time.time()
    saved = (memory_db.DB_PATH, memory_db._conn)       # never touch the real sense_memory.db
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            for _ in range(a.n):
                name, fn, _ = rng.choices(KINDS, [w for _, _, w in KINDS])[0]
                try:
                    ok, info = fn(rng)
                except Exception as e:   # noqa: BLE001
                    import traceback
                    ok, info = False, f"EXCEPTION {type(e).__name__}: {e} {traceback.format_exc()[-600:]}"
                stats[name][0] += 1
                if not ok:
                    stats[name][1] += 1
                    if len(failures) < 25:
                        failures.append(f"{name}: {info}")
    finally:
        memory_db.DB_PATH, memory_db._conn = saved
        _FUZZ.clear()
    for name, (n, bad) in stats.items():
        print(f"  {name:7} {n:6,} cases  {bad:4} failed")
    for f in failures:
        print("  FAIL", f[:1200])
    bad = sum(b for _, b in stats.values())
    print(f"time {time.time() - t0:.1f} s")
    print(f"RESULT: {'PASS' if bad == 0 else 'FAIL'} ({a.n:,} cases)")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
