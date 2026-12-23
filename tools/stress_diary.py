"""
tools/stress_diary.py - 10,000 random cases for the daily memory diary (diary/).

    python tools/stress_diary.py            # 10,000 cases
    python tools/stress_diary.py 2000 --seed 3

  ASK       2,500  "tell me about my day" / "did I take my medicine?" / "how much did I spend?" /
                   "note that ..." / "every night at 9" in many wordings (English, Hinglish,
                   Hindi, Whisper capitals and punctuation, "yesterday" / "kal"): the right
                   answer kind, the right day, the note text kept exactly.
  EXISTING  2,000  a sentence for SENSE's other commands (where is, what changed, who was here,
                   remind me, pay 100 rupees, how much is this note...) must NOT be taken.
  DAY       4,000  a random day (reminders done / unanswered / missed while off, known faces,
                   strangers, every payment kind, phone payments with and without the bank
                   message, SOS, notes) plus noise on the days before and after: every entry said
                   exactly once and in time order, nothing from another day, the total right,
                   "tell me more" reaching the end, the medicine answer true, never "took" for a
                   reminder without an answer, and the whole reply translating to Hindi.
  NIGHTLY   1,500  a random nightly time, SENSE busy or in quiet mode at random moments, the
                   user maybe asking just before: said at most once, never early, never in quiet
                   mode, within 20 s of the first moment it may speak, skipped if asked in the hour.
"""
import argparse
import os
import random
import sqlite3
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import multilingual_tts as M  # noqa: E402
from diary import Diary  # noqa: E402
from diary import manager as DM  # noqa: E402
from diary import words as W  # noqa: E402
from guardian import store as gstore  # noqa: E402
from reminders import Reminders  # noqa: E402
from sos import store as sos_store  # noqa: E402
from upi import store as upi_store  # noqa: E402
from upi.confirm import Confirmation  # noqa: E402

DAY0 = (2026, 12, 21)


def at(h, m=0, s=0, day=0):
    return time.mktime((DAY0[0], DAY0[1], DAY0[2] + day, h, m, s, 0, 0, -1))


def noisy(rng, s):
    if rng.random() < 0.3:
        s = s[:1].upper() + s[1:]
    if rng.random() < 0.3:
        s += rng.choice([".", "?", "!", "", " please"]) if not s.endswith("please") else ""
    if rng.random() < 0.12:
        s = rng.choice(["sense ", "okay sense, ", "hey sense "]) + s
    return s


SUMMARY_EN = ["tell me about my day", "tell me about today", "how was my day", "how was today", "how is my day going",
              "how did my day go", "what did i do today", "what have i done today", "what did i do",
              "summarise my day", "summarize my day", "summary of my day", "recap my day", "recap of today",
              "read my diary", "open my diary", "read me my diary", "what's in my diary", "my diary",
              "daily summary", "today's summary", "end of day summary", "what happened today",
              "what all happened today", "tell me how my day was", "review my day", "go through my day",
              "diary", "what's in today's diary", "describe my day", "read today's diary"]
SUMMARY_Y = ["tell me about yesterday", "how was yesterday", "what did i do yesterday", "what happened yesterday",
             "read yesterday's diary", "summary of yesterday", "recap of yesterday", "my diary for yesterday",
             "kal kya hua", "kal kya kya hua", "kal kya hua tha", "kal ka din kaisa tha", "kal ki diary sunao",
             "कल क्या हुआ था", "कल का दिन कैसा था"]
SUMMARY_HI = ["aaj kya kya hua", "aaj kya hua", "mera din kaisa raha", "aaj ka din kaisa tha", "aaj maine kya kiya",
              "din ka haal batao", "aaj ka hisaab sunao", "meri diary sunao", "meri diary", "aaj ki diary padho",
              "आज क्या क्या हुआ", "आज क्या हुआ", "मेरा दिन कैसा रहा", "मेरी डायरी सुनाओ", "आज मैंने क्या किया"]
