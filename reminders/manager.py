"""Routine reminders: "remind me to take my medicine at 9 pm".

Spoken by SENSE at the time, in the main loop (no thread). Rules:
  * a reminder never talks over a safety warning, over SENSE speaking, or into
    the open microphone: it waits (it is never dropped, unlike other news);
  * "Reminder: take your medicine." is said again after 5 minutes, at most
    twice more, until you say "done" / "got it" / "okay";
  * "snooze" / "later" / "remind me again in 10 minutes" moves it;
  * every day ("every day at 8 am", "roz subah 8 baje") comes back the next day;
  * reminders live in sense_memory.db (table `reminders`) and survive restarts.
    At start, one missed in the last 2 hours is said ("You missed a reminder
    at 9 PM: ..."); older one-time ones are only marked missed.
  * cancelling keeps the row (state "cancelled"): nothing is deleted.
"""

import re
import time

from . import parse as P

RING_AGAIN_S = 300.0        # say it again after 5 minutes without "done"
MAX_RINGS = 3
ACK_WINDOW_S = 600.0        # "done" counts for 10 minutes after a reminder was said
MISSED_SAY_S = 7200.0       # at start, say reminders missed in the last 2 hours
SNOOZE_S = 600.0

ACK = re.compile(r"^(?:ok|okay|हो गया|हो गई|ठीक है|हाँ|हां|ले ली|कर लिया|ok done|okay done|done|i'?m done|i am done|got it|thanks|thank you|"
                 r"thank you sense|yes|i did it|i have done it|did it|taken|i took it|i've taken it|"
                 r"i have taken it|ho gaya|ho gayi|theek hai|thik hai|haan|accha|achha|le li|kar liya|"
                 r"stop reminder|stop the reminder|stop reminding me|dismiss|dismiss it|dismiss reminder|"
                 r"dismiss the reminder|dismiss this reminder|turn off reminder|turn off the reminder|"
                 r"reminder done|mark (?:it |the reminder )?(?:as )?done|band karo|hata do)$")
SNOOZE = re.compile(r"^(?:snooze|snooze it|snooze reminder|snooze the reminder|snooze this reminder|later|not now|"
                    r"remind me later|remind me again(?: later)?|baad mein|baad me|"
                    r"बाद में|baad mein yaad dilana)$")
SNOOZE_IN = re.compile(r"^(?:snooze|snooze it|snooze (?:the |this )?reminder|remind me again|remind me)"
                       r"\s+(?:in|after|for)\s+(.+)$")
LIST = re.compile(r"\b(?:(?:what|which|where|when) (?:are|is) (?:my|the) reminders?|what time is my reminder|my reminder|list (?:my |all )?reminders|my reminders|"
                  r"(?:do i have )?any reminders|show (?:my )?reminders|reminders|what reminders(?: do i have)?|"
                  r"mere reminders?)\b")
CANCEL = re.compile(r"^(?:please\s+)?(?:cancel|delete|remove|stop|clear|forget)\s+(?:the |my |all |all my |all the )?"
                    r"(?:(.+?)\s+)?reminders?(?:\s+(?:for|about|to)\s+(.+))?$")
CANCEL_ALL = re.compile(r"\ball (?:my |the )?reminders\b|\breminders all\b")

