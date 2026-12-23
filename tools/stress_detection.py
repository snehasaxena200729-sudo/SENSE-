"""
tools/stress_detection.py - 10,000 detection cases: how often SENSE sees, names,
places and announces things correctly, and where it goes wrong.

    python tools/stress_detection.py                    # all areas, ~10,000 cases, ~12 min on a laptop CPU
    python tools/stress_detection.py --logic-only       # no model runs (~20 s); used by run_checks.py
    python tools/stress_detection.py --only images colour
    python tools/stress_detection.py --household-model models/household.pt   # Sneha's real model
    python tools/stress_detection.py --json out.json --report report.md

Areas and case counts (default):

  images    2,048  128 COCO photos x 16 conditions, REAL yolov8s + a second model
                   through household.py + household.Merger       (tools/detect_images.py)
  frames      384  frame_pick.py before/after: sharpest-frame pick while walking, low-light averaging
  tracking    120  moving-camera clips, REAL ByteTrack: track id changes per object
  merge     1,800  household.Merger invariants on simulated two-model boxes
  colour    2,016  9 colours x 7 lights, the REAL colour classifier + read_colour()
  distance  2,016  pinhole-camera cases through distance.py
  scene     1,200  random frames through interactive/scene.py (SENSE_SCENE=on)
  announce  2,000  the "is it real?" gate before an object is said or remembered (1,800)
                   and notifier.py cooldowns / safety first (200 runs of 120 s)
                   (merge/colour/distance/announce: tools/detect_logic.py)

What it reports: accuracy per area, per condition and per class, and the most
common FAILURE PATTERNS (grouped), so a number always comes with a reason.

Exit code 1 only when a SAFETY bar breaks (these must hold on every case):
  * after the two-model merge, no object is left as two boxes
  * merge invariants (one id per thing, the stronger score kept, nothing invented)
  * nothing further than 1.2 m is ever called "within arm's reach"
  * a phantom box (low score, or one lucky frame) is never confirmed
  * the same sentence is never repeated inside its cooldown; safety never waits

The image numbers are COCO photos with simulated conditions, not your house:
they show which conditions hurt, not the exact accuracy at home.
"""
import argparse
import json
import os
import random
import sys
import time
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import detect_logic as L  # noqa: E402

AREAS = ("images", "tracking", "frames", "merge", "colour", "distance", "announce", "scene")


def pct(a, b):
    return f"{100.0 * a / b:5.1f}%" if b else "   n/a"


class Report:
    def __init__(self):
        self.lines = []
        self.safety = []          # (bar, ok, detail)
        self.cases = Counter()
        self.data = {}

    def p(self, s=""):
        print(s, flush=True)
        self.lines.append(s)

    def bar(self, name, ok, detail=""):
        self.safety.append((name, ok, detail))


