"""Thousands of made-up situations for the phone's own rules, with the right answer known for each.

    PYTHONPATH=android/app/src/main/python:. python -m phone_cases 10000

The same runs inside the app on the emulated phone (PhoneTest.kt). Each case is made from its number, so a case that
goes wrong can be repeated: run("walks", 1, first=4711).
"""
import queue
import random
import sys
import time
import types

import numpy as np

THINGS = ("chair", "couch", "potted plant", "bench", "suitcase", "tv", "bicycle", "bed", "refrigerator", "dog", "backpack",
          "car", "motorcycle", "truck", "cow", "sink", "toilet", "umbrella")
FACES = ("Asha", "Ravi", "Meera", "Kabir", "Zoya", "Imran")
W, H = 720, 960
FAR = 1e9


# ------------------------------------------------------------------ people and things that come into view
class _Walk:
    """The parts of sense_master that phone_announce.py uses, with a clock that the case turns."""

    def __init__(self, rng):
        import spatial
        self.spatial, self.now, self.speaking_until = spatial, 0.0, -1.0
        self.frame_width, self.frame_height = W, H
        self.is_listening, self.voice_queue, self.enrolment = False, queue.Queue(), None
        self.guide, self.ocr = types.SimpleNamespace(active=False), types.SimpleNamespace(active=False)
        self.notifier = types.SimpleNamespace(level="normal", last_spoken_at=-1e9, safety_clear=lambda s: True)
        self.coco_objects = types.SimpleNamespace(visible=lambda now: list(self.objects))
        self.person_gate = types.SimpleNamespace(history={})
        self.known_people, self.face_ident = {n: 0 for n in FACES}, object()
        self.active_people_crops, self.cumulative_camera_heading, self.objects, self.said = {}, 0.0, [], []
        self.words_a_second = rng.uniform(2.2, 3.4)

    def spoken_name(self, name):
        return name

    def is_speaking(self):
        return self.now < self.speaking_until

    def speak(self, text):
        self.said.append((self.now, text))
        self.speaking_until = self.now + len(text.split()) / self.words_a_second


def _box(angle, height):
    import spatial
    x = (angle / spatial.CAMERA_FOV_DEG + 0.5) * W                       # the view of this phone's lens, once SENSE knows it
    return (x - height * 0.2, H - height, x + height * 0.2, H)


def _side(angle, shake):
    """Every direction that is right for something there; at the border between two words both are right."""
    a, off = abs(angle), 1 + 4 * shake
    return [w for w, ok in (("in front of you", a < 11 + off), ("on your right", angle > 11 - off),
                            ("on your left", angle < off - 11)) if ok]