MED_Q = ["did i take my medicine", "did i take my medicine today", "have i taken my medicine",
         "did i take my tablets", "have i had my medicine today", "did i take my bp tablet", "did i take my pills",
         "is my medicine taken", "medicine taken today", "did i have my morning medicine", "have i taken my insulin",
         "kya maine dawai li", "kya maine aaj dawai li", "maine dawai le li kya", "dawai li kya", "goli kha li kya",
         "क्या मैंने दवाई ली", "मैंने आज दवाई ली क्या", "दवाई ली क्या"]
MED_Q_Y = ["did i take my medicine yesterday", "kya maine kal dawai li"]
SPEND_Q = ["how much did i spend today", "how much did i spend", "how much have i spent today", "how much did i pay today",
           "how much money did i spend today", "what payments did i make today", "my payments today",
           "who did i pay today", "how much i spent today", "what did i spend money on", "today's expenses",
           "aaj kitne paise diye", "aaj kitne paise kharch kiye", "aaj maine kitne paise diye", "kitna kharch hua",
           "आज कितने पैसे खर्च हुए", "कितना खर्च हुआ"]
SPEND_Q_Y = ["how much did i spend yesterday", "what payments did i make yesterday", "kal kitne paise diye"]
NOTE_FORMS = ["note that {t}", "make a note that {t}", "add to my diary that {t}", "add to my diary: {t}",
              "write in my diary that {t}", "put in my diary {t}", "diary note: {t}", "dear diary {t}",
              "note down {t}", "write down {t}", "add {t} to my diary", "write {t} in my diary",
              "diary mein likho {t}", "diary mein likho ki {t}", "{t} diary mein likh lo", "likh lo ki {t}",
              "डायरी में लिखो {t}", "take a note that {t}"]
NOTE_TEXTS = ["i paid the milkman 60 rupees", "riya called from pune", "the plumber fixed the tap", "i went for a walk",
              "doctor said my sugar is fine", "i gave 500 rupees to the maid", "bought vegetables for 120 rupees",
              "my knee hurt in the morning", "maine doodhwale ko 60 rupaye diye", "aaj mandir gaye", "gas cylinder aaya",
              "दूधवाले को 60 रुपये दिए", "the electrician will come tomorrow", "i slept well"]
NIGHT_ON = ["tell me about my day every night", "tell me about my day every night at {h}",
            "read my diary every night at {h} pm", "every night at {h} tell me about my day",
            "turn on the nightly diary", "read my diary at night", "say my day summary every evening at {h}",
            "roz raat {h} baje diary sunana", "har raat diary sunao"]
NIGHT_OFF = ["stop the nightly diary", "turn off the nightly diary", "stop reading my diary at night",
             "don't tell me about my day at night", "no more diary every night", "raat ko diary mat sunao",
             "disable the nightly summary"]
EXISTING = ["where is my phone", "what do you see", "help me", "take me to the kitchen", "this is my bottle",
            "what changed", "what happened", "what changed today", "who was here today", "who was here", "read this",
            "stop looking", "find my keys", "hindi mode", "speak slower", "be quiet", "where am i",
            "this room is the kitchen", "forget my bottle", "what is in front of me", "how many chairs", "next",
            "repeat", "where is the door", "what did you see", "when did you last see my keys",
            "rename my bottle to my medicine", "mera phone kahan hai", "mujhe kitchen le chalo", "madad karo",
            "what color is it", "okay", "done", "remind me to take my medicine at 9 pm", "what are my reminders",
            "remind me every night at 9 to read", "cancel the medicine reminder", "snooze", "scan the qr code",
            "who am i paying", "pay 100 rupees", "did my payment go through", "how much is this note",
            "yeh kitne ka note hai", "what medicine is this", "when does this expire", "is the gas on",
            "where is my medicine", "find my medicine", "what did i do with my keys", "where did i leave my keys",
            "this is my diary", "where is my diary", "find my diary", "tell me more", "more", "continue",
            "what time is it", "how many people are here", "kaun aaya tha", "aaj kaun aaya tha", "spell it",
            "send it to my phone", "who is here", "anything moved", "what moved since this morning",
            "describe the room", "describe the room in detail", "what's around me", "remind me to note the meter",
            "where was my bottle before", "I keep forgetting my keys", "talk more", "normal mode"]


