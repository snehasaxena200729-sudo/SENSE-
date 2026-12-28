"""Is the way free? Anything that stands in it is found by its distance, also what SENSE has no name for: a wall, a box
on the floor, a stool, a bag.

A depth model tells how far away every point of the picture is. The phone knows how it is held, so each point gets a
place: metres ahead, metres to the right and metres above the floor. Floor points are the way; anything that sticks out
of the floor within the width of the user's body is in the way.

The model's distances are right in proportion, but all of them can be too long or too short. The floor corrects that: the
phone hangs about CAMERA_M above it.
"""
from collections import deque

import numpy as np

CAMERA_M = 1.25            # a phone on the chest
TYPICAL = 0.5              # true metres for one of the model's, for a focal length of one picture width. Measured on photos
BODY_M = 0.32              # this far to each side of the middle is the user's way
HEAD_M = 1.85              # what hangs higher is no obstacle
STICKS_OUT_M = 0.08        # lower than this is a carpet, a door sill or a measuring error...
UNSURE = 0.035             # ...which grows by this for each metre
FAR_M = 3.5
DOUBT_M = 0.36             # things lower than this can be a mistake about the floor
OWN_FEET_M = 0.45          # lower things nearer than this are the user's own feet and legs
STEP = 2                   # every second point of the depth picture is enough
UPRIGHT = np.array([[1.0, 0, 0], [0, 0, -1], [0, 1, 0]])


class Way:
    """What one picture says. metres is None when nothing stands in the way within FAR_M."""
    metres = None
    right = 0.0            # metres to the right of the middle
    top = 0.0              # height of the thing above the floor
    under = 0.0            # height of its lowest point: well above 0 = it hangs or sticks out, like a shelf
    wall = False
    corner = False         # it comes towards the user with a point, like the corner of a table
    box = None             # its place in the picture, as parts of width and height
    doubt = False          # low, and it may as well be the floor itself, see _is_doubtful()
    free_m = None          # the nearest floor to be seen on the user's way
    floor = False          # the floor was seen, so the metres are measured and not only estimated


def _places(depth, focal, pose):
    """Metres ahead, to the right and up from the camera, for each point."""
    h, w = depth.shape
    r = UPRIGHT if pose is None else np.asarray(pose, np.float64).reshape(3, 3)
    look = r @ np.array([0, 0, -1.0])
    flat = np.hypot(look[0], look[1])
    if flat < 0.35:
        return None                                  # the camera looks at the floor or the ceiling
    x = (np.arange(w) - (w - 1) / 2) / focal
    y = -(np.arange(h) - (h - 1) / 2) / focal
    ahead, right = look[:2] / flat, np.array([look[1], -look[0]]) / flat
    out = []
    for axis in (np.array([*ahead, 0]), np.array([*right, 0]), np.array([0, 0, 1.0])):
        cx, cy, cz = axis @ r
        out.append((cx * x[None, :] + cy * y[:, None] - cz) * depth)
    return out