def walks(rng):
    """Somebody walks with SENSE on the chest. Things and people come and go."""
    import phone_announce
    p = _Walk(rng)
    announcer = phone_announce.Announcer(p)
    kinds = rng.sample(THINGS, rng.randint(0, 3))
    things = [dict(cls=c, angle=rng.uniform(-32, 32), metres=rng.uniform(0.6, 9.0), filled=False, **_time(rng)) for c in kinds]
    for t in things:
        t["filled"] = t["metres"] < 1.0
    names = rng.sample(FACES, rng.randint(0, 2))
    people = [dict(name=n, angle=rng.uniform(-28, 28), face_after=rng.uniform(0.1, 1.0), track=i + 1, **_time(rng))
              for i, n in enumerate(names)]
    strangers = [dict(angle=rng.uniform(-28, 28), track=50 + i, **_time(rng)) for i in range(rng.choice((0, 0, 1)))]
    ears = rng.uniform(5, 30) if rng.random() < 0.3 else FAR             # the user asks something then
    shake, step = rng.uniform(0, 2.0), rng.uniform(0.10, 0.34)           # 3 to 10 pictures a second
    end = 40.0
    while p.now < end:
        p.now += step * rng.uniform(0.7, 1.4)
        now = p.now
        p.is_listening = ears <= now < ears + 4
        p.objects = [types.SimpleNamespace(cls=t["cls"], box=_box(t["angle"] + rng.gauss(0, shake), 300), hits=t["hits"],
                                           filled=t["filled"], current_distance=lambda _n, m=t["metres"]: m)
                     for t in things if _in_view(t, now)]
        p.active_people_crops = {q["track"]: {
            "current_label": q["name"] if "name" in q and now - q["start"] >= q["face_after"] else "Person",
            "box": _box(q["angle"] + rng.gauss(0, shake), 700)} for q in people + strangers if _in_view(q, now)}
        announcer.look(now)

    def told(part, since=0.0):
        return [(at, s) for at, s in p.said if part in s and at >= since]
    many = len(things) + len(people) + len(strangers)
    patience = 2.0 if many == 1 else 5.0 + 4.0 * many                    # one after the other, the way first
    for q in people:
        named = q["start"] + q["face_after"]
        said = told(q["name"] + " is here", q["start"])
        if min(q["stop"], end) - named > patience + 4 and not named - 9 < ears < named + patience:
            yield bool(said) and said[0][0] - named <= patience, f"{q['name']} came at {named:.1f}", p.said
        if said:
            yield any(said[0][1].endswith(w + ".") for w in _side(q["angle"], shake)), f"{q['name']} is at {q['angle']:.0f}", p.said
        yield len(said) <= 1, f"{q['name']} was said again without having left", p.said
    for t in things:
        name = "TV " if t["cls"] == "tv" else t["cls"].capitalize() + " "
        said = told(name, t["start"])
        in_way, near = abs(t["angle"]) + 3 * shake < 20, t["filled"] or t["metres"] <= 4
        if in_way and near and min(t["stop"], end) - t["start"] > patience + 4 and \
                not t["start"] - 5 < ears < t["start"] + patience + 1:
            yield bool(said) and said[0][0] - t["start"] <= patience + 1, f"{name}came at {t['start']:.1f}", p.said
        if abs(t["angle"]) - 5 * shake > 20 or not near:
            yield not said, f"{name}is not in the way", p.said
        if said:
            yield any(w in said[0][1] for w in _side(t["angle"], shake)), f"{name}is at {t['angle']:.0f}", p.said
        yield len(said) <= 1, f"{name}was said again while it stayed", p.said
    yield len(told("erson")) <= len(strangers) + sum(q["face_after"] > 0.9 for q in people), "too many strangers", p.said
    yield not any(ears <= at < ears + 4 for at, _ in p.said), f"spoke while the user spoke, at {ears:.1f}", p.said


def _time(rng):
    start = rng.uniform(0.5, 25)
    return {"start": start, "stop": start + rng.uniform(6, 40), "hits": 0}


def _in_view(it, now):
    there = it["start"] <= now < it["stop"]
    it["hits"] += there
    return there


# ------------------------------------------------------------------ table corners
def _tilted(down):
    a = np.radians(down)
    look, up = np.array([0, np.cos(a), -np.sin(a)]), np.array([0, np.sin(a), np.cos(a)])
    return np.stack([[1.0, 0, 0], up, -look], axis=1)


def _seen(point, pose, focal):
    import phone_corners
    x, y, z = pose.T @ (np.asarray(point, float) - [0, 0, phone_corners.CAMERA_M])
    return W / 2 + focal * x / -z, H / 2 - focal * y / -z


