"""
spatial_audio.py - "Find my bottle" with SOUND: a soft ping from the item's direction

WHAT IT DOES
------------
While SENSE guides you to something ("find my bottle", "take me to the door"),
a short soft ping plays through your earphones FROM THE DIRECTION of the item:

    item on your left   -> the ping is in your left ear (and reaches it first)
    item straight ahead -> the ping is in both ears, brighter, as a double "ding-ding"
    item behind you     -> the ping is muffled and lower (sounds "behind")
    getting closer      -> pings come faster and a little louder (like a parking sensor)
    only remembered     -> slow, soft, muffled pings from where SENSE last saw it

Turn towards the sound until it is in the middle and "ding-dings", then walk.
The spoken cues ("a little to your left, close") still come; the pings fill the
silence between them, so you always know where it is without waiting for words.

HOW THE DIRECTION IS MADE (no new package, no HRTF database)
------------------------------------------------------------
Our brains locate a sound with two cues between the ears (Lord Rayleigh's
"duplex theory"):

  1. ITD, the interaural TIME difference: the far ear hears it later. Woodworth's
     formula for a round head of radius a = 8.75 cm:
         ITD = (a / c) * (theta + sin theta)        (up to about 0.66 ms at 90 deg)
  2. ILD, the interaural LEVEL difference: the head shadows the far ear, mostly
     for high frequencies. We use an equal-power pan (sin/cos law) with a floor,
     so the far ear never goes fully silent (a hard pan sounds "inside one ear",
     not "out there"), plus a low-pass filter on the far ear whose cut-off falls
     from 9 kHz (ahead) to 1.6 kHz (at the side).

Left/right cues alone cannot tell front from back (the "cone of confusion"): a
sound 30 deg to the left and 150 deg to the left give the same ITD and ILD. Real
ears use the outer ear (pinna), which damps high frequencies from behind. We
exaggerate that: behind = low-passed at 1.2 kHz and a fifth lower in pitch. So
"bright and ding-ding" means ahead, "dull" means turn round.

The sound itself: a sine at 880 Hz with two soft harmonics, a 4 ms raised-cosine
attack and an exponential decay (no click at either end), 110 ms long. Short,
soft and high enough to be heard under speech, low enough not to be piercing.

WHEN IT PLAYS (PingPacer, pure logic, unit-tested with a fake clock)
--------------------------------------------------------------------
* Only while guidance is active and SENSE knows a direction (seen, or remembered
  in this session). No direction -> no ping (a ping from nowhere would mislead).
* Never while SENSE is speaking or listening, and never while a hazard alert is
  waiting or was just said: same rule as the spoken guidance (safety first).
* A minimum gap after speech ends (0.35 s), so a ping never sits on a word.
* Interval: 1.1 s far, 0.8 s a few steps, 0.5 s close, 0.3 s within reach;
  1.6 s when only remembered. With a numeric distance the interval is smooth.
* First sighting: one ping straight away ("there it is").
* Off with "pings off" / "spatial sound off", on with "pings on". Saved setting.

AUDIO OUTPUT
------------
PyAudio is already installed for the microphone, so pings play through one
PortAudio output stream opened on the first ping (a callback copies the ping's
samples; no Python thread of ours). If that fails, `afplay` (macOS) plays a cached
WAV file; if that is missing too, pings are silently off and spoken guidance
works exactly as before.
"""

import io
import math
import os
import re
import shutil
import subprocess
import tempfile
import wave
from collections import OrderedDict

import numpy as np

SAMPLE_RATE = 44100
PING_S = 0.11
BASE_HZ = 880.0
AHEAD_HZ = 1175.0          # brighter note when the item is straight ahead
BEHIND_PITCH = 2.0 / 3.0   # a fifth lower when the item is behind
HEAD_RADIUS_M = 0.0875
SPEED_OF_SOUND = 343.0
FAR_EAR_FLOOR = 0.22       # far-ear gain at 90 deg (about -13 dB), never silent
SHADOW_HZ_AHEAD = 9000.0   # far-ear low-pass cut-off at 0 deg ...
SHADOW_HZ_SIDE = 1600.0    # ... and at 90 deg
BEHIND_LP_HZ = 1200.0      # "behind" muffling
AHEAD_DEG = 10.0           # same as guidance.STRAIGHT_DEG: the double "ding-ding"
QUANT_DEG = 5.0            # cache step; finer than people can hear (about 1-2 deg ahead, 10 at the side)
PEAK = 0.9                 # never above this, so no clipping

