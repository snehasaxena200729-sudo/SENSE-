"""Where in the home the user is, the way to a place, and what SENSE learns about the home while it is used.

The home map is in the app (mapping/home_plan.json, in steps). On top of it:

WHERE  Many guesses of the user's place (Whereabouts) move along with the counted steps and the turns. Each thing the
       camera recognises (couch, bed, fridge, TV ...) keeps the guesses that fit the map and drops the others. When most
       guesses agree, SENSE knows where the user is.
LEARN  From then on every sighting teaches (Learned): furniture gets its true place after a few sightings, also when it
       was moved. A bottle or a bag is where it was seen last. Ways that were walked are remembered, with their steps
       and also when the map doesn't have them. "I am at the main gate" counts at once.
       All of it stays on the phone, in SENSE's own memory. The models are not trained: this is a memory, not an LLM.
GO     "Take me to the kitchen" (Guide): SENSE leads from where the user is, turn by turn, counts the steps by itself
       and corrects the way as they walk. No "say ready", no "next".
"""
import heapq
import math
import re
import time

import numpy as np

STEP_M = 0.65
GUESSES = 700
SURE = 0.6                 # this share of the guesses close together = known
START_SURE, START_MARKS, START_S = 0.85, 5, 3.0            # before leading somebody: this sure, from so many sightings, this long
LOST = 0.5
WALK_WIDTH = 1.7           # steps to each side of the map's walks where people walk
# the object finder's word for the furniture on the map, by a word in its name there
SEEN_AS = (("sofa", "couch"), ("bed", "bed"), ("tv", "tv"), ("fridge", "refrigerator"), ("washroom", "toilet"),
           ("sink", "sink"), ("stove", "oven"), ("table", "dining table"))
FIXED = {"couch", "bed", "tv", "refrigerator", "toilet", "sink", "oven", "microwave", "dining table", "potted plant", "clock"}
SPOKEN = {"couch": "sofa", "refrigerator": "fridge", "dining table": "table", "tv": "TV"}
AS_FOUND = {"sofa": "couch", "settee": "couch", "fridge": "refrigerator", "television": "tv", "telly": "tv", "mobile": "phone",
            "cell phone": "phone", "mug": "cup", "plant": "potted plant", "commode": "toilet", "table": "dining table",
            "medicine": "medicine", "purse": "bag", "handbag": "bag", "backpack": "bag"}


def wrap(deg):
    return (deg + 180.0) % 360.0 - 180.0


# ------------------------------------------------------------------------------------------------ what was learned
class Learned:
    """Tables phone_spots (things and named places), phone_ways (walked ways) and phone_home (single numbers)."""
    KNOWN = 3                  # sightings before a thing counts
    SAME = 3.5                 # steps: nearer than this it is the same couch

    def __init__(self, conn):
        self.conn = conn
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS phone_spots (id INTEGER PRIMARY KEY, name TEXT, kind TEXT, x REAL, y REAL, n REAL,
                                                    missed REAL DEFAULT 0, at REAL, words TEXT);
            CREATE TABLE IF NOT EXISTS phone_ways (a TEXT, b TEXT, n INTEGER, steps REAL, PRIMARY KEY (a, b));
            CREATE TABLE IF NOT EXISTS phone_home (key TEXT PRIMARY KEY, value REAL);""")
        self.last = {}

    def value(self, key, other=None):
        row = self.conn.execute("SELECT value FROM phone_home WHERE key = ?", (key,)).fetchone()
        return row[0] if row else other

    def keep(self, **values):
        self.conn.executemany("INSERT OR REPLACE INTO phone_home VALUES (?, ?)", list(values.items()))
        self.conn.commit()

    def spots(self, name=None, kind=None, known=True):
        """[(id, name, kind, x, y, n, at, words)], the surest first."""
        rows = self.conn.execute("SELECT id, name, kind, x, y, n, at, words FROM phone_spots ORDER BY n DESC").fetchall()
        return [r for r in rows if (name is None or r[1] == name) and (kind is None or r[2] == kind)
                and (not known or r[2] != "thing" or r[5] >= self.KNOWN)]

    def seen(self, name, x, y, now, fixed):
        """A sighting. fixed: furniture, which can stand in several places. Other things are where they were seen last."""
        if now - self.last.get((name, round(x / 3), round(y / 3)), -1e9) < 2.0:
            return                                           # one look, not twenty
        self.last[name, round(x / 3), round(y / 3)] = now
        if not fixed:
            self.conn.execute("DELETE FROM phone_spots WHERE name = ? AND kind = 'loose'", (name,))
            self.conn.execute("INSERT INTO phone_spots (name, kind, x, y, n, at) VALUES (?, 'loose', ?, ?, 1, ?)", (name, x, y, now))
        else:
            near = [(math.hypot(r[3] - x, r[4] - y), r) for r in self.spots(name, "thing", known=False)]
            near = min((n for n in near if n[0] < self.SAME), default=None)
            if near:
                i, _, _, ox, oy, n, _, _ = near[1]
                k = 1 / min(n + 1, 12)                       # the average of the last dozen, so that it can move
                self.conn.execute("UPDATE phone_spots SET x = ?, y = ?, n = ?, missed = 0, at = ? WHERE id = ?",
                                  (ox + k * (x - ox), oy + k * (y - oy), min(n + 1, 50), now, i))
            else:
                self.conn.execute("INSERT INTO phone_spots (name, kind, x, y, n, at) VALUES (?, 'thing', ?, ?, 1, ?)", (name, x, y, now))
        self.conn.commit()

    def missing(self, spot_id, now):
        """It should be in the picture, and is not."""
        if now - self.last.get(spot_id, -1e9) < 2.0:
            return
        self.last[spot_id] = now
        self.conn.execute("UPDATE phone_spots SET missed = missed + 1, n = MIN(n, 12) - 0.5 WHERE id = ?", (spot_id,))
        self.conn.execute("DELETE FROM phone_spots WHERE id = ? AND n <= 0", (spot_id,))
        self.conn.commit()

    def name_place(self, name, x, y, now):
        self.conn.execute("DELETE FROM phone_spots WHERE name = ? AND kind = 'place'", (name,))
        self.conn.execute("INSERT INTO phone_spots (name, kind, x, y, n, at) VALUES (?, 'place', ?, ?, 10, ?)", (name, x, y, now))
        self.conn.commit()

    def told(self, name, words, place, now):
        """'My keys are on the table': for things the camera can't recognise."""
        self.conn.execute("DELETE FROM phone_spots WHERE name = ? AND kind = 'told'", (name,))
        self.conn.execute("INSERT INTO phone_spots (name, kind, x, y, n, at, words) VALUES (?, 'told', ?, ?, 1, ?, ?)",
                          (name, *(place or (None, None)), now, words))
        self.conn.commit()

    def untold(self, spot_id):
        self.conn.execute("DELETE FROM phone_spots WHERE id = ? AND kind = 'told'", (spot_id,))
        self.conn.commit()

    def walked(self, a, b, steps):
        row = self.conn.execute("SELECT n, steps FROM phone_ways WHERE a = ? AND b = ?", (a, b)).fetchone()
        n, known = row or (0, steps)
        self.conn.execute("INSERT OR REPLACE INTO phone_ways VALUES (?, ?, ?, ?)",
                          (a, b, n + 1, known + (steps - known) / min(n + 1, 6)))
        self.conn.commit()

    def ways(self):
        """{(a, b): (times walked, steps)}, both directions together."""
        out = {}
        for a, b, n, steps in self.conn.execute("SELECT a, b, n, steps FROM phone_ways").fetchall():
            key = tuple(sorted((a, b)))
            m, s = out.get(key, (0, 0.0))
            out[key] = (m + n, (m * s + n * steps) / (m + n))
        return out

    def forget(self):
        for table in ("phone_spots", "phone_ways", "phone_home"):
            self.conn.execute(f"DELETE FROM {table}")
        self.conn.commit()


