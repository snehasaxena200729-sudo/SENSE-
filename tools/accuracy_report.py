"""
tools/accuracy_report.py - how often SENSE is RIGHT, in percentages.

Two ways to run it:

1. Simulated (runs anywhere, no camera, ~2 minutes). 10,000 cases per area:

       python tools/accuracy_report.py                 # all four areas, 10,000 cases each
       python tools/accuracy_report.py --cases 2000 --seed 7
       python tools/accuracy_report.py --only objects personal

   objects   one object tracked over 30-150 frames while the detector flips its
             class (phone <-> remote, cup <-> bowl ...) on up to 35% of frames.
             Frame accuracy of the raw detector class vs SENSE's held class
             (class_vote.py).
   personal  "this is my phone", then 40-120 frames with phone/remote flips,
             light changes, camera movement, and often another phone that is not
             yours in view. How many frames say "my phone" on YOUR phone, and how
             many times the OTHER phone is wrongly called "my phone".
   rooms     a home of 2-8 taught rooms (synthetic image fingerprints with noise,
             blur and glimpses of other rooms) and a walk through them. Every
             answer is: right ("You are in X"), "I think" right, unsure, or WRONG.
   nav       directions on Sneha's floor plan: a simulated person who follows
             each instruction (camera heading with noise and drift). Did they
             arrive? Plus 10,000 spoken start answers ("I'm in the room on the
             bed", "near the mandir", Whisper-style noise): understood correctly?

   These numbers are from SIMULATIONS of the camera and the detector. They test
   SENSE's own logic. They are NOT the accuracy of the camera in your house.

2. Your own clips on the Mac (real camera + real YOLO, needs ultralytics):

       python tools/accuracy_report.py record phone.mp4 --seconds 20
       python tools/accuracy_report.py clip phone.mp4 --expect "cell phone"
       python tools/accuracy_report.py clip phone.mp4 --expect "cell phone" --item "my phone"

   `record` saves the camera to a file (hold your phone in view, turn it, move it).
   `clip` runs YOLO + ByteTrack on every frame, like SENSE does, and reports for
   the object you name: in how many frames it was found at all, how many frames
   the raw detector got the class right, and how many SENSE's held class got
   right. With --item it also teaches the item on the first clear frame and
   reports how many frames say "my phone".

   Room recognition on your own photos: tools/mapping_eval.py.

Exit code 0 when the safety bars hold (no WRONG "You are in X", other phone
never called yours in more than 0.5% of frames); 1 otherwise.
"""
import argparse
import json
import os
import random
import sys
import time

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "tests"))

from class_vote import ClassVote  # noqa: E402

CONFUSED = [("cell phone", "remote"), ("cup", "bowl"), ("bottle", "vase"), ("chair", "couch"),
            ("laptop", "tv"), ("book", "cell phone"), ("remote", "cell phone"), ("handbag", "backpack")]


def pct(a, b):
    return 100.0 * a / b if b else 0.0


# ---------------------------------------------------------------- objects
def run_objects(n, rng):
    raw_ok = held_ok = frames = 0
    tracks_perfect_raw = tracks_perfect_held = 0
    for _ in range(n):
        true, other = rng.choice(CONFUSED)
        flip = rng.uniform(0.0, 0.35)
        vote = ClassVote()
        t, bad_raw, bad_held = 0.0, 0, 0
        burst = 0
        for k in range(rng.randint(30, 150)):
            t += rng.uniform(0.05, 0.12)
            if burst > 0:
                cls, burst = other, burst - 1
            elif rng.random() < flip:
                cls = other
                if rng.random() < 0.2:
                    burst = rng.randint(1, 2)          # two or three odd frames in a row
            else:
                cls = true
            conf = rng.uniform(0.40, 0.90) if cls == true else rng.uniform(0.25, 0.70)
            held = vote.update(7, cls, conf, t, fresh=rng.random() < 0.8)
            if k < 2:
                continue                                # first frames: nothing to hold yet
            frames += 1
            raw_ok += cls == true
            held_ok += held == true
            bad_raw += cls != true
            bad_held += held != true
        tracks_perfect_raw += bad_raw == 0
        tracks_perfect_held += bad_held == 0
    return {
        "cases": n, "frames": frames,
        "raw_frame_accuracy": pct(raw_ok, frames),
        "held_frame_accuracy": pct(held_ok, frames),
        "raw_tracks_never_wrong": pct(tracks_perfect_raw, n),
        "held_tracks_never_wrong": pct(tracks_perfect_held, n),
    }