# Pacing (seconds)
INTERVAL = {"reach": 0.3, "close": 0.5, "steps": 0.8, "far": 1.1, None: 0.9}
MEMORY_INTERVAL_S = 1.6
MIN_INTERVAL_S = 0.3
MAX_INTERVAL_S = 1.1
AFTER_SPEECH_S = 0.35
# Loudness (0..1) before the master volume
VOLUME = {"reach": 0.85, "close": 0.7, "steps": 0.55, "far": 0.4, None: 0.5}
MEMORY_VOLUME = 0.3

GUIDE, MEMORY = "guide", "memory"


# ----------------------------------------------------------------------
# Direction maths
# ----------------------------------------------------------------------
def wrap(deg):
    return ((float(deg) + 180.0) % 360.0) - 180.0


def lateral_angle(az):
    """Fold an azimuth (-180..180, + = right) onto the left/right axis (-90..90):
    30 deg and 150 deg give the same ear differences, the 'cone of confusion'."""
    az = wrap(az)
    if az > 90:
        return 180.0 - az
    if az < -90:
        return -180.0 - az
    return az


def is_behind(az):
    return abs(wrap(az)) > 90.0


def itd_seconds(az):
    """Woodworth interaural time difference. + = the RIGHT ear hears it first."""
    lat = math.radians(lateral_angle(az))
    return math.copysign(HEAD_RADIUS_M / SPEED_OF_SOUND * (abs(lat) + math.sin(abs(lat))), lat)


def ear_gains(az):
    """(left, right) gains: equal-power pan, far ear floored at FAR_EAR_FLOOR."""
    lat = math.radians(lateral_angle(az))
    phi = (math.sin(lat) + 1.0) * math.pi / 4.0        # 0 = full left, pi/2 = full right
    left, right = math.cos(phi), math.sin(phi)
    near = max(left, right)
    left = FAR_EAR_FLOOR * near + (1 - FAR_EAR_FLOOR) * left
    right = FAR_EAR_FLOOR * near + (1 - FAR_EAR_FLOOR) * right
    norm = math.sqrt(left * left + right * right)      # equal power at every angle
    return left / norm, right / norm


def shadow_cutoff(az):
    """Far-ear low-pass cut-off: 9 kHz ahead falling to 1.6 kHz at the side."""
    s = abs(math.sin(math.radians(lateral_angle(az))))
    return SHADOW_HZ_AHEAD * (SHADOW_HZ_SIDE / SHADOW_HZ_AHEAD) ** s


def lowpass(x, cutoff_hz, taps=63):
    """Windowed-sinc FIR low-pass (numpy only). Linear phase, so it adds the same
    delay to both ears when used on both and does not change the ITD."""
    fc = min(cutoff_hz, SAMPLE_RATE / 2 * 0.98) / SAMPLE_RATE
    n = np.arange(taps) - (taps - 1) / 2
    h = 2 * fc * np.sinc(2 * fc * n) * np.hamming(taps)
    h /= h.sum()
    return np.convolve(x, h, mode="same")


# ----------------------------------------------------------------------
# Rendering
# ----------------------------------------------------------------------
def _tone(freq, length, sr=SAMPLE_RATE):
    t = np.arange(length) / sr
    wave_ = (np.sin(2 * np.pi * freq * t) + 0.3 * np.sin(4 * np.pi * freq * t)
             + 0.1 * np.sin(6 * np.pi * freq * t))
    attack = max(1, int(0.004 * sr))
    env = np.exp(-t / 0.035)
    env[:attack] *= 0.5 - 0.5 * np.cos(np.pi * np.arange(attack) / attack)
    tail = max(1, int(0.012 * sr))
    env[-tail:] *= 0.5 + 0.5 * np.cos(np.pi * np.arange(tail) / tail)
    return wave_ * env


def ping_mono(ahead=False, behind=False, mode=GUIDE, sr=SAMPLE_RATE):
    """The ping before it is placed in space."""
    n = int(PING_S * sr)
    freq = AHEAD_HZ if ahead else BASE_HZ
    if behind:
        freq *= BEHIND_PITCH
    if ahead and not behind and mode == GUIDE:
        gap = int(0.03 * sr)
        x = np.concatenate([_tone(freq, n, sr), np.zeros(gap), _tone(freq, n, sr)])   # "ding-ding"
    else:
        x = _tone(freq, n, sr)
    if behind:
        x = lowpass(x, BEHIND_LP_HZ)
    if mode == MEMORY:
        x = lowpass(x, 2500.0)        # remembered, not seen: softer, rounder
    return x / max(1e-9, np.max(np.abs(x)))


