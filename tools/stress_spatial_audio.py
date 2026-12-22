"""
tools/stress_spatial_audio.py - 10,000 randomised checks of the spatial pings (spatial_audio.py)

    python tools/stress_spatial_audio.py [--iterations 10000] [--seed 0]

No speakers needed: every check looks at the SAMPLES SENSE would play. Five suites,
shares of --iterations (30 / 30 / 25 / 10 / 5 %):

  A. RENDER   random direction, loudness and mode. Invariants on every ping:
              finite; peak <= PEAK (no clipping); silent at both ends (no click);
              the louder ear AND the ear that hears it first are on the item's side;
              the time difference matches Woodworth's ITD within 1 sample;
              behind sounds duller (lower spectral centroid) than its mirror in front;
              straight ahead is a double "ding-ding", elsewhere a single ping.
  B. PACING   random 20 s timelines: speech, listening and hazard alerts block at
              random; target, distance and mode change at random. Invariants: never a
              ping while blocked or within AFTER_SPEECH_S of speech ending; never two
              pings closer than the interval (MIN_INTERVAL_S for a first sighting);
              never a ping without a direction or when switched off; closer = faster.
  C. LISTENER closed loop. A simulated listener hears ONLY the rendered audio: it
              reads the time difference between the ears (cross-correlation), turns
              the left/right estimate around when the ping sounds dull (behind), and
              turns that way with sloppy motor control (±25 % turn error, ±4 deg noise).
              The item is at a random angle, including behind. It must be within
              10 deg of straight ahead after at most 12 pings.
  D. GUIDE    FindGuide (guidance.py) sessions with noisy, missing detections and a
              drifting heading: ping_target() must point to the item's true side
              (> 20 deg off-centre), use 'guide' while seen, 'memory' while only
              remembered, and give no target when nothing is known.
  E. VOICE    "pings off" / "turn on spatial sound" in many wordings, plus ordinary
              commands ("find my phone", "stop looking") that must NOT toggle pings.

Prints a summary and exits 1 on any failure.
"""
import argparse
import math
import os
import random
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import numpy as np  # noqa: E402

import guidance  # noqa: E402
import spatial  # noqa: E402
import spatial_audio as sa  # noqa: E402

SR = sa.SAMPLE_RATE
failures = []


def fail(suite, case, msg):
    failures.append(f"[{suite} #{case}] {msg}")


# ----------------------------------------------------------------------
# Signal measurements (what an ear could hear)
# ----------------------------------------------------------------------
def ear_lag(stereo, max_lag=40):
    """Samples by which the RIGHT ear lags the LEFT ear (+ = left first)."""
    left, right = stereo[:, 0].astype(np.float64), stereo[:, 1].astype(np.float64)
    best, best_lag = -1e18, 0
    for lag in range(-max_lag, max_lag + 1):
        if lag >= 0:
            v = np.dot(left[:len(left) - lag], right[lag:])
        else:
            v = np.dot(left[-lag:], right[:len(right) + lag])
        if v > best:
            best, best_lag = v, lag
    return best_lag


def rms(x):
    return float(np.sqrt(np.mean(np.square(x, dtype=np.float64))))


def centroid(stereo):
    mono = stereo.sum(axis=1)
    spec = np.abs(np.fft.rfft(mono))
    freqs = np.fft.rfftfreq(len(mono), 1 / SR)
    return float((spec * freqs).sum() / max(1e-12, spec.sum()))


def bursts(stereo):
    """Number of separate sound bursts: the smoothed envelope rises above 30 % of its
    peak and falls below 5 % between bursts (hysteresis, so ripple is not a burst)."""
    env = np.abs(stereo).max(axis=1)
    win = int(0.005 * SR)
    env = np.convolve(env, np.ones(win) / win, mode="same")
    hi, lo = 0.3 * env.max(), 0.05 * env.max()
    count, on = 0, False
    for v in env[::8]:
        if not on and v > hi:
            on, count = True, count + 1
        elif on and v < lo:
            on = False
    return count


# Centroid threshold between "front" and "behind", measured once from the renderer
# itself (a listener learns what "dull" means after a few pings).
def _threshold():
    fronts = [centroid(sa.render_ping(a, 0.6)) for a in range(15, 86, 10)] + \
             [centroid(sa.render_ping(-a, 0.6)) for a in range(15, 86, 10)]
    backs = [centroid(sa.render_ping(180 - a, 0.6)) for a in range(15, 86, 10)] + \
            [centroid(sa.render_ping(-180 + a, 0.6)) for a in range(15, 86, 10)]
    return (min(fronts) + max(backs)) / 2, min(fronts), max(backs)


