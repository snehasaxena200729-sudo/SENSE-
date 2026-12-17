"""
tools/stress_reminders.py - 10,000 random cases for routine reminders (reminders/).

    python tools/stress_reminders.py            # 10,000 cases
    python tools/stress_reminders.py 2000 --seed 3

  SAY       "remind me ..." in many wordings (English and Hinglish, times as
            digits or words, am/pm or none, before or after the task, Whisper
            capitals and punctuation). The task and the time must be exactly right.
  EXISTING  a sentence for SENSE's other commands must NOT be taken as a reminder.
  TIMELINE  a few reminders, a random clock (SENSE busy speaking at random
            moments, "done" or not): never said early, said within 2 s of the
            first moment SENSE may speak, at most 3 times, daily ones come back.
"""
import argparse
import os
import random
import sqlite3
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from reminders import Reminders  # noqa: E402
from reminders.parse import parse  # noqa: E402

TASKS = ["take my medicine", "call mom", "drink water", "check the oven", "feed the cat", "lock the door",
         "take my tablet", "water the plants", "call papa", "charge my phone", "stretch", "eat lunch"]
WORDS = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight",
         9: "nine", 10: "ten", 11: "eleven", 12: "twelve"}
EXISTING = ["where is my phone", "what do you see", "help me", "take me to the kitchen", "this is my bottle",
            "what changed", "who was here today", "read this", "stop looking", "find my keys", "hindi mode",
            "speak slower", "be quiet", "where am i", "this room is the kitchen", "forget my bottle",
            "what is in front of me", "how many chairs", "next", "repeat", "i'm here", "where is the door",
            "what did you see", "when did you last see my keys", "rename my bottle to my medicine",
            "mera phone kahan hai", "mujhe kitchen le chalo", "madad karo", "what color is it", "okay", "done"]
BASE = time.mktime((2026, 12, 16, 10, 0, 0, 0, 0, -1))


def at(day_offset, h, m):
    lt = time.localtime(BASE)
    return time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday + day_offset, h, m, 0, 0, 0, -1))


def noisy(rng, s):
    if rng.random() < 0.3:
        s = s.capitalize()
    if rng.random() < 0.3:
        s += rng.choice([".", "?", "!", " please", ""])
    if rng.random() < 0.15:
        s = rng.choice(["sense ", "okay sense ", "please "]) + s
    return s


def case_say(rng):
    now = BASE + rng.randint(0, 13 * 3600)            # 10 AM .. 11 PM
    task = rng.choice(TASKS)
    want_task = task.replace("my ", "your ")
    kind = rng.random()
    if kind < 0.3:                                    # relative
        n = rng.randint(1, 59)
        unit = rng.choice(["minutes", "minute", "mins"]) if n != 1 else "minute"
        n_said = str(n) if rng.random() < 0.7 or n > 12 else WORDS[n]
        when, due = f"in {n_said} {unit}", now + 60 * n
        if rng.random() < 0.2:
            h = rng.randint(1, 5)
            when, due = f"in {h} hours", now + 3600 * h
    else:                                             # a clock time with am/pm
        h12, mm = rng.randint(1, 12), rng.choice([0, 0, 0, 15, 30, 45, 5])
        pm = rng.random() < 0.5
        h24 = h12 % 12 + (12 if pm else 0)
        hs = str(h12) if rng.random() < 0.7 else WORDS[h12]
        clock = hs + (f":{mm:02d}" if mm else "")
        if mm and hs.isalpha():
            clock = str(h12) + f":{mm:02d}"
        suffix = rng.choice(["pm", "p.m.", "PM"]) if pm else rng.choice(["am", "a.m.", "AM"])
        when = f"at {clock} {suffix}"
        due = at(0, h24, mm)
        if due <= now + 30:
            due = at(1, h24, mm)
        if rng.random() < 0.2:
            when = "tomorrow " + when
            due = at(1, h24, mm) if at(0, h24, mm) > now + 30 else at(1, h24, mm)
    if rng.random() < 0.5:
        said = f"remind me to {task} {when}"
    else:
        said = f"remind me {when} to {task}"
    said = noisy(rng, said)
    r = parse(said, now)
    if r is None:
        return False, f"not a reminder: {said!r}"
    if r.task != want_task:
        return False, f"task {r.task!r} != {want_task!r} for {said!r}"
    if r.due != due:
        return False, f"time {time.ctime(r.due) if r.due else None} != {time.ctime(due)} for {said!r} at {time.ctime(now)}"
    return True, ""