def render_ping(az, volume=0.6, mode=GUIDE, sr=SAMPLE_RATE):
    """Stereo float32 array (n, 2) in [-PEAK, PEAK]: a ping that sounds as if it
    comes from azimuth `az` degrees (0 ahead, + right, +-180 behind)."""
    az = wrap(az)
    ahead = abs(az) <= AHEAD_DEG
    behind = is_behind(az)
    x = ping_mono(ahead, behind, mode, sr)
    itd = itd_seconds(az)
    delay = int(round(abs(itd) * sr))
    gl, gr = ear_gains(az)
    pad = int(round(HEAD_RADIUS_M / SPEED_OF_SOUND * (math.pi / 2 + 1) * sr)) + 2
    near = np.concatenate([x, np.zeros(pad)])
    far = np.concatenate([np.zeros(delay), x, np.zeros(pad - delay)])
    far = lowpass(far, shadow_cutoff(az))
    near = lowpass(near, SHADOW_HZ_AHEAD)   # same filter delay on both ears
    if itd >= 0:            # right ear first
        right, left = near * gr, far * gl
    else:
        left, right = near * gl, far * gr
    out = np.stack([left, right], axis=1) * float(np.clip(volume, 0.0, 1.0))
    peak = np.max(np.abs(out))
    if peak > PEAK:
        out *= PEAK / peak
    return out.astype(np.float32)


def to_int16(stereo):
    return (np.clip(stereo, -1.0, 1.0) * 32767).astype("<i2")


def wav_bytes(stereo, sr=SAMPLE_RATE):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(to_int16(stereo).tobytes())
    return buf.getvalue()


# ----------------------------------------------------------------------
# Pacing: when to ping and how
# ----------------------------------------------------------------------
def _usable(dist_m):
    """A real distance: not missing, not NaN (which would switch the pacing off: a ping every frame)."""
    return dist_m is not None and math.isfinite(dist_m) and dist_m > 0


def ping_interval(band, dist_m=None, mode=GUIDE):
    if mode == MEMORY:
        return MEMORY_INTERVAL_S
    if _usable(dist_m):
        # smooth parking-sensor pace: 0.3 s at arm's length up to 1.1 s at 3.5 m+
        return float(np.clip(0.3 + (dist_m - 0.8) * (0.8 / 2.7), MIN_INTERVAL_S, MAX_INTERVAL_S))
    return INTERVAL.get(band, INTERVAL[None])


def ping_volume(band, dist_m=None, mode=GUIDE):
    if mode == MEMORY:
        return MEMORY_VOLUME
    if _usable(dist_m):
        return float(np.clip(0.85 - (dist_m - 0.8) * (0.45 / 2.7), 0.4, 0.85))
    return VOLUME.get(band, VOLUME[None])


class PingPacer:
    """Decides, frame by frame, whether to ping now. Pure logic (no audio)."""

    def __init__(self, enabled=True):
        self.enabled = enabled
        self.reset()

    def reset(self):
        self.last_ping_at = -1e9
        self.quiet_since = None
        self.last_mode = None
        self.pings = 0

    def tick(self, now, target, can_ping):
        """target: None or {"rel_angle", "band", "dist_m", "mode"} (FindGuide.ping_target).
        can_ping: False while SENSE talks or listens or a hazard alert is pending.
        Returns None or {"az", "volume", "mode", "interval"}."""
        if now < self.last_ping_at:          # the computer's clock was set back: don't go silent until it catches up
            self.last_ping_at, self.quiet_since = -1e9, None
        if not can_ping:
            self.quiet_since = None
            return None
        if self.quiet_since is not None and now < self.quiet_since:
            self.quiet_since = now
        if self.quiet_since is None:
            self.quiet_since = now
        if not self.enabled or target is None or not math.isfinite(target["rel_angle"]):
            self.last_mode = None
            return None
        mode = target.get("mode", GUIDE)
        interval = ping_interval(target.get("band"), target.get("dist_m"), mode)
        first_sight = mode == GUIDE and self.last_mode != GUIDE
        self.last_mode = mode
        if now - self.quiet_since < AFTER_SPEECH_S:
            return None
        if not first_sight and now - self.last_ping_at < interval:
            return None
        if first_sight and now - self.last_ping_at < MIN_INTERVAL_S:
            return None
        self.last_ping_at = now
        self.pings += 1
        return {"az": wrap(target["rel_angle"]), "mode": mode, "interval": interval,
                "volume": ping_volume(target.get("band"), target.get("dist_m"), mode)}