# ----------------------------------------------------------------------
# A. Render
# ----------------------------------------------------------------------
def suite_render(n, rng):
    for i in range(n):
        az = rng.uniform(-180, 180)
        vol = rng.choice([rng.uniform(0, 1), 1.0, 0.05])
        mode = rng.choice([sa.GUIDE, sa.GUIDE, sa.MEMORY])
        x = sa.render_ping(az, vol, mode)
        if x.ndim != 2 or x.shape[1] != 2 or len(x) < int(0.1 * SR):
            fail("A", i, f"bad shape {x.shape}")
            continue
        if not np.all(np.isfinite(x)):
            fail("A", i, "non-finite samples")
            continue
        peak = float(np.abs(x).max())
        if peak > sa.PEAK + 1e-6:
            fail("A", i, f"clipping risk: peak {peak:.3f}")
        if np.abs(x[:2]).max() > 0.01 * max(peak, 1e-9) + 1e-6 or np.abs(x[-2:]).max() > 0.01 * max(peak, 1e-9) + 1e-6:
            fail("A", i, f"click at start/end az={az:.1f}")
        lat = sa.lateral_angle(az)
        if abs(lat) > 4:
            lag = ear_lag(x)
            louder_right = rms(x[:, 1]) > rms(x[:, 0])
            want_right = lat > 0
            if louder_right != want_right:
                fail("A", i, f"louder ear on the wrong side az={az:.1f}")
            if (lag < 0) != want_right or lag == 0:
                fail("A", i, f"leading ear on the wrong side az={az:.1f} lag={lag}")
            want_lag = abs(sa.itd_seconds(az)) * SR
            if abs(abs(lag) - want_lag) > 1.01:
                fail("A", i, f"ITD {abs(lag)} samples, want {want_lag:.1f} (az={az:.1f})")
        if mode == sa.GUIDE and 5 < abs(lat) < 85 and vol > 0.01:
            mirror = math.copysign(180 - abs(az), az)
            if sa.is_behind(az) and centroid(x) >= centroid(sa.render_ping(mirror, vol, mode)):
                fail("A", i, f"behind not duller than its front mirror az={az:.1f}")
        if vol > 0.01:
            want = 2 if (abs(sa.wrap(az)) <= sa.AHEAD_DEG and mode == sa.GUIDE) else 1
            got = bursts(x)
            if got != want:
                fail("A", i, f"{got} bursts, want {want} (az={az:.1f}, mode={mode})")


# ----------------------------------------------------------------------
# B. Pacing
# ----------------------------------------------------------------------
def suite_pacing(n, rng):
    for i in range(n):
        pacer = sa.PingPacer(enabled=rng.random() > 0.1)
        fps = rng.choice([10.0, 15.0, 30.0])
        t, blocked, last_blocked_end = 0.0, rng.random() < 0.3, -1e9
        target = None
        last_ping, last_mode, quiet_from = None, None, 0.0 if not blocked else None
        pings = 0
        while t < 20.0:
            if rng.random() < 0.02:
                was = blocked
                blocked = not blocked
                if was and not blocked:
                    last_blocked_end = t
            if rng.random() < 0.03:
                r = rng.random()
                if r < 0.15:
                    target = None
                else:
                    mode = sa.MEMORY if r < 0.35 else sa.GUIDE
                    target = {"rel_angle": rng.uniform(-180, 180), "mode": mode,
                              "band": rng.choice(["reach", "close", "steps", "far", None]),
                              "dist_m": rng.choice([None, rng.uniform(0.3, 6.0)])}
            elif target is not None and rng.random() < 0.3:
                target = dict(target, rel_angle=target["rel_angle"] + rng.uniform(-5, 5))
            p = pacer.tick(t, target, can_ping=not blocked)
            if p is not None:
                pings += 1
                if blocked:
                    fail("B", i, f"ping while blocked at t={t:.2f}")
                if not pacer.enabled:
                    fail("B", i, "ping while switched off")
                if target is None:
                    fail("B", i, "ping without a direction")
                if t - last_blocked_end < sa.AFTER_SPEECH_S - 1e-9:
                    fail("B", i, f"ping {t - last_blocked_end:.2f}s after speech")
                if p["volume"] <= 0 or p["volume"] > 1:
                    fail("B", i, f"bad volume {p['volume']}")
                if last_ping is not None:
                    gap = t - last_ping
                    first_sight = p["mode"] == sa.GUIDE and last_mode != sa.GUIDE
                    need = sa.MIN_INTERVAL_S if first_sight else p["interval"]
                    if gap < need - 1e-9:
                        fail("B", i, f"gap {gap:.2f}s < {need:.2f}s")
                last_ping = t
            if not blocked:
                last_mode = target.get("mode") if (target is not None and pacer.enabled) else None
            t += 1.0 / fps
    # closer = faster and not quieter (whole range)
    for a, b in zip(np.linspace(0.2, 8, 200)[:-1], np.linspace(0.2, 8, 200)[1:]):
        if sa.ping_interval(None, a) > sa.ping_interval(None, b) + 1e-9:
            fail("B", "mono", f"interval not monotonic at {a:.2f} m")
        if sa.ping_volume(None, a) < sa.ping_volume(None, b) - 1e-9:
            fail("B", "mono", f"volume not monotonic at {a:.2f} m")
    order = ["reach", "close", "steps", "far"]
    for a, b in zip(order, order[1:]):
        if not sa.ping_interval(a) < sa.ping_interval(b) or not sa.ping_volume(a) > sa.ping_volume(b):
            fail("B", "bands", f"{a} not faster and louder than {b}")