def corners(rng):
    """A drawn table whose nearest corner is at a known place. Is it said when it is near, and only then?"""
    import cv2
    import phone_corners
    pose, focal, turned = _tilted(rng.uniform(15, 32)), rng.uniform(560, 760), np.radians(rng.uniform(25, 65))
    ahead, right = rng.choice((rng.uniform(1.05, 1.4), rng.uniform(2.3, 4.0))), rng.uniform(-0.45, 0.45)
    top, floor = (np.array([rng.randint(lo, hi) for _ in range(3)], float) for lo, hi in ((150, 230), (50, 100)))
    noise = np.random.default_rng(rng.randrange(1 << 30))
    e1, e2 = np.array([np.cos(turned), np.sin(turned)]), np.array([-np.sin(turned), np.cos(turned)])
    found, said = phone_corners.Corners(), []
    for i in range(7):
        # the user breathes and sways a little, so no two pictures are the same
        at = np.array([right, ahead]) + noise.normal(0, 0.012, 2)
        flat = [at + d for d in (0 * e1, 1.2 * e1, 1.2 * e1 + 0.7 * e2, 0.7 * e2)]
        plate = np.array([_seen((*q, 0.75), pose, focal) for q in flat])
        feet = np.array([_seen((*q, 0.0), pose, focal) for q in flat])
        picture = np.full((H, W, 3), floor + 60, np.uint8)
        picture[max(0, int(_seen((0, 6, 0), pose, focal)[1])):] = floor
        for a, b in zip(plate, feet):
            cv2.line(picture, tuple(int(v) for v in a), tuple(int(v) for v in b), (40, 50, 60), 12)
        cv2.fillPoly(picture, [np.int32(plate + [0, 14])], tuple(top * 0.45))
        cv2.fillPoly(picture, [np.int32(plate)], tuple(top))
        picture = cv2.GaussianBlur(picture, (3, 3), 0)
        picture = cv2.add(picture, noise.integers(0, 9, picture.shape, np.uint8))
        both = np.clip(np.vstack([plate, feet]), 0, [W - 1, H - 1])
        found.saw("dining table", 0.8, (*both.min(0), *both.max(0)), i * 0.2)
        words = found.look(picture, focal, pose.ravel(), i * 0.2)
        if words:
            said.append(words)
    where = f"corner {ahead:.2f} m ahead, {right:.2f} m to the right"
    if ahead > 2:
        yield not said, where + " is no danger yet", said
        return
    yield len(said) == 1, where, said
    if said:
        # the table has two more corners that point at the user's way; each of them is a right answer
        near = [q for q in (np.array([right, ahead]) + d for d in (0 * e1, 1.2 * e1, 0.7 * e2)) if q[1] < 1.75]
        sides = [s for q in near for s, ok in (("in front of you", abs(q[0]) < 0.25), ("on your right", q[0] > 0.05),
                                               ("on your left", q[0] < -0.05)) if ok]
        yield any(s in said[0] for s in sides), where, said


# ------------------------------------------------------------------ the same person keeps the same number
def crowds(rng):
    """Two or three people walk through the picture. Everybody keeps the own number, or names would jump."""
    from phone_tracker import Tracker
    n, tracker = rng.randint(1, 3), Tracker()
    height = rng.uniform(300, 700)
    people = [[W * (i + 0.5) / n, rng.uniform(-3, 3) / n, height * rng.uniform(0.9, 1.1)] for i in range(n)]
    seen = [set() for _ in people]
    hidden = (rng.randrange(n), rng.randint(6, 12), rng.randint(1, 4))
    for t in range(24):
        boxes = []
        for i, q in enumerate(people):
            q[0] += q[1]
            if i == hidden[0] and hidden[1] <= t < hidden[1] + hidden[2]:
                continue
            x, w = q[0] + rng.gauss(0, 2), q[2] * 0.3
            boxes.append((i, (x - w / 2, 200, x + w / 2, 200 + q[2], rng.uniform(0.6, 0.95), 0)))
        rng.shuffle(boxes)
        for track in tracker.update([b for _, b in boxes]):
            middle = (track[0] + track[2]) / 2
            seen[min(range(n), key=lambda i: abs(people[i][0] - middle))].add(track[4])
    yield all(len(s) == 1 for s in seen) and len(set.union(*seen)) == n, f"{n} people had the numbers {seen}", []


# ------------------------------------------------------------------ Hindi
def hindi(rng):
    """Every warning and announcement can be said in Hindi."""
    import multilingual_tts as t
    import phone_sense
    phone_sense._hindi_words()
    side, feet = rng.choice(("in front of you", "on your left", "on your right")), rng.randint(1, 13)
    away = rng.choice(("very close", f"about {feet} feet away"))
    thing, name = rng.choice(THINGS), rng.choice(FACES)
    kind = rng.randrange(5)
    text = (f"{thing.capitalize() if thing != 'tv' else 'TV'} {side}, {away}.", f"{name} is here, {side}.",
            f"{rng.choice(('Person', 'Unknown person'))} {side}, {away}.", f"Careful, a {thing} {side}, {away}.",
            f"Careful, a table {rng.choice(('corner', 'edge'))} {side}, {away}.")[kind]
    said = t.translate(text, "hindi")
    yield bool(said) and any("\u0900" <= c <= "\u097f" for c in said), text, [said]
    if said:
        yield kind != 1 or name in said, text, [said]
        yield "feet" not in text or str(feet) in said, text, [said]
        words = {"in front of you": "सामने", "on your left": "बाईं", "on your right": "दाईं"}
        yield words[side] in said and not any(w in said for s, w in words.items() if s != side), text, [said]