def kind_of(reply):
    if reply is None:
        return None
    if reply.startswith(("Here is", "I have nothing in your diary")):
        return "summary"
    if reply.startswith(("Yes.", "Not yet.", "I have no record")):
        return "medicine"
    if reply.startswith(("Altogether", "I have no payments")) or (reply.startswith("At ") and "paid" in reply):
        return "spend"
    if reply.startswith(("Okay, I wrote it", "Okay, I didn't")):
        return "note"
    if reply.startswith(("Okay. Every night", "I can read your diary")):
        return "night_on"
    if reply.startswith("Okay, I won't read"):
        return "night_off"
    return "other"


def new_db():
    conn = sqlite3.connect(":memory:")
    upi_store.migrate(conn)
    sos_store.migrate(conn)
    gstore.migrate(conn)
    conn.execute("CREATE TABLE face_profiles (id INTEGER PRIMARY KEY, name TEXT, embedding BLOB, created_at REAL)")
    conn.execute("CREATE TABLE events (id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, name TEXT, event TEXT, zone TEXT, "
                 "world_angle REAL, session_id TEXT, dist_feet REAL, detail TEXT)")
    return conn


# ------------------------------------------------------------------ ASK
def case_ask(rng, conn):
    d = Diary(conn)
    now = at(rng.randint(8, 22), rng.randint(0, 59))
    r = rng.random()
    if r < 0.28:
        if rng.random() < 0.25:
            text, want, off = rng.choice(SUMMARY_Y), "summary", -1
        else:
            text, want, off = rng.choice(SUMMARY_EN + SUMMARY_HI), "summary", 0
    elif r < 0.44:
        if rng.random() < 0.15:
            text, want, off = rng.choice(MED_Q_Y), "medicine", -1
        else:
            text, want, off = rng.choice(MED_Q), "medicine", 0
    elif r < 0.6:
        if rng.random() < 0.15:
            text, want, off = rng.choice(SPEND_Q_Y), "spend", -1
        else:
            text, want, off = rng.choice(SPEND_Q), "spend", 0
    elif r < 0.85:
        note = rng.choice(NOTE_TEXTS)
        text, want, off = rng.choice(NOTE_FORMS).format(t=note), "note", 0
    elif r < 0.95:
        h = rng.randint(6, 11)
        tmpl = rng.choice(NIGHT_ON)
        text, want, off = tmpl.format(h=h), "night_on", 0
    else:
        text, want, off = rng.choice(NIGHT_OFF), "night_off", 0
    said = noisy(rng, text) if want != "note" else text if rng.random() < 0.5 else text[:1].upper() + text[1:] + "."
    reply = d.handle(said, now)
    got = kind_of(reply)
    if got != want:
        return f"ASK '{said}': wanted {want}, got {got}: {reply!r}"
    if want == "summary" and off == -1 and not (reply.startswith("Here is yesterday") or "for yesterday" in reply):
        return f"ASK '{said}': not yesterday: {reply!r}"
    if want == "summary" and off == 0 and "yesterday" in reply:
        return f"ASK '{said}': said yesterday: {reply!r}"
    if want in ("medicine", "spend") and off == -1 and "yesterday" not in reply:
        return f"ASK '{said}': not yesterday: {reply!r}"
    if want == "note":
        rows = conn.execute("SELECT text FROM diary_notes").fetchall()
        expect = note.strip()
        if len(rows) != 1 or rows[0][0] != expect:
            return f"ASK '{said}': note stored {rows!r}, wanted {expect!r}"
    if want == "night_on":
        on, v = d.nightly()
        hm = None
        if "{h}" in tmpl:
            hm = (h % 12 + 12) * 60
        if not on or (hm is not None and v != hm) or (hm is None and v != 21 * 60):
            return f"ASK '{said}': nightly {on, v}, wanted {hm or 21 * 60}"
    if want == "night_off" and d.nightly()[0]:
        return f"ASK '{said}': still on"
    if reply and M.translate(reply, "hindi") is None and want != "note":
        return f"ASK '{said}': no Hindi for {reply!r}"
    return None