def case_existing(rng):
    s = noisy(rng, rng.choice(EXISTING))
    if parse(s, BASE) is not None:
        return False, f"{s!r} taken as a reminder"
    r = Reminders(sqlite3.connect(":memory:"), clock=lambda: BASE)
    if r.handle(s) is not None:
        return False, f"{s!r} answered by reminders: {r.handle(s)!r}"
    return True, ""


def case_timeline(rng):
    now = BASE
    clock = [now]
    r = Reminders(sqlite3.connect(":memory:"), clock=lambda: clock[0])
    planned = []
    for _ in range(rng.randint(1, 4)):
        n = rng.randint(1, 120)
        daily = rng.random() < 0.2
        if daily:
            reply = r.handle(f"remind me every day at {rng.randint(1, 11)} pm to {rng.choice(TASKS)}")
        else:
            reply = r.handle(f"remind me in {n} minutes to {rng.choice(TASKS)}")
        if not reply or not reply.startswith("Okay"):
            return False, f"not set: {reply!r}"
    planned = {row["id"]: row["due"] for row in r.active()}
    rings = {}
    busy_until = 0.0
    may_since = None
    end = now + 2 * 86400
    while clock[0] < end:
        if r._next_due is not None and r._next_due - clock[0] > 30 and clock[0] >= busy_until:
            clock[0] = min(end, r._next_due - rng.uniform(1, 20))      # nothing due: skip ahead
            may_since = None
        clock[0] += rng.choice([0.5, 1.0, 1.0, 2.0])
        t = clock[0]
        if rng.random() < 0.01:
            busy_until = t + rng.uniform(1, 20)       # SENSE talking / a hazard
        can = t >= busy_until
        s = r.tick(t, can)
        if s:
            rid = r.last_rung[0]
            rings.setdefault(rid, []).append(t)
            if t < planned[rid] - 1e-6:
                return False, f"said early: {s} at {t - planned[rid]:.0f} s"
            if rng.random() < 0.5:
                if r.handle(rng.choice(["done", "okay", "got it", "thank you"])) is None:
                    return False, "done not understood"
        if not can:
            may_since = None
        elif may_since is None:
            may_since = t
        for row in r.active():
            last = row["last_ring"]
            due = row["due"] if last is None else max(row["due"], last + 300)
            if can and t - max(due, may_since or t) > 2.5 and row["rings"] < 3:
                return False, f"reminder {row['id']} late by {t - due:.0f} s"
    for rid, ts in rings.items():
        # a daily one rings up to 3 times per day
        per_day = {}
        for t in ts:
            per_day[int((t - BASE) // 86400)] = per_day.get(int((t - BASE) // 86400), 0) + 1
        if max(per_day.values()) > 3:
            return False, f"reminder {rid} said {max(per_day.values())} times in a day"
    return True, ""


KINDS = [("SAY", case_say, 60), ("EXISTING", case_existing, 25), ("TIMELINE", case_timeline, 15)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("n", nargs="?", type=int, default=10_000)
    ap.add_argument("--seed", type=int, default=2026)
    a = ap.parse_args()
    rng = random.Random(a.seed)
    counts, fails = {k: [0, 0] for k, _, _ in KINDS}, []
    import contextlib
    import io
    for _ in range(a.n):
        name, fn, _ = rng.choices(KINDS, [w for _, _, w in KINDS])[0]
        with contextlib.redirect_stdout(io.StringIO()):
            try:
                ok, info = fn(rng)
            except Exception as e:  # noqa: BLE001
                ok, info = False, f"EXCEPTION {e!r}"
        counts[name][0] += 1
        if not ok:
            counts[name][1] += 1
            fails.append(f"{name}: {info}")
    for k, (n, f) in counts.items():
        print(f"  {k:9} {n:6,} cases {f:5} failed")
    for f in fails[:15]:
        print("  FAIL", f)
    print(f"RESULT: {'PASS' if not fails else 'FAIL'} ({a.n:,} cases)")
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