# ------------------------------------------------------------------ images
def area_images(rep, cases):
    objs = [o | {"cond": c["cond"]} for c in cases for o in c["objects"] if not o["small"]]
    small = sum(1 for c in cases for o in c["objects"] if o["small"])
    rep.cases["images"] = len(cases)
    rep.p(f"\n== images: {len(cases)} cases (photo x condition), {len(objs)} labelled SENSE objects "
          f"(+{small} smaller than {24} px, not counted)")
    rep.p("   Found = a box of the right SENSE class, IoU >= 0.5, at SENSE's announce threshold.")
    rep.p(f"   {'condition':16s} {'COCO':>7s} {'merged':>7s} {'boxed*':>7s} {'wrong boxes':>12s} {'dups':>5s}")
    by = defaultdict(list)
    for o in objs:
        by[o["cond"]].append(o)
    base = None
    per_cond = {}
    for cond in dict.fromkeys(c["cond"] for c in cases):
        os_ = by[cond]
        cc = [c for c in cases if c["cond"] == cond]
        wrong = sum(len(c["wrong"]) for c in cc)
        dups = sum(c["dups"] for c in cc)
        rc = sum(o["coco"] for o in os_) / max(1, len(os_))
        rm = sum(o["merged"] for o in os_) / max(1, len(os_))
        base = rc if base is None else base
        per_cond[cond] = {"coco": rc, "merged": rm, "wrong": wrong, "dups": dups, "n": len(os_)}
        rs = sum(o["seen"] for o in os_) / max(1, len(os_))
        per_cond[cond]["boxed"] = rs
        rep.p(f"   {cond:16s} {100 * rc:6.1f}% {100 * rm:6.1f}% {100 * rs:6.1f}% {wrong:12d} {dups:5d}")
    rep.data["images_by_condition"] = per_cond
    rep.p("   * boxed = found at score >= 0.25, under SENSE's announce threshold: tracked, not yet said")
    tot = len(objs)
    rep.p(f"   ALL             {pct(sum(o['coco'] for o in objs), tot)} {pct(sum(o['merged'] for o in objs), tot)}")
    # per class (all conditions), worst first
    cls = defaultdict(lambda: [0, 0, 0])
    for o in objs:
        cls[o["cls"]][0] += 1
        cls[o["cls"]][1] += o["seen"]
        cls[o["cls"]][2] += o["merged"]
    rep.p("   per class (all conditions, >= 32 objects), worst first: said / boxed at >= 0.25")
    for k, (n, a, m) in sorted(cls.items(), key=lambda kv: kv[1][2] / kv[1][0]):
        if n >= 32:
            rep.p(f"     {k:10s} {pct(m, n)} / {pct(a, n).strip():>6s} of {n}")
    # size
    sz = defaultdict(lambda: [0, 0])
    for o in objs:
        b = "24-48 px" if o["size"] < 48 else "48-96 px" if o["size"] < 96 else "96-200 px" if o["size"] < 200 else ">200 px"
        sz[b][0] += 1
        sz[b][1] += o["merged"]
    rep.p("   by object size: " + ", ".join(f"{k} {pct(v[1], v[0]).strip()}" for k, v in
                                          sorted(sz.items(), key=lambda kv: int(kv[0].strip('>').split('-')[0].split()[0]))))
    wrong = Counter(w for c in cases for w in c["wrong"])
    rep.p("   wrong boxes by class: " + (", ".join(f"{k} {v}" for k, v in wrong.most_common(8)) or "none"))
    gain = sum(1 for o in objs if o["merged"] and not o["coco"])
    rep.p(f"   the second model found {gain} objects COCO missed ({pct(gain, tot).strip()} of all)")
    dups = sum(c["dups"] for c in cases)
    rep.bar("no object left as two boxes after the merge (real photos)", dups == 0, f"{dups} duplicates")
    # patterns
    rep.p("   failure patterns:")
    drops = sorted(((per_cond[c]["merged"] - per_cond["original"]["merged"], c) for c in per_cond if c != "original"))
    for d, c in drops[:5]:
        rep.p(f"     - {c}: {100 * -d:.0f} points fewer objects found than in the original photos")


def area_tracking(rep, clips, header=True):
    if header:
        rep.cases["tracking"] = len({c["clip"] for c in clips})
        rep.p(f"\n== tracking: {rep.cases['tracking']} clips of 20 frames, {len(clips)} labelled objects, "
              f"REAL ByteTrack (SENSE's default)")
    rep.p(f"   {'clip':12s} {'objects':>7s} {'seen frames':>11s} {'kept 1 id':>10s} {'id changes':>10s}")
    by = defaultdict(list)
    for c in clips:
        by[c["kind"]].append(c)
    for k, cs in by.items():
        seen = sum(c["found"] for c in cs) / max(1, sum(c["frames"] for c in cs))
        one = sum(1 for c in cs if c["found"] and c["ids"] == 1) / max(1, sum(1 for c in cs if c["found"]))
        sw = sum(c["switches"] for c in cs)
        rep.p(f"   {k:12s} {len(cs):7d} {100 * seen:10.1f}% {100 * one:9.1f}% {sw:10d}")
    cls = Counter(c["cls"] for c in clips if c["switches"])
    rep.p("   id changes by class: " + (", ".join(f"{k} {v}" for k, v in cls.most_common(6)) or "none"))
    rep.data["tracking" if header else "tracking_botsort"] = {k: {"objects": len(v), "switches": sum(c["switches"] for c in v)} for k, v in by.items()}