# ------------------------------------------------------------------ EXISTING
def case_existing(rng, conn):
    d = Diary(conn)
    now = at(rng.randint(8, 22), rng.randint(0, 59))
    said = noisy(rng, rng.choice(EXISTING))
    reply = d.handle(said, now)
    if reply is not None:
        return f"EXISTING '{said}' was taken: {reply!r}"
    # the reminder words still go to reminders, not lost to the diary
    return None


# ------------------------------------------------------------------ DAY
TASKS = ["take my medicine", "take my bp tablet", "call mom", "drink water", "lock the door", "feed the cat",
         "water the plants", "take my insulin", "eat lunch", "check the oven", "dawai lena", "go for a walk"]
PEOPLE = ["Riya", "Amit", "Mom", "Papa", "Priya", "Dr Mehta"]
SHOPS = ["Sharma Stores", "Gupta Medical", None, "sharma.stores@okaxis", "Raju Kirana", "Amazon"]


def reminder_day(rng, conn, rem, day, expect):
    for task in rng.sample(TASKS, rng.randint(0, 4)):
        h, mm = rng.randint(7, 21), rng.choice([0, 0, 15, 30, 45])
        due = at(h, mm, day=day)
        outcome = rng.choice(["done", "done", "no_answer", "missed"])
        rid = rem._add(task, due, rng.choice(["none", "daily"]), due - 7200)
        row = rem._by_id(rid)
        if outcome == "done":
            rem._set(rid, rings=1, last_ring=due)
            rem.last_rung = (rid, due)
            ack = due + rng.randint(5, 500)
            rem.handle("done", ack)
            expect.append(("done", ack, task, day))
        elif outcome == "no_answer":
            rem._set(rid, rings=3, last_ring=due + 600)
            rem.tick(due + 905)
            expect.append(("no_answer", due, task, day))
        else:
            rem.startup(due + rng.randint(60, 3 * 3600))
            expect.append(("missed", due, task, day))
        conn.execute("UPDATE reminders SET state = 'cancelled' WHERE id = ?", (row["id"],))