# ------------------------------------------------------------------ the way through the home
def ways(rng):
    """From any place of the home to any other: directions that arrive, in as many steps as were announced."""
    from mapping import floorplan, navigate
    ways.plan = plan = ways.plan or floorplan.FloorPlan.load()
    places = [q for q in map(plan.find, plan.names()) if q is not None and q.kind != "ambiguous"]
    start, goal = rng.sample(places, 2)
    guide, heading = navigate.Navigator(plan), rng.uniform(-180, 180)
    said = [guide.go(goal, start=start, heading=heading, now=0.0)]
    if start.name == goal.name or guide.state == "where":            # a room without a door: SENSE asks where in it
        yield bool(said[0]), f"{start.name} to {goal.name}", said
        return
    walked = 0
    while guide.state == "guiding" and walked < 60:
        walked += 1
        if rng.random() < 0.2:
            again = guide.control("repeat", heading=heading, now=float(walked))
            yield bool(again), f"{start.name} to {goal.name}: repeat", said
        said.append(guide.control(rng.choice(("next", "Next.", "ready", "okay next")), heading=heading, now=float(walked)))
    yield guide.arrived == goal.name, f"{start.name} to {goal.name} ended with {guide.state}, {guide.arrived}", said
    yield all(said), f"{start.name} to {goal.name}: silent", said


ways.plan = None

# kind: (cases, share of all cases, share that may go wrong). A drawn table's front corner can hide behind its own leg.
KINDS = {"walks": (walks, 0.45, 0), "corners": (corners, 0.10, 0.01), "crowds": (crowds, 0.15, 0), "hindi": (hindi, 0.20, 0),
         "ways": (ways, 0.10, 0)}


# ------------------------------------------------------------------ questions to all of SENSE, while it runs
def _question(rng, plan):
    """[(what the user says, what must be in the answer)]"""
    see = r"i see|i do not see|i don't see|i can"
    thing = rng.choice(("passport", "blue umbrella", "wallet", "house keys", "headphones", "charger"))
    places = [q.name for q in map(plan.find, plan.names()) if q is not None and q.kind == "room"]
    room, hour = rng.choice(places), rng.randint(1, 12)
    kind = rng.randrange(12)
    if kind == 0:
        return [(rng.choice(("what do you see", "What do you see?", "what can you see", "what is around me", "What's in front of me?")), see)]
    if kind == 1:
        return [(rng.choice(("where is my {}", "Where is my {}?", "find my {}", "have you seen my {}")).format(thing),
                 thing.split()[-1] + "|no record|did not catch|don't know|looking|haven't|can't look")]
    if kind == 2:
        go = rng.choice(("take me to the {}", "Take me to the {}.", "how do i get to the {}")).format(room)
        return [(f"{go} from the main gate", "steps|walk|turn|already|where|which|right here|say ready"),
                (rng.choice(("stop", "Stop.", "stop the directions")), "stop|wasn't|nothing")]
    if kind == 3:
        return [(rng.choice(("hindi mode", "speak in hindi", "हिंदी मोड")), "hindi|हिंदी|हिन्दी"),
                (rng.choice(("मेरे सामने क्या है?", "aage kya hai", "सामने क्या है", "आगे क्या है?")), see),
                (rng.choice(("english mode", "speak in english")), "english")]
    if kind == 4:
        return [(f"remind me to {rng.choice(('take my medicine', 'call the doctor', 'drink water'))} at {hour} "
                 f"{rng.choice(('am', 'pm', 'p.m.'))}", "remind"), ("what are my reminders", "remind|at "),
                ("cancel all reminders", "cancel|remind")]
    if kind == 5:
        return [(rng.choice(("cancel the payment", "who am i paying", "did my payment go through")), "pay|qr|cancel|stopped|okay")]
    if kind == 6:
        return [(rng.choice(("speak slower", "speak faster", "talk slower")), "slower|faster")]
    if kind == 7:
        return [(rng.choice(("quiet mode", "be quiet")), "quiet"), (rng.choice(("normal mode",)), "normal")]
    if kind == 8:
        return [(rng.choice(("where am i", "Where am I?", "which room is this")), "room|you|where|know")]
    if kind == 9:
        return [(rng.choice(("who is here", "who is in front of me", "Who do you see?")), "person|people|one|see|here|know")]
    if kind == 10:
        return [(rng.choice(("help me", "Help me!", "sos", "emergency")), "guardian|help|sos|emergency|alert")]
    words = "the blue maybe tomorrow window after yes seven okay banana think river because".split()
    return [(" ".join(rng.sample(words, rng.randint(2, 6))), ".")]