# ---------------------------------------------------------------- personal
def run_personal(n, rng):
    from personal.config import PersonalConfig
    from personal.matcher import PersonalMatcher
    from personal_sim import LOOKS, chroma_signature, render

    nrng = np.random.default_rng(rng.randint(0, 2**31))
    looks = sorted(LOOKS)
    # Light changes slowly within a scene (clouds, you move nearer a window), and
    # sometimes all at once (a lamp is switched on). Looks are pre-rendered per
    # light level, then each case drifts through the levels.
    levels = [round(0.70 + 0.025 * i, 3) for i in range(25)]          # 0.70 .. 1.30
    pool = {lk: {lv: [chroma_signature(render(lk, nrng, light=lv)) for _ in range(6)] for lv in levels}
            for lk in looks}

    def look(lk, li):
        return rng.choice(pool[lk][levels[li]])
    cfg = PersonalConfig()
    mine_frames = mine_named = other_frames = other_named = 0
    locked_in = []                     # frames until "my phone" first appears after teaching
    lost_after_lock = 0
    light_jumps = [0]
    for case in range(n):
        m = PersonalMatcher(f"s{case}", cfg)
        mine_look = rng.choice(looks)
        decoy = rng.random() < 0.6
        other_look = rng.choice([lk for lk in looks if lk != mine_look]) if decoy else None
        flip = rng.uniform(0.0, 0.35)
        t = 1000.0
        a_mine, a_other = rng.uniform(-30, 30), rng.uniform(40, 120) * rng.choice([-1, 1])
        li = rng.randrange(4, len(levels) - 4)           # this scene's light
        m.label(1, "phone", look(mine_look, li), a_mine, t, True)
        m.end_frame(t, True)
        m.teach("my phone", "phone", look(mine_look, li), 1, a_mine, t)
        first, seen_lock = None, False
        for k in range(rng.randint(40, 120)):
            t += 0.1
            stable = rng.random() > 0.1
            heading_noise = rng.gauss(0, 2)
            if rng.random() < 0.15:                          # slow drift of the light
                li = min(len(levels) - 1, max(0, li + rng.choice([-1, 1])))
            if rng.random() < 0.002:                         # a lamp switched on or off
                li = rng.randrange(len(levels))
                light_jumps[0] += 1
            cat = "remote" if rng.random() < flip else "phone"
            name = m.label(1, cat, look(mine_look, li), a_mine + heading_noise, t, stable)
            mine_frames += 1
            mine_named += name == "my phone"
            if name == "my phone":
                seen_lock = True
                first = k if first is None else first
            elif seen_lock:
                lost_after_lock += 1
            if decoy:
                cat2 = "remote" if rng.random() < flip else "phone"
                name2 = m.label(2, cat2, look(other_look, li), a_other + heading_noise, t, stable)
                other_frames += 1
                other_named += name2 == "my phone"
            m.end_frame(t, stable)
        locked_in.append(first if first is not None else 999)
    return {
        "cases": n,
        "my_phone_frames_named": pct(mine_named, mine_frames),
        "other_phone_called_mine": pct(other_named, other_frames),
        "other_phone_frames": other_frames,
        "other_phone_wrong_frames": other_named,
        "frames_lost_after_lock": pct(lost_after_lock, mine_frames),
        "named_from_first_frame": pct(sum(1 for f in locked_in if f == 0), n),
        "sudden_light_changes": light_jumps[0],
    }