def build_day(rng, conn):
    rem = Reminders(conn)
    d = Diary(conn)
    expect = []                  # (kind, ts, key, day)
    for p in PEOPLE:
        conn.execute("INSERT INTO face_profiles (name, embedding, created_at) VALUES (?, x'00', ?)", (p, at(0, day=-5)))
    for day in (-1, 0, 1):
        reminder_day(rng, conn, rem, day, expect)
        for p in rng.sample(PEOPLE, rng.randint(0, 3)):
            times = sorted(at(rng.randint(7, 21), rng.randint(0, 59), day=day) for _ in range(rng.randint(1, 6)))
            for t in times:
                conn.execute("INSERT INTO events (ts, name, event) VALUES (?, ?, ?)",
                             (t, p.lower(), rng.choice(["APPEARED", "RETURNED"])))
            visits, last = [times[0]], times[0]
            for t in times[1:]:
                if t - last > 45 * 60:
                    visits.append(t)
                last = t
            if len(visits) > 3:
                expect.append(("regular", visits[0], p, day))
            else:
                expect.extend(("visit", t, p, day) for t in visits)
        conn.execute("INSERT INTO events (ts, name, event) VALUES (?, 'chair', 'APPEARED')", (at(12, day=day),))
        strangers = sorted(at(rng.randint(7, 21), rng.randint(0, 59), day=day) for _ in range(rng.randint(0, 3)))
        groups = []
        for t in strangers:
            conn.execute("INSERT INTO unknown_people (first_seen, last_seen, status) VALUES (?, ?, 'PENDING')", (t, t))
            if groups and t - groups[-1][0] <= 3600:
                groups[-1][1] += 1
            else:
                groups.append([t, 1])
        expect.extend(("stranger", t, n, day) for t, n in groups)
        paid_times = []
        for _ in range(rng.randint(0, 4)):
            kind = rng.choice(["paid", "paid", "paid", "received", "refund", "failed", "request"])
            amt = rng.choice(["250.00", "60.00", "1250.00", "99.50", "1.00", "2000.00", "15.00"])
            shop = rng.choice(SHOPS)
            t = at(rng.randint(7, 21), rng.randint(0, 59), rng.randint(0, 59), day=day)
            conn.execute("INSERT INTO upi_confirmations (received, kind, amount, party) VALUES (?, ?, ?, ?)",
                         (t, kind, amt, shop))
            expect.append((kind, t, (amt, shop), day))
            if kind == "paid":
                paid_times.append(t)
        for _ in range(rng.randint(0, 2)):
            t = at(rng.randint(7, 21), rng.randint(0, 59), day=day)
            amt = rng.choice(["250.00", "40.00", None])
            conn.execute("INSERT INTO upi_handoffs (created, uri, name, vpa, amount, state, opened_at) "
                         "VALUES (?, 'upi://pay', 'Kirana', 'kirana@ybl', ?, 'opened', ?)", (t - 30, amt, t))
            if not any(0 <= p - t <= 20 * 60 for p in paid_times):
                expect.append(("opened", t, amt, day))
        if rng.random() < 0.2:
            t = at(rng.randint(7, 21), rng.randint(0, 59), day=day)
            src = rng.choice(["voice", "dashboard"])
            conn.execute("INSERT INTO sos_alerts (created_at, source, delivery_status) VALUES (?, ?, ?)",
                         (t, src, rng.choice(["SENT", "FAILED", "PENDING", "NOT_CONFIGURED", "PARTIAL"])))
            expect.append(("sos", t, src, day))
        for _ in range(rng.randint(0, 3)):
            t = at(rng.randint(7, 21), rng.randint(0, 59), day=day)
            text = rng.choice(NOTE_TEXTS)
            if rng.random() < 0.3:
                d.add_note(text, t, "guardian")
            else:
                conn.execute("INSERT INTO diary_notes (ts, text, source) VALUES (?, ?, 'voice')", (t, text))
            expect.append(("note", t, text, day))
    conn.commit()
    return d, expect


def case_day(rng, conn):
    d, expect = build_day(rng, conn)
    now = at(23, 30)
    off = -1 if rng.random() < 0.2 else 0
    want = sorted((e for e in expect if e[3] == off), key=lambda e: e[1])
    rep = d.report(now, off)
    es = rep["entries"]
    if len(es) != len(want):
        return f"DAY: {len(es)} entries, wanted {len(want)}: {[e['kind'] for e in es]} vs {[w[0] for w in want]}"
    start, end = d.bounds(now, off)
    for e, w in zip(sorted(es, key=lambda e: e["ts"]), want):
        if not start <= e["ts"] < end:
            return f"DAY: entry from another day: {e}"
    if sorted((e["kind"], round(e["ts"])) for e in es) != sorted((w[0], round(w[1])) for w in want):
        return f"DAY: wrong entries {sorted((e['kind'], e['ts']) for e in es)} vs {sorted((w[0], w[1]) for w in want)}"
    if [e["ts"] for e in es] != sorted(e["ts"] for e in es):
        return "DAY: not in time order"
    lines = rep["lines"]
    for e, line in zip(es, lines):
        if e["kind"] in ("no_answer", "missed") and " you took" in line:
            return f"DAY: '{line}' for an unanswered reminder"
    total = sum(float(w[2][0]) for w in want if w[0] == "paid") + \
        sum(W.note_spend(w[2]) or 0 for w in want if w[0] == "note")
    if abs(rep["spent"] - round(total, 2)) > 0.001:
        return f"DAY: spent {rep['spent']}, wanted {total}"
    # read it all: first answer + "tell me more" until done
    first = d.say_day(now, off)
    heard = first
    for _ in range(20):
        if not d.pending:
            break
        heard += " " + d.handle("tell me more", now + 5)
    for line in lines:
        if heard.count(line) < 1:
            return f"DAY: never said '{line}'"
    if d.pending:
        return "DAY: 'tell me more' never reached the end"
    if es and M.translate(first, "hindi") is None:
        return f"DAY: no Hindi for {first!r}"
    # medicine answer
    taken = any(w[0] == "done" and W.is_medicine(w[2]) for w in want) or any(
        w[0] == "note" and W.is_medicine(w[2]) and DM._TAKEN.search(w[2]) for w in want)
    med = d.medicine(now, off)
    if taken != med.startswith("Yes."):
        return f"DAY: medicine answer {med!r} (taken={taken})"
    return None