def questions(count, first=0, wait_s=1500):
    """Asks the running SENSE. Its own main loop answers, a few cases with each camera picture."""
    import re

    import phone_sense
    from mapping import floorplan
    program, plan = phone_sense._program(), floorplan.FloorPlan.load()
    answer, speak = program.answer_voice_query, program.speak
    token, wrong, asked, done = object(), [], [0], [first]

    def few():
        said = []
        program.speak = lambda text: said.append(str(text))
        try:
            for n in range(done[0], min(done[0] + 5, first + count)):
                done[0] = n + 1
                for text, right in _question(random.Random(f"question {n}"), plan):
                    del said[:]
                    asked[0] += 1
                    try:
                        answer(phone_sense.as_sense_knows_it(text))
                    except Exception as e:  # noqa: BLE001
                        said.append(f"CRASHED {e!r}")
                    qa = getattr(program, "qa", None)
                    if not said and qa is not None and qa.held is not None:      # said as soon as a warning is over
                        said.append(qa.held[0])
                        qa.held = None
                    if not re.search(right, " ".join(said).lower()) or "CRASHED" in " ".join(said):
                        wrong.append(f"question {n}: {text!r}. Said: {said}")
        finally:
            program.speak = speak
    program.answer_voice_query = lambda text: few() if text is token else answer(text)
    try:
        end = time.time() + wait_s
        while done[0] < first + count and time.time() < end:
            before = phone_sense.status["loops"]
            program.voice_queue.put(("text", token))
            # SENSE looks at two new pictures before the next few questions, as it does when a person asks
            while phone_sense.status["loops"] < before + 2 and time.time() < end:
                time.sleep(0.01)
    finally:
        program.answer_voice_query = answer
    lines = [f"questions: {done[0] - first} cases, {asked[0]} sentences, {len(wrong)} wrong"] + ["  " + w[:600] for w in wrong[:8]]
    return "\n".join(lines)


def run(kind, count, first=0):
    """(cases, checks, what went wrong)"""
    checks, wrong = 0, []
    for n in range(first, first + count):
        try:
            for ok, what, said in KINDS[kind][0](random.Random(f"{kind} {n}")):
                checks += 1
                if not ok:
                    wrong.append(f"{kind} {n}: {what}. Said: {said}")
        except Exception as e:  # noqa: BLE001
            wrong.append(f"{kind} {n}: {e!r}")
    return count, checks, wrong


def report(count):
    """All kinds together, as text."""
    lines, total, bad, fine = [], 0, 0, True
    for kind, (_, share, allowed) in KINDS.items():
        from_ = time.time()
        cases, checks, wrong = run(kind, round(count * share))
        total += cases
        cases_wrong = len({w.split(": ")[0] for w in wrong})
        bad += cases_wrong
        fine = fine and cases_wrong <= cases * allowed
        lines.append(f"{kind}: {cases} cases, {checks} checks, {cases_wrong} cases wrong, "
                     f"{time.time() - from_:.0f} s")
        lines += ["  " + w[:600] for w in wrong[:6]]
    return "\n".join([f"{total} cases, {bad} wrong: {'fine' if fine else 'NOT FINE'}"] + lines)


if __name__ == "__main__":
    text = report(int(sys.argv[1]) if len(sys.argv) > 1 else 1000)
    print(text)
    sys.exit("NOT FINE" in text)