def area_frames(rep, fp, n_photos):
    rep.cases["frames"] = n_photos * 3
    rep.p(f"\n== frames: frame_pick.py before/after, REAL yolov8s ({n_photos} photos x 3 tests)")

    def row(name, old, new, how):
        rep.p(f"   {name:34s} {pct(*fp[old]).strip():>6s} -> {pct(*fp[new]).strip():>6s}   {how}")
    row("walking, blur changing per frame", "blur_old", "blur_new", "SENSE_SHARP_PICK=on, same YOLO budget")
    row("dark room, camera still", "dark room_old", "dark room_new", "SENSE_LOWLIGHT=on")
    row("very dark room, camera still", "very dark_old", "very dark_new", "SENSE_LOWLIGHT=on")
    rep.data["frames"] = {k: v[0] / max(1, v[1]) for k, v in fp.items()}


# ------------------------------------------------------------------ logic areas
def area_merge(rep, n, r):
    fails, pats, two = Counter(), Counter(), 0
    per = Counter()
    for i in range(n):
        kind = L.MERGE_KINDS[i % len(L.MERGE_KINDS)]
        f, facts = L.merge_case(r, kind)
        per[kind] += 1
        two += facts["two_left"]
        if f:
            fails[kind] += 1
            for x in set(s.split(":")[0] if s.startswith("frame") else s for s in f):
                pats[f"{kind}: {x if not x.startswith('frame') else f[0]}"[:150]] += 1
    rep.cases["merge"] = n
    rep.p(f"\n== merge: {n} cases (clips of 6-20 frames through household.Merger)")
    for k in L.MERGE_KINDS:
        if k == "classes disagree":
            continue
        rep.p(f"   {k:20s} {pct(per[k] - fails[k], per[k])} correct")
    d = per["classes disagree"]
    rep.p(f"   classes disagree     COCO says remote, household says phone: {pct(two, d).strip()} kept as two "
          f"boxes here (sense_master drops the weaker one when they overlap > 0.7)")
    for p_, c in pats.most_common(5):
        rep.p(f"     - {c}x {p_}")
    rep.bar("merge invariants hold (one id, stronger score, nothing invented, raw box findable)",
            sum(fails.values()) == 0, f"{sum(fails.values())} failing cases")