# ----------------------------------------------------------------------
# C. Closed-loop listener (hears only the samples)
# ----------------------------------------------------------------------
_LAT_TABLE = None


def lat_from_lag(lag_samples):
    global _LAT_TABLE
    if _LAT_TABLE is None:
        lats = np.linspace(0, 90, 901)
        _LAT_TABLE = (lats, np.array([abs(sa.itd_seconds(a)) * SR for a in lats]))
    lats, lags = _LAT_TABLE
    return float(np.interp(abs(lag_samples), lags, lats)) * (1 if lag_samples < 0 else -1)


def suite_listener(n, rng, thr):
    player = sa.PingPlayer(backend=object())   # renders and caches only
    worst = 0
    for i in range(n):
        world = rng.uniform(-180, 180)
        heading = 0.0
        ok = False
        for k in range(12):
            rel = spatial.relative_angle(world, heading)
            if abs(rel) <= 10:
                ok = True
                worst = max(worst, k)
                break
            _, x = player.render({"az": rel, "volume": rng.uniform(0.3, 0.85),
                                  "mode": rng.choice([sa.GUIDE, sa.MEMORY])})
            lag = ear_lag(x)
            lat = lat_from_lag(lag) if lag != 0 else 0.0
            behind = centroid(x) < thr
            est = math.copysign(180 - abs(lat), lat if lat != 0 else 1) if behind else lat
            heading += est * rng.uniform(0.75, 1.25) + rng.gauss(0, 4)
        if not ok and abs(spatial.relative_angle(world, heading)) > 10:
            fail("C", i, f"listener not facing the item after 12 pings (item {world:.1f}, "
                         f"off by {spatial.relative_angle(world, heading):.1f})")
    return worst


# ----------------------------------------------------------------------
# D. FindGuide integration
# ----------------------------------------------------------------------
def suite_guide(n, rng):
    half = spatial.CAMERA_FOV_DEG / 2
    seen_modes = {"guide": 0, "memory": 0}
    for i in range(n):
        g = guidance.FindGuide()
        item = rng.uniform(-180, 180)
        dist = rng.uniform(0.5, 5)
        heading, drift = 0.0, rng.uniform(-0.05, 0.05)
        remembered = rng.random() < 0.5
        mem = {"world_angle": item + rng.gauss(0, 3), "age_text": "a minute ago", "where": "on your left",
               "relation": None, "turn": None} if remembered else None
        g.start("your bottle", 0.0, mem)
        if not remembered and g.ping_target(0.0, heading) is not None:
            fail("D", i, "ping target with nothing known")
        t = 0.0
        seen_once = remembered
        for f in range(300):
            t += 1 / 15
            heading += rng.uniform(-3, 3) + drift
            true_heading = heading
            est_heading = heading + rng.gauss(0, 1)
            rel_true = spatial.relative_angle(item, true_heading)
            if abs(rel_true) < half - 2 and rng.random() > 0.25:
                obs = {"angle": rel_true + rng.gauss(0, 1.5), "dist_m": dist * rng.uniform(0.9, 1.1), "max_m": None}
                g.observe(t, [obs], est_heading)
                seen_once = True
            g.poll(t, est_heading, can_speak=rng.random() > 0.3)
            if not g.active:
                break
            tgt = g.ping_target(t, est_heading)
            if not seen_once:
                if tgt is not None:
                    fail("D", i, "ping target before anything was seen or remembered")
                continue
            if tgt is None:
                if not g.said_should_be_here:
                    fail("D", i, "no ping target although a direction is known")
                continue
            recently = g.last_seen is not None and t - g.last_seen <= guidance.LOST_S
            want_mode = "guide" if (g.state == guidance.GUIDING and recently) else "memory"
            seen_modes[tgt["mode"]] += 1
            if tgt["mode"] != want_mode:
                fail("D", i, f"mode {tgt['mode']} want {want_mode}")
            # the world angle is updated from noisy detections and the heading drifts:
            # only demand the right side when clearly off-centre
            if abs(rel_true) > 20 and abs(rel_true) < 160 and (tgt["rel_angle"] > 0) != (rel_true > 0):
                fail("D", i, f"ping on the wrong side: ping {tgt['rel_angle']:.1f}, true {rel_true:.1f}")
            if tgt["mode"] == "guide" and tgt["dist_m"] is not None and abs(tgt["dist_m"] - dist) > 0.6:
                fail("D", i, f"distance {tgt['dist_m']:.2f} vs true {dist:.2f}")
    if n >= 50 and min(seen_modes.values()) < n:
        fail("D", "coverage", f"too few frames of a mode: {seen_modes}")
    return seen_modes