# ----------------------------------------------------------------------
# Output
# ----------------------------------------------------------------------
class _Sound:
    """One ping being played: its samples and how far the callback has got. Kept together, so a new
    ping can never start in the middle (with separate fields the audio thread could write the old
    ping's position over the new one's 0, and the new ping lost its beginning, with a click)."""
    __slots__ = ("pcm", "pos", "fade")

    def __init__(self, pcm):
        self.pcm, self.pos, self.fade = pcm, 0, False


class _PyAudioOut:
    def __init__(self):
        import pyaudio  # already a SENSE dependency (microphone)
        self._pa = pyaudio.PyAudio()
        self._sound = None
        self._continue = pyaudio.paContinue

        def callback(_in, frames, _info, _status):
            snd = self._sound             # read once: play() may swap it at any moment
            out = np.zeros((frames, 2), dtype="<i2")
            if snd is not None and snd.pos < len(snd.pcm):
                chunk = snd.pcm[snd.pos:snd.pos + frames]
                if snd.fade:              # stopped in the middle: fade out over this block, no click
                    chunk = (chunk * np.linspace(1.0, 0.0, len(chunk))[:, None]).astype("<i2")
                    snd.pos = len(snd.pcm)
                else:
                    snd.pos += frames
                out[:len(chunk)] = chunk
            return out.tobytes(), self._continue

        try:
            self._stream = self._pa.open(format=pyaudio.paInt16, channels=2, rate=SAMPLE_RATE,
                                         output=True, frames_per_buffer=512, stream_callback=callback)
            self._stream.start_stream()
        except Exception:
            self._pa.terminate()
            raise

    def alive(self):
        """False once the output device is gone (Bluetooth earphones switched off, a cable pulled)."""
        try:
            return bool(self._stream.is_active())
        except Exception:  # noqa: BLE001
            return False

    def play(self, stereo):
        self._sound = _Sound(to_int16(stereo))    # one assignment: the callback sees old or new, never half

    def stop(self):
        snd = self._sound
        if snd is not None:
            snd.fade = True

    def close(self):
        try:
            self._stream.stop_stream()
            self._stream.close()
        except Exception:  # noqa: BLE001
            pass
        try:
            self._pa.terminate()
        except Exception:  # noqa: BLE001
            pass


class _FileOut:
    """afplay (macOS) / paplay / aplay with cached WAV files."""
    MAX_FILES = 256

    def __init__(self, player):
        self._files = OrderedDict()
        self.player = player
        self.dir = tempfile.mkdtemp(prefix="sense_pings_")
        self.proc = None

    def play(self, stereo, key=None):
        name = "ping.wav" if key is None else "_".join(str(k) for k in key).replace(os.sep, "") + ".wav"
        path = os.path.join(self.dir, name)
        self.stop()
        if key is None or not os.path.exists(path):
            with open(path, "wb") as f:
                f.write(wav_bytes(stereo))
        if key is not None:                       # a long day of searching must not fill the disk
            self._files[path] = True
            self._files.move_to_end(path)
            while len(self._files) > self.MAX_FILES:
                old, _ = self._files.popitem(last=False)
                if os.path.exists(old):
                    os.remove(old)
        self.proc = subprocess.Popen([self.player, path], stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL)

    def stop(self):
        if self.proc is not None and self.proc.poll() is None:
            self.proc.terminate()
        self.proc = None

    def close(self):
        self.stop()
        shutil.rmtree(self.dir, ignore_errors=True)