class Eyes:
    """Turns depth pictures into Way. Keeps what it learned about the model's scale on this phone."""

    def __init__(self, camera_m=CAMERA_M):
        self.camera_m, self.scale = camera_m, None
        self.scales = deque(maxlen=40)
        self.ahead = None                            # metres ahead for each point of the last picture

    def look(self, depth, focal, pose=None):
        """depth: metres as the model gives them. focal: of the depth picture, in its own pixels."""
        way = Way()
        places = _places(depth[::STEP, ::STEP].astype(np.float64), focal / STEP, pose)
        if places is None:
            return None
        ahead, right, up = places
        self.scale = self.scale or TYPICAL * focal / depth.shape[1]
        level = self.level = self._level(ahead, right, up)
        floor = self._floor(ahead, right, up, level)
        if floor is not None:
            way.floor = True
            down, slope_a, slope_r = floor
            scale = self.camera_m / down
            self.scales.append(scale)
            self.scale = float(np.median(self.scales))
            height = (up + down - slope_a * ahead - slope_r * right) * scale
        else:
            scale = self.scale
            height = up * scale + self.camera_m
        ahead, right = ahead * scale, right * scale
        self.ahead, self.right, self.height = ahead, right, height
        solid = (height > STICKS_OUT_M + UNSURE * ahead) & (height < HEAD_M) & (ahead > 0.15) & (ahead < FAR_M) & \
            (np.abs(right) < BODY_M)
        solid[:3] = solid[-2:] = False               # the model is often wrong along the edge of the picture
        solid[:, :2] = solid[:, -2:] = False
        if floor is None:                            # without the floor in view, low things can't be told from it
            solid &= height > 0.35
        if floor is not None:
            way_floor = (np.abs(height) < STICKS_OUT_M) & (np.abs(right) < BODY_M) & (ahead > 0)
            if way_floor.sum() > 20:
                way.free_m = float(np.percentile(ahead[way_floor], 3))
            solid &= ~((ahead < OWN_FEET_M) & (height < 0.5))
        self._nearest(way, solid, ahead, right, height, focal / STEP, level)
        if way.floor and way.metres is not None and way.top < DOUBT_M:
            way.doubt = self._is_doubtful(way, solid, level, focal / STEP)
        return way

    def _is_doubtful(self, way, solid, level, focal):
        """In photos of 345 real rooms 25 of 98 low things were not there. Most of those were tiny, or as level as the
        floor with no floor to be seen before them: this finds 18 of 25, and doubts 18 of 73 real ones, which are seen
        better in the next pictures as the user comes nearer."""
        thing = solid & (self.ahead >= way.metres - 0.05) & (self.ahead < way.metres + 0.3)
        if thing.sum() * (way.metres / focal) ** 2 < 0.021:            # square metres
            return True
        before = (np.abs(self.right - way.right) < 0.2) & (self.ahead > way.metres - 0.45) & \
            (self.ahead < way.metres - 0.08) & (self.height < 0.5)
        return bool(before.sum() <= 5 and way.metres < 1.2 and np.median(level[thing]) > 0.79)

    def metres(self, box):
        """How far away the thing in a box is (x1, y1, x2, y2 as parts of the picture)."""
        if self.ahead is None:
            return None
        h, w = self.ahead.shape
        x1, y1, x2, y2 = box
        dx, dy = (x2 - x1) / 5, (y2 - y1) / 5         # its middle: at the rim is what stands behind it
        part = self.ahead[int(max(0, y1 + dy) * h):int(np.ceil(min(1, y2 - dy) * h)),
                          int(max(0, x1 + dx) * w):int(np.ceil(min(1, x2 - dx) * w))]
        return float(np.percentile(part, 30)) if part.size else None

    def edge(self, box, aside=0.6, low=0.3, high=1.15):
        """The nearest part of a table top in a box (as in metres()), no further than [aside] from the user's way:
        (metres ahead, metres to the right, does it end in a corner there), or None. Chairs before it and what stands on it are not taken for it."""
        if self.ahead is None:
            return None
        h, w = self.ahead.shape
        x1, y1, x2, y2 = box
        place = np.s_[int(max(0, y1) * h):int(np.ceil(min(1, y2) * h)), int(max(0, x1) * w):int(np.ceil(min(1, x2) * w))]
        ahead, right, height = self.ahead[place], self.right[place], self.height[place]
        top = (height > low) & (height < high) & (ahead > 0.15) & (self.level[place] > 0.8)
        if top.sum() < 12:
            return None
        tall = np.median(height[top])                            # how high this table is
        top &= np.abs(height - tall) < 0.12
        near = top & (np.abs(right) < aside)
        if near.sum() < 8:
            return None
        first = np.percentile(ahead[near], 4)
        tip = near & (ahead < first + 0.12)
        return float(first), float(np.median(right[tip])), _pointed(ahead[top], right[top])

    @staticmethod
    def _level(ahead, right, up):
        """How level the surface is at each point: 1 = like a floor or a table, 0 = like a wall."""
        p = np.stack([ahead, right, up], -1)
        dx, dy = np.zeros_like(p), np.zeros_like(p)
        dx[:, 2:-2] = p[:, 4:] - p[:, :-4]
        dy[2:-2] = p[4:] - p[:-4]
        n = np.cross(dx, dy)
        return np.abs(n[..., 2]) / np.maximum(np.linalg.norm(n, axis=2), 1e-9)

    def _floor(self, ahead, right, up, level):
        """(metres the floor is below the camera, slope ahead, slope to the right) in the model's metres, or None."""
        flat = (level > 0.85) & (up < 0)
        down = -up[flat] * self.scale / self.camera_m        # 1 = where the floor should be
        low, high = (0.64, 1.4) if len(self.scales) < 10 else (0.76, 1.28)
        good = (down > low) & (down < high)
        if good.sum() < 0.012 * up.size:
            return None
        counts, edges = np.histogram(down[good], bins=38, range=(0.64, 1.4))
        counts = np.convolve(counts, np.ones(5), "same")
        peaks = np.flatnonzero(counts >= 0.4 * counts.max())
        middle = edges[peaks[-1]] + 0.01           # the lowest big one: a bed or a table is higher than the floor
        near = np.abs(down - middle) < 0.12
        a, r, u = ahead[flat][near], right[flat][near], up[flat][near]
        if len(a) < 0.012 * up.size:
            return None
        line = np.stack([np.ones_like(a), a, r], 1)
        fit = np.linalg.lstsq(line, u, rcond=None)[0]
        for _ in range(3):
            off = np.abs(line @ fit - u)
            keep = off < max(2.0 * np.median(off), 0.008 * self.camera_m)
            fit = np.linalg.lstsq(line[keep], u[keep], rcond=None)[0]
        if fit[0] >= 0 or abs(fit[1]) > 0.18 or abs(fit[2]) > 0.18 or not 0.6 < -fit[0] * self.scale / self.camera_m < 1.45:
            return None
        return -fit[0], fit[1], fit[2]

    @staticmethod
    def _nearest(way, solid, ahead, right, height, focal, level):
        near = np.sort(ahead[solid])
        if len(near) < 6:
            return
        # as many points as a thing of 12 x 12 cm has at that distance must lie within 25 cm
        need = np.clip(0.5 * (0.12 * focal / near) ** 2, 6, 150)
        within = np.searchsorted(near, near + 0.25) - np.arange(len(near))
        enough = np.flatnonzero(within >= need)
        if not len(enough):
            return
        first = near[enough[0]]
        thing = solid & (ahead >= first - 0.02) & (ahead < first + 0.3)
        way.metres = float(np.percentile(ahead[thing], 15))
        way.right = float(np.median(right[thing]))
        way.top = float(np.percentile(height[thing], 97))
        rows, columns = np.nonzero(thing)
        h, w = solid.shape
        way.box = (columns.min() / w, rows.min() / h, (columns.max() + 1) / w, (rows.max() + 1) / h)
        # a wall fills the whole way, stands upright and is not low
        wide = np.ptp(np.percentile(right[thing], [3, 97]))
        way.under = float(np.percentile(height[thing], 3))
        way.wall = bool(wide > 1.6 * BODY_M and way.top > 1.2 and np.mean(level[thing] < 0.35) > 0.7)
        if 0.35 < way.top < 1.2:
            rim = (np.abs(height - way.top) < 0.12) & (np.abs(right - way.right) < 0.6) & (ahead < first + 0.6)
            way.corner = _pointed(ahead[rim], right[rim])