# ------------------------------------------------------------------ NIGHTLY
def case_nightly(rng, conn):
    d = Diary(conn)
    d.add_note("the plumber came", at(10))
    v = rng.randint(17 * 60, 23 * 60 + 59)
    d.set_nightly(True, v)
    due = at(v // 60, v % 60)
    asked = None
    if rng.random() < 0.25:
        asked = due - rng.randint(60, 2 * 3600)
        d.handle("tell me about my day", asked)
    busy = set()
    if rng.random() < 0.5:
        b0 = due + rng.randint(-600, 1200)
        for k in range(rng.randint(1, 60)):
            busy.add(int((b0 - due) // 5) + k)
    quiet_until = due + rng.randint(0, 3600) if rng.random() < 0.15 else None
    said, first_ok = [], None
    t = due - rng.randint(60, 3600)
    end = min(due + 4 * 3600, at(23, 59, 59))
    while t < end:
        step = int((t - due) // 5)
        can = step not in busy
        quiet = quiet_until is not None and t < quiet_until
        if can and not quiet and t >= due and first_ok is None:
            first_ok = t
        out = d.tick(t, can_speak=can, quiet=quiet)
        if out:
            said.append(t)
            if can is False or quiet:
                return "NIGHTLY: spoke while busy or quiet"
        t += 5
    skip = asked is not None and (first_ok is not None and first_ok - asked <= DM.NIGHT_SKIP_IF_ASKED_S)
    late = first_ok is not None and first_ok - due > DM.NIGHT_LATE_S
    if len(said) > 1:
        return f"NIGHTLY: said {len(said)} times"
    if said and said[0] < due:
        return "NIGHTLY: said early"
    if skip or late or first_ok is None:
        if said and skip:
            return f"NIGHTLY: said although asked {(said[0] - asked) / 60:.0f} min before"
        return None
    if not said:
        return f"NIGHTLY: never said (first chance {first_ok - due:.0f} s after)"
    if said[0] - first_ok > DM.CHECK_EVERY_S + 5:
        return (f"NIGHTLY: said {said[0] - first_ok:.0f} s after the first chance (due {v // 60}:{v % 60:02d}, "
                f"asked {None if asked is None else round((due - asked) / 60)} min before, "
                f"quiet until {None if quiet_until is None else round((quiet_until - due) / 60)} min, busy {len(busy)})")
    return None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("n", nargs="?", type=int, default=10000)
    ap.add_argument("--seed", type=int, default=21)
    args = ap.parse_args(argv)
    rng = random.Random(args.seed)
    plan = [("ask", case_ask, 0.25), ("existing", case_existing, 0.20), ("day", case_day, 0.40),
            ("nightly", case_nightly, 0.15)]
    counts, fails = {}, []
    import contextlib
    import io
    for i in range(args.n):
        x = (i + 0.5) / args.n
        acc = 0
        for name, fn, share in plan:
            acc += share
            if x <= acc:
                break
        conn = new_db()
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                err = fn(rng, conn)
        except Exception as e:  # noqa: BLE001
            import traceback
            err = f"{name}: crashed {e!r}\n{traceback.format_exc()}"
        finally:
            conn.close()
        counts[name] = counts.get(name, 0) + 1
        if err:
            fails.append(err)
    for name, *_ in plan:
        print(f"  {name:<9} {counts.get(name, 0):>6} cases")
    for f in fails[:25]:
        print("  FAIL", f)
    print(f"RESULT: {'PASS' if not fails else 'FAIL'} ({args.n - len(fails):,} of {args.n:,} cases passed)")
    return 0 if not fails else 1


if __name__ == "__main__":
    raise SystemExit(main())