_SCHEMA = """CREATE TABLE IF NOT EXISTS reminders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task TEXT NOT NULL,
    due REAL NOT NULL,
    repeat TEXT NOT NULL DEFAULT 'none',
    state TEXT NOT NULL DEFAULT 'active',      -- active | done | cancelled | missed
    rings INTEGER NOT NULL DEFAULT 0,
    last_ring REAL,
    created REAL NOT NULL,
    source TEXT NOT NULL DEFAULT 'voice',      -- voice | guardian (dashboard)
    announced INTEGER NOT NULL DEFAULT 1       -- 0: a guardian's new reminder SENSE has not mentioned yet
)"""
# One row per outcome, so the daily diary can say "at 9 AM you took your medicine" even for an
# every-day reminder (its own row moves on to tomorrow and keeps no record of today).
_LOG_SCHEMA = """CREATE TABLE IF NOT EXISTS reminder_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    reminder_id INTEGER,
    task TEXT NOT NULL,
    due REAL NOT NULL,             -- when it was due (the time the diary says)
    at REAL NOT NULL,              -- when this happened
    outcome TEXT NOT NULL          -- done | no_answer (rung 3 times) | missed (SENSE was off) | snoozed
)"""
_COLUMNS = {"source": "TEXT NOT NULL DEFAULT 'voice'", "announced": "INTEGER NOT NULL DEFAULT 1"}
ASK_TASK_S = 60.0            # "What should I remind you about?" waits this long for the answer
NEVER_MIND = re.compile(r"^(?:no|nothing|never ?mind|cancel|stop|forget it|leave it|kuch nahi|kuchh nahi|rehne do|"
                        r"कुछ नहीं|रहने दो)$")
CHECK_EVERY_S = 5.0          # look for reminders added from the dashboard this often


def _clean(text):
    t = P.romanise(text or "").lower().replace("’", "'")
    t = re.sub(r"[^a-z0-9':. \u0900-\u097f]+", " ", t)
    t = re.sub(r"\s+", " ", t).strip(" .")
    t = re.sub(r"^(?:sense|hey sense|ok sense|okay sense)\s+", "", t)
    return t


def migrate(conn):
    """Create the table, and add columns a copy from an earlier version lacks (additive)."""
    conn.execute(_SCHEMA)
    conn.execute(_LOG_SCHEMA)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_reminder_log_at ON reminder_log(at)")
    have = {r[1] for r in conn.execute("PRAGMA table_info(reminders)")}
    for col, decl in _COLUMNS.items():
        if col not in have:
            conn.execute(f"ALTER TABLE reminders ADD COLUMN {col} {decl}")
    conn.commit()


def _is_list(t):
    """'what are my reminders' / 'mere reminder' (not 'remind me ... ')."""
    return bool(LIST.search(t)) and not re.search(r"\bremind me\b|\byaad dila|\bset (?:a |an )?reminder\b", t)