def area_colour(rep, n, r):
    rows = []
    for i in range(n):
        c = list(L.COLOURS)[i % len(L.COLOURS)]
        light = L.LIGHTS[(i // len(L.COLOURS)) % len(L.LIGHTS)]
        rows.append(L.colour_case(r, c, light))
    rep.cases["colour"] = n
    ok = sum(x["ok_spoken"] for x in rows)
    raw = sum(x["ok_name"] for x in rows)
    rep.p(f"\n== colour: {n} cases (9 colours x 7 lights, rendered objects)")
    rep.p(f"   spoken answer right (or 'A or B' with the right one, or an honest 'can't tell'): {pct(ok, n)}")
    rep.p(f"   raw colour word right:                                                  {pct(raw, n)}")
    by_l = defaultdict(lambda: [0, 0])
    by_c = defaultdict(lambda: [0, 0])
    for x in rows:
        by_l[x["light"]][0] += 1
        by_l[x["light"]][1] += x["ok_spoken"]
        by_c[x["colour"]][0] += 1
        by_c[x["colour"]][1] += x["ok_spoken"]
    rep.p("   by light:  " + ", ".join(f"{k} {pct(v[1], v[0]).strip()}" for k, v in by_l.items()))
    rep.p("   by colour: " + ", ".join(f"{k} {pct(v[1], v[0]).strip()}" for k, v in by_c.items()))
    pats = Counter((x["colour"], x["light"], x["spoken"]) for x in rows if not x["ok_spoken"])
    rep.p("   failure patterns (true colour, light -> said):")
    for (c, li, s), k in pats.most_common(6):
        rep.p(f"     - {k}x {c} under {li} -> '{s}'")
    r2 = random.Random(r.random())
    wb = [L.colour_case(r2, list(L.COLOURS)[i % len(L.COLOURS)],
                        L.LIGHTS[(i // len(L.COLOURS)) % len(L.LIGHTS)], white_balance=True) for i in range(n)]
    wb_by = defaultdict(lambda: [0, 0])
    for x in wb:
        wb_by[x["light"]][0] += 1
        wb_by[x["light"]][1] += x["ok_spoken"]
    rep.p(f"   with SENSE_COLOUR_WB=on (white balance from the frame, off by default): "
          f"{pct(sum(x['ok_spoken'] for x in wb), n).strip()} right; warm bulb "
          f"{pct(wb_by['warm bulb'][1], wb_by['warm bulb'][0]).strip()}, daylight "
          f"{pct(wb_by['daylight'][1], wb_by['daylight'][0]).strip()}")
    rep.data["colour"] = {"spoken_ok": ok / n, "raw_ok": raw / n,
                          "wb_ok": sum(x["ok_spoken"] for x in wb) / n,
                          "by_light": {k: v[1] / v[0] for k, v in by_l.items()}}


def area_distance(rep, n, r):
    rows = []
    classes = L.DIST_CLASSES + ["person"]
    i = 0
    while len(rows) < n:
        d = L.distance_case(r, classes[i % len(classes)])
        i += 1
        if d:
            rows.append(d)
    rep.cases["distance"] = n
    known = [x for x in rows if x["known"]]
    inside = sum(x["inside"] for x in known)
    rep.p(f"\n== distance: {n} cases (pinhole camera, lens 58-72 degrees, size within distance.py's ranges)")
    rep.p(f"   true distance inside the spoken range: {pct(inside, len(known))} "
          f"(cut-off boxes: {pct(sum(x['inside'] for x in known if x['cut']), sum(1 for x in known if x['cut'])).strip()}, "
          f"whole boxes: {pct(sum(x['inside'] for x in known if not x['cut']), sum(1 for x in known if not x['cut'])).strip()})")
    errs = sorted(x["err"] for x in known if x["err"] is not None)
    if errs:
        import math
        rep.p(f"   typical error of the middle value: {100 * (math.exp(errs[len(errs) // 2]) - 1):.0f}% "
              f"(90% of cases within {100 * (math.exp(errs[int(len(errs) * 0.9)]) - 1):.0f}%)")
    arm = sum(x["arm_wrong"] for x in rows)
    far = sum(x["far_wrong"] for x in rows)
    rep.p(f"   'within arm's reach' said for something > 1.2 m away: {arm}; 'far away' for something < 2.5 m: {far}")
    pats = Counter((x["cls"], "cut off" if x["cut"] else "whole") for x in known if not x["inside"])
    rep.p("   outside the range, by class: " + ", ".join(f"{c} ({w}) {k}" for (c, w), k in pats.most_common(8)))
    rep.bar("nothing further than 1.2 m is called 'within arm's reach'", arm == 0, f"{arm} cases")
    rep.data["distance"] = {"inside": inside / max(1, len(known)), "arm_wrong": arm, "far_wrong": far}


def area_announce(rep, n, r):
    n_gate = int(n * 0.9)
    fails, first, per = Counter(), defaultdict(list), Counter()
    for i in range(n_gate):
        kind = L.ANNOUNCE_KINDS[i % len(L.ANNOUNCE_KINDS)]
        f, fr = L.announce_case(r, kind)
        per[kind] += 1
        for x in f:
            fails[(kind, x.split(" was ")[0].split(" took ")[0][:40] if "confirmed as" not in x else "two names for one object")] += 1
        if fr is not None:
            first[kind].append(fr + 1)
    n_not = n - n_gate
    nf = [L.notifier_case(r) for _ in range(n_not)]
    rep.cases["announce"] = n
    rep.p(f"\n== announce: {n_gate} gate cases + {n_not} notifier runs of 120 s")
    for k in L.ANNOUNCE_KINDS:
        bad = sum(v for (kk, _), v in fails.items() if kk == k)
        fs = sorted(first[k])
        extra = f", confirmed after {fs[len(fs) // 2]} frames (median)" if fs and not k.startswith("phantom") else ""
        rep.p(f"   {k:30s} {pct(per[k] - bad, per[k])} as expected{extra}")
    for (k, x), v in fails.most_common(6):
        rep.p(f"     - {v}x {k}: {x}")
    phantom = sum(v for (k, _), v in fails.items() if k.startswith("phantom"))
    rep.bar("a phantom box is never confirmed", phantom == 0, f"{phantom} cases")
    rep.bar("nothing repeated inside its cooldown; safety never waits", sum(map(len, nf)) == 0,
            f"{sum(map(len, nf))} problems")


def area_scene(rep, n, r):
    fails, per = Counter(), Counter()
    words = defaultdict(list)
    for i in range(n):
        detail = "concise" if i % 2 == 0 else "detailed"
        f = L.scene_case(r, detail)
        per[detail] += 1
        for x in f:
            fails[(detail, x.split(":")[0] if x.startswith("exception") else x)] += 1
    rep.cases["scene"] = n
    rep.p(f"\n== scene: {n} random frames through interactive/scene.py (half concise, half detailed)")
    for d in ("concise", "detailed"):
        bad = sum(v for (k, _), v in fails.items() if k == d)
        rep.p(f"   {d:9s} {pct(per[d] - bad, per[d])} without a problem")
    for (d, x), v in fails.most_common(6):
        rep.p(f"     - {v}x {d}: {x}")
    rep.bar("scene: hazards first, nothing invented, no unverified names", sum(fails.values()) == 0,
            f"{sum(fails.values())} problems")


# ------------------------------------------------------------------ main
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--only", nargs="*", choices=AREAS)
    ap.add_argument("--logic-only", action="store_true", help="skip the two areas that run the models")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--scale", type=float, default=1.0, help="multiply the logic case counts")
    ap.add_argument("--photos", default=None, help="COCO128 folder (downloaded if missing)")
    ap.add_argument("--limit-photos", type=int, default=None)
    ap.add_argument("--household-model", default="yolov8n.pt",
                    help="second model for the merge test (default: yolov8n.pt as a stand-in)")
    ap.add_argument("--compare-botsort", action="store_true", help="run the tracking clips with BoT-SORT too")
    ap.add_argument("--json", default=None)
    ap.add_argument("--report", default=None, help="write the report as Markdown")
    a = ap.parse_args(argv)
    areas = list(a.only or AREAS)
    if a.logic_only:
        areas = [x for x in areas if x not in ("images", "tracking", "frames")]
    rep = Report()
    t0 = time.time()
    rep.p(f"SENSE detection stress test (seed {a.seed}): {', '.join(areas)}")
    r = random.Random(a.seed)
    raw = {}
    if "images" in areas or "tracking" in areas or "frames" in areas:
        import numpy as np
        import detect_images as D
        photos = D.coco128(a.photos)[:a.limit_photos] if a.limit_photos else D.coco128(a.photos)
        coco, house = D.load_models(house_path=a.household_model)
        standin = os.path.basename(a.household_model).startswith("yolov8")
        rep.p(f"Models: yolov8s.pt (COCO) + {a.household_model}"
              + (" as a STAND-IN for the household model (only phone/remote/bottle/cup kept, the classes "
                 "both models know)" if standin else " (household model)"))
        if "images" in areas:
            raw["images"] = D.run_images(photos, coco, house, np.random.default_rng(a.seed), standin=standin)
            area_images(rep, raw["images"])
        if "tracking" in areas:
            raw["tracking"] = D.run_tracking(photos, coco, random.Random(a.seed))
            area_tracking(rep, raw["tracking"])
            if a.compare_botsort:
                raw["tracking_botsort"] = D.run_tracking(photos, coco, random.Random(a.seed), tracker="botsort.yaml")
                rep.p("   ... the same clips with SENSE_TRACKER=botsort (camera-motion compensation):")
                area_tracking(rep, raw["tracking_botsort"], header=False)
        if "frames" in areas:
            fp = D.run_frame_pick(photos, coco, a.seed)
            raw["frames"] = fp
            area_frames(rep, fp, len(photos))
    k = a.scale
    if "merge" in areas:
        area_merge(rep, int(1800 * k), r)
    if "colour" in areas:
        area_colour(rep, int(2016 * k), r)
    if "distance" in areas:
        area_distance(rep, int(2016 * k), r)
    if "announce" in areas:
        area_announce(rep, int(2000 * k), r)
    if "scene" in areas:
        area_scene(rep, int(1200 * k), r)
    total = sum(rep.cases.values())
    rep.p(f"\n== safety bars ({total:,} cases, {time.time() - t0:.0f} s)")
    for name, ok, detail in rep.safety:
        rep.p(f"   {'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f"  ({detail})"))
    bad = [s for s in rep.safety if not s[1]]
    rep.p(f"RESULT: {'PASS' if not bad else 'FAIL'} ({total:,} cases)")
    if a.json:
        json.dump({"cases": dict(rep.cases), "data": rep.data, "safety": rep.safety, "raw": raw},
                  open(a.json, "w"), default=str)
    if a.report:
        with open(a.report, "w") as f:
            f.write("# SENSE detection stress test\n\n```\n" + "\n".join(rep.lines) + "\n```\n")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