# ---------------------------------------------------------------- rooms
def run_rooms(n, rng):
    """Same simulated homes as tools/stress_mapping.py (RECOGNISE), scored by what
    the right answer is: in a taught room, its name; in an untaught place (a
    corridor, a friend's house), NOT naming a room."""
    from stress_mapping import CFG, unit
    from mapping.recognise import UNKNOWN, Recogniser, RoomModel

    c = dict(room_checks=0, sure_right=0, think_right=0, unsure_in_room=0, wrong_in_room=0,
             think_wrong=0, untaught_checks=0, untaught_quiet=0, untaught_named=0, wrong_sure=0)
    for _ in range(n):
        nrng = np.random.default_rng(rng.randint(0, 2**31))
        dim, n_rooms = 128, rng.randint(2, 8)
        protos = [unit(nrng.normal(size=dim)) for _ in range(n_rooms + 3)]
        shared = unit(nrng.normal(size=dim))
        noise = rng.uniform(0.6, 1.1)

        def view(room):
            return unit(1.2 * shared + protos[room] + noise * unit(nrng.normal(size=dim)))
        rec = Recogniser(CFG)
        rec.set_rooms([RoomModel(i, f"r{i}", [{"emb": view(i), "pts": None, "des": None, "landmarks": []}
                                              for _ in range(rng.randint(8, 18))]) for i in range(n_rooms)])
        where, settled = rng.randrange(n_rooms + 3), 99
        for step in range(rng.randint(10, 60)):
            if rng.random() < 0.08:
                where, settled = rng.randrange(n_rooms + 3), 0
            settled += 1
            if settled <= 2:
                seen = rng.choice([where, rng.randrange(n_rooms + 3), "junk"])
            else:
                u = rng.random()
                seen = "junk" if u < 0.10 else rng.randrange(n_rooms + 3) if u < 0.13 else where
            emb = unit(nrng.normal(size=dim)) if seen == "junk" else view(seen)
            rec.update(emb, None, None, set(), step)
            if settled < 5:
                continue
            state, p = rec.best()
            named = state is not None and state != UNKNOWN and p >= CFG.likely_prob
            sure = named and p >= CFG.sure_prob and rec.verified(state)
            truth = where if where < n_rooms else None
            if sure and state != truth:
                c["wrong_sure"] += 1
            if truth is None:
                c["untaught_checks"] += 1
                c["untaught_quiet"] += not named
                c["untaught_named"] += named
                continue
            c["room_checks"] += 1
            if sure and state == truth:
                c["sure_right"] += 1
            elif named and state == truth:
                c["think_right"] += 1
            elif named:
                c["think_wrong"] += 1
            else:
                c["unsure_in_room"] += 1
    rc, uc = c["room_checks"], c["untaught_checks"]
    return {
        "cases": n, "checks": rc + uc, "room_checks": rc, "untaught_checks": uc,
        "sure_right": pct(c["sure_right"], rc), "think_right": pct(c["think_right"], rc),
        "unsure": pct(c["unsure_in_room"], rc), "think_wrong": pct(c["think_wrong"], rc),
        "untaught_quiet": pct(c["untaught_quiet"], uc), "untaught_named": pct(c["untaught_named"], uc),
        "WRONG_sure": pct(c["wrong_sure"], rc + uc), "WRONG_sure_count": c["wrong_sure"],
    }


# ---------------------------------------------------------------- navigation
START_TEMPLATES = ["{p}", "i am at {p}", "i'm near {p}", "at {p}", "i am in {r} near {p}",
                   "i'm in {r} on {p}", "near {p} in {r}", "standing next to {p}", "{p} please",
                   "right now i am at {p}", "ok i'm at {p}"]