class Reminders:
    def __init__(self, conn, clock=time.time, localtime=time.localtime, mktime=time.mktime):
        self.conn = conn
        self.clock = clock
        self.localtime, self.mktime = localtime, mktime
        migrate(self.conn)
        self._checked_at = -1e9
        self.asking = None           # task waiting for "when?"
        self.asking_task = None      # time "What should I remind you about?" was asked
        self.last_rung = None        # (id, time) of the reminder said last
        self._next_due = None        # cache: earliest due among active rows

    # ------------------------------------------------------------ storage
    def _rows(self, where="state = 'active'", args=()):
        cur = self.conn.execute(f"SELECT id, task, due, repeat, rings, last_ring FROM reminders "
                                f"WHERE {where} ORDER BY due", args)
        return [dict(zip(("id", "task", "due", "repeat", "rings", "last_ring"), r)) for r in cur.fetchall()]

    def active(self):
        return self._rows()

    def _add(self, task, due, repeat, now, source="voice"):
        cur = self.conn.execute("INSERT INTO reminders (task, due, repeat, created, source, announced) "
                                "VALUES (?, ?, ?, ?, ?, ?)",
                                (task, float(due), repeat, float(now), source, 0 if source == "guardian" else 1))
        self.conn.commit()
        self._next_due = None
        return cur.lastrowid

    def _set(self, rid, **cols):
        sets = ", ".join(f"{k} = ?" for k in cols)
        self.conn.execute(f"UPDATE reminders SET {sets} WHERE id = ?", (*cols.values(), rid))
        self.conn.commit()
        self._next_due = None

    def _log(self, row, now, outcome):
        """Write what happened to a reminder (for the diary). Never stops a reminder working."""
        try:
            self.conn.execute("INSERT INTO reminder_log (reminder_id, task, due, at, outcome) VALUES (?, ?, ?, ?, ?)",
                              (row["id"], row["task"], float(row["due"]), float(now), outcome))
            self.conn.commit()
        except Exception as e:  # noqa: BLE001
            print(f"⏰ Reminder log: {e!r}")

    def _finish(self, row, now, state="done"):
        """One-time: done/missed. Every day: the same time tomorrow (or the next one after now)."""
        if row["repeat"] == "daily" and state != "cancelled":
            nxt = row["due"]
            while nxt <= now + 30:
                nxt += 86400
            self._set(row["id"], due=nxt, rings=0, last_ring=None)
        else:
            self._set(row["id"], state=state)

    # ------------------------------------------------------------ voice
    def handle(self, text, now=None, requests_only=False):
        """The reply for a reminder sentence, or None (not about reminders).
        requests_only: only 'remind me ...' (used before the Hindi/Hinglish rewrite,
        so a romanised 'roz 8 baje dawai ki yaad dilana' is read as said)."""
        now = self.clock() if now is None else now
        t = _clean(text)
        if not t:
            return None
        if self.asking_task is not None:
            reply = self._answer_task(t, now)
            if reply is not None:
                return reply
        if requests_only:             # requests, lists and cancels (never "done" / "okay")
            if self.asking is None and (P.is_reminder_request(t) or _is_list(t)
                                        or (CANCEL.match(t) and re.search(r"\breminders?\b", t))):
                return self.handle(text, now)
            return None
        ringing = self.last_rung is not None and now - self.last_rung[1] <= ACK_WINDOW_S
        if ringing and ACK.match(t):
            row = self._by_id(self.last_rung[0])
            self.last_rung = None
            if row is not None and row["rings"] > 0:
                self._log(row, now, "done")
                self._finish(row, now)
                return "Okay." + (f" I'll remind you again tomorrow {P.clock_words(row['due'], self.localtime)}."
                                  if row["repeat"] == "daily" else "")
            return "Okay."
        if ringing and (SNOOZE.match(t) or SNOOZE_IN.match(t)):
            row = self._by_id(self.last_rung[0])
            self.last_rung = None
            if row is None:
                return None
            delay = SNOOZE_S
            m = SNOOZE_IN.match(t)
            if m:
                due, _, _ = P.parse_when("in " + m.group(1), now, self.localtime, self.mktime)
                if due:
                    delay = max(60.0, due - now)
            self._log(row, now, "snoozed")
            if row["repeat"] == "daily":       # a snoozed daily one: a one-time copy, the daily stays
                self._finish(row, now)
                self._add(row["task"], now + delay, "none", now)
            else:
                self._set(row["id"], due=now + delay, rings=0, last_ring=None)
            return f"Okay, I'll remind you {P.say_time(now + delay, now, self.localtime)}."
        if self.asking is not None:
            due, repeat, _ = P.parse_when(t, now, self.localtime, self.mktime)
            task, self.asking = self.asking, None
            if due is not None:
                return self._confirm(task, due, repeat, now)
            if P.is_reminder_request(t):
                pass                            # a new request: handled below
            else:
                return None                     # not a time: the sentence goes on as usual
        if CANCEL.match(t) and re.search(r"\breminders?\b", t):
            return self._cancel(t, now)
        if _is_list(t):
            return self._list(now)
        req = P.parse(t, now, self.localtime, self.mktime)
        if req is None:
            return None
        if not req.task:
            self.asking_task = now
            return "What should I remind you about? Say for example: remind me to take my medicine at 9 PM."
        if req.due is None:
            self.asking = req.task
            return f"When should I remind you to {req.task}? Say for example: at 9 PM, or in 10 minutes."
        return self._confirm(req.task, req.due, req.repeat, now)

    def _answer_task(self, t, now):
        """The answer to "What should I remind you about?": 'my medicine', 'take my
        medicine at 9 pm', 'call mom'. Field test (17 Dec): the answer went on to the
        question code and 'my medicine' became 'where is my medicine'. Returns None
        when the question has timed out or a new reminder request was said instead."""
        asked, self.asking_task = self.asking_task, None
        if now - asked > ASK_TASK_S or P.is_reminder_request(t) or _is_list(t):
            return None
        if NEVER_MIND.match(t):
            return "Okay, no reminder."
        req = P.parse("remind me to " + t, now, self.localtime, self.mktime)
        if req is None or not req.task:
            self.asking_task = now
            return "Sorry, what should I remind you about? Say for example: take my medicine at 9 PM."
        task = req.task
        if re.match(r"(?:your|the|a|an)\b", task) and re.search(r"\b(?:medicines?|pills?|tablets?|dawai|dawa)\b", task):
            task = "take " + task              # 'your medicine' -> 'take your medicine'
        if req.due is None:
            self.asking = task
            return f"When should I remind you to {task}? Say for example: at 9 PM, or in 10 minutes."
        return self._confirm(task, req.due, req.repeat, now)

    def _confirm(self, task, due, repeat, now):
        self._add(task, due, repeat, now)
        when = P.say_time(due, now, self.localtime)
        if repeat == "daily":
            return f"Okay. Every day at {P.clock_words(due, self.localtime)}, I'll remind you to {task}."
        return f"Okay. I'll remind you to {task} {when}."

    def _by_id(self, rid):
        rows = self._rows("id = ?", (rid,))
        return rows[0] if rows else None

    def _list(self, now):
        rows = self.active()
        if not rows:
            return "You have no reminders."
        parts = []
        for r in rows[:5]:
            when = (f"every day at {P.clock_words(r['due'], self.localtime)}" if r["repeat"] == "daily"
                    else P.say_time(r["due"], now, self.localtime))
            parts.append(f"{r['task']}, {when}")
        more = f" And {len(rows) - 5} more." if len(rows) > 5 else ""
        n = len(rows)
        return f"You have {n} reminder{'s' if n != 1 else ''}: " + "; ".join(parts) + "." + more

    def _cancel(self, t, now):
        rows = self.active()
        if not rows:
            return "You have no reminders."
        if CANCEL_ALL.search(t):
            for r in rows:
                self._set(r["id"], state="cancelled")
            return f"Okay, I cancelled all {len(rows)} reminders." if len(rows) > 1 else "Okay, I cancelled your reminder."
        m = CANCEL.match(t)
        words = " ".join(g for g in m.groups() if g) if m else ""
        words = set(P.you(words).split()) - {"the", "my", "your", "a", "to", "reminder", "reminders", "for", "about"}
        if not words:
            if len(rows) == 1:
                self._set(rows[0]["id"], state="cancelled")
                return f"Okay, I cancelled the reminder to {rows[0]['task']}."
            return "Which reminder? Say for example: cancel the " + rows[0]["task"].split()[-1] + " reminder."
        scored = sorted(((len(words & set(r["task"].split())), r) for r in rows), key=lambda x: -x[0])
        if scored[0][0] == 0:
            return "I couldn't find that reminder. Say: what are my reminders."
        if len(scored) > 1 and scored[1][0] == scored[0][0]:
            return "More than one reminder matches. Say: what are my reminders, then cancel one by its words."
        r = scored[0][1]
        self._set(r["id"], state="cancelled")
        return f"Okay, I cancelled the reminder to {r['task']}."

    # ------------------------------------------------------------ time passing
    def startup(self, now=None):
        """Call once at start. Returns a sentence for a recently missed reminder, or None."""
        now = self.clock() if now is None else now
        said = []
        for r in self.active():
            if r["due"] > now:
                continue
            self._log(r, now, "missed")
            if r["repeat"] == "daily":
                if now - r["due"] <= MISSED_SAY_S:
                    said.append(r)
                self._finish(r, now)
            elif now - r["due"] <= MISSED_SAY_S:
                said.append(r)
                self._set(r["id"], state="missed")
            else:
                self._set(r["id"], state="missed")
        if not said:
            return None
        r = said[-1]
        extra = f" and {len(said) - 1} more" if len(said) > 1 else ""
        return (f"You missed a reminder at {P.clock_words(r['due'], self.localtime)}: {r['task']}{extra}. "
                f"Say: what are my reminders.")

    # ------------------------------------------------------------ dashboard
    def add(self, task, due, repeat="none", now=None, source="guardian"):
        """A reminder from the guardian dashboard. SENSE mentions it once."""
        now = self.clock() if now is None else now
        return self._add(task, due, repeat, now, source)

    def cancel(self, rid):
        row = self._by_id(rid)
        if row is None:
            return False
        self._set(rid, state="cancelled")
        return True

    def recent(self, limit=20):
        cur = self.conn.execute("SELECT id, task, due, repeat, state, source, created FROM reminders "
                                "WHERE state != 'active' ORDER BY id DESC LIMIT ?", (int(limit),))
        return [dict(zip(("id", "task", "due", "repeat", "state", "source", "created"), r)) for r in cur.fetchall()]

    def _announce(self, now):
        cur = self.conn.execute("SELECT id, task, due, repeat FROM reminders "
                                "WHERE state = 'active' AND announced = 0 ORDER BY id LIMIT 1")
        row = cur.fetchone()
        if row is None:
            return None
        rid, task, due, repeat = row
        self.conn.execute("UPDATE reminders SET announced = 1 WHERE id = ?", (rid,))
        self.conn.commit()
        when = (f"every day at {P.clock_words(due, self.localtime)}" if repeat == "daily"
                else P.say_time(due, now, self.localtime))
        return f"Your guardian added a reminder: {task}, {when}."

    def tick(self, now=None, can_speak=True):
        """Call every frame. Returns the sentence to say now, or None."""
        now = self.clock() if now is None else now
        if now - self._checked_at >= CHECK_EVERY_S:      # the dashboard may have added or cancelled one
            self._checked_at = now
            self._next_due = None
            if can_speak:
                note = self._announce(now)
                if note:
                    return note
        if self._next_due is None:
            rows = self.active()
            nxt = [r["due"] if not r["last_ring"] else max(r["due"], r["last_ring"] + RING_AGAIN_S) for r in rows]
            self._next_due = min(nxt) if nxt else float("inf")
        if now < self._next_due or not can_speak:
            return None
        for r in self.active():
            if r["due"] > now:
                continue
            if r["last_ring"] is not None and now - r["last_ring"] < RING_AGAIN_S:
                continue
            if r["rings"] >= MAX_RINGS:
                self._log(r, now, "no_answer")
                self._finish(r, now)
                continue
            self._set(r["id"], rings=r["rings"] + 1, last_ring=now)
            self.last_rung = (r["id"], now)
            again = (" Say done to dismiss it, or snooze for 10 minutes." if r["rings"] == 0
                     else " Say done, or snooze.")
            print(f"⏰ Reminder {r['id']} (ring {r['rings'] + 1}): {r['task']}")
            return f"Reminder: {r['task']}.{again}"
        self._next_due = None
        return None


class _Disabled:
    def handle(self, *a, **k):
        return None

    def tick(self, *a, **k):
        return None

    def startup(self, *a, **k):
        return None


def create(conn=None):
    """Reminders on memory_db's connection; never raises (SENSE runs without them)."""
    try:
        if conn is None:
            import memory_db
            conn = memory_db._get_conn()
        r = Reminders(conn)
        print(f"⏰ Reminders on ({len(r.active())} active).")
        return r
    except Exception as e:  # noqa: BLE001
        print(f"⏰ Reminders off ({e!r})")
        return _Disabled()