class PingPlayer:
    """Renders (with a cache) and plays pings. Opens audio only on the first ping."""

    def __init__(self, master_volume=0.8, backend=None, cache_size=256):
        self.master_volume = master_volume
        self._backend = backend
        self._tried = backend is not None
        self._cache = OrderedDict()
        self.cache_size = cache_size
        self.played = 0
        self.backend_name = type(backend).__name__ if backend is not None else None

    def _open(self):
        self._tried = True
        try:
            self._backend = _PyAudioOut()
            self.backend_name = "pyaudio"
            return
        except Exception as e:  # noqa: BLE001
            print(f"Spatial sound: PyAudio output unavailable ({e}); trying a command-line player.")
        for player in ("afplay", "paplay", "aplay"):
            if shutil.which(player):
                self._backend = _FileOut(player)
                self.backend_name = player
                return
        print("Spatial sound: no audio output found, pings are off (spoken guidance still works).")
        self._backend = None

    def key(self, ping):
        real = wrap(ping["az"])
        az = round(real / QUANT_DEG) * QUANT_DEG
        # Rounding must not change what the ping MEANS: 11 degrees is not "straight ahead"
        # (the words say "a little to your right"), and 92 degrees is behind, not beside.
        if abs(az) <= AHEAD_DEG < abs(real):
            az = math.copysign(AHEAD_DEG + QUANT_DEG, real)
        elif is_behind(real) and not is_behind(az):
            az = math.copysign(90.0 + QUANT_DEG, real)
        if az == -180.0:
            az = 180.0
        return (az, round(ping["volume"] * self.master_volume, 2), ping.get("mode", GUIDE))

    def render(self, ping):
        k = self.key(ping)
        if k in self._cache:
            self._cache.move_to_end(k)
            return k, self._cache[k]
        stereo = render_ping(k[0], k[1], k[2])
        self._cache[k] = stereo
        while len(self._cache) > self.cache_size:
            self._cache.popitem(last=False)
        return k, stereo

    def play(self, ping):
        if not self._tried:
            self._open()
        if self._backend is None:
            return False
        k, stereo = self.render(ping)
        if not getattr(self._backend, "alive", lambda: True)():     # earphones changed: open the output that is there now
            print("Spatial sound: the audio output stopped; opening it again.")
            self._backend.close()
            self._open()
            if self._backend is None:
                return False
        try:
            if isinstance(self._backend, _FileOut):
                self._backend.play(stereo, key=k)
            else:
                self._backend.play(stereo)
            self.played += 1
            return True
        except Exception as e:  # noqa: BLE001
            print(f"Spatial sound error: {e}; pings off for this run.")
            self._backend = None
            return False

    def stop(self):
        if self._backend is not None:
            try:
                self._backend.stop()
            except Exception:  # noqa: BLE001
                pass

    def close(self):
        if self._backend is not None:
            self._backend.close()


# ----------------------------------------------------------------------
# Voice commands: "pings off", "turn on spatial sound"
# ----------------------------------------------------------------------
_SOUND = r"(?:pings?|pinging|beeps?|beeping|spatial sound|spatial audio|direction (?:sounds?|pings?)|sound guide|guide sounds?)"
_OFF_RE = re.compile(r"\b(?:(?:turn|switch|put)\s+(?:the\s+)?" + _SOUND + r"\s+off|(?:turn|switch)\s+off\s+(?:(?:the|that|this|those|these|all|all the|my)\s+)?"
                     + _SOUND + r"|" + _SOUND + r"\s+off|(?:no|mute|disable|stop)\s+(?:the\s+)?" + _SOUND + r")\b")
_ON_RE = re.compile(r"\b(?:(?:turn|switch|put)\s+(?:the\s+)?" + _SOUND + r"\s+(?:back\s+)?on|(?:turn|switch)\s+(?:back\s+)?on\s+(?:(?:the|that|this|those|these|all|all the|my)\s+)?"
                    + _SOUND + r"|" + _SOUND + r"\s+(?:back\s+)?on|(?:unmute|enable|use|start)\s+(?:the\s+)?" + _SOUND + r")\b")


# "Why are the pings off?", "are the beeps on?", "don't turn off the pings": not an order to change it.
_NOT_A_COMMAND = re.compile(r"^\s*(?:why|are|is|were|was|when|how|did|do i|does)\b|\b(?:don'?t|do not|never|mat)\b|मत ")
_HI_SOUND = r"(?:pings?|beeps?|पिंग|बीप)(?: (?:sound|ki awaz|ki aawaz|की आवाज़|की आवाज))?"
_HI_OFF = re.compile(r"(?<![\w])" + _HI_SOUND + r" (?:ko )?(?:band|bandh|बंद|बन्द) (?:karo|kar do|kardo|kijiye|करो|कर दो|कीजिए)")
_HI_ON = re.compile(r"(?<![\w])" + _HI_SOUND + r" (?:ko )?(?:chalu|chaalu|shuru|on|चालू|शुरू) (?:karo|kar do|kardo|kijiye|करो|कर दो|कीजिए)")


def sound_command(text):
    """'off', 'on' or None for 'pings off' / 'turn on spatial sound' / ..."""
    t = (text or "").lower().strip()
    t = re.sub(r"^(?:(?:hey |ok |okay )?sense\b[\s,]*|(?:okay|ok|yes|please|can you|could you)\b[\s,]*|no\s*,\s*)+", "", t)  # "no, beeps on"
    t = re.sub(r"[,.!?]+", " ", t.replace("\u2019", "'"))
    if _NOT_A_COMMAND.search(t):
        return None
    if _HI_OFF.search(t):
        return "off"
    if _HI_ON.search(t):
        return "on"
    if _OFF_RE.search(t):
        return "off"
    if _ON_RE.search(t):
        return "on"
    return None