def run_nav(n, rng):
    import stress_navigation as sn
    from mapping.floorplan import FloorPlan
    from mapping.navigate import Navigator

    arrived = failed = 0
    for _ in range(n):
        ok, _info = sn.case_walk(rng)
        arrived += ok
        failed += not ok
    plan = FloorPlan.load()
    places = [p["name"] for p in plan.places.values()]
    goals = [r["name"] for r in plan.rooms.values()]
    right = asked = wrong = 0
    examples = []
    for _ in range(n):
        p = rng.choice(places)
        pm = plan.find(p)
        room = pm.room
        spoken_p = sn.say_place(rng, p)[0]
        spoken_r = "my room" if room == "my room" else ("my parents room" if room.startswith("parents")
                                                        else f"the {room}")
        said = rng.choice(START_TEMPLATES).format(p=spoken_p, r=spoken_r)
        goal = rng.choice([g for g in goals if g != room] or goals)
        nav = Navigator(plan)
        nav.go(plan.find(goal))
        out = nav.control(sn.hear(said)) or ""
        if nav.state == "guiding" or "already" in out:
            start = getattr(nav, "start", None)
            if "already" in out or (start is not None and start.name == pm.name):
                right += 1
            else:
                wrong += 1
                if len(examples) < 15:
                    examples.append(f"{said!r} -> {start.name if start else None} (meant {pm.name})")
        elif out.startswith("Which "):
            asked += 1
        else:
            wrong += 1
            if len(examples) < 15:
                examples.append(f"{said!r} -> {out[:60]!r} (meant {pm.name})")
    return {
        "examples_not_understood": examples,
        "walks": n, "arrived": pct(arrived, n), "walks_failed": failed,
        "start_answers": n, "start_understood": pct(right, n), "start_asked_which": pct(asked, n),
        "start_not_understood": pct(wrong, n),
    }


# ---------------------------------------------------------------- report
def report(res):
    lines = ["", "================ SENSE ACCURACY (simulated) ================"]
    if "objects" in res:
        o = res["objects"]
        lines += [f"Object class held steady   ({o['cases']:,} tracks, {o['frames']:,} frames, up to 35% flips)",
                  f"   detector alone, frames right ........ {o['raw_frame_accuracy']:6.2f} %",
                  f"   SENSE (held class), frames right .... {o['held_frame_accuracy']:6.2f} %",
                  f"   tracks with NO wrong frame: detector {o['raw_tracks_never_wrong']:.1f} %, "
                  f"SENSE {o['held_tracks_never_wrong']:.1f} %"]
    if "personal" in res:
        p = res["personal"]
        lines += [f"\"My phone\"                  ({p['cases']:,} cases, phone/remote flips, light changes)",
                  f"   frames your phone is named .......... {p['my_phone_frames_named']:6.2f} %",
                  f"   named from the first frame .......... {p['named_from_first_frame']:6.2f} %",
                  f"   frames lost once named .............. {p['frames_lost_after_lock']:6.2f} %",
                  f"   OTHER phone called yours ............ {p['other_phone_called_mine']:6.3f} % "
                  f"({p['other_phone_wrong_frames']} of {p['other_phone_frames']:,} frames)"]
    if "rooms" in res:
        r = res["rooms"]
        lines += [f"Room recognition            ({r['cases']:,} homes, {r['checks']:,} answers)",
                  f"   in a taught room ({r['room_checks']:,} answers):",
                  f"     \"You are in X\", right ............. {r['sure_right']:6.2f} %",
                  f"     \"I think you are in X\", right ...... {r['think_right']:6.2f} %",
                  f"     \"I'm not sure\" .................... {r['unsure']:6.2f} %",
                  f"     \"I think\", wrong ................... {r['think_wrong']:6.2f} %",
                  f"   in a place you never taught ({r['untaught_checks']:,} answers):",
                  f"     no room named (right) .............. {r['untaught_quiet']:6.2f} %",
                  f"     \"I think you are in X\" ............. {r['untaught_named']:6.2f} %",
                  f"   \"You are in X\", WRONG (any) .......... {r['WRONG_sure']:6.3f} % ({r['WRONG_sure_count']})"]
    if "nav" in res:
        v = res["nav"]
        lines += [f"Home directions             ({v['walks']:,} walks, {v['start_answers']:,} start answers)",
                  f"   walks that arrived .................. {v['arrived']:6.2f} %",
                  f"   start answer understood ............. {v['start_understood']:6.2f} %",
                  f"   asked \"which one?\" (bed, sofa...) .... {v['start_asked_which']:6.2f} %",
                  f"   start answer not understood ......... {v['start_not_understood']:6.2f} %"]
    lines += ["",
              "Simulated camera and detector: this measures SENSE's logic, not the camera in",
              "your house. For that, record clips:  python tools/accuracy_report.py record ...", ""]
    return "\n".join(lines)