# ------------------------------------------------------------------------------------------------ where the user is
class Whereabouts:
    """The guesses: place on the map in steps, and how the phone's turning relates to the map's directions."""

    def __init__(self, plan, seed=None):
        self.plan = plan
        self.rng = np.random.default_rng(seed)
        self.names = list(plan.adj)
        self.at = np.array([plan.pos[s] for s in self.names], float)
        self.set_ways({})
        self.sure, self.best = 0.0, None
        self.everywhere()

    def set_ways(self, more):
        """more: learned ways {(a, b): ...} that the map does not have."""
        pairs = sorted({tuple(sorted((a, b))) for a in self.plan.adj for b, _, _ in self.plan.adj[a]} | set(more))
        p = self.plan.pos
        self.a = np.array([p[a] for a, b in pairs], float)
        self.b = np.array([p[b] for a, b in pairs], float)

    def off_the_way(self, xy):
        """Steps from the nearest walk on the map."""
        d = self.b - self.a
        t = np.clip(((xy[:, None] - self.a) * d).sum(2) / (d * d).sum(1), 0, 1)
        return np.linalg.norm(xy[:, None] - (self.a + t[..., None] * d), axis=2).min(1)

    def _spread(self, n):
        length = np.linalg.norm(self.b - self.a, axis=1) + 1
        k = self.rng.choice(len(self.a), n, p=length / length.sum())
        t = self.rng.random((n, 1))
        return self.a[k] + t * (self.b[k] - self.a[k]) + self.rng.normal(0, 0.8, (n, 2))

    def everywhere(self, last=None, turn=None):
        """At the start. last: (x, y) of the last time, which is where half of the guesses begin."""
        self.marks = 0                                       # things recognised since then: they tell the direction
        self.xy = self._spread(GUESSES)
        if last is not None:
            self.xy[:GUESSES // 2] = np.array(last) + self.rng.normal(0, 2.0, (GUESSES // 2, 2))
        self.turn = self.rng.uniform(-180, 180, GUESSES) if turn is None else turn + self.rng.normal(0, 35, GUESSES)
        self.w = np.full(GUESSES, 1 / GUESSES)
        self._agree()

    def put(self, x, y, spread=0.8, turn=None, compass=None):
        """The user said it, or a place was reached."""
        if turn is None and self.sure >= SURE:
            turn = self.best[2]                              # the directions were right already
        elif turn is None and compass is not None:
            turn = compass
        if self.sure < SURE:
            self.marks = 0
        self.xy = np.array([x, y]) + self.rng.normal(0, spread, (GUESSES, 2))
        self.turn = self.rng.uniform(-180, 180, GUESSES) if turn is None else turn + self.rng.normal(0, 20, GUESSES)
        self.w = np.full(GUESSES, 1 / GUESSES)
        self._agree()

    def walk(self, steps, turned):
        way = np.radians(self.turn + turned + self.rng.normal(0, 7, GUESSES))
        length = steps * self.rng.normal(1.0, 0.15, GUESSES)
        self.xy = self.xy + np.stack([np.sin(way), np.cos(way)], 1) * length[:, None]
        self.turn = self.turn + self.rng.normal(0, 0.8, GUESSES)
        off = self.off_the_way(self.xy)
        self._weigh(np.where(off < WALK_WIDTH, 1.0, np.exp(-((off - WALK_WIDTH) / 0.7) ** 2)) + 0.02)

    compass = None                                           # what it said last

    def compass_says(self, turn, off=40.0):
        self.compass = turn
        self._weigh(np.exp(-(wrap(self.turn - turn) / off) ** 2 / 2) + 0.15)

    def sees(self, places, bearing, steps, turned):
        """A thing [bearing] degrees to the right, [steps] away. places: [(x, y)] where such things are."""
        self.marks += 1
        fit = np.zeros(GUESSES)
        for x, y in places:
            dx, dy = x - self.xy[:, 0], y - self.xy[:, 1]
            aside = wrap(np.degrees(np.arctan2(dx, dy)) - (self.turn + turned + bearing))
            far = np.hypot(dx, dy)
            near = 1 / (1 + far)                             # beside a big thing the direction of its middle is vague
            fit = np.maximum(fit, np.exp(-(aside / (16 + 45 * near)) ** 2 / 2 - ((far - steps) / (1.2 + 0.25 * steps)) ** 2 / 2))
        self._weigh(fit + 0.08)

    def _weigh(self, fit):
        self.w = self.w * fit
        total = self.w.sum()
        self.w = self.w / total if total > 1e-12 else np.full(GUESSES, 1 / GUESSES)
        if 1 / (self.w ** 2).sum() < GUESSES / 2:
            at = (self.rng.random() + np.arange(GUESSES)) / GUESSES
            keep = np.minimum(np.searchsorted(np.cumsum(self.w), at), GUESSES - 1)
            self.xy = self.xy[keep] + self.rng.normal(0, 0.15, (GUESSES, 2))
            self.turn = self.turn[keep] + self.rng.normal(0, 1.5, GUESSES)
            lost = self.rng.random(GUESSES) < 0.03           # a few look elsewhere, should all others be wrong
            n = int(lost.sum())
            self.xy[lost], self.turn[lost] = self._spread(n), self.rng.uniform(-180, 180, n)
            if self.compass is not None:                     # most of them look the way the compass says
                by = lost & (self.rng.random(GUESSES) < 0.7)
                self.turn[by] = self.compass + self.rng.normal(0, 30, int(by.sum()))
            self.w = np.full(GUESSES, 1 / GUESSES)
        self._agree()

    def _agree(self):
        top = np.argsort(-self.w)[:24] if self.w.max() > 1.01 * self.w.min() else self.rng.integers(GUESSES, size=24)
        best = (0.0, None)
        for i in top:
            close = (np.hypot(*(self.xy - self.xy[i]).T) < 2.6) & (np.abs(wrap(self.turn - self.turn[i])) < 40)
            share = self.w[close].sum()
            if share > best[0]:
                best = (share, close)
        self.sure = float(best[0])
        w, close = self.w[best[1]], best[1]
        x, y = (self.xy[close] * w[:, None]).sum(0) / w.sum()
        r = np.radians(self.turn[close])
        self.best = float(x), float(y), math.degrees(math.atan2((np.sin(r) * w).sum(), (np.cos(r) * w).sum()))

    def known(self):
        return self.sure >= SURE

    def spot(self, xy=None):
        """The map's spot nearest to the user, and how many steps away it is."""
        x, y = xy or self.best[:2]
        d = np.hypot(self.at[:, 0] - x, self.at[:, 1] - y)
        i = int(d.argmin())
        return self.names[i], float(d[i])


# ------------------------------------------------------------------------------------------------ leading the way
class Goal:
    def __init__(self, words, x, y, spot, side=None, look_for=None):
        self.words, self.x, self.y, self.spot = words, x, y, spot        # words: "the kitchen"
        self.side, self.look_for = side, look_for                        # look_for: the camera takes over at the end
        self.at, self.scan = None, None                                  # a thing that was put there: the place, and what to look for


class Guide:
    """Turn by turn from wherever the user is. say() gives the next sentence, if there is one."""
    REACHED = 1.3
    REPEAT_S = 7.0
    GIVE_UP_S = 90.0

    def __init__(self, home, goal, now):
        self.home, self.goal = home, goal
        self.points, self.i = [], 0
        self.said, self.said_at, self.walked, self.moved_at = None, -1e9, 0.0, now
        self.first = True
        self.stand, self.still = None, None                  # how to stand at the start: (map direction, sentence)
        self.plan_way()

    def direction(self, now, turned):
        """The way begins at a place the user named, and only the compass says which way they look. So they stand with
        their back to that place first, and stand still. Returns a sentence, '' to wait, or None: go."""
        words = self.stand[1]
        if self.said != "stand":
            self.still = (now, turned)
            return self._say("stand", now, words)
        if abs(wrap(turned - self.still[1])) > 8:
            self.still = (now, turned)
        if now - self.still[0] < 2.5 or now - self.said_at < 5:
            return ""
        self._stands(turned)
        return None

    def _stands(self, turned):
        """The user looks away from the place they named."""
        x, y, _ = self.home.me.best
        self.home.me.put(x, y, 0.8, turn=wrap(self.stand[0] - turned))
        self.stand, self.said = None, None
        self.plan_way()

    def go(self, now, turned):
        """The user says that they stand as they were asked to."""
        self._stands(turned)
        words = self.step(now, turned, 0)
        return words if words not in ("arrived", "gave up") else None

    def plan_way(self):
        x, y, _ = self.home.me.best
        plan, spot = self.home.plan, self.home.me.spot()[0]
        # begin with the spot that makes the whole way shortest, so that nobody is sent back first
        near = [s for s in plan.adj if math.dist(plan.pos[s], (x, y)) < 4.5 and plan.room_of(s) == plan.room_of(spot)] or [spot]
        ways = {s: self.home.way(s, self.goal.spot) for s in near}
        best = min(near, key=lambda s: 1.15 * math.dist(plan.pos[s], (x, y)) + ways[s][0])
        points = [plan.pos[s] for s in ways[best][1]]
        if math.dist(points[-1], (self.goal.x, self.goal.y)) > 1.0:
            points.append((self.goal.x, self.goal.y))
        self.points = [p for k, p in enumerate(points) if k == len(points) - 1 or not self._straight(points, k)]
        self.i = 0

    @staticmethod
    def _straight(points, k):
        """A spot in the middle of a straight stretch needs no sentence."""
        if k == 0:
            return False
        a, b, c = points[k - 1:k + 2]
        return abs(wrap(math.degrees(math.atan2(b[0] - a[0], b[1] - a[1]) - math.atan2(c[0] - b[0], c[1] - b[1])))) < 20

    def left(self):
        x, y, _ = self.home.me.best
        points = [(x, y)] + self.points[self.i:]
        return sum(math.dist(a, b) for a, b in zip(points, points[1:]))

    def step(self, now, turned, steps):
        """After each picture. Returns a sentence, 'arrived' or None. steps: made since the last call."""
        if self.stand:
            words = self.direction(now, turned)
            if words is not None:
                self.moved_at = now
                return words or None
        x, y, turn = self.home.me.best
        self.walked += steps
        if steps:
            self.moved_at = now
        to = self.points[self.i]
        away = math.dist(to, (x, y))
        behind = self.i + 1 < len(self.points) and self._passed(x, y)
        if away < self.REACHED or behind:
            if self.i + 1 == len(self.points):
                return "arrived"
            self.i += 1
            to, self.said, self.walked = self.points[self.i], None, 0.0
            away = math.dist(to, (x, y))
        aside = wrap(math.degrees(math.atan2(to[0] - x, to[1] - y)) - (turn + turned))
        if now - self.moved_at > self.GIVE_UP_S:
            return "gave up"
        facing = abs(aside) < (38 if self.said == "walk" else 24)
        if facing or self.said == "walk" and away < 2.2:       # close to a corner the direction jumps
            if self.said != "walk":
                self.walked = 0.0
                return self._say("walk", now, self._walk_words(away))
            if now - self.said_at > self.REPEAT_S and now - self.moved_at > 4.0:
                return self._say("walk", now, self._walk_words(away))
            return None
        turn_words = self.home.turn_words(aside)
        if self.said != turn_words and (self.said in (None, "walk") or now - self.said_at > 2.5) or now - self.said_at > self.REPEAT_S:
            return self._say(turn_words, now, turn_words[0].upper() + turn_words[1:] + ".")
        return None

    def _passed(self, x, y):
        """Already on the next stretch: the corner was cut."""
        (ax, ay), (bx, by) = self.points[self.i:self.i + 2]
        length = math.dist((ax, ay), (bx, by)) or 1.0
        along = ((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / length
        aside = abs((x - ax) * (by - ay) - (y - ay) * (bx - ax)) / length
        return along > 0.8 and aside < 1.5

    def _walk_words(self, away):
        n = max(1, round(away * self.home.stride))
        last = self.i + 1 == len(self.points)
        door = self.home.door_near(self.points[self.i])
        words = f"Walk straight about {n} step{'s' if n > 1 else ''}"
        if door and not last:
            words += f", to the door of {door}"
        return words + "."

    def _say(self, what, now, words):
        self.said, self.said_at = what, now
        return words


# ------------------------------------------------------------------------------------------------ all together
_GO = re.compile(r"^(?:(?:please|sense|hey sense|can you|could you|will you|i want to|i want you to|i need to|i would like to|let's|now) )*"
                 r"(?:(?:take|bring|guide|lead|walk|get|direct|navigate) (?:me|us) (?:back )?(?:to|into|towards|in)|"
                 r"(?:go|navigate|walk|going) (?:back )?(?:to|into)|(?:give me |tell me )?(?:the )?(?:directions?|way|route) to|"
                 r"how (?:do|can) i (?:get|go|reach) (?:to )?|show me the way to|reach) ?(?P<n>.+?)(?: from (?P<from>.+))?$")
_HERE = re.compile(r"^(?:(?:no|sense|okay|now|right now|actually) )*(?:i am|i'm|im|we are|we're|you are|standing) (?:now |right now |standing |here )*"
                   r"(?:at|in|near|by|next to|beside|in front of|on|inside|outside) (?P<n>.+)$|^this (?:room )?is (?P<r>.+)$")
_NAME_IT = re.compile(r"^(?:remember|save|call|name|learn) this (?:place|spot|corner|position|location) (?:as |is |by the name )?(?P<n>.+)$|"
                      r"^this (?:place|spot|corner) is (?:called |named )?(?P<m>.+)$")
_KEEP = r"(?:i|we)(?:'m|'ve| am| are| have| had| just| will| was)*(?: just| now)* (?:keeping|putting|leaving|placing|put|keep|kept|left|leave|placed) "
_KEPT = re.compile(rf"^(?:{_KEEP}(?:(?:my|the|his|her|their|your|our|a|an|some) )?|(?:my|the|his|her|their|your|our) )(?P<n>[a-z]+(?: [a-z]+){{0,3}}?) "
                   r"(?:are |is |were |was |kept |lying |sitting |placed )*(?P<w>(?:(?:back )?(?:on|in|under|behind|beside|near|next to|inside|at|by|below|above|over|between) |"
                   r"(?:here|there)$).*)$")
_REMEMBER = re.compile(r"^(?:(?:please|sense|hey sense|okay|can you|and|also) )*(?:remember|note|note down|keep in mind|don't forget)(?: that)? ")
_ANOTHER = re.compile(rf"(?:,| and| also)* (?={_KEEP})| and (?=(?:my|the|his|her|their|your) [a-z ]+? (?:on|in|under|behind|beside|near|next to|inside|below) )")


def kept(text):
    """[(thing, where)] from "remember I am keeping the keys on the TV cabinet and the bottle on the couch", or []."""
    remember = _REMEMBER.match(text)
    if remember:
        text = text[remember.end():]
    out, keeping = [], False
    for part in _ANOTHER.split(text):
        m = _KEPT.match(part.strip())
        if not m or re.match(r"at (?:\d|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|night|noon)", m["w"]):
            return []
        keeping = keeping or bool(re.match(_KEEP, part))
        out.append((m["n"], m["w"]))
    return out if keeping or remember or len(out) == 1 else []


_FIND = re.compile(r"^(?:(?:please|sense|hey sense|can you|could you|will you|help me|i want to|i need to|i can't|i cannot|to) )*"
                   r"(?:find|look for|search for|search|locate|looking for|where (?:are|is|did i (?:keep|put|leave))|"
                   r"where have i (?:kept|put|left)) (?:me )?(?P<n>.+)$")
_SEE = re.compile(r"^(?:(?:okay|please|sense|now|and|so) )*(?:(?:do|can|could) you (?:see|spot|find)|are|is|scan for|scan|look (?:here )?for|check (?:here )?(?:for|if)|"
                  r"do you see any|can you see any) (?:my |the |his |her |any |a )?(?P<n>[a-z ]+?)(?: (?:are|is))?(?P<h> (?:here|there|on it|in front of me|around|over here|anywhere))?$")
_WHATS_THERE = re.compile(r"^what (?:did|have|do) i (?:keep|put|kept|leave|left|have) (?:on|in|under|near|at) (?P<n>.+)$")
_CAN_DO = re.compile(r"^(?:tell me )?(?:what (?:all )?(?:can|could) (?:you|sense|i) (?:all )?(?:do|help(?: me)?(?: with)?|ask|say)(?: for me| you)?|"
                     r"what are your features|how can you help(?: me)?|what do you do|help me use (?:you|sense)|what are you able to do)$")
_LEARNED = re.compile(r"^(?:tell me )?what (?:have|did) you (?:learn|learned|learnt|learned about)(?: about)?(?: my| the| this)?(?: home| house)?(?: so far| today)?$|"
                      r"^what do you know about (?:my|the) (?:home|house)$")
_FORGET = re.compile(r"^forget (?:everything )?(?:what )?(?:you )?(?:have )?(?:learned |learnt )?(?:about )?(?:my |the )(?:home|house)$")
_WRONG = re.compile(r"^(?:no )*(?:(?:that|this|it) is (?:wrong|not right)|that's wrong|thats wrong|wrong place|you are wrong|you're wrong|wrong)$")
STOP = {"stop", "cancel", "stop it", "stop guiding", "stop directions", "never mind", "stop looking", "okay stop", "enough", "bas", "ruko"}
_STOP = re.compile(r"^(?:okay |please |now )*(?:stop|cancel|end|quit|leave)(?: (?:the|my|this|giving|me|to|directions?|guiding|guidance|leading|"
                   r"navigation|navigating|way|walk|walking|taking|there))*$")
CAN_DO = ("I warn you about walls, steps and things in your way, and I say who is in front of you. You can say: "
          "what do you see. Find my bottle. This is my laptop. Remember I am keeping my keys on the table. Do you see my keys. Take me to the kitchen. "
          "Where am I. Read this. How much is this note. Remind me at 8 to take my medicine. And in danger: help me.")
# often asked for, and the object finder does not know them
UNKNOWN_THINGS = {"keys", "key", "glasses", "spectacles", "specs", "wallet", "stick", "cane", "white cane", "charger", "earphones",
                  "headphones", "slippers", "slipper", "shoes", "shoe", "medicine", "medicines", "tablets", "watch", "pen", "comb",
                  "card", "money", "id card", "adapter", "cable", "towel", "clothes", "lighter", "ring", "hearing aid", "box", "stool"}


def plain(text):
    t = re.sub(r"[^a-z0-9' ]+", " ", (text or "").lower().replace("’", "'"))
    t = re.sub(r"\s+", " ", t).strip(" '")
    return re.sub(r" (?:please|now|sense|right now)$", "", t)


def bare(name):
    return re.sub(r"^(?:the|a|an|to|my|your|our) ", "", name.strip())


def place_of(words):
    """"on the TV cabinet" -> "the TV cabinet\""""
    return re.sub(r"^(?:on top of|next to|on|in|under|behind|beside|near|inside|at|by|below|above|over|between) ", "", words)


def be(name):
    return "are" if name.endswith("s") and not name.endswith("ss") else "is"


def the(name):
    name = re.sub(r"\btv\b", "TV", name)
    n = name.lower()
    if n.startswith("my "):
        return "your " + name[3:]
    if n.startswith(("parents'", "mother's")):
        return "your " + name
    return name if n.startswith("your ") else "the " + name


class Home:
    def __init__(self, program, bridge, way, seed=None):
        self.p, self.bridge, self.way_ahead = program, bridge, way
        self.map = program.home_map
        self.plan = self.map.plan
        self.known = Learned(self.map.rooms.conn)
        self.me = Whereabouts(self.plan, seed)
        self.stride = self.known.value("stride", 1.0)                 # the user's steps for one step of the map
        self.steps, self.turned = bridge.steps(), self._turned()
        self.guide, self.wanted, self.asked_at, self.which = None, None, -1e9, None
        self.saved_at = self.compass_at = -1e9
        self.looks, self.trail, self.told_at = {}, None, None
        self.fits = {}                                                # furniture: (when it was seen last, where the map has it?)
        self._learned_ways()
        at, x, y = (self.known.value(k) for k in ("at", "x", "y"))
        self.me.everywhere((x, y) if at and time.time() - at < 12 * 3600 else None, self._compass())
        self.answer = program.answer_voice_query
        program.answer_voice_query = self.hear
        self.map.current_room = self._current_room(self.map.current_room)

    def _turned(self):
        t = self.bridge.turned()
        return 0.0 if t != t else t

    def _compass(self):
        """What to add to the turning to get the map's direction, as the phone's compass says. None: no compass.
        Iron in walls bends it, so it only helps to choose. Its mistake at this home is learned as well."""
        north, up = self.bridge.north(), self.plan.north_from_up
        if north != north or up is None:
            return None
        return wrap(north + up - self._turned() + self.known.value("compass", 0.0))

    def _put(self, x, y, spread=0.8):
        self.me.put(x, y, spread, compass=self._compass())

    # ------------------------------------------------------------------ the map with what was learned
    def _learned_ways(self):
        self.ways = self.known.ways()
        joined = {tuple(sorted((a, b))) for a in self.plan.adj for b, _, _ in self.plan.adj[a]}
        self.new_ways = {k: v for k, v in self.ways.items() if k not in joined and v[0] >= 3
                         and all(s in self.plan.adj for s in k)}
        self.me.set_ways(self.new_ways)

    def way(self, start, end):
        """(cost, [spots]) of the best way. What the user has often walked is preferred."""
        links = {a: [(b, n) for b, _, n in out] for a, out in self.plan.adj.items()}
        for (a, b), (_, steps) in self.new_ways.items():
            links[a].append((b, steps))
            links[b].append((a, steps))
        best, heap = {}, [(0.0, start, None, (start,))]
        while heap:
            cost, a, before, path = heapq.heappop(heap)
            if a == end:
                return cost, list(path)
            if best.get((a, before), 1e9) <= cost:
                continue
            best[a, before] = cost
            for b, n in links[a]:
                walked = self.ways.get(tuple(sorted((a, b))), (0, 0))[0]
                turn = 0.0
                if before is not None:
                    p, q, r = (self.plan.pos[s] for s in (before, a, b))
                    turn = abs(wrap(math.degrees(math.atan2(q[0] - p[0], q[1] - p[1]) - math.atan2(r[0] - q[0], r[1] - q[1])))) / 60
                heapq.heappush(heap, (cost + n * (0.8 if walked >= 3 else 1.0) + turn, b, a, path + (b,)))
        return 1e9, [end]

    def places_of(self, kind):
        """Where things of this kind stand: as learned, and as on the map as long as nothing better is known."""
        out = [(x, y) for _, _, _, x, y, *_ in self.known.spots(kind, "thing")]
        for name, x, y in self.on_the_map(kind):
            if all(math.dist((x, y), o) > 5 for o in out):
                out.append((x, y))
        return out

    def on_the_map(self, kind=None):
        from mapping.floorplan import DIRS
        for place in self.plan.places.values():
            seen_as = next((k for word, k in SEEN_AS if word in place["name"].lower().split()), None)
            if seen_as and (kind is None or seen_as == kind):
                r, away = math.radians(DIRS[place["side"]]), 2.5 if seen_as == "toilet" else 1.5
                x, y = self.plan.pos[place["stand"]]
                yield place["name"], x + away * math.sin(r), y + away * math.cos(r)

    def door_near(self, point):
        for room in self.plan.rooms.values():
            if room.get("door") and math.dist(self.plan.pos[room["door"]], point) < 0.6:
                return the(room["name"])
        return None

    @staticmethod
    def turn_words(aside):
        from mapping.floorplan import turn_words
        return turn_words(aside if abs(aside) >= 25 else math.copysign(26, aside))

    def _current_room(self, before):
        def current_room(now):
            if self.me.known():
                name = self.plan.room_of(self.me.spot()[0])
                room = name and self.map.rooms.get(name)
                if name and room is None:
                    room, _ = self.map.rooms.register(name, None, now - 1e6)
                if room:
                    return room
            return before(now)
        return current_room

    # ------------------------------------------------------------------ after each picture
    def look(self, now, things):
        """things: [(name, own name or None, degrees to the right, metres)] that the camera sees now."""
        steps, turned = self.bridge.steps(), self._turned()
        made = max(0, steps - self.steps) if steps >= 0 else 0
        self.steps, self.turned = steps, turned
        for i in range(made):
            self.me.walk(1 / self.stride, turned)
        if now - self.compass_at > 5:
            self.compass_at = now
            compass = self._compass()
            if compass is not None:
                self.me.compass_says(compass)
                if self.me.sure > 0.85:
                    off = wrap(self.me.best[2] - compass)
                    self.known.keep(compass=wrap(self.known.value("compass", 0.0) + 0.05 * off))
        self._recognise(now, things, turned)
        if self.me.known():
            self._learn(now, things, turned, made)
        else:
            self.trail = None
        if now - self.saved_at > 10 and self.me.known():
            self.saved_at = now
            self.known.keep(x=self.me.best[0], y=self.me.best[1], at=now)
        return made

    def _recognise(self, now, things, turned):
        for name, _, bearing, metres in things:
            key = (name, round((bearing + turned) / 25))
            if name not in FIXED or metres is None or metres > 6 or now - self.looks.get(key, -1e9) < 1.2:
                continue
            places = self.places_of(name)
            if places:
                self.looks[key] = now
                self.me.sees(places, bearing, metres / STEP_M, turned)
                x, y, turn = self.me.best
                r, far = math.radians(turn + turned + bearing), metres / STEP_M
                at = x + far * math.sin(r), y + far * math.cos(r)
                # does it stand where the map has it? What was learned doesn't count: that would confirm itself
                on_map = [p[1:] for p in self.on_the_map(name)]
                self.fits[name] = now, bool(on_map) and min(math.dist(at, p) for p in on_map) < 2.5 + 0.15 * far

    def _others_fit(self, name, now):
        """Furniture is only learned while other furniture stands where the map says. Otherwise SENSE itself may be at the
        wrong place, would learn the thing there, and would then believe that it is right."""
        lately = [fits for other, (at, fits) in self.fits.items() if other != name and now - at < self.LATELY_S]
        return sum(lately) >= self.OTHERS and sum(lately) > 2 * (len(lately) - sum(lately))

    LATELY_S, OTHERS = 40.0, 2

    def _learn(self, now, things, turned, made):
        x, y, turn = self.me.best
        room = self.plan.room_of(self.me.spot()[0])
        seen = set()
        for name, own, bearing, metres in things:
            seen.add(name)
            if metres is None or metres > 4.5 or name == "person" or self.me.sure < 0.7:
                continue
            r, far = math.radians(turn + turned + bearing), metres / STEP_M
            at = x + far * math.sin(r), y + far * math.cos(r)
            fixed = name in FIXED and not own
            if not fixed or self._others_fit(name, now):
                self.known.seen(own or name, *at, now, fixed=fixed)
        # something that should stand in the middle of the picture and doesn't was moved away
        if self.me.sure > 0.8 and self.way_ahead.works():
            for i, name, kind, sx, sy, *_ in self.known.spots(kind="thing", known=False):
                far = math.dist((sx, sy), (x, y))
                aside = wrap(math.degrees(math.atan2(sx - x, sy - y)) - turn - turned)
                free = self.way_ahead.metres((0.4, 0.35, 0.6, 0.6))
                if name not in seen and 2.5 < far < 6 and abs(aside) < 10 and free and free / STEP_M > far + 2 \
                        and self.plan.room_of(self.me.spot((sx, sy))[0]) == room:
                    self.known.missing(i, now)
        # the way that is walked
        spot, away = self.me.spot()
        if away < 1.3 and self.me.sure > 0.75:
            if self.trail is None or self.trail[0] == spot:
                self.trail = (spot, 0 if self.trail is None else min(self.trail[1] + made, 1))
            else:
                before, steps = self.trail
                steps += made
                straight = math.dist(self.plan.pos[before], self.plan.pos[spot])
                if steps and 0.6 * straight < steps / self.stride < 1.5 * straight + 1:
                    self.known.walked(before, spot, steps / self.stride)
                    if self.ways.get(tuple(sorted((before, spot))), (0,))[0] < 3:
                        self._learned_ways()
                self.trail = (spot, 0)
        elif self.trail:
            self.trail = (self.trail[0], self.trail[1] + made)

    def say(self, now, made):
        """The next sentence of the way, or None. Called when SENSE may speak."""
        if self.guide is None:
            if self.wanted is None:
                return None
            goal, since = self.wanted
            if self.me.sure < START_SURE or self.me.marks < START_MARKS:
                self.sure_since = None
            self.sure_since = self.sure_since or (now if self.me.sure >= START_SURE and self.me.marks >= START_MARKS else None)
            if self.sure_since and now - self.sure_since >= START_S:
                self.wanted = self.sure_since = None
                return self._start(goal, now, found=True)
            if now - since > 180:
                self.wanted = None
                return f"I stopped waiting to take you to {goal.words}."
            if now - self.asked_at > 25:
                self.asked_at = now
                if now - self.said_room[1] < 120:
                    door = f"{the(self.said_room[0])}".replace("your", "my", 1)
                    return f"I still can't see where exactly. Go to the door of {the(self.said_room[0])}, double tap and say, I am at the door of {door}."
                return "I still can't tell where we are. Turn slowly, or double tap and say where you are, for example: I am at the main gate."
            return None
        guide = self.guide
        if self.me.sure < LOST and not guide.stand:
            self.guide, self.wanted, self.asked_at = None, (guide.goal, now), now
            return "I am not sure where we are any more. Please stand still and turn slowly, so that I can look around."
        words = guide.step(now, self.turned, made)
        if words == "arrived":
            return self._arrived(guide, now)
        if words == "gave up":
            self.guide = None
            return f"I stopped the way to {guide.goal.words}. Say take me to {guide.goal.words} to go on."
        return words

    def _arrived(self, guide, now):
        goal, self.guide = guide.goal, None
        x, y, turn = self.me.best
        words = f"You have arrived at {goal.at or goal.words}."
        if goal.look_for:
            self.p.start_find(f"find {goal.look_for}", now, walk=False)
            return None
        from mapping.floorplan import side_words
        if goal.side is not None:
            name = goal.at or goal.words
            words = f"You have arrived. {name[0].upper() + name[1:]} is {side_words(goal.side - turn - self.turned)}."
        if goal.scan:
            looking = self._scan(goal.scan, now)
            return words + (" " + looking if looking else f" Your {goal.scan} should be here.")
        there = self.kept_at(bare(goal.words))
        if there:
            words += f" You told me: {self.listed(there)}. To check, say, do you see my {there[0][0]}."
        return words

    # ------------------------------------------------------------------ what the user says
    def hear(self, text):
        """Takes the place of answer_voice_query in sense_master.py, for sentences about the home."""
        now = time.time()
        try:
            reply = self._reply(text, now)
        except Exception as e:  # noqa: BLE001  SENSE's own answers go on
            import traceback
            traceback.print_exc()
            print(f"🏠 Home answer failed: {e!r}")
            reply = None
        if reply is None:
            return self.answer(text)
        if reply:
            self.p.speak(reply)
        return None

    def _reply(self, text, now):
        import answers
        import multilingual_commands
        english = multilingual_commands.normalise(text.lower().strip(), known_names=set(self.p.known_objects)
                                                  | {n.lower() for n in self.p.known_people})
        t = plain(english.text if english.status == multilingual_commands.TRANSLATED else text)
        if not t or answers.is_sos_command(text.lower()) or answers.is_sos_command(t) or self.map.teach is not None or self.map.tour:
            return None
        if self.which:                                                   # "Which bed: your bed or your parents' bed?"
            options, self.which = self.which, None
            choice = self.plan.pick(options, t)
            if choice:
                return self._go(choice, now)
        if (t in STOP or _STOP.match(t)) and (self.guide or self.wanted):
            goal = self.guide.goal if self.guide else self.wanted[0]
            self.guide = self.wanted = None
            return f"Okay, I stopped the way to {goal.words}."
        if self.guide:
            if t in ("repeat", "again", "say again", "what", "say that again", "what now", "where now", "which way"):
                self.guide.said = None
                return ""
            if re.search(r"\bhow (?:far|long|many (?:more )?steps)\b|\bsteps left\b", t):
                n = max(1, round(self.guide.left() * self.stride))
                return f"About {n} steps to {self.guide.goal.words}."
            if self.guide.stand and t in ("ready", "i am ready", "i'm ready", "okay", "ok", "yes", "done", "next", "go", "start"):
                return self.guide.go(now, self.turned) or ""
            if t in ("ready", "i am ready", "i'm ready"):
                self.guide.said = None
                return ""
            if t in ("i am here", "i'm here", "im here", "next", "done", "reached", "i have reached"):
                x, y = self.guide.points[self.guide.i]
                self._put(x, y)
                return ""
        if _CAN_DO.match(t):
            return CAN_DO
        if _LEARNED.match(t):
            return self._what_i_learned()
        if _FORGET.match(t):
            self.known.forget()
            self.guide = self.wanted = None
            self._learned_ways()
            return "Okay. I forgot what I had learned about your home. The home map is still there."
        if _WRONG.match(t) and (self.guide or self.me.known()):
            goal = self.guide.goal if self.guide else self.wanted[0] if self.wanted else None
            self.guide, self.wanted, self.asked_at = None, (goal, now) if goal else None, now
            self.me.everywhere(None, self._compass())
            return "Sorry. Where are you? Double tap and say, for example: I am at the main gate."
        m = _NAME_IT.match(t)
        if m:
            name = bare(m["n"] or m["m"])
            if self.plan.find(name) is None:
                if not self.me.known():
                    return f"I don't know yet where we are. First say, for example: I am at the main gate. Then name {the(name)} again."
                self.known.name_place(name, *self.me.best[:2], now)
                return f"Okay. I will remember this place as {the(name)}."
        m = _HERE.match(t)
        if m:
            return self._told_where(m["n"] or m["r"], t, now)
        if t in ("where am i", "which room am i in", "where are we", "what room is this", "which room is this") and self.me.known():
            return self._where_am_i()
        m = _GO.match(t)
        if m:
            if m["from"]:
                here = self.plan.find(m["from"])
                if here is not None and here.kind != "ambiguous":
                    self._at(here)
            return self._go(m["n"], now)
        m = _WHATS_THERE.match(t)
        if m:
            there = self.kept_at(bare(m["n"]))
            if there:
                return f"You told me: {self.listed(there)}."
        m = _SEE.match(t)
        if m and (m["h"] or not t.startswith(("is ", "are "))):
            reply = self._scan(bare(m["n"]), now)
            if reply is not None:
                return reply
        things = kept(t)
        if things:
            replies = [self._keep_in_mind(bare(n), w, now) for n, w in things]
            if all(replies):
                return "Okay. I will remember that " + " and ".join(replies) + "."
        m = _FIND.match(t)
        if m:
            return self._find(m["n"], t, now)
        if self.wanted:                                                  # just "main gate", after being asked
            here = self.plan.find(re.sub(r"^(?:at|in|near|on) ", "", t))
            if here is not None:
                return self._told_where(t, t, now)
        return None

    def _told_where(self, name, text, now):
        name = re.sub(r"^(?:the )?(?:door|entrance) of (.+)$", r"\1 door", name)       # "the door of my room"
        here = self.plan.find(name) or self.plan.find(bare(name))
        spot = next(iter(self.known.spots(bare(name), "place")), None)
        if here is None and spot is None or text.startswith("this") and (here is None or here.kind != "room"):
            return None                                                  # "this is my laptop"
        if here is not None and here.kind == "ambiguous":
            near = [self.plan.find(o) for o in here.options]
            here = min(near, key=lambda o: math.dist(self.plan.pos[o.stand], self.me.best[:2])) if self.me.sure > 0.4 else near[0]
        if spot is not None:
            self._put(spot[3], spot[4])
        elif here.kind == "room":
            if self.me.known() and self.plan.room_of(self.me.spot()[0]) == here.name:
                pass                                                     # that much was known, and more exactly
            else:
                spots = [self.plan.pos[s] for s in self.plan.adj if self.plan.room_of(s) == here.name]
                self._put(*np.mean(spots, 0), spread=2.0)
                self.said_room = (here.name, now)
        else:
            self._at(here)
        if text.startswith("this"):
            return None                                                  # SENSE also learns the look of the room
        words = the(here.name if here is not None else spot[1])
        if self.guide or self.wanted:
            goal = self.guide.goal if self.guide else self.wanted[0]
            self.wanted = self.guide = None
            return f"Okay, you are at {words}. " + self._start(goal, now)
        return f"Okay, you are at {words}."

    def _at(self, here):
        """The user is at this place of the map."""
        self._put(*self.plan.pos[here.stand])
        self.told_at, self.said_name = None, here.name
        if here.kind == "place" and here.side is not None:
            at = self.plan.pos[here.stand]
            self.told_at = (at, wrap(here.side + 180), f"First stand with your back to {the(here.name)}, and stand still.")

    def _just_told(self):
        """The user named this place and is still there, so only the direction is not known."""
        return self.told_at and self.me.marks < 2 and math.dist(self.told_at[0], self.me.best[:2]) < 2

    def _where_am_i(self):
        spot, away = self.me.spot()
        room = self.plan.room_of(spot)
        x, y = self.me.best[:2]
        near = [(math.dist((x, y), self.plan.pos[p["stand"]]) - (p["name"] == self.said_name), p["name"]) for p in self.plan.places.values()]
        near += [(math.dist((x, y), (s[3], s[4])), s[1]) for s in self.known.spots(kind="place")]
        away, name = min(near)
        words = f"You are in {the(room)}" if room else "You are at home"
        return words + (f", near {the(name)}." if away < 3.5 else ".")

    def _go(self, name, now):
        goal = self._goal(name)
        if goal is None or goal == "":
            return None if goal is None else ""
        if isinstance(goal, str):
            return goal
        if self.steps < 0:
            return None                                                  # no step counter: SENSE's own "say next" directions
        if self.p.guide.active:
            self.p.guide.stop("user")
        self.guide = self.wanted = None
        if self.me.known() or self._just_told():
            return self._start(goal, now)
        self.wanted, self.asked_at = (goal, now), now
        if now - self.said_room[1] < 60:
            return f"Okay, {goal.words}. You are in {the(self.said_room[0])}. Turn slowly in a circle so that I can see where exactly."
        return (f"Okay, {goal.words}. I don't know yet where we are. Turn slowly in a circle so that I can look around, "
                "or double tap and say where you are, for example: I am at the main gate.")

    def _start(self, goal, now, found=False):
        x, y, _ = self.me.best
        if math.dist((x, y), (goal.x, goal.y)) < 1.4 and not goal.look_for:
            return f"You are already at {goal.words}."
        self.guide = Guide(self, goal, now)
        if self._just_told():
            self.guide.stand = self.told_at[1:]
        n = max(1, round(self.guide.left() * self.stride))
        words = (f"Now I know where we are. {self._where_am_i()} " if found else "") + f"I take you to {goal.words}, about {n} steps."
        first = self.guide.step(now, self.turned, 0)
        return words + (" " + first if first and first not in ("arrived", "gave up") else "")

    def _goal(self, name, only_places=False):
        """A Goal, a question to ask back, '' (the camera leads already) or None (not a place SENSE knows)."""
        name = name.strip()
        word = bare(name)
        spot = next(iter(self.known.spots(word, "place")), None)
        if spot:
            return Goal(the(word), spot[3], spot[4], self.me.spot((spot[3], spot[4]))[0])
        personal = [n for n in self.p.known_objects if n in (name, word, "my " + word)]
        kind = AS_FOUND.get(word, word)
        if personal or kind not in FIXED:
            hit = self.plan.find(name, exclude=set(self.p.known_objects)) if not personal else None
        else:
            hit = self.plan.find(SPOKEN.get(kind, kind))
        if hit is not None and hit.kind == "ambiguous":
            options = [self.plan.find(o) for o in hit.options]
            if self.me.known():                                          # the nearest one, by the way there
                here = self.me.spot()[0]
                hit = min(options, key=lambda o: self.way(here, o.stand)[0])
            elif kind in FIXED:
                hit = options[0]
            else:
                self.which = hit.options
                return f"Which {hit.name}: {' or '.join(the(o) for o in hit.options)}?"
        if hit is not None:
            x, y = self.plan.pos[hit.stand]
            moved = self._learned_place(hit, kind)
            if moved:
                return Goal(the(hit.name), *moved, self.me.spot(moved)[0], look_for=kind)
            return Goal(the(hit.name), x, y, hit.stand, hit.side)
        if only_places:
            return None
        told = self.told_about(word)
        if told:
            place = self.place_in(told[7])
            if place or told[3] is not None:
                goal = place or Goal("", told[3], told[4], self.me.spot((told[3], told[4]))[0])
                goal.words, goal.scan = "your " + told[1], told[1]
                goal.at = place_of(told[7]) if place else None
                return goal
        thing = personal[0] if personal else kind
        if any(thing in (own, n) for n, own, _, _ in self.now_seen()):
            self.p.start_find(f"find {thing}", time.time())              # in view: the camera leads
            return ""
        spots = self.known.spots(thing)
        if spots:
            if self.me.known():
                spots.sort(key=lambda s: math.dist((s[3] or 0, s[4] or 0), self.me.best[:2]) if s[2] == "thing" else 0)
            _, _, kind_of, x, y, _, _, _ = spots[0]
            if x is None or kind_of == "told":
                return None
            return Goal(the(thing if kind_of == "thing" else "my " + bare(thing)), x, y, self.me.spot((x, y))[0], look_for=thing)
        return None

    def _learned_place(self, hit, kind):
        """Where this piece of furniture was really seen, if that is somewhere else than on the map."""
        if kind not in FIXED or hit.side is None:
            return None
        mine = next(((x, y) for n, x, y in self.on_the_map(kind) if n == hit.name), None)
        if mine is None:
            return None
        rows = [(s[3], s[4]) for s in self.known.spots(kind, "thing")]
        if not rows:
            return None
        near = min(rows, key=lambda s: math.dist(s, mine))
        others = [(x, y) for n, x, y in self.on_the_map(kind) if n != hit.name]
        if any(math.dist(near, o) < math.dist(near, mine) for o in others):
            return None                                                  # that one is another couch
        return near if 2.5 < math.dist(near, mine) < 12 else None

    seen_now = (-1e9, [])
    scan = None                                                          # phone_scan.py, set by phone_sense.py
    said_room = ("", -1e9)
    sure_since = None
    said_name = None                                                     # of two places side by side, the one the user named

    def now_seen(self):
        return self.seen_now[1] if time.time() - self.seen_now[0] < 1.0 else []

    def _find(self, name, text, now):
        word = bare(name)
        told = self.told_about(word)
        thing = AS_FOUND.get(word, word)
        taught = [n for n in self.p.known_objects if n in (name, word, "my " + word)]
        seen = any((taught or [thing])[0] in (own, n) for n, own, _, _ in self.now_seen())
        if told and not seen:
            import answers
            import memory_db
            _, word, _, x, _, _, at, words = told
            newer = memory_db.find_latest_memory((taught or [thing])[0])
            if taught and newer is not None and newer["last_seen"] > at:
                return None                                              # the camera saw this very thing after that
            when = answers.format_time_ago(now - at) if now - at > 20 else "just now"
            reply = f"You told me {when}: your {word} {be(word)} {words}."
            if newer is not None and newer["last_seen"] > at + 60:       # perhaps another bottle
                reply += f" After that I saw a {word}, {answers.format_time_ago(now - newer['last_seen'])}."
            return reply + (f" Say, take me to my {word}, and I will lead you there." if x is not None or self.place_in(words) else "")
        if word in UNKNOWN_THINGS and not taught and not self.p.find_target(word):
            reply = self._scan(word, now) if not re.search(r"\bwhere\b", text) else None
            if reply is not None:
                return reply
            them = "them" if be(word) == "are" else "it"
            return (f"I don't know where your {word} {be(word)}. When you put {them} down, say, remember I am keeping my {word} on the table. "
                    f"Or say, do you see my {word}, and I look around here.")
        if not seen and not re.search(r"\bwhere\b", text) and self.me.known() and self.steps >= 0:
            goal = self._goal(name)
            if isinstance(goal, Goal) and math.dist((goal.x, goal.y), self.me.best[:2]) > 3.5:
                goal.look_for = goal.look_for or (thing if thing in self.p.ALLOWED_ITEMS.values() else None)
                self.guide = self.wanted = None
                return self._start(goal, now)
        return None

    def _keep_in_mind(self, name, words, now):
        """Returns what is remembered, "your keys are on the TV cabinet", or None: that was about something else."""
        if self.plan.find(name) is not None or name in ("room", "house", "home", "way", "person", "gas", "door") or name.startswith("to "):
            return None
        words = re.sub(r"\b(?:my|his|her|their)\b", "your", re.sub(r"^back ", "", words))
        words = re.sub(r"\btv\b", "TV", words)
        place = self.place_in(words)
        x = place and (place.x, place.y)
        if words in ("here", "there"):
            x = self.me.best[:2] if self.me.known() else None
            words = "in " + the(self.plan.room_of(self.me.spot()[0]) or "home") if x else words
        self.known.told(name, words, x, now)
        return f"your {name} {be(name)} {words}"

    def place_in(self, words):
        """The Goal for the place in "on the TV cabinet", or None."""
        name = re.sub(r"^your ", "my ", place_of(words.lower()))
        which, self.which = self.which, None
        goal = self._goal(name, only_places=True)
        self.which = which
        return goal if isinstance(goal, Goal) else None

    def told_about(self, word):
        """The row of what the user or the guardian said about this thing."""
        for name in (word, word + "s", re.sub(r"s$", "", word)):
            for row in self.known.spots(name, "told"):
                return row
        return None

    def kept_at(self, name):
        """What was said to be at this place: [(thing, words)]."""
        goal = self.place_in("on " + name)
        rows = self.known.spots(kind="told")
        return [(r[1], r[7]) for r in rows if bare(place_of(r[7])).lower() == name.lower()
                or goal is not None and r[3] is not None and math.dist((goal.x, goal.y), (r[3], r[4])) < 1.0]

    @staticmethod
    def listed(things):
        return " and ".join(f"your {n} {be(n)} {w}" for n, w in things)

    def _scan(self, name, now):
        """"Do you see my keys?" Looks with the finder for small things. None: that is not for it."""
        return self.scan and self.scan(name, now)

    def _what_i_learned(self):
        things = sorted({SPOKEN.get(s[1], s[1]) for s in self.known.spots(kind="thing")})
        loose = sorted({s[1] for s in self.known.spots(kind="loose")})
        places = [s[1] for s in self.known.spots(kind="place")]
        ways = sum(1 for n, _ in self.ways.values() if n)
        if not (things or loose or places or ways):
            return ("Nothing yet, besides your home map. Say where you are, for example: I am at the main gate. "
                    "Then walk around, and I learn on the way.")
        parts = []
        if things:
            parts.append("I know where these stand: " + ", ".join(things) + ".")
        if loose:
            parts.append("I last saw: " + ", ".join(re.sub("^my ", "your ", x) for x in loose[:8]) + ".")
        if places:
            parts.append("Places you named: " + ", ".join(places) + ".")
        if ways:
            parts.append(f"And I remember {ways} stretch{'es' if ways > 1 else ''} that you walked.")
        return " ".join(parts)