def _pointed(ahead, right):
    """Is the nearest part of a rim narrow, and does the rim get wider behind it to both sides?"""
    if len(ahead) < 12:
        return False
    first = np.percentile(ahead, 4)
    tip = right[ahead < first + 0.08]
    middle = np.median(tip)
    behind = right[(ahead > first + 0.15) & (ahead < first + 0.45)]
    return bool(np.ptp(np.percentile(tip, [10, 90])) < 0.3 and len(behind) >= 12
                and np.percentile(behind, 90) > middle + 0.12 and np.percentile(behind, 10) < middle - 0.12)


TABLES = ("dining table", "table", "coffee table", "desk")
STOP_M = 1.15              # "Stop": the next step or the one after
FEET_M = 1.4               # the same for low things, which are soon out of sight
CAREFUL_M = 2.0            # "Careful" while walking...
LED_M, LED_LOW_M = 1.7, 2.1  # "Careful" while SENSE leads the user somewhere: only what is close
LOW_M = 2.7                # ...and earlier for low things: the camera looks over them once they are nearer
STEP_M = 0.65
SMALL_M = 0.18             # what seems lower than this is often only a mark on the floor or a carpet, but can be a small
                           # box: it must look as high each time, and SENSE says "maybe"
LOWEST_M = 0.11
AWAY_M = 0.5               # it must have been this much farther than the last warning before it is said again
FREE_S = 1.5               # ...or the way was free this long
STILL_S = 2.5              # no step for this long = the user stands
BETWEEN_S = 3.0            # between two "careful"s about different things, unless the next one is much nearer
AGAIN_S = 3.0              # "stop" again when the user walks on