def safety_ok(res):
    ok = True
    if "rooms" in res and res["rooms"]["WRONG_sure_count"]:
        ok = False
    if "personal" in res and res["personal"]["other_phone_called_mine"] > 0.5:
        ok = False
    if "nav" in res and res["nav"]["walks_failed"]:
        ok = False
    return ok


def simulate(args):
    rng = random.Random(args.seed)
    areas = {"objects": run_objects, "personal": run_personal, "rooms": run_rooms, "nav": run_nav}
    res = {}
    for name in args.only or list(areas):
        t0 = time.time()
        sys.stdout.write(f"== {name}: {args.cases:,} cases ... ")
        sys.stdout.flush()
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()):     # SENSE's own prints
            res[name] = areas[name](args.cases, rng)
        print(f"{time.time() - t0:.0f} s")
    print(report(res))
    if args.json:
        with open(args.json, "w") as f:
            json.dump(res, f, indent=2)
    ok = safety_ok(res)
    print("RESULT:", "PASS" if ok else "FAIL", f"({args.cases:,} cases per area)")
    return 0 if ok else 1


# ---------------------------------------------------------------- real clips
def record(args):
    import cv2
    cap = cv2.VideoCapture(args.camera)
    if not cap.isOpened():
        print("Could not open the camera.")
        return 1
    fps = 15.0
    ok, frame = cap.read()
    if not ok:
        print("The camera gave no picture.")
        return 1
    h, w = frame.shape[:2]
    out = cv2.VideoWriter(args.out, cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    print(f"Recording {args.seconds} s to {args.out} ...")
    end = time.time() + args.seconds
    while time.time() < end and ok:
        out.write(frame)
        time.sleep(max(0.0, 1.0 / fps - 0.005))
        ok, frame = cap.read()
    out.release()
    cap.release()
    print("Saved.")
    return 0


def _box_iou(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / ua if ua > 0 else 0.0


def score_clip(frames_dets, expect, item=None, sig_of=None, confusable=("remote", "cell phone")):
    """frames_dets: per frame, a list of (track_id, class, conf, box, crop or None).
    Follows the one object you named: the box of that class (or a class the
    detector confuses it with) that best continues the previous one."""
    from personal.config import PersonalConfig
    from personal.matcher import PersonalMatcher

    alts = {expect} | ({c for c in confusable if c != expect} if expect in confusable else set())
    vote = ClassVote()
    cat = {"cell phone": "phone"}.get(expect, expect)
    m = PersonalMatcher("clip", PersonalConfig()) if item else None
    taught = False
    last_box = None
    n = found = raw_ok = held_ok = named = after_teach = 0
    for k, dets in enumerate(frames_dets):
        n += 1
        t = k / 15.0
        held_of = {}
        for tid, cls, conf, box, _crop in dets:
            held_of[tid] = vote.update(tid, cls, conf, t)
        cands = [d for d in dets if d[1] in alts or held_of.get(d[0]) in alts]
        if last_box is not None and cands:
            cands.sort(key=lambda d: -_box_iou(d[3], last_box))
        elif cands:
            cands.sort(key=lambda d: -d[2])
        if not cands:
            if m is not None:
                m.end_frame(t, True)
            continue
        tid, cls, conf, box, crop = cands[0]
        last_box = box
        found += 1
        raw_ok += cls == expect
        held_ok += held_of[tid] == expect
        if m is not None:
            sig = sig_of(crop) if (sig_of and crop is not None) else None
            label_cat = {"cell phone": "phone"}.get(held_of[tid], held_of[tid])
            if not taught and cls == expect and conf >= 0.5 and sig is not None:
                m.label(tid, cat, sig, 0.0, t, True)
                m.end_frame(t, True)
                m.teach(item, cat, sig, tid, 0.0, t)
                taught = True
                continue
            if taught:
                after_teach += 1
                named += m.label(tid, label_cat, sig, 0.0, t, True) == item
            m.end_frame(t, True)
    res = {"frames": n, "found": pct(found, n), "raw_right": pct(raw_ok, found),
           "held_right": pct(held_ok, found)}
    if item:
        res["item_named"] = pct(named, after_teach) if taught else None
    return res


def clip(args):
    import cv2
    try:
        from ultralytics import YOLO
    except ImportError:
        print("This needs ultralytics (the same as SENSE): pip install ultralytics")
        return 1

    def sig_of(crop):
        if crop is None or crop.size == 0 or crop.shape[0] < 25 or crop.shape[1] < 25:
            return None
        ycrcb = cv2.cvtColor(cv2.resize(crop, (60, 80)), cv2.COLOR_BGR2YCrCb)
        hist = cv2.calcHist([ycrcb], [1, 2], None, [16, 20], [0, 256, 0, 256])
        cv2.normalize(hist, hist, 0, 1, cv2.NORM_MINMAX)
        return hist.astype(np.float32)

    model = YOLO(args.model)
    names = model.names
    if args.expect not in names.values():
        print(f"'{args.expect}' is not a YOLO class. Some: cell phone, remote, cup, bottle, laptop, book.")
        return 1
    cap = cv2.VideoCapture(args.video)
    frames = []
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        r = model.track(frame, persist=True, conf=0.10, tracker="bytetrack.yaml", verbose=False)[0]
        dets = []
        if r.boxes is not None and r.boxes.id is not None:
            for b in r.boxes:
                x1, y1, x2, y2 = map(int, b.xyxy[0])
                dets.append((int(b.id[0]), names[int(b.cls[0])], float(b.conf[0]), (x1, y1, x2, y2),
                             frame[max(0, y1):y2, max(0, x1):x2].copy() if args.item else None))
        frames.append(dets)
    cap.release()
    if not frames:
        print("No frames in the clip.")
        return 1
    res = score_clip(frames, args.expect, args.item, sig_of)
    print(f"\n{args.video}: {res['frames']} frames")
    def line(label, text):
        print(f"   {label} {'.' * max(3, 34 - len(label))} {text}")
    line(f"{args.expect} found in", f"{res['found']:6.2f} % of frames")
    line("detector class right", f"{res['raw_right']:6.2f} % of those")
    line("SENSE held class right", f"{res['held_right']:6.2f} % of those")
    if args.item:
        v = res["item_named"]
        line(f'"{args.item}" named', f"{v:6.2f} % of frames after teaching" if v is not None
             else "never taught (no clear frame)")
    return 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["record"]:
        ap = argparse.ArgumentParser(prog="accuracy_report.py record")
        ap.add_argument("out")
        ap.add_argument("--seconds", type=float, default=20)
        ap.add_argument("--camera", type=int, default=0)
        return record(ap.parse_args(argv[1:]))
    if argv[:1] == ["clip"]:
        ap = argparse.ArgumentParser(prog="accuracy_report.py clip")
        ap.add_argument("video")
        ap.add_argument("--expect", required=True, help='YOLO class, e.g. "cell phone"')
        ap.add_argument("--item", help='also teach and score a personal item, e.g. "my phone"')
        local = os.path.join(ROOT, "yolov8s.pt")
        ap.add_argument("--model", default=local if os.path.exists(local) else "yolov8s.pt",
                        help="the same model as SENSE (yolov8s.pt, downloaded by ultralytics if missing)")
        return clip(ap.parse_args(argv[1:]))
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--cases", type=int, default=10_000)
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--only", nargs="+", choices=["objects", "personal", "rooms", "nav"])
    ap.add_argument("--json", help="also write the numbers to this file")
    return simulate(ap.parse_args(argv))


if __name__ == "__main__":
    sys.exit(main())
