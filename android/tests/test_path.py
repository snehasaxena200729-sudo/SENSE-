"""phone_path.py in made-up rooms: a user walks towards things, the phone sees true distances with the depth model's
typical mistakes (a wrong scale, bumps, blur). How good the model itself is was measured on real rooms, see
tools/export_phone_models.py.

    python -m unittest test_path
"""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app", "src", "main", "python"))
import phone_path  # noqa: E402

W, H, FOCAL = 252, 336, 252 / 2 / np.tan(np.radians(27))          # a phone's camera sees 54 degrees across
SPEED, LOOKS = 0.8, 3.0                                           # metres and looks a second
WALL = 9.0


def tilt(pitch, roll, heading=0.0):
    """The phone's rotation matrix. pitch: degrees the camera looks down. roll: turned like a wheel."""
    p, r, h = np.radians([pitch, roll, heading])
    up = np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], float)
    down = np.array([[1, 0, 0], [0, np.cos(p), np.sin(p)], [0, -np.sin(p), np.cos(p)]])
    wheel = np.array([[np.cos(r), -np.sin(r), 0], [np.sin(r), np.cos(r), 0], [0, 0, 1]])
    turn = np.array([[np.cos(h), np.sin(h), 0], [-np.sin(h), np.cos(h), 0], [0, 0, 1]])
    return turn @ down @ up @ wheel


def depth(boxes, at, pose, camera=1.25):
    """The distance picture of a room 5 m wide with [boxes] (x1, x2, y1, y2, z1, z2), seen from (0, at, camera)."""
    x = (np.arange(W) - (W - 1) / 2) / FOCAL
    y = -(np.arange(H) - (H - 1) / 2) / FOCAL
    rays = np.stack([np.broadcast_to(x, (H, W)), np.broadcast_to(y[:, None], (H, W)), -np.ones((H, W))], -1) @ np.asarray(pose).T
    rays = np.where(np.abs(rays) < 1e-9, 1e-9, rays)
    start = np.array([0, at, camera])
    best = np.full((H, W), 60.0)
    for x1, x2, y1, y2, z1, z2 in boxes + [(-9, 9, -9, 60, -1, 0), (-9, 9, -9, 60, 2.7, 3), (-9, -2.5, -9, 60, 0, 3),
                                           (2.5, 9, -9, 60, 0, 3)]:
        a = (np.array([x1, y1, z1]) - start) / rays
        b = (np.array([x2, y2, z2]) - start) / rays
        near, far = np.minimum(a, b).max(-1), np.maximum(a, b).min(-1)
        hit = (near < far) & (near > 0.02)
        best = np.where(hit & (near < best), near, best)
    return best                                                    # = metres along the camera's axis, the rays have z = -1


def model(true, rng, scale):
    """What the depth model makes of it."""
    import cv2
    bumps = cv2.resize(rng.normal(0, 0.03, (7, 5)).astype(np.float32), (W, H), interpolation=cv2.INTER_CUBIC)
    return cv2.GaussianBlur((true * scale * (1 + bumps)).astype(np.float32), (0, 0), 2.0)


def walk(boxes, rng, metres=5.0, speed=SPEED, name=None, **camera):
    """Walks [metres] straight ahead. Returns [(metres walked, level, sentence)]."""
    eyes, watch, said = phone_path.Eyes(), phone_path.Watch(), []
    scale = rng.uniform(1.4, 2.6)
    pitch, roll = rng.uniform(-8, 15), rng.uniform(-6, 6)
    height = camera.get("height", rng.uniform(1.12, 1.38))
    for i in range(int(metres / speed * LOOKS) if speed else 30):
        now, at = i / LOOKS, i / LOOKS * speed
        sway = np.sin(now * 6) * 2.5
        pose = tilt(pitch + sway, roll + sway / 2, 0)
        way = eyes.look(model(depth(boxes, at, pose, height), rng, scale), FOCAL, pose)
        warning = watch.look(way, now, int(at / 0.65), 0.0, name)
        if warning:
            said.append((at, *warning))
    return said


class Path(unittest.TestCase):
    N = int(os.environ.get("SENSE_WALKS", 6))

    def ahead(self, make, words, before, stop=True, **k):
        """Of N walks towards the thing that make(rng) puts 4 m ahead, all must be warned [before] metres ahead of it."""
        late = []
        for seed in range(self.N):
            rng = np.random.default_rng(seed)
            said = walk(make(rng), rng, **k)
            first = [at for at, _, text in said if any(w in text.lower() for w in words)]
            stops = [at for at, level, _ in said if level == 2]
            if not first or 4 - first[0] < before or stop and not (stops and 0.3 <= 4 - stops[0] <= 1.7):
                late.append((seed, said))
        self.assertLessEqual(len(late), self.N // 6, late)

    def test_wall(self):
        self.ahead(lambda rng: [(-9, 9, 4, 5, 0, 3)], ["wall", "something"], 1.3)

    def test_wall_is_called_a_wall(self):
        said = [walk([(-9, 9, 4, 5, 0, 3)], np.random.default_rng(s)) for s in range(self.N)]
        self.assertGreater(np.mean([any("wall" in t.lower() for _, _, t in one) for one in said]), 0.8)

    def test_small_box_on_the_floor(self):
        self.ahead(lambda rng: [(x := rng.uniform(-0.3, 0.05), x + 0.25, 4, 4.25, 0, 0.22)], ["low", "something"], 1.3)

    def test_stool(self):
        self.ahead(lambda rng: [(x := rng.uniform(-0.3, 0), x + 0.32, 4, 4.32, 0, 0.45)], ["low", "something"], 1.3)

    def test_table_corner(self):
        """A table whose corner reaches into the way."""
        self.ahead(lambda rng: [(-0.1, 1.2, 4, 4.8, 0.70, 0.75), (-0.05, 0, 4.05, 4.1, 0, 0.7)], ["corner", "something"], 1.2)

    def test_shelf_at_head_height(self):
        self.ahead(lambda rng: [(-0.6, 0.6, 4, 4.4, 1.4, 1.7)], ["something", "head", "chest"], 1.2)

    def test_free_way(self):
        """Things beside the way, and a wall far ahead."""
        false = []
        for seed in range(self.N):
            rng = np.random.default_rng(seed)
            false += walk([(0.7, 1.5, 2, 3, 0, 0.8), (-1.6, -0.75, 3, 4, 0, 0.45), (-9, 9, 9, 10, 0, 3)], rng, 4.0)
        self.assertLessEqual(len(false), self.N // 6, false)

    def test_standing_still_is_quiet(self):
        for seed in range(self.N):
            said = walk([(-9, 9, 0.8, 1, 0, 3)], np.random.default_rng(seed), speed=0)
            self.assertLessEqual(len(said), 1, said)
            self.assertTrue(said and said[0][1] == 2, said)

    def test_nearest_first(self):
        """A box at 2.5 m in front of a cupboard at 4 m."""
        for seed in range(self.N):
            said = walk([(-0.15, 0.15, 2.5, 2.8, 0, 0.25), (-1, 1, 4, 5, 0, 2)], np.random.default_rng(seed), 1.6)
            self.assertTrue(said and said[0][0] < 1.5 and "low" in said[0][2], (seed, said))

    def test_name(self):
        said = walk([(-0.2, 0.2, 4, 4.4, 0, 0.9)], np.random.default_rng(1), name="chair")
        self.assertIn("chair", said[0][2])


if __name__ == "__main__":
    unittest.main()