# ----------------------------------------------------------------------
# E. Voice commands
# ----------------------------------------------------------------------
OFF = ["pings off", "turn off the pings", "turn the pings off", "switch off the beeps", "no beeps",
       "mute the pings", "stop the beeping", "stop pinging", "spatial sound off", "disable spatial sound",
       "turn off spatial audio", "please turn the beeps off", "beeps off please", "stop the pings",
       "direction sounds off", "switch the spatial sound off"]
ON = ["pings on", "turn on the pings", "turn the pings on", "switch on the beeps", "beeps on",
      "unmute the pings", "turn the pings back on", "spatial sound on", "enable spatial sound",
      "turn on spatial audio", "use pings", "start the beeps", "pings back on", "turn spatial sound on"]
NEITHER = ["find my phone", "stop looking", "where is my bottle", "speak slower", "turn on the light",
           "what do you see", "take me to the door", "be quiet", "cancel", "i found it", "is the stove on",
           "this is my water bottle", "turn off the tap", "what's on the table", "is my phone off the charger",
           "remind me to take medicine", "turn left", "the sound is too loud", "stop", "find my keys"]


def suite_voice(n, rng):
    fillers = ["", "please ", "hey sense ", "okay ", "can you "]
    ends = ["", ".", " please", "!", " now"]
    for i in range(n):
        kind = rng.choice(["off", "on", None])
        base = rng.choice(OFF if kind == "off" else ON if kind == "on" else NEITHER)
        text = rng.choice(fillers) + base + rng.choice(ends)
        if rng.random() < 0.3:
            text = text.capitalize()
        got = sa.sound_command(text)
        if got != kind:
            fail("E", i, f"{text!r} -> {got}, want {kind}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--iterations", type=int, default=10000)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()
    rng = random.Random(args.seed)
    n = args.iterations
    shares = {"A": int(n * 0.30), "B": int(n * 0.30), "C": int(n * 0.25), "D": int(n * 0.10)}
    shares["E"] = n - sum(shares.values())
    thr, fmin, bmax = _threshold()
    t0 = time.time()
    timings = {}
    for name, fn in (("A", lambda k: suite_render(k, rng)), ("B", lambda k: suite_pacing(k, rng)),
                     ("C", lambda k: suite_listener(k, rng, thr)), ("D", lambda k: suite_guide(k, rng)),
                     ("E", lambda k: suite_voice(k, rng))):
        s = time.time()
        before = len(failures)
        out = fn(shares[name])
        timings[name] = (time.time() - s, len(failures) - before, out)
    total = sum(shares.values())
    print(f"Spatial sound stress test: {total} cases, seed {args.seed}, {time.time() - t0:.1f} s")
    print(f"  front/behind brightness: front >= {fmin:.0f} Hz, behind <= {bmax:.0f} Hz, threshold {thr:.0f} Hz")
    labels = {"A": "render", "B": "pacing", "C": "listener", "D": "guide", "E": "voice"}
    for k in "ABCDE":
        secs, nf, out = timings[k]
        extra = f", slowest convergence {out + 1} pings" if k == "C" and out is not None else \
            (f", ping frames {out}" if k == "D" else "")
        print(f"  {k} {labels[k]:9s} {shares[k]:5d} cases  {nf:4d} failures  {secs:5.1f} s{extra}")
    if failures:
        print(f"\nFAILED: {len(failures)}")
        for f in failures[:40]:
            print("  " + f)
        sys.exit(1)
    print("All passed.")


if __name__ == "__main__":
    main()