class Watch:
    """Makes warnings from Ways. One warning when something comes near, one when the next step would hit it."""

    def __init__(self):
        self.seen = deque(maxlen=6)                 # (time, Way, steps)
        self.warned, self.warned_m, self.warned_at = 0, 0.0, -1e9     # 0 nothing, 1 careful, 2 stop
        self.free_since, self.missing = None, 0
        self.low = None                             # a low thing that will leave the picture: (metres, steps, turned, name, when)
        self.stopped = None                         # (steps, turned) at the last "stop"
        self.steps, self.walked_at = None, -1e9
        self.close_only = False                     # SENSE leads the user somewhere
        self.metres = None                          # what stands in the way now, for the other announcements

    def look(self, way, now, steps=-1, turned=0.0, name=None):
        """way: from Eyes.look, or None when it could not tell. name: what the object finder calls that place.
        Returns (level, sentence) or None. level 2 = stop, 1 = careful."""
        if self.steps is not None and steps != self.steps:
            self.walked_at = now
        self.steps = steps
        walking = now - self.walked_at < STILL_S or steps < 0
        feet = self._at_the_feet(steps, turned, now)
        if feet:
            return feet
        if way is None:
            return None
        self.seen.append((now, way, max(0, steps)))
        self._gone(way, steps)
        # the last two or three pictures, also on a phone that needs a second for each
        lately = max(1.6, 2.2 * (now - self.seen[-2][0])) if len(self.seen) > 1 and now - self.seen[-2][0] < 2.5 else 1.6
        near = [w.metres for t, w, _ in self.seen if w.metres is not None and now - t < lately]
        if way.metres is None or len(near) < 2:
            self.metres = None
            if way.metres is None:
                self.free_since = self.free_since or now
                if now - self.free_since > FREE_S:
                    self.warned = 0
            return None
        self.free_since = None
        metres = self.metres = way.metres
        is_low = way.floor and way.top < 0.5 and not way.wall       # those are checked by their place in the room, below
        if not (is_low and steps >= 0) and sum(m < max(1.35 * metres, metres + 0.4) for m in near) < 2:
            return None                             # one picture alone is not believed
        if self.warned and metres > self.warned_m + AWAY_M:
            self.warned = 0
        sure_low, small = self._low(way, now) if is_low else (True, False)
        if not sure_low:
            return None
        if is_low and not small and metres < 3.2 and steps >= 0:
            sure = metres
            if self.low and abs(turned - self.low[2]) < 25:      # only its far end is in the picture: it is no farther
                sure = min(metres, max(0.3, self.low[0] - (steps - self.low[1]) * STEP_M) + 0.3)
                name = name or self.low[3]
            self.low = (sure, steps, turned, name, now)
        low_m, careful_m = (LED_LOW_M, LED_M) if self.close_only else (LOW_M, CAREFUL_M)
        if small:
            level = 1 if metres <= low_m and walking else 0       # too unsure for "stop"
        else:
            level = 2 if metres <= (FEET_M if is_low else STOP_M) else 1 if metres <= (low_m if is_low else careful_m) and walking else 0
        again = level == 2 and self.warned == 2 and now - self.warned_at > AGAIN_S and self.walked_at > self.warned_at
        if level <= self.warned and not again:
            return None
        if level == 1 and now - self.warned_at < BETWEEN_S and metres > self.warned_m - 0.7:
            return None
        self.warned, self.warned_m, self.warned_at = level, metres, now
        if level == 2:
            self.stopped = (steps, turned)
        return level, self._words(level, way, metres, name, small)

    def between(self, now, steps=-1, turned=0.0):
        """Between two pictures only the steps are counted: a low thing can be at the feet before the next one is measured."""
        return self._at_the_feet(steps, turned, now)

    def again(self):
        """What was warned about could not be said: it is new again."""
        self.warned, self.warned_at = 0, -1e9

    def _low(self, way, now):
        """(is it really there, is it a small one). Low things are where the depth model errs most: they must have been
        in the same place of the room for a few pictures, whatever the user walked in between."""
        here = way.metres + max(0, self.steps) * STEP_M
        same = [w.top for t, w, s in self.seen if w.metres is not None and w.floor and w.top < 0.6 and not w.doubt
                and abs(w.metres + s * STEP_M - here) < 0.55 and now - t < 4.0]
        slow = len(self.seen) > 1 and now - self.seen[-2][0] > 0.8          # each picture took a second
        top = float(np.median(same)) if same else way.top
        if top < SMALL_M:                                                   # each time about as high
            return top >= LOWEST_M and len(same) >= 3 and np.ptp(same) < 0.12, True
        return len(same) >= (2 if slow or top >= 0.35 else 3), False

    def _gone(self, way, steps):
        """Is there free floor where the low thing should be? Then it was a mistake, or somebody took it away."""
        if self.low is None or not way.floor or way.free_m is None:
            return
        left = self.low[0] - (steps - self.low[1]) * STEP_M
        if left > way.free_m + 0.25 and (way.metres is None or way.metres > left + 0.8):
            self.missing += 1
            if self.missing >= 2:
                self.low = None
        else:
            self.missing = 0

    def _at_the_feet(self, steps, turned, now):
        """A box on the floor is below the picture when the user is about to walk into it."""
        if self.low is None or steps < 0:
            return None
        metres, then, heading, name, seen = self.low
        if abs(turned - heading) > 25:              # the user goes another way
            self.low = None
            return None
        left = metres - (steps - then) * STEP_M
        if left > FEET_M or now - seen < 0.7:
            return None
        self.low = None
        if left < -0.7 or self.stopped and steps - self.stopped[0] <= 2 and abs(turned - self.stopped[1]) < 25:
            return None                             # "stop" was just said for it
        self.warned = 2
        self.warned_m, self.warned_at = max(left, 0.3), now
        return 2, f"Stop. {(name or 'something low').capitalize()} at your feet"

    @staticmethod
    def _words(level, way, metres, name, small=False):
        if way.wall and name not in ("door", "refrigerator", "person"):
            what = "wall"
        elif way.corner and (way.top > 0.55 or name in TABLES):
            table = name in TABLES or name is None and 0.6 < way.top < 0.9
            what = "table corner" if table else "sharp corner" if name is None else f"corner of the {name}"
        elif name:
            what = name
        elif way.top < 0.5 and way.floor:
            what = "something low on the floor" if not small else "maybe something small on the floor"
        elif way.under > 0.9:
            what = "something at chest height" if way.under < 1.3 else "something at head height"
        else:
            what = "something"
        side = "" if abs(way.right) < 0.12 else ", a little to the right" if way.right > 0 else ", a little to the left"
        if level == 2:
            return f"Stop. {what.capitalize()} right in front of you"
        return f"Careful, {what} {max(1, round(metres * 3.28))} feet ahead{side}"
