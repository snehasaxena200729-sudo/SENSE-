import os
try:      # certificates for the one-time model downloads (a fresh Python on a Mac has none)
    import certifi
    os.environ.setdefault("SSL_CERT_FILE", certifi.where())
except ImportError:
    pass
import cv2
import numpy as np
import time
import json
import subprocess
import threading
import queue
import argparse
import re
from collections import defaultdict, Counter
import speech_recognition as sr
from ultralytics import YOLO
import memory_db
import spatial
import distance
import answers
from identity import EntityResolver
from events import EventTracker
from notifier import Notifier, P1, P2, P3
from hazards import LoomingDetector, ApproachTracker, SceneHazardDetector
import person_names
from people import PersonIdentityGate, count_phrase
from continuity import ObjectContinuity
from face_id import FaceID, Enrolment, MATCH_THRESHOLD, decide as face_decide, likeness
from guidance import FindGuide
import spatial_audio
import whereabouts
import personal
from heading_fusion import TurnEstimator, pick_points
import door_distance
import held as held_items      # things held up to the camera (held.py)
# Hindi / Hinglish voice (separate modules; English behaviour is unchanged)
import language_config
import multilingual_commands
import multilingual_tts
import platform_audio
platform_audio.ensure_utf8_console()
from depth_cue import BackgroundCue, DepthCue, DepthOverlay, depth_enabled
import hardware
from latest_frame import StreamReport, open_live, window_size

# =====================================================================
# 1. INITIALIZATION & SETUP
# =====================================================================
# Video source: webcam index (default 0) or a path to a recorded video file.
# Example: python sense_master.py --source test_clips/desk.mp4
parser = argparse.ArgumentParser(description="SENSE Master Assistive System")
parser.add_argument("--source", default="0",
                    help="Camera index (e.g. 0) or path to a video file for repeatable testing")
parser.add_argument("--scene-model", default=None,
                    help="door/stairs model (default: yolov8m-oiv7.pt with an NVIDIA card, else yolov8n-oiv7.pt; "
                         "compare them on your own doors with tools/check_doors.py)")
parser.add_argument("--household-model", default=None,
                    help="your own Roboflow/YOLO weights (.pt), run beside the COCO model "
                         "(default: models/household.pt in the sense folder, if it is there; "
                         "'off' turns it off)")
args = parser.parse_args()
video_source = int(args.source) if args.source.isdigit() else args.source

memory_db.init_database()
print("Starting SENSE Master Spatial Intelligence System (Dual-Tier Object Re-ID)...")
platform_audio.keep_voice_ready()
tuned = hardware.tune_process(cv2)
_gpu_free = hardware.gpu_free_mb()
large_models = hardware.use_large_models(_gpu_free)      # hardware.py: bigger models with an NVIDIA card
detector_options = hardware.detector_options(large_models)
model = hardware.load_detector("objects", large_models, YOLO)
import fast_objects
model = fast_objects.choose(model, YOLO, large_models)   # same model, faster engine (tools/speed_objects.py)
print(f"⚙️ Objects: {os.path.basename(str(model.ckpt_path))}, NVIDIA card memory free: {_gpu_free} MB"
      + (f", tuned: {', '.join(tuned)}" if tuned else ""))

# ByteTrack returns its Kalman-FILTERED box, not the detection itself. For a new
# track the filter starts small and "grows" into the real box over ~1 s - which
# looked exactly like walking towards it (found in the smoke run: a false
# "person very close"). Size-based distance and approach need the raw detection,
# so we keep a copy of the detector output before the tracker replaces it.
# Registered before the first model.track() call, so it runs before the tracker.
_raw_dets = {"xyxy": None, "conf": None, "cls": None}


def _stash_raw_detections(predictor):
    b = predictor.results[0].boxes
    _raw_dets.update(xyxy=b.xyxy.cpu().numpy(), conf=b.conf.cpu().numpy(), cls=b.cls.cpu().numpy())


model.add_callback("on_predict_postprocess_end", _stash_raw_detections)

# Sneha's household-object model (household.py), run beside the COCO model.
import household
import colour_name
household_det, _household_msg = household.create(args.household_model)
print(_household_msg)
detector_report = household.FrameReport()
household_merger = household.Merger(lambda n: ALLOWED_ITEMS.get(n))   # one steady id per thing
import frame_pick
sharp_picker = frame_pick.SharpPicker(every_frame=large_models)       # SENSE_SHARP_PICK=on
low_light = frame_pick.LowLight()             # SENSE_LOWLIGHT=on
still_skip = frame_pick.StillSkip()           # SENSE_STILL_SKIP=on
if still_skip.enabled:
    print("🔎 Detector frames: skipped while nothing in the picture changes")
if sharp_picker.enabled or low_light.enabled:
    print(f"🔎 Detector frames: sharpest-of-3 while moving {'on' if sharp_picker.enabled else 'off'}, "
          f"low-light averaging {'on' if low_light.enabled else 'off'}")
TRACKER_CFG = household.tracker_config()     # SENSE_TRACKER=botsort: steadier ids while the camera shakes
if TRACKER_CFG != "bytetrack.yaml":
    print(f"🔎 Tracker: {TRACKER_CFG} (camera-motion compensation)")
# "Careful, the gas is still on" from the household model's flame/knob classes (gas_watch.py)
import gas_watch
gas = gas_watch.GasWatch()


def raw_detection_box(tracked_box, conf, cls_id):
    """The detector's own box behind a tracked box: same class, same score (the
    tracker copies the score of the detection it matched), best overlap."""
    if _raw_dets["xyxy"] is None:
        return tracked_box
    best, best_iou = tracked_box, 0.3
    for xyxy, c, k in zip(_raw_dets["xyxy"], _raw_dets["conf"], _raw_dets["cls"]):
        if int(k) != cls_id or abs(float(c) - conf) > 1e-4:
            continue
        ov = box_iou(tracked_box, tuple(float(v) for v in xyxy))
        if ov > best_iou:
            best, best_iou = tuple(float(v) for v in xyxy), ov
    return best
# Doors / stairs: COCO has no such classes, so a small Open Images model is used
# (downloaded once on the first run, then offline). SENSE still works without it.
try:
    scene_hazards = SceneHazardDetector(
        YOLO(args.scene_model) if args.scene_model else hardware.load_detector("scene", large_models, YOLO),
        detector_options)
    if not scene_hazards.class_ids:
        raise ValueError("model has no door/stairs classes")
    print(f"🚪 Door/stairs detection on: {sorted(set(scene_hazards.class_ids.values()))}")
except Exception as e:
    scene_hazards = None
    print(f"🚪 Door/stairs detection off ({e}). Connect to the internet once to download it.")
from camera_guard import (
    CameraGuard,
    is_live_source,
    is_network_source,
)
is_live = is_live_source(video_source)
is_network = is_network_source(video_source)
stream_report = StreamReport() if is_network else None


def open_camera():
    """The video source. A live camera is read on its own thread (latest_frame.py), so
    SENSE always works on the newest picture; a video file is read frame by frame."""
    return open_live(video_source, cv2) if is_live else platform_audio.open_video_capture(video_source, cv2)


if large_models:                 # the first run on the card is slow: do it before the first picture
    hardware.warm_up([model, scene_hazards.model if scene_hazards is not None else None], detector_options)
camera = open_camera()

recognizer = sr.Recognizer()
recognizer.pause_threshold = 1.0   # silence that ends a question (was 1.3 s)
recognizer.energy_threshold = 300

# High-Speed Optical Flow Parameters (winSize 31x31, Level 3)
lk_params = dict(winSize=(31, 31), maxLevel=3,
                 criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 15, 0.03))

ret, old_frame = camera.wait_first(20.0) if is_live else camera.read()
if not ret:
    raise SystemExit(f"Could not read from video source: {args.source}")
camera_guard = CameraGuard(
    camera,
    open_camera,
    live=is_live,
    self_reconnecting=is_network,
)
print(f"📷 Source {args.source!r}: live={is_live}, newest_frame_only={is_live}")
old_gray = cv2.cvtColor(old_frame, cv2.COLOR_BGR2GRAY)
p0 = pick_points(old_gray, None)

# Load Permanent People & Custom Objects from SQLite!
# Audit fix 1: the saved "people profiles" are colour histograms of a SHIRT,
# not of a face. They cannot tell people apart, so they no longer name anyone.
# Only names that a real face check verifies (person_gate) are ever spoken.
legacy_people = memory_db.load_all_people_visual_profiles()
LEGACY_PEOPLE = {n.lower() for n in legacy_people}
known_people = {}            # name -> enrolment time, for people verifiable by FACE
person_gate = PersonIdentityGate()
# Audit fix 4: real identity = face recognition (OpenCV YuNet + SFace, offline
# after a one-time model download). Without it, nobody is ever named.
face_ident = FaceID.create()
enrolment = None             # an active "this is Sneha" face-sample collection
face_eye_px = {}             # track id -> (time, eye distance in px) for distance
FACE_EVERY_N = 3             # identity check on every 3rd frame per person (CPU budget)
depth_overlay = DepthOverlay(cue=BackgroundCue(DepthCue())) if depth_enabled() else None
if depth_overlay is not None:
    print(f"🧭 Depth debug overlay ON (every {depth_overlay.every} steady frames; no speech)")
    depth_overlay.warmup()


def refresh_people():
    """Reload face profiles from SQLite into the recogniser and known_people."""
    global whisper_prompt
    known_people.clear()
    if face_ident is not None:
        face_ident.set_profiles(memory_db.load_face_profiles())
        known_people.update(face_ident.since)
    # Hints only help Whisper SPELL names it has been taught (not "Neha" or "snail").
    # They cannot create an identity: naming needs a verified face.
    hint_names = list(known_people) + [n.title() for n in LEGACY_PEOPLE if n.title() not in known_people]
    # No command words here: on silence Whisper can echo this prompt back, and an
    # echoed "forget" / "rename" was obeyed as a real command (it deleted memory).
    whisper_prompt = ", ".join(hint_names + ["water bottle", "medicine", "medicine bottle", "phone",
                                            "laptop"] + PLACE_HINTS) + "."


whisper_prompt = ""
PLACE_HINTS = []             # floor-plan place names (set once the home map is on): nouns only
refresh_people()
if face_ident is not None:
    print(f"🙂 Face recognition on. People enrolled by face: {list(known_people) or 'none yet'}")
live_people = {}             # track id -> what we know about an (unnamed) person in view
known_objects = memory_db.load_all_custom_object_profiles()
if legacy_people:
    print(f"👥 Ignoring {len(legacy_people)} old clothing-colour people profiles "
          f"({', '.join(legacy_people)}): they cannot verify identity.")
print(f"📦 Restored personal items: {list(known_objects.keys())}")

# --- Roadmap state (all used only by the main thread) ---
SESSION_ID = str(int(time.time()))       # world angles are only valid within one run
SESSION_START = time.time()
resolver = EntityResolver(memory_db.load_entities())     # E1 stable identities
event_tracker = EventTracker()                           # E2 debounced events
last_db_write = {}                                       # E2 throttle: name -> time
DB_WRITE_INTERVAL_S = 1.0
last_changes_query = None                                # E6 "what changed" bookmark
looming = LoomingDetector()                              # sudden obstacles, any object
approach = ApproachTracker()                             # fast-growing YOLO boxes, other classes
last_frame_time = None
track_conf = {}                                          # tid -> smoothed detector confidence
guide = FindGuide()                                      # "find my bottle" guidance (guidance.py)
item_whereabouts = whereabouts.create(SESSION_ID)        # "on the table, left of the laptop" (whereabouts/)
turn_estimator = TurnEstimator()                         # keeps the heading right in quick turns (heading_fusion.py)
ping_pacer = spatial_audio.PingPacer(                   # "find my ..." pings from the item's direction
    enabled=memory_db.get_setting("spatial_sound", "on") != "off")
ping_player = spatial_audio.PingPlayer()                 # opens audio only on the first ping
guide_target = None                                      # {"kind": item|person|door|stairs, "name": ...}
last_guide_seen = (0.0, [])                              # (time, observations) of the last YOLO frame

# Field-test fix: random things were called "phone". A detection now has to be
# confident ON AVERAGE (exponential moving average per track) and consistent
# for several frames before SENSE believes it. Small items are confused most.
MIN_CONFIDENCE = {"phone": 0.55, "remote": 0.55, "mouse": 0.55, "cup": 0.50,
                  "bottle": 0.45, "book": 0.50, "laptop": 0.50, "person": 0.50,
                  "chair": 0.60,
                  "bp monitor": 0.65}   # bp monitor: a phone in the hand was one (21 Dec)
# chair: phantom "orange chair" in the field test of 18 Dec
DEFAULT_MIN_CONFIDENCE = 0.50
# SENSE_CONF_PROFILE=recall (off by default): lower thresholds only for classes where
# tools/stress_detection.py found no extra unlabelled boxes when lowered (COCO photos,
# 3 lighting conditions): books 7% -> 16% found, tables 41% -> 59%, plants 55% -> 64%.
# Chairs, people and bottles keep theirs: lower scores there brought phantom boxes.
CONF_PROFILES = {"recall": {"book": 0.35, "table": 0.35, "plant": 0.35, "bag": 0.40, "cup": 0.45,
                            "bench": 0.45}}
MIN_CONFIDENCE.update(CONF_PROFILES.get(os.environ.get("SENSE_CONF_PROFILE", "").strip().lower(), {}))
CONF_SMOOTHING = 0.3            # EMA weight of the newest frame
MIN_FRAMES_TO_CONFIRM = 4       # was 2
MIN_CLASS_SHARE = 0.6           # winning class must have 60% of the votes
# Audit fix 2: focal length in pixels. Measured once with tools/validate_distance.py
# (stored as f / frame width); until then it is derived from the assumed field of view.
try:
    FOCAL_RATIO = float(memory_db.get_setting("focal_ratio", "0")) or None
except ValueError:
    FOCAL_RATIO = None
FOCAL_UNC = distance.CALIBRATED_FOCAL_UNCERTAINTY if FOCAL_RATIO else distance.FOCAL_UNCERTAINTY
print("📏 Distance: " + ("calibrated focal length." if FOCAL_RATIO else
      "NOT calibrated (assumed 65 degree view). Run tools/validate_distance.py to calibrate."))
# Door distance: "Door approximately 5 feet ahead", smoothed per tracked door (door_distance.py)
door_ranger = door_distance.DoorRanger(door_distance.load_calibration(memory_db.get_setting))
print("🚪📏 Door distance: " + ("calibrated." if door_ranger.cal else
      "standard door size assumed. Run tools/door_distance_test.py --calibrate to calibrate."))
try:
    speech_rate = int(memory_db.get_setting("speech_rate", "190"))   # O2 preference
except ValueError:
    speech_rate = 190
print(f"🧩 Restored {sum(1 for e in resolver.entities.values() if e.get('name'))} stable object identities.")

# System States
live_memory = {}
track_votes = defaultdict(list)
track_last_seen = {}       # tid -> last time ByteTrack reported it (to prune the per-track tables)
track_locked_identities = {}
active_people_crops = {}
active_object_crops = {}
# Boxes too weak to announce (below MIN_CONFIDENCE) but still a phone/remote/... to the
# detector: "my phone from the back" may use them. Field test (17 Dec): the back of a
# phone in a white case was never confident enough to get a box, so it could not be taught.
weak_object_crops = {}       # track id -> {"crop", "area", "category", "conf"}
WEAK_TEACH_MIN_CONF = 0.15
is_listening = False
last_camera_move_time = 0
last_person_boxes = []     # people in the last detector frame (left out of the camera-motion check)

# Voice hand-off queue (listener thread -> main thread).
# The listener thread only records and transcribes, then puts the text here.
# The main loop answers it, so all shared dicts are touched by ONE thread only.
# Items are tuples: ("text", transcript), ("unclear", transcript not trusted)
# or ("error", message_to_speak).
voice_queue = queue.Queue()

# Event detection now lives in events.py (Roadmap E2).

# Heading & Display Persistence Buffers
cumulative_camera_heading = 0.0
frame_count = 0

from personal.matcher import CONFUSABLE as personal_matcher_confusable   # phone <-> remote
from class_vote import ClassVote
from ear_errors import EarErrors
class_votes = ClassVote()                     # per-track class, held steady across frames

ALLOWED_ITEMS = {
    "cell phone": "phone",
    "remote": "remote",
    "cup": "cup",
    "bottle": "bottle",
    "book": "book",
    "laptop": "laptop",
    "mouse": "mouse",
    # "where is my bag?" - YOLO's two bag classes, one SENSE word (personal/)
    "backpack": "bag",
    "handbag": "bag",
    # a "toothbrush" held up to the camera is renamed "pen" first (held.py); COCO
    # has no pen class and says toothbrush for every pen and pencil (20 Dec)
    "pen": "pen",
    # a "toothbrush" box with a "book" box on it is a flat printed strip (held.py, 21 Dec)
    "medicine strip": "medicine strip",
}

# Roadmap O1: obstacles the COCO-trained YOLOv8 model already recognises.
# They are remembered like other objects and can trigger approach warnings.
HAZARD_ITEMS = {
    "chair": "chair", "couch": "couch", "bed": "bed", "dining table": "table",
    "potted plant": "plant", "tv": "tv", "dog": "dog", "cat": "cat",
    "suitcase": "suitcase", "bench": "bench", "bicycle": "bicycle",
}
ALLOWED_ITEMS.update(HAZARD_ITEMS)
if household_det is not None:                 # its classes are SENSE names already
    for _hn in household_det.classes():
        if _hn != "person":
            ALLOWED_ITEMS.setdefault(_hn, _hn)
HAZARD_NAMES = set(HAZARD_ITEMS.values())
# "my cup" = ONE physical cup, never every cup (personal/)
personal_items = personal.create(SESSION_ID, known_objects, set(ALLOWED_ITEMS.values()))

# Foundation fix 2 + 3: persistent identities and distance-trend proximity
# alerts for the things you can walk into (continuity.py). One instance per
# detector, because they run at different rates.
CONTINUITY_CLASSES = HAZARD_NAMES | {"person"}
coco_objects = ObjectContinuity(CONTINUITY_CLASSES, source="coco")
scene_objects = ObjectContinuity({"door", "stairs", "door handle"}, source="scene")
shift_since_coco = [0.0, 0.0]        # camera image motion since each tracker last ran
shift_since_scene = [0.0, 0.0]
last_scene_announce = {}             # class -> (time, angle) of the last "door ahead"
CONTINUITY_MIN_CREATE_CONF = 0.35    # weaker boxes may only continue an existing object

# Object sizes for distance estimates now live in distance.py (audit fix 2).

# =====================================================================
# 2. AUDIO & 360-DEGREE SPATIAL COMPASS HELPERS
# =====================================================================
speech_process = None

def speak(message):
    global speech_process
    # Read speech mode preference (dashboard sync):
    try:
        portal_mode = memory_db.get_setting("speech_mode", None)
        effective_rate = answers.speech_rate_for_mode(portal_mode, speech_rate)
    except Exception:
        effective_rate = str(speech_rate)
    # Hindi / Hinglish (multilingual_tts.py): same sentence, same priority and timing,
    # only the words and voice change. Any problem there gives the old English command.
    argv, spoken = multilingual_tts.english_command(message, effective_rate), message
    try:
        argv, spoken, _ = multilingual_tts.say_command(
            message, effective_rate, language_config.current(memory_db.get_setting),
            english_voice=language_config.english_voice(memory_db.get_setting))
    except Exception as e:  # noqa: BLE001
        print(f"Language note: {e}")
    try:
        memory_db.set_setting("last_voice_reply", spoken)
    except Exception:
        pass

    platform_audio.stop_speech()
    print(f"\n🔊 SENSE: '{spoken}'")
    try:
        speech_process = platform_audio.track_process(platform_audio.start_speech(argv, subprocess.Popen))
    except Exception:  # noqa: BLE001  (never lose a sentence: fall back to the English command)
        speech_process = platform_audio.track_process(
            subprocess.Popen(multilingual_tts.english_command(message, effective_rate)))

def is_speaking():
    """True while the last `say` process is still talking (non-blocking check)."""
    return speech_process is not None and speech_process.poll() is None

# Reads the installed voices (`say -v ?`) in a short background process, so a later
# switch to Hindi can use Lekha without the camera loop ever waiting for it.
multilingual_tts.catalog.start()

# Roadmap E3: decides which events are worth saying out loud.
notifier = Notifier(speak, is_speaking, level=memory_db.get_setting("notify_level", "normal"))

try:  # optional text reading (ocr/ package); SENSE runs exactly as before without it
    from ocr import OCRController
    ocr = OCRController.create()
except Exception as e:
    ocr = None
    print(f"📖 Text reading off ({e})")

try:  # optional question answering (interactive/ package). It only READS what this loop
    import interactive  # computes; SENSE runs exactly as before without it.
    qa = interactive.create(dict(
        speak=lambda text: speak(text), is_speaking=lambda: is_speaking(),
        p1_talking=lambda: is_speaking() and time.time() - notifier.last_p1_at < 6.0,
        is_listening=lambda: is_listening, colour_name=lambda crop: get_dominant_color_name(crop),
        heading=lambda: cumulative_camera_heading, session_id=SESSION_ID,
        classify=answers.classify_intent, find_target=lambda t: find_target(t),
        ocr_owns=lambda t: ocr is not None and ocr.match_command(t) is not None,
        ocr_read=lambda now: ocr.handle_command("read this", now) if ocr is not None else None,
        spoken_name=lambda n: spoken_name(n), known_people=lambda: list(known_people),
        unverified=lambda: unverifiable_people(), memory=memory_db,
        scene_visible=lambda now: scene_hazards.visible(now) if scene_hazards is not None else {},
        doors=lambda now: [(st.angle, door_ranger.describe_visible(st, now, globals().get("frame_width", 1280),
                                                                   globals().get("f_px"))[0])
                           for st in door_ranger.visible_doors(now)] if scene_hazards is not None else []))
    if household_det is not None:   # "what colour is my wallet?": the household model can see it
        import interactive.text as _qa_text
        _qa_text.add_detectable(n for n in household_det.classes() if n in ALLOWED_ITEMS.values())
except Exception as e:
    qa = None
    print(f"💬 Interactive questions off ({e})")

try:  # optional home map (mapping/ package): rooms you name by voice. SENSE runs exactly as before without it.
    import mapping
    home_map = mapping.create(SESSION_ID)
    # Help Whisper spell the places in the floor plan ("balcony door" was misheard
    # 5 or 6 times on Sneha's Mac). Nouns only; directions ignore an echoed list.
    PLACE_HINTS[:] = getattr(home_map, "whisper_hints", lambda: [])()
    if PLACE_HINTS:
        refresh_people()
except Exception as e:
    home_map = None
    print(f"🏠 Home map off ({e})")

# "Take me to my phone" / "where did I leave my keys? ... take me there" (lostfound/):
# walks you over the floor plan to the room where SENSE last saw it, then the camera's
# find guidance takes over. Needs the home map; SENSE runs exactly as before without it.
try:
    import lostfound
    lost_found = lostfound.LostFound(home_map) if getattr(home_map, "enabled", False) else None
except Exception as e:
    lost_found = None
    print(f"🧭 Lost-item guide off ({e})")

# UPI payment help (upi/ package): "scan the QR code" reads a shop's UPI QR aloud and
# hands it to the user's phone; payment messages from the phone are read aloud.
# SENSE never moves money. SENSE runs exactly as before without it.
try:
    import upi as upi_pkg
    upi_help = upi_pkg.create()
except Exception as e:  # noqa: BLE001
    upi_help = None
    print(f"💳 UPI QR help off ({e})")

# Routine reminders (reminders/ package): "remind me to take my medicine at 9 pm".
# Stored in sense_memory.db, spoken by the main loop; SENSE runs as before without it.
import reminders as reminders_pkg
routine = reminders_pkg.create()

# Daily memory diary (diary/ package): "tell me about my day", "did I take my medicine?",
# "how much did I spend today?", "note that I paid the milkman 60 rupees", and, when turned
# on, the day said once at night. It only reads what SENSE already keeps; runs as before without it.
import diary as diary_pkg
day_diary = diary_pkg.create()

# Change awareness (changes/ package): "Careful, the chair has been moved since
# this morning." Compares where things are now with where they were before you
# looked away or restarted SENSE. SENSE runs exactly as before if it can't start.
import changes


def _looks_like_yours(tid):
    """Your taught items this track looks like but could not be confirmed as
    (after a restart, personal/ never calls it 'yours' until taught again)."""
    try:
        ts = personal_items.matcher.tracks.get(tid) if personal_items.enabled else None
        return set(ts.lookalike_of) if ts is not None else set()
    except Exception:
        return set()


change_watch = changes.create(
    SESSION_ID, log_event=memory_db.log_event,
    # a moved chair is an obstacle in a new place: safety priority, said even in quiet mode
    announce=lambda name, text, careful=False: notifier.push(P1 if careful else P2, name.lower() + ":changed", text),
    spoken_name=lambda n: spoken_name(n),
    is_personal=lambda n: n.lower() in known_objects or n.lower().startswith("my "),
    anchor_of=lambda n: item_whereabouts.store.get(n) if getattr(item_whereabouts, "enabled", False) else None,
    looks_like=_looks_like_yours)
item_whereabouts.on_place = change_watch.on_anchor
if home_map is not None:
    item_whereabouts.room_fn = lambda: (home_map.current_room(time.time()) or {}).get("id")

# Guardian dashboard link (guardian/ package): unknown people for the guardian to
# name, face reloads after dashboard changes, and a small status heartbeat. All
# main thread; SENSE runs exactly as before if it can't start.
from guardian.main_loop import GuardianHooks
from sos import store as sos_store, trigger as sos_trigger
guardian_hooks = GuardianHooks.create(memory_db._get_conn(), SESSION_ID, face_ident, person_gate,
                                      refresh_people, known_people, home_map,
                                      extra_keys=(sos_store.DELIVERY_KEY,))


def on_sos_delivery(value):
    """The alert sender finished: tell the user whether their guardian was reached."""
    try:
        info = json.loads(value or "{}")
    except ValueError:
        return
    if info.get("source") == "voice":
        reply = sos_trigger.delivery_reply(info.get("status"))
        if reply:
            speak(reply)


if guardian_hooks is not None:
    guardian_hooks.on(sos_store.DELIVERY_KEY, on_sos_delivery)


def guardian_status():
    """What the dashboard shows as 'live' (called every 2 s by guardian_hooks)."""
    now = time.time()
    names = sorted({v["current_label"] for v in active_people_crops.values() if v["current_label"] != "Person"})
    return {
        "camera": "on",
        "source": ("phone camera" if is_network else
                   "video file" if not str(args.source).isdigit() else f"camera {args.source}"),
        "room": guardian_hooks.room_name(now) if guardian_hooks is not None else None,
        "people_in_view": len(active_people_crops),
        "named_in_view": names,
        "unknown_in_view": guardian_hooks.unknown_in_view(now) if guardian_hooks is not None else 0,
        "objects_in_view": sorted({v["category"] for v in active_object_crops.values()}),
        "face_recognition": face_ident is not None,
        "alert_level": notifier.level if hasattr(notifier, "level") else None,
        "voice_language": language_config.current(memory_db.get_setting),
        # the directions being given right now, for the dashboard's live home map
        "nav": getattr(home_map, "live_route", lambda: None)() if home_map is not None else None,
    }


def get_spatial_zone_from_x(x_coordinate, frame_width=640):
    third = frame_width / 3.0
    if x_coordinate < third:
        return "on your left"
    elif x_coordinate < (third * 2):
        return "in front of you"
    else:
        return "on your right"


def format_time_ago(seconds):
    seconds = int(seconds)
    if seconds < 60:
        return f"{seconds} seconds ago"
    minutes = seconds // 60
    if minutes < 60:
        return f"{minutes} minute{'s' if minutes > 1 else ''} ago"
    hours = minutes // 60
    return f"{hours} hour{'s' if hours > 1 else ''} ago"

# =====================================================================
# 3. VISUAL SIGNATURES, COLOR EXTRACTION & RE-ID
# =====================================================================
def get_unified_chroma_signature(crop):
    """Generates light-invariant 2D chrominance signature."""
    if crop is None or crop.size == 0:
        return None
    h, w, _ = crop.shape
    if h < 25 or w < 25:
        return None

    resized = cv2.resize(crop, (60, 80))
    ycrcb = cv2.cvtColor(resized, cv2.COLOR_BGR2YCrCb)
    hist = cv2.calcHist([ycrcb], [1, 2], None, [16, 20], [0, 256, 0, 256])
    cv2.normalize(hist, hist, 0, 1, cv2.NORM_MINMAX)
    return hist.astype(np.float32)

def get_dominant_color_name(crop, category=None):
    """'white', 'brown', ... or '' when unsure (colour_name.py: core of the box, no
    skin, dark red/orange is brown, no word for furniture or mixed colours)."""
    return colour_name.dominant_colour(crop, category)

def match_custom_object(crop, base_category, threshold=0.55):
    """Matches crop against your personal saved items."""
    if not known_objects:
        return None
    sig = get_unified_chroma_signature(crop)
    if sig is None:
        return None

    best_match = None
    best_score = -1.0
    for name, data in known_objects.items():
        if data["category"] == base_category:
            score = cv2.compareHist(sig, data["sig"], cv2.HISTCMP_CORREL)
            if score > best_score and score > threshold:
                best_score = score
                best_match = name
    return best_match

def custom_item_for_track(tid, crop, category, center_x, now):
    """Which personal item (if any) this track is. personal/ decides from the
    look, the position and the other objects around it; the old colour-only
    match is used only if that package could not start."""
    if not personal_items.enabled:
        return match_custom_object(crop, category) if crop.size > 0 else None
    if not personal_items.has_category(category):
        return None
    sig = get_unified_chroma_signature(crop) if crop.size > 0 else None
    angle = spatial.world_angle(center_x, globals().get("frame_width", 1280), cumulative_camera_heading)
    return personal_items.label(tid, category, sig, angle, now, camera_is_stable)


STOPWORDS = {"now", "here", "there", "it", "this", "that", "me", "you", "them", "someone", "something", "anything", "please"}

name_check = person_names.NameCheck()        # "Did you say Vansh?"

def introduce_person(heard):
    """'This is <heard>': speech recognition writes 'one' or 'bunch' for Vansh. A name that is not on
    the list of names is asked about first, so that no wrong name is ever saved."""
    if heard.lower().strip(" .,!?") in STOPWORDS or face_ident is None:
        learn_person(heard)                    # says what is wrong
        return
    _learn_or_ask(name_check.introduce(heard, time.time(), known_people))

def _learn_or_ask(result):
    name, question = result
    if name:
        learn_person(name)
    else:
        speak(question)

def learn_person(name):
    """'This is Sneha'. Audit fix 4: learns the FACE (several samples over a few
    seconds, collected by the main loop so nothing blocks). The old version saved
    the shirt colour, which matched other people."""
    global enrolment
    if face_ident is None:
        speak("Face recognition is off, so I won't name people. "
              + (f"The reason: {FaceID.last_error}" if FaceID.last_error else ""))
        return
    if not active_people_crops:
        speak("I don't see anyone clearly in front of the camera.")
        return
    clean_name = name.strip(" .,!?").title()
    if not clean_name or clean_name.lower() in STOPWORDS:
        speak("That does not seem like a person's name.")
        return
    def face_size(tid):     # the person showing the biggest face is the one being introduced
        crop = active_people_crops[tid]["crop"]
        _, face = face_ident.best_face(crop, (0, 0, crop.shape[1], crop.shape[0]))
        return 0.0 if face is None else float(face[2] * face[3])
    sizes = {tid: face_size(tid) for tid in active_people_crops}
    target = max(sizes, key=sizes.get)
    if sizes[target] == 0.0:
        speak("I can't see a face. Please look at the camera and say it again.")
        return
    enrolment = Enrolment(clean_name, target, time.time())
    speak(f"Okay. {clean_name}, please look at the camera for a moment.")
    print(f"🙂 Enrolling '{clean_name}' on track {target}...")


def finish_enrolment(now):
    """Called by the main loop when the face samples are collected (or time ran out)."""
    global enrolment
    e, enrolment = enrolment, None
    if not e.ok():
        speak(f"I couldn't see {e.name}'s face clearly. Face the camera in good light and say it again.")
        return
    if not e.consistent():
        speak("The face changed while I was learning. Please try again with only one person in view.")
        return
    # a second "this is Mummy" adds to the face that is saved. Another woman's face among
    # Mummy's would make SENSE call both of them Mummy.
    saved = next((embs for n, embs in face_ident.profiles.items() if n.lower() == e.name.lower()), None)
    if saved is not None and not any(max(likeness(s, k) for k in saved) >= MATCH_THRESHOLD for s in e.samples):
        speak(f"This does not look like the {e.name} I know, so I did not save it. "
              f"To learn {e.name} again, say forget {e.name}, then try again.")
        return
    others = {n: embs for n, embs in face_ident.profiles.items() if n.lower() != e.name.lower()}
    votes = [face_decide(emb, others)[0] for emb in e.samples] if others else []
    clash = [v for v in votes if isinstance(v, str) and v in others]
    if len(clash) > len(votes) // 2:
        speak(f"This face already looks like {clash[0]}. If that is wrong, say forget {clash[0]}, then try again.")
        return
    memory_db.save_face_embeddings(e.name, e.samples, created_at=now)
    refresh_people()
    person_gate.reset_track(e.track_id)   # old "unknown" checks must not count against the new name
    print(f"✨ Enrolled {e.name} by face ({len(e.samples)} samples).")
    speak(f"Got it. I will recognise {e.name} by face.")

def learn_custom_object(custom_name):
    """Voice trainer: strictly locks object category based on what you said."""
    if not active_object_crops:
        speak("I don't see any familiar object in front of the camera to name.")
        return

    clean_name = custom_name.strip().lower()

    # "this is the other side of my phone" / "this is also my phone": one more look
    # of an item already taught, so it is recognised from that side too
    view_match = re.match(r"^(?:also\s+|(?:(?:the|its|this|another|other|back|front|left|right)\s+)*"
                          r"(?:side|angle|view)\s+of\s+)(.+)$", clean_name)
    if view_match:
        clean_name = view_match.group(1).strip()
        if personal_items.enabled and clean_name in personal_items.matcher.items:
            item_cat = personal_items.matcher.items[clean_name].category
            kinds = {item_cat, personal_matcher_confusable.get(item_cat)}
            crops = active_object_crops
            same = [(tid, d["area"]) for tid, d in crops.items() if d["category"] in kinds]
            if not same:
                # A side the detector is unsure about (the back of a phone in a case):
                # use a weak box, the largest one, if it is the only kind of thing in view.
                crops = weak_object_crops
                same = [(tid, d["area"]) for tid, d in crops.items() if d["category"] in kinds]
                if same:
                    print(f"🧭 Teaching from a weak box: {[(t, round(crops[t]['conf'], 2)) for t, _ in same]}")
            target_tid, clear = personal_items.pick_teach_target(same)
            item_words = clean_name[3:] if clean_name.startswith("my ") else clean_name
            if target_tid is None or not clear:
                speak(f"I can't see your {item_words} from this side. Hold it a little further from the "
                      f"camera, flat and still, with nothing else in your hand, and say it again.")
                return
            n = personal_items.add_view(clean_name, get_unified_chroma_signature(
                crops[target_tid]["crop"]), target_tid, time.time())
            if n:
                track_locked_identities[target_tid] = clean_name.title()
                speak(f"Got it. I now know {n} sides of your {item_words}.")
            else:
                speak("Could not capture the object clearly. Please try again.")
            return

    # Detect expected base category directly from your speech!
    expected_cat = None
    for item in ALLOWED_ITEMS.values():
        if item in clean_name:
            expected_cat = item
            break

    # Pick the target crop that matches what you said, or the largest one
    if expected_cat and personal_items.enabled:
        # personal/: the name goes to ONE cup. No cup in view, or two cups of
        # about the same size -> ask, never bind the name to a guess.
        same = [(tid, d["area"]) for tid, d in active_object_crops.items() if d["category"] == expected_cat]
        if not same and expected_cat in personal_matcher_confusable:
            # "this is my phone" while the detector calls it a remote this frame (16 Dec log)
            other = personal_matcher_confusable[expected_cat]
            same = [(tid, d["area"]) for tid, d in active_object_crops.items() if d["category"] == other]
        if not same:
            # "this is my phone" with the back of the phone showing (20 Dec): the detector
            # saw a phone, but too weakly for a box. Use the weak box, as for "other side of".
            kinds = {expected_cat, personal_matcher_confusable.get(expected_cat)}
            weak = [(tid, d["area"]) for tid, d in weak_object_crops.items() if d["category"] in kinds]
            if weak:
                print(f"🧭 Teaching from a weak box: {[(t, round(weak_object_crops[t]['conf'], 2)) for t, _ in weak]}")
                for tid, _ in weak:
                    active_object_crops.setdefault(tid, weak_object_crops[tid])
                same = weak
        target_tid, clear = personal_items.pick_teach_target(same)
        if target_tid is None:
            speak(f"I can't see a {expected_cat} right now. Point the camera at it and say it again.")
            return
        if not clear:
            speak(f"I can see more than one {expected_cat}. Hold yours closer to the camera, "
                  f"or move the others away, and say it again.")
            return
    elif expected_cat:
        matching_tids = [tid for tid, d in active_object_crops.items() if d["category"] == expected_cat]
        target_tid = max(matching_tids, key=lambda k: active_object_crops[k]["area"]) if matching_tids else max(active_object_crops.keys(), key=lambda k: active_object_crops[k]["area"])
    else:
        target_tid = max(active_object_crops.keys(), key=lambda k: active_object_crops[k]["area"])

    target_data = active_object_crops[target_tid]
    crop = target_data["crop"]
    base_cat = expected_cat if expected_cat else target_data["category"]
    
    sig = get_unified_chroma_signature(crop)
    if sig is not None:
        known_objects[clean_name] = {"category": base_cat, "sig": sig}
        # Roadmap E1/E2: the track had a generic name ("White Bottle"); retire it so
        # the renamed object does not also produce a false "gone" event.
        old_eid = resolver.track_to_entity.get(target_tid)
        old_name = resolver.name_of(old_eid) if old_eid else None
        if old_name:
            event_tracker.items.pop(old_name.title(), None)
            live_memory.pop(old_name.title(), None)
            if personal_items.enabled and old_name.lower() not in known_objects:
                # personal/: "blue cup" WAS this cup. Left in memory, it became a
                # ghost landmark ("your cup, next to the blue cup") - remove it.
                memory_db.forget(old_name)
                item_whereabouts.forget(old_name)
                resolver.forget_track(target_tid)
                resolver.entities.pop(old_eid, None)
        track_locked_identities[target_tid] = clean_name.title()
        memory_db.save_custom_object_profile(clean_name, base_cat, sig)
        # personal/: bind the name to THIS instance; the other objects of the
        # same kind in view are different objects, remembered as look-alikes
        fw = globals().get("frame_width", 1280)
        others = [(get_unified_chroma_signature(d["crop"]),
                   spatial.world_angle(d.get("center_x", fw / 2), fw, cumulative_camera_heading), t)
                  for t, d in active_object_crops.items() if t != target_tid and d["category"] == base_cat]
        personal_items.teach(clean_name, base_cat, sig, target_tid,
                             spatial.world_angle(target_data.get("center_x", fw / 2), fw, cumulative_camera_heading),
                             time.time(), [o for o in others if o[0] is not None])
        item_words = clean_name[3:] if clean_name.startswith("my ") else clean_name
        speak(f"Got it. I have permanently memorized your {item_words}.")
        print(f"📦 Successfully memorized item: '{clean_name}' as a {base_cat}!")
    else:
        speak("Could not capture the object clearly. Please try again.")

# =====================================================================
# 4. VOICE INTENT PARSER & WORLD-CENTRIC QUERY ENGINE
# =====================================================================
def extract_name_from_speech(text):
    clean_text = text.lower().strip(".,!?")
    for trigger in ["this is", "my name is", "remember as", "call her", "call him", "call this", "call it"]:
        if trigger in clean_text:
            return clean_text.split(trigger)[-1].strip()
    words = clean_text.split()
    return words[-1] if words else None

def answer_voice_query(user_text):
    user_text = user_text.lower().strip()
    print(f"👂 Transcribed: '{user_text}'")
    current_time = time.time()
    try:
        memory_db.set_setting("last_voice_query", user_text)
        memory_db.set_setting("last_voice_ts", str(current_time))
    except Exception:
        pass

    # Hindi / Hinglish (multilingual_commands.py): rewrite the question into the English
    # command SENSE already understands, BEFORE everything below (SOS included), so
    # there is one execution path. English text comes back unchanged.
    ml = multilingual_commands.normalise(
        user_text, known_names={p.lower() for p in known_people} | set(known_objects))
    if ml.status == multilingual_commands.MODE:
        set_voice_language(ml.mode)
        return
    # "Did you say Vansh?" is open: "yes", "no", or the name once more. Never before an SOS.
    if not answers.is_sos_command(user_text) and not answers.is_sos_command(ml.text or ""):
        named = name_check.answer(user_text, current_time, known_people)
        if named:
            _learn_or_ask(named)
            return
    # "remind me ..." / "roz 8 baje dawai ki yaad dilana": read as said, before the
    # Hindi/Hinglish rewrite. Never before an SOS.
    if not answers.is_sos_command(user_text) and not answers.is_sos_command(ml.text or ""):
        rem_reply = routine.handle(user_text, current_time, requests_only=True)
        if rem_reply:
            speak(rem_reply)
            return
    # "tell me about my day" / "aaj kya kya hua" / "did I take my medicine?" / "note that ...":
    # the daily diary (diary/), read as said (it knows Hindi and Hinglish). Never before an SOS.
    if not answers.is_sos_command(user_text) and not answers.is_sos_command(ml.text or ""):
        diary_reply = day_diary.handle(user_text, current_time)
        if diary_reply:
            speak(diary_reply)
            return
    # "scan the QR code" / "who am I paying?" / "QR code padho" / "spell it" / "did my payment go
    # through?": UPI help (upi/), read as said, before the rewrite. Never before an SOS.
    if upi_help is not None and not answers.is_sos_command(user_text) \
            and not answers.is_sos_command(ml.text or ""):
        upi_reply = upi_help.handle(user_text, current_time)
        if upi_reply:
            speak(upi_reply)
            return
    # Spatial sound (spatial_audio.py): "pings off" / "turn on spatial sound" /
    # "ping band karo". As said, before the Hindi rewrite: that made "ping band karo" into
    # "stop looking" and ended the search. Never before an SOS.
    sound_cmd = None
    if not answers.is_sos_command(user_text) and not answers.is_sos_command(ml.text or ""):
        sound_cmd = spatial_audio.sound_command(user_text)
    if sound_cmd:
        ping_pacer.enabled = sound_cmd == "on"
        memory_db.set_setting("spatial_sound", sound_cmd)
        if sound_cmd == "off":
            ping_player.stop()
        speak("Direction pings on. Wear earphones: the ping comes from where the item is."
              if sound_cmd == "on" else "Direction pings off. I will guide you with words only.")
        return
    if ml.status == multilingual_commands.AMBIGUOUS and home_map is not None:
        # Home directions are waiting for "where are you?" / "next": they read Hindi place
        # words themselves ("बालकनी के पास"). None when no directions are running.
        guide_reply = home_map.guide(user_text, current_time, heading=cumulative_camera_heading)
        if guide_reply:
            speak(guide_reply)
            return
        lost_reply = lost_item_command(user_text, current_time)   # "mere phone tak le chalo"
        if lost_reply:
            speak(lost_reply)
            return
    if ml.status == multilingual_commands.AMBIGUOUS:
        print(f"🌐 Not sure what this means, asking again: '{user_text}'")
        speak(language_config.not_understood_reply(language_config.current(memory_db.get_setting)))
        return
    if ml.status == multilingual_commands.TRANSLATED:
        print(f"🌐 {ml.language}: '{user_text}' -> '{ml.text}'")
        user_text = ml.text

    # Emergency SOS ("Help me", "Emergency", "SOS"): record it, keep one snapshot, and
    # send it to the guardian by Telegram/SMS in a separate process (sos/ package).
    if answers.is_sos_command(user_text):
        try:
            result = sos_trigger.trigger(
                memory_db._get_conn(), memory_db.DB_PATH, "voice", f"Voice SOS: '{user_text}'",
                room=guardian_hooks.room_name(current_time) if guardian_hooks is not None else None,
                frame=globals().get("raw_frame"), now=current_time)
            speak(sos_trigger.spoken_reply(result))
            print(f"🚨 SOS alert {result['alert']['id']} recorded; sending: {result['sending']}")
        except Exception as e:  # noqa: BLE001  (the user must always hear something)
            print(f"SOS error: {e}")
            speak("Emergency alert triggered, but I could not send it. If you can, call someone for help.")
        return
    # Home directions (mapping/navigate.py) are running: "next", "repeat", "stop", "how many
    # steps left" go to them first. Returns None when no directions are running.
    guide_reply = home_map.guide(user_text, current_time, heading=cumulative_camera_heading) \
        if home_map is not None else None
    if guide_reply:
        speak(guide_reply)
        return
    rem_reply = routine.handle(user_text, current_time)   # "done", "snooze", "what are my reminders"
    if rem_reply:
        speak(rem_reply)
        return
    ocr_reply = ocr.handle_command(user_text, current_time) if ocr is not None else None
    if ocr_reply:  # "read this" / "keep reading" / "stop reading"; anything else goes on below
        speak(ocr_reply)
        return
    if gas_watch.is_gas_question(user_text):   # "is the gas on?" / "did I turn off the stove?"
        speak(gas.answer(current_time, answers.format_time_ago))
        return
    qa_reply = qa.handle(user_text, current_time) if qa is not None else None
    if qa_reply is not None and qa_reply.kind == "spoken":   # colour, how many, left/right... (interactive/)
        return
    if qa_reply is not None and qa_reply.kind == "rewrite":  # "where is it?" -> "where is the bottle"
        user_text = qa_reply.text
    # Room commands (mapping/): "this room is the kitchen", "where am I?", "take me to the
    # bedroom", "which rooms do you know?". Anything else returns None and goes on below.
    map_reply = home_map.handle(user_text, current_time, known_names=set(known_objects) |
                                {p.lower() for p in known_people},
                                heading=cumulative_camera_heading) if home_map is not None else None
    if map_reply:
        speak(map_reply)
        return
    # "take me to my phone" / "take me there": a floor-plan walk to the room where it was
    # last seen (lostfound/). None when it is in view, in this room, or not tagged with a room.
    lost_reply = lost_item_command(user_text, current_time)
    if lost_reply:
        speak(lost_reply)
        return
    intent = answers.classify_intent(user_text)   # Roadmap E6 (rule-based, offline)
    print(f"🧭 Intent: {intent}")

    # "My phone from the back" / "the back of my phone": one more look of a taught item
    # (field test 17 Dec: it was answered as "where is my phone")
    extra = answers.parse_extra_view(user_text)
    if extra:
        if personal_items.enabled and extra in personal_items.matcher.items:
            print(f"🧭 Read as another side of: {extra}")
            learn_custom_object(f"other side of {extra}")
        else:
            words = extra[3:] if extra.startswith("my ") else extra
            speak(f"I don't know your {words} yet. Hold it in front of the camera and say: this is {extra}. "
                  f"Then turn it around and say: my {words} from the back.")
        return

    # Safety net: only ONE word heard (just a name) while a person is in front of
    # the camera is most likely a clipped "this is Sneha" (spoken before the beep).
    # Don't guess either way: tell the user exactly what was heard and how to retry.
    lone = user_text.strip(" .,!?")
    object_words = set(ALLOWED_ITEMS.values()) | {w for n in known_objects for w in n.split()}

    # Mac test 2: Whisper heard "Is Sneha." / "Listen, is Sneha." for "This is Sneha".
    # With a person on camera, a clipped "this is <name>" is an introduction.
    intro = answers.parse_introduction(user_text) if intent == "WHERE" else None
    if intro and intro not in object_words and active_people_crops:
        print(f"🧭 Read as an introduction: this is {intro}")
        introduce_person(intro.capitalize())
        return
    if (intent == "WHERE" and lone and " " not in lone and lone not in object_words
            and active_people_crops):
        speak(f"I only heard {lone}. To introduce someone, press space, wait for the beep, "
              f"then say: this is {lone.capitalize()}.")
        return

    # Intent A: Name Learning ("This is Sneha", "This is my water bottle")
    if intent == "LEARN":
        extracted = extract_name_from_speech(user_text)
        if not extracted:
            speak("I didn't catch the name.")
            return

        # whole words only: "Catherine" contains "cat" but is a person's name
        words = extracted.split()
        is_object_name = any(item in words for item in ALLOWED_ITEMS.values()) or (
            words[:1] == ["my"] and words[1:2] != ["name"] and not person_names.is_family(words[1:2]))
        
        if is_object_name:
            learn_custom_object(extracted)
        else:
            introduce_person(extracted.capitalize())
        return

    # Field test: "rename my bottle to medicine" keeps the learned look + history
    if intent == "RENAME":
        rename_command(user_text)
        return

    # Roadmap E6 / O2: privacy and preference commands
    if intent == "FORGET":
        forget_command(user_text)
        return
    if intent in ("QUIET", "VERBOSE", "NORMAL"):
        level = {"QUIET": "quiet", "VERBOSE": "verbose", "NORMAL": "normal"}[intent]
        notifier.set_level(level)
        memory_db.set_setting("notify_level", level)
        speak({"quiet": "Quiet mode. I will only warn you about obstacles.",
               "verbose": "Okay, I will tell you about every change I notice.",
               "normal": "Normal mode. I will tell you about your items and people you know."}[level])
        return
    if intent in ("SLOWER", "FASTER"):
        global speech_rate
        speech_rate = max(130, min(260, speech_rate + (-30 if intent == "SLOWER" else 30)))
        memory_db.set_setting("speech_rate", speech_rate)
        speak("Okay, I will speak slower." if intent == "SLOWER" else "Okay, I will speak faster.")
        return

    # "Find my bottle": spoken left / right / straight guidance (guidance.py)
    if intent == "STOP_FIND":
        if guide.active:
            speak(guide.stop("user"))
        else:
            speak("I wasn't looking for anything.")
        return
    if intent == "FIND":
        start_find(user_text, current_time)
        return

    # Intent B: Room Overview ("What do you see?") - what is visible right now
    if intent == "OVERVIEW":
        active_items = []
        for name, data in live_memory.items():
            if current_time - data["last_seen"] <= 2.5:
                active_items.append(f"{name} {data['last_zone']}, {data['dist_phrase']}")
        people_now = [d for d in live_people.values() if current_time - d["last_seen"] <= 2.5]
        if len(people_now) == 1:
            active_items.append(f"a person {people_now[0]['zone']}, {people_now[0]['dist_phrase']}")
        elif people_now:
            active_items.append(count_phrase(len(people_now)))
        # Things you can walk into, tracked by continuity.py: they are reported
        # even while you walk (live_memory above only fills when the camera is
        # steady, so "what do you see" used to answer nothing while moving).
        said = " ".join(active_items).lower()
        for obj in sorted(coco_objects.objects.values(), key=lambda o: -o.hits):
            if obj.cls == "person" or current_time - obj.last_seen > 2.5 or obj.cls in said:
                continue
            angle = spatial.pixel_to_angle((obj.box[0] + obj.box[2]) / 2, globals().get("frame_width", 1280))
            d = obj.current_distance(current_time)
            dist_words = (", " + distance.phrase(distance.Estimate(d, d * 0.8, d * 1.2))) if d else ""
            active_items.append(f"{object_label(obj)} {spatial.direction_phrase(angle)}{dist_words}")
            said += " " + obj.cls
        if scene_hazards is not None:   # doors / stairs from the second model
            for hz_name, hz_angle in scene_hazards.visible(current_time).items():
                doors = door_ranger.overview_items(current_time, globals().get("frame_width", 1280),
                                                   globals().get("f_px")) if hz_name == "door" else []
                active_items.extend(doors or [f"a {hz_name} {spatial.direction_phrase(hz_angle)}"])

        if not active_items:
            speak("I do not see any familiar objects or people right now.")
        else:
            speak("Currently, I see " + " and ".join(active_items) + ".")
        return

    # Doors / stairs: "where is the door?"
    if scene_hazards is not None and intent == "WHERE":
        for hz_name in scene_hazards.HAZARD_NAMES:
            if hz_name in user_text or (hz_name == "stairs" and "stair" in user_text):
                d = scene_hazards.seen.get(hz_name)
                handle = scene_hazards.seen.get(scene_hazards.HANDLE) if hz_name == "door" else None
                if (not d or current_time - d["time"] > scene_hazards.VISIBLE_S) and handle \
                        and current_time - handle["time"] <= scene_hazards.VISIBLE_S:
                    # only the handle is visible: say exactly that (audit fix 3)
                    speak(f"I can't see the whole door, but there is a door handle "
                          f"{spatial.direction_phrase(handle['angle'])}.")
                elif hz_name == "door" and door_ranger.where_answer(current_time) is not None:
                    speak(door_ranger.where_answer(current_time, cumulative_camera_heading,
                                                   globals().get("frame_width", 1280), globals().get("f_px")))
                elif d and current_time - d["time"] <= scene_hazards.VISIBLE_S:
                    speak(f"There is a {hz_name} {spatial.direction_phrase(d['angle'])}.")
                elif d:
                    speak(f"I saw a {hz_name} {answers.format_time_ago(current_time - d['time'])}, "
                          f"but I can't see it right now.")
                else:
                    speak(f"I haven't seen a {hz_name} yet.")
                return

    # Roadmap E6: memory conversations
    if intent == "CHANGES":
        answer_changes(current_time, user_text)
        return
    if intent == "WHO":
        answer_who(current_time)
        return
    if intent == "RECENT":
        answer_recent(current_time)
        return

    # Audit fix 1: never answer where a named person is from unverified sightings
    who = asked_about_unverifiable_person(user_text)
    if who:
        speak(f"I only knew {who.capitalize()} by clothing colour, which is not reliable, so I won't guess. "
              f"Please introduce {who.capitalize()} to me again by face.")
        return

    # Intents WHERE / WHEN / PREVIOUS need a target item or person.
    # personal/: "my cup" is ONE cup - resolve it before the generic name match,
    # which would otherwise answer about whichever cup was seen last.
    personal_q = personal_items.query(user_text, current_time)
    if personal_q and personal_q[0] == "say":      # "which bottle?" / "which cup is yours?"
        speak(personal_q[1])
        return
    found_target = personal_q[1].title() if personal_q else find_target(user_text)
    personal_note = personal_items.note(found_target, current_time, cumulative_camera_heading) \
        if personal_q else ""
    if not found_target:
        if qa is not None and qa.free_form(user_text, current_time):   # local AI model, offline
            return
        speak("I heard you, but I did not catch which item or person you asked about.")
        return

    if intent == "PREVIOUS":
        answer_previous(found_target, current_time)
        return

    # 1. Live Check ("I can see it right now")
    live_matches = [name for name in live_memory if found_target.lower() in name.lower() and (current_time - live_memory[name]["last_seen"] <= 2.5)]
    if live_matches:
        announcements = []
        for m in live_matches:
            d = live_memory[m]
            rel = live_relation(m)
            announcements.append(f"{spoken_name(m)} {d['last_zone']}, {d['dist_phrase']}" + (f", {rel}" if rel else ""))
        prefix = "Right now, I see " if intent == "WHEN" else "I see "
        cur_room = home_map.current_room(current_time) if home_map is not None else None
        if cur_room and cur_room.get("name"):
            prefix = f"In {answers.spoken_room(cur_room['name'])}, " + prefix[0].lower() + prefix[1:]
        speak(prefix + " and ".join(announcements) + ".")
        return

    # 2. Memory: newest matching record, world-anchored and uncertainty-aware (E4 + E5)
    db_record = memory_db.find_latest_memory(found_target)
    person_since = {p.lower(): t for p, t in known_people.items()}.get(found_target.lower())
    if db_record is not None and person_since and db_record["last_seen"] < person_since:
        db_record = None      # that sighting came from clothing colour, not a face
    if db_record is None:
        speak(f"I have no record of {found_target} in my memory database." + personal_note)
        return
    name = spoken_name(db_record["name"])
    age = current_time - db_record["last_seen"]
    if intent == "WHEN":
        speak(f"I last saw {name} {answers.format_time_ago(age)}, {db_record['last_zone']}." + personal_note)
        return
    where, turn_hint, same_session = location_words(db_record)
    if person_since:
        # people walk around: report the last verified sighting, never "probably still there"
        speak((turn_estimator.since_sentence(db_record["name"], name) if same_session else "") +
              f"I last recognised {name} {answers.format_time_ago(age)}, {where}." +
              (f" To face where they were, {turn_hint}." if turn_hint else "") + " I can't see them now.")
        return

    # Room-aware spatial memory (mapping/): connects items to rooms cleanly
    item_room_info = home_map.objects.get(db_record["name"].lower()) if home_map is not None else None
    # A room tag older than the last sighting is not evidence (the item was seen later
    # somewhere SENSE could not tell): lostfound.guide.room_for
    item_room = lostfound.guide.room_for(db_record.get("last_seen"), item_room_info) if lost_found is not None \
        else (item_room_info.get("room_name") if item_room_info else None)
    cur_room = home_map.current_room(current_time) if home_map is not None else None
    cur_room_name = cur_room.get("name") if cur_room else None

    relation = memory_relation(db_record) if same_session else None
    sentence, level, score = answers.describe_memory_with_room(
        name, age, db_record.get("status"), where, db_record.get("last_zone"),
        same_session, turn_hint, relation, item_room=item_room, cur_room=cur_room_name,
        anchored_fn=lambda w, th: item_whereabouts.describe(db_record, name, age, w, same_session, th),
        stale_note=item_whereabouts.stale_note(db_record, current_time),
        since_sentence=turn_estimator.since_sentence(db_record["name"], name) if same_session else "",
    )
    print(f"🎯 Confidence {score:.2f} ({level})")
    offer = ""
    if lost_found is not None and item_room:
        offer = lost_found.offer(lost_sighting(db_record, same_session), cur_room_name, current_time)
    speak(sentence + personal_note + offer)


# ---------------------------------------------------------------------
# Roadmap helpers: names, locations, relations, memory answers
# ---------------------------------------------------------------------
def set_voice_language(lang):
    """'hindi mode' / 'english mode' / 'hinglish mode' (or the dashboard): one setting."""
    lang = language_config.choose(memory_db.set_setting, lang)
    multilingual_tts.catalog.start()
    if lang == language_config.HINDI and multilingual_tts.catalog.ready() \
            and multilingual_tts.catalog.find_hindi(multilingual_tts.HINDI_VOICE) is None:
        speak(platform_audio.missing_hindi_notice())
        return
    speak(language_config.switch_reply(lang))


def spoken_name(name):
    """'my bottle' -> 'your bottle', 'white cup' -> 'the white cup', 'sneha' -> 'Sneha'."""
    lower = name.lower()
    if lower in {p.lower() for p in known_people}:
        return name.capitalize()
    if lower.startswith("my "):
        return "your " + lower[3:]
    return "the " + lower


# Everyday words for things the detector calls something else ("take me to the
# sofa" was "I can't look for that": the detector's word is "couch").
FIND_SYNONYMS = {"sofa": "couch", "settee": "couch", "television": "tv", "telly": "tv"}


def lost_sighting(rec, same_session=None):
    """lostfound.Sighting for a memory record: its room (if tagged then) and place words."""
    room_info = home_map.objects.get(rec["name"].lower()) if home_map is not None else None
    store = getattr(item_whereabouts, "store", None)
    anchor = store.get(rec["name"]) if store is not None else None
    if same_session is None:
        same_session = rec.get("session_id") == SESSION_ID and rec.get("world_angle") is not None
    place = whereabouts.phrasing.relation_text(anchor) if anchor else None
    return lostfound.make_sighting(rec, spoken_name(rec["name"]), room_info, anchor, place,
                                   has_direction=bool(same_session))


def lost_item_lookup(words):
    """For lostfound: the remembered item these words name. VISIBLE if in view now, None if
    SENSE has no record, or it is a person or furniture (people move; furniture is on the plan)."""
    now = time.time()
    personal_q = personal_items.query(words, now)
    if personal_q and personal_q[0] == "say":
        return None                      # "which cup is yours?": the usual answer asks
    found = personal_q[1] if personal_q else find_target(words)
    if not found:
        return None
    name = found.lower()
    if name in {p.lower() for p in known_people} or name in HAZARD_NAMES or name in ("door", "stairs"):
        return None
    if any(name in n.lower() and now - d["last_seen"] <= 2.5 for n, d in live_memory.items()):
        return lostfound.VISIBLE
    rec = memory_db.find_latest_memory(name)
    if rec is None:
        return None
    return lost_sighting(rec)


def lost_item_command(user_text, now):
    if lost_found is None or home_map is None:
        return None
    global guide_target
    cur = home_map.current_room(now)
    reply = lost_found.handle(user_text, now, heading=cumulative_camera_heading, lookup=lost_item_lookup,
                              known_names=set(known_objects) | {p.lower() for p in known_people},
                              cur_room=cur.get("name") if cur else None)
    if reply and guide.active:            # walking to another room: the camera search waits for arrival
        guide.stop("user")
        guide_target = None
    return reply


def find_target(user_text):
    user_text = re.sub(r"[a-z]+", lambda m: FIND_SYNONYMS.get(m.group(0), m.group(0)), user_text.lower())
    candidates = set(known_objects.keys()) | {p.lower() for p in known_people}
    candidates |= set(ALLOWED_ITEMS.values())
    candidates |= {n.lower() for n in live_memory if n not in ("Unfamiliar Person", "Person")}
    candidates |= set(memory_db.get_all_memory_names())
    candidates -= unverifiable_people()   # old shirt-colour sightings are not evidence
    match = answers.fuzzy_find(user_text, sorted(candidates))   # tolerant of mishearing
    return match.title() if match else None


def unverifiable_people():
    """Names taught with the old clothing-colour method and not verifiable now."""
    return LEGACY_PEOPLE - {p.lower() for p in known_people}


def asked_about_unverifiable_person(user_text):
    names = sorted(unverifiable_people())
    return answers.fuzzy_find(user_text, names) if names else None


def location_words(rec):
    """Where is a remembered thing NOW, relative to the user? (Roadmap E4)"""
    if rec.get("session_id") == SESSION_ID and rec.get("world_angle") is not None:
        rel = spatial.relative_angle(rec["world_angle"], cumulative_camera_heading)
        return spatial.direction_phrase(rel), spatial.turn_instruction(rel), True
    # Seen in an earlier run: the heading was reset, so only the old zone is known
    return rec["last_zone"], None, False


def _relation_candidates(exclude):
    people = {p.lower() for p in known_people}
    out = []
    now = time.time()
    for n, d in live_memory.items():
        if now - d["last_seen"] > 2.5:      # only things visible right now
            continue
        if n.lower() == exclude.lower() or n in ("Unfamiliar Person", "Person") or n.lower() in people:
            continue
        out.append({"name": n.lower(), "world_angle": d.get("world_angle"),
                    "last_y": d.get("last_y"), "last_seen": d["last_seen"]})
    return out


def live_relation(name):
    d = live_memory.get(name)
    if not d or d.get("category") == "person" or name.lower() in {p.lower() for p in known_people}:
        return None
    target = {"name": name.lower(), "world_angle": d.get("world_angle"),
              "last_y": d.get("last_y"), "last_seen": d["last_seen"]}
    return spatial.relation_phrase(target, spatial.nearest_neighbour(target, _relation_candidates(name)))


def memory_relation(rec):
    if rec["name"] in {p.lower() for p in known_people}:
        return None
    target = {"name": rec["name"], "world_angle": rec.get("world_angle"),
              "last_y": rec.get("last_y"), "last_seen": rec["last_seen"]}
    others = [{"name": r["name"], "world_angle": r.get("world_angle"), "last_y": r.get("last_y"),
               "last_seen": r["last_seen"]}
              for r in memory_db.get_memories_seen_since(rec["last_seen"] - 30)
              if r.get("session_id") == SESSION_ID and r["name"] not in {p.lower() for p in known_people}]
    return spatial.relation_phrase(target, spatial.nearest_neighbour(target, others))


def answer_changes(current_time, user_text=""):
    """'What changed?' - events since the last time you asked (max 30 minutes back).

    'What changed since this morning / yesterday / I was away?' (changes/) looks
    back to that time instead, and reports what is still true at the end:
    things moved, and things that disappeared and were not seen again. Over
    hours, 'appeared' and 'out of view' of every glance around are noise."""
    global last_changes_query
    asked = changes.parse_since(user_text, current_time)
    if asked is not None:
        asked_since, since_words = asked
        events_list = changes.changes_in_period(memory_db.get_events_since(asked_since))
    else:
        since = current_time - 1800
        if last_changes_query is not None:
            since = max(since, last_changes_query)
        events_list = [ev for ev in memory_db.get_events_since(since)
                       if ev["type"] in ("MOVED", "GONE")
                       or (ev["type"] == "RETURNED" and ev.get("detail"))
                       or (ev["type"] == "APPEARED" and ev["ts"] > SESSION_START + 15)]
        since_words = None
    for ev in events_list:
        ev["name"] = spoken_name(ev["name"])
        if ev["type"] == "RETURNED":
            ev["type"] = "MOVED"   # came back somewhere else = it was moved
    last_changes_query = current_time
    summary = answers.summarise_changes(events_list, since=since_words)
    speak(summary[0].upper() + summary[1:])


def answer_who(current_time):
    """'Who was here?' - known people seen today, newest first."""
    lt = time.localtime(current_time)
    midnight = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 0, 0, 0, 0, 0, -1))
    if not known_people:
        speak("Nobody has been introduced to me by face yet, so I can't tell you who was here."
              if face_ident is not None else
              "Face recognition is off, so I can't tell you who was here.")
        return
    people = {p.lower(): p for p in known_people}
    since = {p.lower(): t for p, t in known_people.items()}
    # only sightings verified by face (older ones came from clothing colour)
    seen = [r for r in memory_db.get_memories_seen_since(midnight)
            if r["name"] in people and r["last_seen"] >= since[r["name"]]]
    if not seen:
        speak("I have not recognised anyone by face today.")
        return
    parts = []
    for r in seen:
        age = current_time - r["last_seen"]
        if age <= 2.5:
            parts.append(f"{people[r['name']]}, who is here right now")
        else:
            parts.append(f"{people[r['name']]}, last seen {answers.format_time_ago(age)}")
    speak("Today I saw " + " and ".join(parts) + ".")


def answer_recent(current_time):
    """'What did you see?' - things seen in the last 10 minutes that are not visible now."""
    recent = [r for r in memory_db.get_memories_seen_since(current_time - 600)
              if current_time - r["last_seen"] > 2.5]
    if not recent:
        speak("I have not seen anything else in the last ten minutes.")
        return
    parts = [f"{spoken_name(r['name'])} {answers.format_time_ago(current_time - r['last_seen'])}"
             for r in recent[:5]]
    speak("In the last ten minutes I also saw " + ", ".join(parts) + ".")


def answer_previous(found_target, current_time):
    """'Where was my bottle before?' - uses the event history (Roadmap E2/E6)."""
    history = memory_db.get_item_history(found_target)
    for ev in history:
        if ev["type"] in ("MOVED", "RETURNED") and ev.get("detail"):
            name = spoken_name(ev["name"])
            speak(f"Before it was moved {answers.format_time_ago(current_time - ev['ts'])}, "
                  f"{name} was {ev['detail'].replace('from ', '')}. Now it is {ev['zone']}.")
            return
    if history:
        speak(f"I have not seen {spoken_name(history[0]['name'])} move. "
              f"It was {history[0]['zone']} when I last noticed it.")
    else:
        speak(f"I have no history for {found_target}.")


def rename_command(user_text):
    """'rename my bottle to my medicine' / 'change my bottle to medicine'.

    The object keeps its colour fingerprint, last position and event history;
    only the name changes, in SQLite and in every in-memory table."""
    parsed = answers.parse_rename(user_text)
    if not parsed:
        speak("Say it like this: rename my bottle to my medicine.")
        return
    old_words, new_name = parsed
    candidates = set(known_objects.keys()) | {p.lower() for p in known_people} | set(memory_db.get_all_memory_names())
    old = answers.fuzzy_find(old_words, sorted(candidates))
    if not old:
        speak(f"I don't know anything called {old_words}. You can point the camera at it and say: this is my {new_name.replace('my ', '', 1)}.")
        return
    old = old.lower()
    if old.startswith("my ") and not new_name.startswith("my "):
        new_name = "my " + new_name
    if new_name == old:
        speak(f"It is already called {spoken_name(old)}.")
        return
    memory_db.rename(old, new_name)
    item_whereabouts.rename(old, new_name)
    personal_items.rename(old, new_name)
    if old in known_objects:
        known_objects[new_name] = known_objects.pop(old)
    refresh_people()      # face profiles were renamed in SQLite
    for tid, n in list(track_locked_identities.items()):
        if n.lower() == old:
            track_locked_identities[tid] = new_name.title()
    person_gate.rename(old, new_name.title())
    for k in list(live_memory):
        if k.lower() == old:
            live_memory[new_name.title()] = live_memory.pop(k)
    for k in list(event_tracker.items):
        if k.lower() == old:
            event_tracker.items[new_name.title()] = event_tracker.items.pop(k)
    for ent in resolver.entities.values():
        if (ent.get("name") or "").lower() == old:
            ent["name"] = new_name
    if home_map is not None:
        try:
            home_map.objects.rename(old, new_name)
        except Exception:
            pass
    print(f"✏️ Renamed '{old}' -> '{new_name}'")
    speak(f"Okay. {spoken_name(old)[0].upper() + spoken_name(old)[1:]} is now called {spoken_name(new_name)}.")


def forget_command(user_text):
    """Privacy: 'forget Sneha' / 'forget my bottle' deletes profile, memory and history."""
    candidates = set(known_objects.keys()) | {p.lower() for p in known_people} | set(memory_db.get_all_memory_names())
    target = answers.fuzzy_find(user_text.replace("forget", " "), sorted(candidates))
    if not target:
        speak("Tell me who or what to forget, for example: forget my bottle.")
        return
    memory_db.forget(target)
    item_whereabouts.forget(target)
    change_watch.forget(target)
    personal_items.forget(target)
    if home_map is not None:
        try:
            home_map.objects.forget(target)
        except Exception:
            pass
    if lost_found is not None:
        lost_found.forget(target)
    refresh_people()      # face profiles were deleted in SQLite
    for store in (known_people, legacy_people):
        for k in list(store):
            if k.lower() == target.lower():
                del store[k]
    LEGACY_PEOPLE.discard(target.lower())
    person_gate.forget_name(target)
    known_objects.pop(target.lower(), None)
    for k in list(live_memory):
        if k.lower() == target.lower():
            del live_memory[k]
    for tid in [t for t, n in track_locked_identities.items() if n.lower() == target.lower()]:
        del track_locked_identities[tid]
    for k in list(event_tracker.items):
        if k.lower() == target.lower():
            del event_tracker.items[k]
    speak(f"Done. I have forgotten {target}.")


def start_find(user_text, now, walk=True):
    """Start "find my ..." guidance. The main loop then feeds guide.observe()
    with every sighting of the target and speaks what guide.poll() returns.
    walk=False: no floor-plan walk first (we have just walked there, lostfound/)."""
    global guide_target
    target = None
    for hz in ("door", "stairs"):
        if hz in user_text or (hz == "stairs" and "stair" in user_text):
            if scene_hazards is None:
                speak(f"Door and stairs detection is off, so I can't look for the {hz}.")
                return
            target = {"kind": hz, "name": hz}
            label = f"the {hz}"
    if target is None:
        who = asked_about_unverifiable_person(user_text)
        if who:
            speak(f"I can't recognise {who.capitalize()} reliably yet. Please introduce them to me again by face.")
            return
        personal_q = personal_items.query(user_text, now)     # "find my cup": that one cup
        if personal_q and personal_q[0] == "say":
            speak(personal_q[1])
            return
        found = personal_q[1].title() if personal_q else find_target(user_text)
        if not found:
            speak("I can't look for that. I can find a bottle, cup, phone, remote, book, laptop, mouse, "
                  "chair, sofa, bed, table, door, stairs, people I know by face, and items you taught me. "
                  "To walk to a room or a place in your home, say: take me to the kitchen.")
            return
        name = found.lower()
        if name in {p.lower() for p in known_people}:
            target = {"kind": "person", "name": name}
        else:
            target = {"kind": "item", "name": name}
        label = spoken_name(found)
    guide_target = target
    print(f"🔎 Find mode: {target}")

    seen_t, seen = last_guide_seen
    visible_now = [o for o in seen if guide_matches(o)] if now - seen_t <= 0.7 else []
    if visible_now:
        speak(guide.start_visible(label, now, visible_now[0], cumulative_camera_heading))
        return
    offer = ""
    if target["kind"] == "item" and lost_found is not None and home_map is not None:
        # In another room (lostfound/): SENSE knows both rooms, so walk there over the floor
        # plan first; the camera guidance starts on arrival. Room of the user unknown: offer it.
        lost = lost_item_lookup(target["name"])
        if isinstance(lost, lostfound.Sighting) and lost.room:
            cur = home_map.current_room(now)
            cur_name = cur.get("name") if cur else None
            if walk and lost_found.elsewhere(lost, cur_name):
                reply = lost_found.walk_to(lost, now, cumulative_camera_heading, cur_name)
                if reply:
                    guide_target = None
                    speak(reply)
                    return
            if walk and not cur_name:
                offer = lost_found.offer(lost, None, now)
    speak(guide.start(label, now, find_memory(target, now)) + offer)


def find_memory(target, now):
    """Last remembered sighting, for "I last saw it on your left, near the laptop"."""
    if target["kind"] not in ("item", "person"):
        return None
    rec = memory_db.find_latest_memory(target["name"])
    if rec is None:
        return None
    if target["kind"] == "person":
        since = {p.lower(): t for p, t in known_people.items()}.get(target["name"])
        if since and rec["last_seen"] < since:
            return None      # that sighting came from clothing colour, not a face
    where, turn, same_session = location_words(rec)
    relation = memory_relation(rec) if same_session and target["kind"] == "item" else None
    if relation and target["name"].split()[-1] in relation:
        relation = None      # "the bicycle, next to the yellow bicycle": the same thing twice
    relation = (item_whereabouts.relation_for(rec) if target["kind"] == "item" else None) or relation
    if same_session and target["kind"] == "item" and (rec.get("status") or "").upper() == "GONE":
        where += ", but it disappeared from there, so it may have been moved"   # same honesty as "where is"
    return {"world_angle": rec.get("world_angle") if same_session else None,
            "age_text": answers.format_time_ago(now - rec["last_seen"]),
            "where": where if same_session else f"{where} at that time",
            "relation": relation,
            "turn": turn}


def guide_matches(o):
    """Does this sighting belong to the thing we are guiding to?"""
    if guide_target is None:
        return False
    kind, name = guide_target["kind"], guide_target["name"]
    if kind in ("door", "stairs"):
        return o.get("cls") == kind
    if kind == "person":
        return (o.get("person") or "").lower() == name
    if name in known_objects:                  # a personal item: only that item
        return name in o["names"]
    # a generic class ("bottle") or a remembered label ("white bottle")
    return name in o["names"] or name.split()[-1] == o.get("cls")


def box_iou(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def object_label(obj):
    """Spoken name for a persistent object: a person only by verified face."""
    if obj.cls == "person":
        return person_gate.spoken(obj.bt_id) if obj.bt_id is not None else "a person"
    return obj.cls if obj.cls == "stairs" else f"a {obj.cls}"


def update_coco_objects(dets, now, frame_w, frame_h):
    """Foundation fix 2 + 3: identity continuity and ONE alert per approach."""
    coco_objects.update(dets, now, tuple(shift_since_coco), frame_size=(frame_w, frame_h))
    shift_since_coco[:] = [0.0, 0.0]
    for obj, words in coco_objects.proximity_alerts(now, frame_w):
        where = spatial.direction_phrase(spatial.pixel_to_angle((obj.box[0] + obj.box[2]) / 2, frame_w))
        notifier.push(P1, f"near:coco:{obj.oid}", f"Careful, {object_label(obj)} {where}, {words}")


def update_scene_objects(dets, now, frame_w, frame_h, f_px):
    """Doors / stairs from the second model, with the same continuity layer."""
    cdets = [{"cls": n, "box": b, "conf": c, "bt_id": None, "can_create": True,
              "est": None if n == "door handle" else
              distance.object_distance(n, b, frame_w, frame_h, f_px, focal_unc=FOCAL_UNC)}
             for n, c, b in dets]
    _, created = scene_objects.update(cdets, now, tuple(shift_since_scene), frame_size=(frame_w, frame_h))
    shift_since_scene[:] = [0.0, 0.0]
    for obj, _ in created:
        angle = spatial.pixel_to_angle((obj.box[0] + obj.box[2]) / 2, frame_w)
        if obj.cls == "door":      # announced with its distance by door_distance.py, below
            door_ranger.on_created(obj, now, angle)
            continue
        prev = last_scene_announce.get(obj.cls)
        last_scene_announce[obj.cls] = (now, angle)
        if prev and now - prev[0] < 10.0 and abs(angle - prev[1]) < 25.0:
            continue      # the same door flickering in and out: say it once
        # was: box taller than 70% of the frame - but a 2 m door 3 m away already
        # is (smoke test). Use the distance estimate, or "wider than the view".
        d = obj.current_distance(now)
        very_close = obj.filled or (d is not None and d <= distance.ARM_REACH_M)
        notifier.push(P1, f"seen:{obj.cls}", f"{obj.cls.capitalize()} {spatial.direction_phrase(angle)}"
                      + (", very close" if very_close else ""))
    for obj, words in scene_objects.proximity_alerts(now, frame_w):
        where = spatial.direction_phrase(spatial.pixel_to_angle((obj.box[0] + obj.box[2]) / 2, frame_w))
        if notifier.push(P1, f"near:scene:{obj.oid}", f"Careful, {object_label(obj)} {where}, {words}") \
                and obj.cls == "door":
            door_ranger.note_alert(obj.oid, now)
    # after the warnings, so a distance update never follows a "Careful, door" at once
    for key, text in door_ranger.update(scene_objects.objects, now, frame_w, frame_h, f_px,
                                        cumulative_camera_heading, focal_unc=FOCAL_UNC,
                                        allow_updates=not guide.active and notifier.level != "quiet"):
        notifier.push(P1, key, text)


def handle_event(ev):
    """Log an event to SQLite and decide whether it is worth saying (Roadmap E2 + E3)."""
    name, kind = ev["name"], ev["type"]
    detail = f"from {ev['from_zone']}" if ev.get("from_zone") else None
    memory_db.log_event(ev["ts"], name, kind, ev.get("zone"), ev.get("world_angle"),
                        SESSION_ID, ev.get("dist_feet"), detail)
    icon = {"APPEARED": "🆕", "MOVED": "↔️", "GONE": "📤", "OUT_OF_VIEW": "🙈", "RETURNED": "👋"}.get(kind, "•")
    print(f"{icon} {kind}: '{name}' {ev.get('zone') or ''} {detail or ''}".rstrip())
    if kind in ("GONE", "OUT_OF_VIEW"):
        memory_db.set_object_status(name, kind)

    lower = name.lower()
    is_person = lower in {p.lower() for p in known_people}
    is_personal = is_person or lower in known_objects
    if ev.get("world_angle") is not None:
        where = spatial.direction_phrase(spatial.relative_angle(ev["world_angle"], cumulative_camera_heading))
    else:
        where = ev.get("zone") or ""
    label = spoken_name(name)
    label = label[0].upper() + label[1:]

    text = None
    if is_person:
        if kind in ("APPEARED", "RETURNED"):
            text = f"{label} is here, {where}"
        elif kind == "GONE":
            text = f"{label} has left"
    else:
        if kind == "MOVED" or (kind == "RETURNED" and ev.get("from_zone")):
            text = f"{label} was moved. It is now {where}"
        elif kind == "GONE":
            text = f"{label} is no longer {where}"
        elif kind == "APPEARED":
            text = f"I see {spoken_name(name)} {where}"
    if text and not ev.get("brief"):
        notifier.push(P2 if is_personal else P3, lower, text)


# Whisper hint words (whisper_prompt) come from refresh_people(): names are only
# included for people SENSE can verify, so Whisper is not nudged into hearing a
# name that was never said.
WHISPER_JUNK = {"", "listening", "you", "thank you", "thanks for watching", "bye"}
LISTEN_START_TIMEOUT_S = 5.0     # time to START speaking (as before PR #3: 4.5)
LISTEN_MAX_PHRASE_S = 5.0        # longest question (as before PR #3). Noise can keep the
                                 # mic "hearing speech", so this cap is the worst case.

HINDI_HINTS = " फोन, बोतल, चाबी, दरवाज़ा, कुर्सी, मेज़."   # nouns only, never command words (see refresh_people)


def listen_in_background(whisper_opts=None):
    """Listener thread: cue, record, transcribe. Never answers (main thread does).

    Speed fix (krish, field test 2): PR #3 waited for a spoken "Listening.",
    then a beep, then 0.4 s of noise calibration, and allowed 8 s phrases:
    about 1.5 s extra before the mic opened and up to 3 s extra recording.
    Now: stop any speech, play only the short beep (~0.15 s, it has ended
    before the mic opens, so the mic cannot hear SENSE), then record with the
    old limits. Timings are printed so slow steps are visible.
    """
    global is_listening
    is_listening = True
    t0 = time.time()
    stage = "mic"   # which step failed, for a clearer spoken message (ear_errors.py)
    try:
        platform_audio.stop_speech()
        # Bug fix ("this is Sneha" heard as just the name): opening the Mac microphone
        # takes ~1 s. We used to beep FIRST, so the user started talking while the
        # mic was still closed and "This is" was lost. Now the mic is opened first
        # and the beep means "the mic is already recording".
        mic_ctx = platform_audio.open_microphone(sr_module=sr)
        if mic_ctx is None:
            mic_ctx = sr.Microphone()
        with mic_ctx as source:
            t_mic = time.time()
            # Mac test 2: a BLOCKING afplay took ~1.4 s (player start-up), and the mic
            # was not being read meanwhile, so "This" was dropped again. Start the beep
            # in the background (a short-lived process, not a Python thread) and start
            # recording at once: everything from the moment the mic opened is kept.
            platform_audio.play_earcon("listen", rate_wpm=speech_rate)
            print(f"\n🎙️ Listening now... (mic open after {t_mic - t0:.2f}s, recording)")
            audio = recognizer.listen(source, timeout=LISTEN_START_TIMEOUT_S,
                                      phrase_time_limit=LISTEN_MAX_PHRASE_S)
        t_rec = time.time()
        stage = "transcribe"
        ear_errors.ok()
        # Microphone is released before the (slower) transcription
        opts = whisper_opts or {"model": "tiny"}
        if "language" not in opts:            # English mode
            # English mode means English: without a language Whisper guessed the language
            # itself, and on Sneha's Mac (16 Dec) it wrote English speech in Devanagari
            # ("किषन, काब है?"). Hindi is only listened for in Hindi / Hinglish mode.
            # One pass at temperature 0 (no random retries, which invent sentences
            # from noise), and the per-segment scores to judge the result by.
            result = hindi_whisper.transcribe_english(audio, whisper_prompt)   # on an NVIDIA card
            if result is None:
                language_config.release_other_models(recognizer, opts["model"])   # after Hindi mode
                hindi_whisper.clear()
                result = recognizer.recognize_whisper(
                    audio,
                    model=opts["model"],
                    language="english",
                    initial_prompt=whisper_prompt,
                    show_dict=True,
                    **language_config.TRANSCRIBE_OPTIONS
                )
            text = (result.get("text", "") if isinstance(result, dict) else str(result)).strip()
            doubt = language_config.transcript_doubt(result)
        else:                                 # Hindi / Hinglish (language_config.py)
            text = transcribe_hindi(audio, opts)
            doubt = None
        if not doubt and language_config.foreign_script(text):
            doubt = "letters SENSE never expects"
        t_done = time.time()
        heard_as = "" if "language" not in opts else f" [heard as {hindi_whisper.last_info.get('language', '?')}]"
        print(f"👂 Heard: '{text}'{heard_as}  ⏱ recorded {t_rec - t_mic:.1f}s, Whisper {t_done - t_rec:.1f}s, "
              f"total {t_done - t0:.1f}s since space")
        if text.lower().strip(" .!?,") in WHISPER_JUNK or multilingual_commands.is_junk(text):
            voice_queue.put(("error", nothing_heard(audio, opts, text)))
        elif doubt and not answers.is_sos_command(text):
            # A mishearing must not be answered as a question (it was answered as
            # "where is the red bottle"). An SOS is always passed on.
            print(f"   ⚠️ Not trusted ({doubt}), asking again.")
            voice_queue.put(("unclear", text))
        else:
            # Do NOT answer here: hand the text to the main thread.
            voice_queue.put(("text", text))
    except sr.WaitTimeoutError:
        ear_errors.ok()   # the mic opened and listened: it works
        voice_queue.put(("error", "I didn't hear anything. Press space and speak after the beep."))
    except Exception as e:
        voice_queue.put(("error", ear_errors.sentence(stage, e)))
    finally:
        is_listening = False

def nothing_heard(audio, opts, text):
    """Print WHY a question came back empty (mic level, mode, Whisper's verdict)
    and pick the spoken help. Field test (17 Dec): three questions in a row were
    "Heard: ''" with nothing to tell a quiet or wrong microphone from Whisper."""
    try:
        samples = language_config.to_16k_float(audio.get_raw_data(), audio.sample_rate, audio.sample_width)
        peak, db = language_config.audio_level(samples)
    except Exception:  # noqa: BLE001
        peak, db = None, None
    mode = "English" if "language" not in opts else "Hindi/Hinglish"
    info = hindi_whisper.last_info if "language" in opts else {}
    level = f"peak {peak:.2f}, average {db:.0f} dBFS" if peak is not None else "unknown"
    print(f"   ⚠️ Empty transcript: {mode} mode, Whisper '{opts.get('model')}', mic level {level}"
          + (f", Whisper said: {text!r}" if text else "")
          + (f", rejected as {info['rejected']} (no-speech {info.get('no_speech') or 0:.2f}, "
             f"avg log-prob {info.get('avg_logprob') or 0:.2f})" if info.get("rejected") else ""))
    if peak is not None and peak < 0.02:
        print(platform_audio.mic_silence_console_note())
        return ("I could not hear you, the microphone sounds almost silent. "
                "Please check the microphone, then press space and speak after the beep.")
    return "I didn't hear a question. Press space and speak after the beep."


ear_errors = EarErrors()   # mic vs speech-recognition failures, with guidance

hindi_whisper = language_config.WhisperCache()   # one model, loaded once; on an NVIDIA card English uses it too


def transcribe_hindi(audio, opts):
    """Whisper in Hindi with ONE model in memory, loaded once and reused (see
    language_config.WhisperCache). If the bigger model cannot load (for example
    it was never downloaded and there is no internet), fall back to the tiny
    model instead of failing the question. Runs on the listener thread."""
    model = opts["model"]
    language_config.release_other_models(recognizer, model)
    try:
        return hindi_whisper.transcribe(audio, model, opts["language"], whisper_prompt + HINDI_HINTS,
                                        english_prompt=whisper_prompt)
    except Exception as e:  # noqa: BLE001
        if model == "tiny":
            raise
        print(f"Whisper '{model}' failed ({e}); using 'tiny' for this question.")
        return hindi_whisper.transcribe(audio, "tiny", opts["language"], whisper_prompt + HINDI_HINTS,
                                        english_prompt=whisper_prompt)


def trigger_voice():
    global is_listening
    if not is_listening:
        # Set the flag BEFORE starting the thread, so a second key press
        # can never start a second listener (keeps us at 2 threads max).
        is_listening = True
        # language is read here, on the main thread, and handed to the listener
        opts = language_config.whisper_options(language_config.current(memory_db.get_setting),
                                               memory_db.get_setting)
        threading.Thread(target=listen_in_background, args=(opts,), daemon=True).start()

def process_voice_queue():
    """Runs on the main thread: answers any transcripts the listener produced."""
    while True:
        try:
            kind, payload = voice_queue.get_nowait()
        except queue.Empty:
            return
        if kind == "text":
            answer_voice_query(payload)
        elif kind == "unclear":
            guiding = home_map is not None and getattr(home_map, "guiding", lambda: False)()
            speak("Sorry, I didn't catch that. " + ("Say ready, repeat, or stop." if guiding
                                                     else "Please say it again."))
        else:
            speak(payload)

# Startup Greeting
saved_items = memory_db.get_all_remembered_items()
print(f"💾 Restored {len(saved_items)} objects and {len(known_people)} people.")
startup = f"Sense Master Online. Restored {len(saved_items)} objects and {len(known_people)} people."
if face_ident is None:
    startup += " Face recognition is off, so I will not name people."
elif unverifiable_people():
    n = len(unverifiable_people())
    startup += (f" {n} {'person was' if n == 1 else 'people were'} taught with the old clothing method. "
                f"Please introduce them again by face.")
# Say which language SENSE listens in: the choice is saved, so Hindi mode from an
# earlier run stays on after a restart (Mac, 18 Dec) and must not be a surprise.
_voice_lang = language_config.current(memory_db.get_setting)
_listen = language_config.whisper_options(_voice_lang, memory_db.get_setting)
_hindi_model = hindi_whisper.backend_for(_listen["model"]) if "language" in _listen else \
    ((hindi_whisper.gpu_name(), "cuda") if hindi_whisper.gpu_name() else (_listen["model"], "torch"))
print(f"🌐 Voice language: {_voice_lang} (Whisper '{_listen['model']}'"
      + f" running as '{_hindi_model[0]}' on "
      + {"mlx": "the Mac GPU (MLX)", "cuda": "the NVIDIA card"}.get(_hindi_model[1], "the CPU") + ", "
      + ("English only)" if "language" not in _listen else
         "Hindi unless clearly English)" if _listen["language"] == language_config.HINDI_FIRST else
         "English or Hindi per question)")
      + (". Say 'English mode' to switch." if _voice_lang != language_config.ENGLISH else ""))
if language_config.startup_note(_voice_lang):
    startup += " " + language_config.startup_note(_voice_lang)
# Hindi mode saved from an earlier run, or an NVIDIA card: load the Whisper model now
# (a few seconds, once) so the first question is not the slow one.
if "language" in _listen or _hindi_model[1] == "cuda":
    _t_warm = time.time()
    if hindi_whisper.warm(_listen["model"] if "language" in _listen else _hindi_model[0]):
        print(f"🌐 Whisper ready in {time.time() - _t_warm:.1f}s.")
missed_reminder = routine.startup()
if missed_reminder:
    startup += " " + missed_reminder
speak(startup)

# =====================================================================
# 5. MAIN REAL-TIME MULTIMODAL LOOP
# =====================================================================
try:
    while True:
        # Answer pending voice questions first, on the main thread, using the
        # crops and memory from the previous frame (before they are cleared below).
        process_voice_queue()

        # camera_guard.py: a dropped camera no longer ends SENSE; it says so, keeps
        # answering voice commands (SOS included) and reconnects
        cam_state, frame, cam_note = camera_guard.read(time.time())
        if cam_note:
            speak(cam_note)
        if cam_state == "end":
            break
        if cam_state == "waiting":
            # Reminders (medicine!) still ring while the camera is lost; there is no
            # obstacle warning to wait for, only speech and listening.
            reminder_now = routine.tick(time.time(), can_speak=not is_speaking() and not is_listening
                                        and notifier.safety_clear())
            if reminder_now:
                speak(reminder_now)
            elif upi_help is not None:   # payment messages are still read out (no camera: no scanning)
                upi_msg = upi_help.poll(time.time(), can_speak=not is_speaking() and not is_listening
                                        and notifier.safety_clear())
                if upi_msg:
                    speak(upi_msg.text)
            key = cv2.waitKey(30) & 0xFF
            if key == ord('q'):
                platform_audio.stop_speech()
                break
            elif key == ord(' '):
                trigger_voice()
            continue
        if cam_state == "recovered":
            p0 = None                  # a fresh picture: restart optical flow from it
            old_gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

        current_time = time.time()
        frame_height, frame_width, _ = frame.shape
        f_px = distance.focal_px(frame_width, focal_ratio=FOCAL_RATIO)
        frame_gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        raw_frame = frame.copy()   # crops come from here: `frame` gets HUD boxes drawn on it
        frame_count += 1

        # -------------------------------------------------------------
        # SUB-SYSTEM A: ROBUST BACKGROUND OPTICAL FLOW & HEADING
        # -------------------------------------------------------------
        bg_mask = np.zeros((frame_height, frame_width), dtype=np.uint8)
        bg_mask[0:int(frame_height * 0.45), :] = 255
        # People are not background: Sneha's head and hands moving in front of the laptop
        # camera read as "CAM MOVING" (20 Dec), so nothing was remembered while she showed
        # things to it. Their boxes from the last detector frame are left out.
        for px1, py1, px2, py2 in last_person_boxes:
            bg_mask[max(0, int(py1)):max(0, int(py2)), max(0, int(px1)):max(0, int(px2))] = 0

        camera_dx = 0.0
        camera_dy = 0.0
        camera_speed = 0.0
        lk_points = 0

        if p0 is not None and len(p0) > 0:
            p1, st, err = cv2.calcOpticalFlowPyrLK(old_gray, frame_gray, p0, None, **lk_params)
            if p1 is not None and st is not None:
                good_new = p1[st == 1]
                good_old = p0[st == 1]

                if len(good_new) >= 4:
                    displacements = good_new - good_old
                    camera_dx = np.median(displacements[:, 0])
                    camera_dy = np.median(displacements[:, 1])
                    camera_speed = (camera_dx**2 + camera_dy**2)**0.5
                    lk_points = len(good_new)

                    if len(good_new) < 60:
                        fresh_pts = pick_points(frame_gray, bg_mask)
                        if fresh_pts is not None:
                            good_new = np.vstack((good_new.reshape(-1, 1, 2), fresh_pts))

                    p0 = good_new.reshape(-1, 1, 2)
                else:
                    p0 = pick_points(frame_gray, bg_mask)
            else:
                p0 = pick_points(frame_gray, bg_mask)
        else:
            p0 = pick_points(frame_gray, bg_mask)

        old_gray = frame_gray.copy()
        # Heading: LK as before, phase correlation when a quick turn defeats LK (heading_fusion.py)
        heading_dx = turn_estimator.update(frame_gray, camera_dx, lk_points)
        cumulative_camera_heading = spatial.wrap_angle(
            cumulative_camera_heading + turn_estimator.add_turn(-heading_dx * (65.0 / float(frame_width))))

        # Sudden obstacle, any kind (wall, door, box, hand): optical-flow looming
        # (time between the two PICTURES: with a live camera not the same as between two loops)
        taken = getattr(camera_guard.camera, "frame_time", None) or current_time
        frame_dt = (taken - last_frame_time) if last_frame_time else 0.0
        last_frame_time = taken
        ttc = looming.update(frame_gray, frame_dt)
        if ttc is not None:
            notifier.push(P1, "looming", "Stop. Something is right in front of you")
        shift_since_coco[0] += camera_dx
        shift_since_coco[1] += camera_dy
        shift_since_scene[0] += camera_dx
        shift_since_scene[1] += camera_dy
        if scene_hazards is not None:
            scene_dets = scene_hazards.detect(raw_frame, frame_count, current_time)
            if scene_dets is not None:      # the door model ran on this frame
                update_scene_objects(scene_dets, current_time, frame_width, frame_height,
                                     distance.focal_px(frame_width, focal_ratio=FOCAL_RATIO))
        is_camera_moving = camera_speed > 3.0
        if depth_overlay is not None:
            depth_overlay.maybe_update(raw_frame, frame_count, is_camera_moving)
        if is_camera_moving:
            last_camera_move_time = current_time
        camera_is_stable = (current_time - last_camera_move_time) > 0.8
        if upi_help is not None:  # does nothing until "scan the QR code"; payment messages checked once a second
            upi_help.feed(raw_frame, current_time, camera_moving=is_camera_moving)
            upi_msg = upi_help.poll(current_time, can_speak=not is_listening and not is_speaking()
                                    and notifier.safety_clear())
            if upi_msg:
                speak(upi_msg.text)
        if ocr is not None:  # does nothing until asked; tesseract runs as its own process, never blocks
            ocr.feed(raw_frame, current_time, camera_moving=is_camera_moving)
            ocr_msg = ocr.poll(current_time, can_speak=not is_listening and not is_speaking())
            if ocr_msg and ocr_msg.is_answer:     # the user asked: answer now (SENSE is quiet)
                speak(ocr_msg.text)
            elif ocr_msg:                         # "keep reading" news: the notifier lets safety go first
                notifier.push(P2, ocr_msg.key, ocr_msg.text)

        # -------------------------------------------------------------
        # SUB-SYSTEM B: PERCEPTION & TRACKING (YOLOv8s + ByteTrack)
        # -------------------------------------------------------------
        # frame_pick.py (all off by default): SENSE_SHARP_PICK runs YOLO on the sharpest
        # frame of each group of 3 while moving; SENSE_LOWLIGHT averages still dark frames;
        # SENSE_STILL_SKIP leaves out frames that look the same as the last one YOLO saw
        should_run_yolo = sharp_picker.should_run(frame_gray, frame_count, camera_is_stable)
        if should_run_yolo and still_skip.skip(
                frame_gray, camera_is_stable, current_time,
                busy=bool(last_person_boxes) or guide.active or enrolment is not None or gas.state == "on"):
            should_run_yolo = False
        det_frame = low_light.frame_for_detector(raw_frame, frame_gray, camera_is_stable) \
            if should_run_yolo else frame

        if should_run_yolo:
            # Foundation fix 2: conf=0.10 (was 0.30). ByteTrack's second stage keeps
            # tracks alive with LOW-score boxes (0.1-0.25) during blur or partial
            # occlusion; filtering them out before tracking broke tracks. SENSE's
            # own per-class confidence gates below still decide what is announced.
            results = model.track(det_frame, persist=True, conf=0.10, tracker=TRACKER_CFG, verbose=False,
                                  **detector_options)
            boxes = results[0].boxes
            detections = household.from_boxes(boxes, model.names)
            house_dets, house_ms = None, 0.0
            if household_det is not None:
                try:
                    _t0 = time.time()
                    house_dets = household_det.track(det_frame)
                    house_ms = (time.time() - _t0) * 1000
                except Exception as e:  # noqa: BLE001  the COCO model alone still works
                    print(f"🏠🔎 Household model error ({e}); using the COCO model only.")
                    household_det = None
            detector_report.report(detections, house_dets, house_ms)
            if house_dets is not None:
                detections = household_merger.merge(detections, house_dets, current_time)
            gas_msg = gas.update([(d.name, d.conf) for d in detections], current_time)
            if gas_msg:   # safety: said even in quiet mode, and between direction steps
                notifier.push(P1, "gas:off" if gas_msg == gas_watch.NOW_OFF else "gas:on", gas_msg)
        else:
            # Foundation fix 2: no stale boxes. Objects keep their identity in
            # continuity.py while YOLO is skipped, but nothing old is shown or used.
            boxes = None
            detections = []
        continuity_dets = []

        candidates = []
        if should_run_yolo:     # skipped frame: keep the last crops ("this is Sneha" while the image moves)
            active_people_crops.clear()
            active_object_crops.clear()
            weak_object_crops.clear()
        frame_observations = {}   # name -> this frame's stable observation (Roadmap E2)
        enrol_candidates = []     # (eye px, track id, face embedding) while enrolling
        guide_seen = []           # confirmed sightings this frame, for "find my ..." guidance

        if should_run_yolo:
            last_person_boxes = [d.xyxy for d in detections if d.name == "person" and d.conf >= 0.35]
        person_boxes_now = [d.xyxy for d in detections if d.name == "person" and d.conf >= 0.35]
        book_boxes_now = [d.xyxy for d in detections if d.name == "book"]   # flat printed things (held.py)
        if detections:
            for det in detections:       # COCO and household boxes (household.py), one shape
                raw_name = det.name
                track_id = det.track_id
                conf = det.conf
                track_last_seen[track_id] = current_time
                x1, y1, x2, y2 = det.xyxy
                center_x = int((x1 + x2) / 2)
                center_y = int((y1 + y2) / 2)
                # Held up to the camera (held.py): "toothbrush" -> "pen", a squat "phone" -> "bottle"
                is_held = held_items.is_held(raw_name, det.xyxy, person_boxes_now, frame_width, frame_height)
                if is_held:
                    raw_name = held_items.held_name(raw_name, det.xyxy, book_boxes_now)
                    if ocr is not None and raw_name in ("book", "medicine strip", "wallet"):
                        ocr.set_held_box(det.xyxy, current_time)   # key M reads the note there (ocr/)

                # Persistent identity + proximity for things you can walk into
                sense_name = "person" if raw_name == "person" else HAZARD_ITEMS.get(raw_name)
                if sense_name in CONTINUITY_CLASSES:
                    rb = raw_detection_box((x1, y1, x2, y2), det.lookup_conf, det.cls_id)
                    bx = (max(0, rb[0]), max(0, rb[1]), min(frame_width, rb[2]), min(frame_height, rb[3]))
                    if sense_name == "person":
                        eye_t, eye_px_c = face_eye_px.get(track_id, (0.0, None))
                        est_c = distance.person_distance(bx, frame_width, frame_height, f_px,
                                                         eye_px=eye_px_c if current_time - eye_t < 0.5 else None,
                                                         focal_unc=FOCAL_UNC)
                    else:
                        est_c = distance.object_distance(sense_name, bx, frame_width, frame_height,
                                                         f_px, focal_unc=FOCAL_UNC)
                    continuity_dets.append({"cls": sense_name, "box": bx, "conf": conf, "bt_id": track_id,
                                            "can_create": conf >= CONTINUITY_MIN_CREATE_CONF, "est": est_c})

                # Sudden-obstacle check for the OTHER YOLO classes (box growth),
                # on fresh detections only, even while walking.
                if sense_name not in CONTINUITY_CLASSES and raw_name not in gas_watch.NAMES \
                        and not is_held and conf >= 0.35 and approach.update(
                        track_id, current_time, y2 - y1, frame_height,
                        spatial.pixel_to_angle(center_x, frame_width),
                        is_person=(raw_name == "person")):
                    said = ALLOWED_ITEMS.get(raw_name) or "something"   # never COCO's odd guesses ("toothbrush")
                    notifier.push(P1, f"approach:{said}", f"Careful, {'a ' + said if said != 'something' else said} right in front of you")

                # Hold the class steady per track (class_vote.py): YOLO flips a phone to
                # "remote" for a frame or two. Hazard checks above use the raw class.
                raw_name = class_votes.update(track_id, raw_name, conf, current_time, fresh=should_run_yolo)
                if raw_name == "person":
                    entity_name = "person"
                elif raw_name in ALLOWED_ITEMS:
                    entity_name = ALLOWED_ITEMS[raw_name]
                else:
                    continue

                # Smoothed confidence per track; drop tracks that are not convincing
                if should_run_yolo:
                    prev_conf = track_conf.get(track_id, conf)
                    track_conf[track_id] = (1 - CONF_SMOOTHING) * prev_conf + CONF_SMOOTHING * conf
                need = MIN_CONFIDENCE.get(entity_name, DEFAULT_MIN_CONFIDENCE)
                if is_held:      # shown on purpose (held.py): the back of a phone scored 0.31
                    need = min(need, held_items.HELD_MIN_CONF)
                if track_conf.get(track_id, conf) < need:
                    if should_run_yolo and entity_name != "person" and conf >= WEAK_TEACH_MIN_CONF:
                        wx1, wy1, wx2, wy2 = max(0, x1), max(0, y1), min(frame_width, x2), min(frame_height, y2)
                        wcrop = raw_frame[wy1:wy2, wx1:wx2]
                        if wcrop.size > 0:
                            weak_object_crops[track_id] = {"crop": wcrop, "area": (wx2 - wx1) * (wy2 - wy1),
                                                           "category": entity_name, "conf": conf}
                    continue

                candidates.append({
                    "track_id": track_id,
                    "name": entity_name,
                    "conf": conf,
                    "box": (x1, y1, x2, y2),
                    "center": (center_x, center_y),
                    "cls_id": det.cls_id,
                    "lookup_conf": det.lookup_conf,   # the detector's own score (household.Merger)
                })

        if should_run_yolo:
            update_coco_objects(continuity_dets, current_time, frame_width, frame_height)

        # Duplicate suppression: two boxes for the SAME thing (YOLO sometimes gives
        # one object two classes). Was: any box within 75 px of a stronger one, which
        # also deleted a phone lying on a laptop. Now the boxes must overlap heavily.
        filtered_candidates = []
        candidates.sort(key=lambda c: c["conf"], reverse=True)

        for cand in candidates:
            cx, cy = cand["center"]
            conflict = False
            for chosen in filtered_candidates:
                if box_iou(cand["box"], chosen["box"]) > 0.7:
                    conflict = True
                    break
            if not conflict:
                filtered_candidates.append(cand)
        if ocr is not None and should_run_yolo:   # "read this" uses them to know which object holds the text
            ocr.set_objects([(c["name"], c["box"]) for c in filtered_candidates])

        # -------------------------------------------------------------
        # SUB-SYSTEM D: DUAL-TIER OBJECT & PERSON RE-ID
        # -------------------------------------------------------------
        for cand in filtered_candidates:
            tid = cand["track_id"]
            track_votes[tid].append(cand["name"])
            if len(track_votes[tid]) > 15:
                track_votes[tid].pop(0)

            # Lock-on needs a few consistent frames (field-test fix: fewer random "phones")
            winner_name, winner_votes = Counter(track_votes[tid]).most_common(1)[0]
            if len(track_votes[tid]) >= MIN_FRAMES_TO_CONFIRM and winner_votes / len(track_votes[tid]) >= MIN_CLASS_SHARE:
                entity_settled = True   # becomes False while a new object's colour is still being voted
                x1, y1, x2, y2 = cand["box"]
                x1, y1 = max(0, x1), max(0, y1)
                x2, y2 = min(frame_width, x2), min(frame_height, y2)
                center_x, center_y = cand["center"]

                zone = get_spatial_zone_from_x(center_x, frame_width)
                w_px = x2 - x1
                h_px = y2 - y1
                crop = raw_frame[y1:y2, x1:x2]

                           # --- BRANCH 1: PERSON RE-ID ---
                if winner_name == "person":
                    # Audit fix 1 + 4: detection + tracking say "a person is here", never
                    # who. A name appears only after face checks pass the identity gate.
                    person_gate.touch(tid, current_time)
                    enrolling = enrolment is not None
                    if face_ident is not None and should_run_yolo and (enrolling or frame_count % FACE_EVERY_N == 0):
                        result, eye_px, emb = face_ident.check(raw_frame, (x1, y1, x2, y2))
                        if not enrolling:
                            person_gate.observe(tid, result)
                        elif emb is not None:
                            enrol_candidates.append((eye_px or 0.0, tid, emb))
                        if eye_px:
                            face_eye_px[tid] = (current_time, eye_px)
                        if not enrolling and guardian_hooks is not None:   # unfamiliar faces -> guardian review
                            guardian_hooks.on_face_check(tid, result, emb, eye_px, raw_frame,
                                                         (x1, y1, x2, y2), current_time)
                    verified = person_gate.label(tid)

                    # Audit fix 2: geometry with cut-off detection and an error range;
                    # the eye distance of a visible face is the most reliable cue
                    eye_t, eye_px = face_eye_px.get(tid, (0.0, None))
                    est = distance.person_distance((x1, y1, x2, y2), frame_width, frame_height, f_px,
                                                   eye_px=eye_px if current_time - eye_t < 0.5 else None,
                                                   focal_unc=FOCAL_UNC)
                    display_name = verified if verified else "Person"

                    if crop.size > 0:
                        active_people_crops[tid] = {
                            "crop": crop,
                            "area": w_px * h_px,
                            "box": (x1, y1, x2, y2),
                            "current_label": display_name,
                            "frame_width": frame_width
                        }
                    is_custom_item = verified is not None

                # --- BRANCH 2: DUAL-TIER OBJECT RE-ID ---
                else:
                    est = distance.object_distance(winner_name, (x1, y1, x2, y2), frame_width,
                                                   frame_height, f_px, focal_unc=FOCAL_UNC)

                    if crop.size > 0:
                        active_object_crops[tid] = {
                            "crop": crop,
                            "area": w_px * h_px,
                            "category": winner_name,
                            "center_x": center_x,     # where it is, for "this is my cup" (personal/)
                        }

                    # Check if this tracklet is locked to a custom item OF THIS SAME CATEGORY!
                    is_custom_item = False
                    if tid in track_locked_identities and not personal_items.enabled:
                        locked_name = track_locked_identities[tid].lower()
                        if locked_name in known_objects and known_objects[locked_name]["category"] == winner_name:
                            display_name = track_locked_identities[tid]
                            is_custom_item = True
                        else:
                            del track_locked_identities[tid]

                    if not is_custom_item:
                        custom_match = custom_item_for_track(tid, crop, winner_name, center_x, current_time)
                        if custom_match:
                            display_name = custom_match.title()
                            track_locked_identities[tid] = display_name
                            is_custom_item = True
                        else:
                            # Roadmap E1: stable identity. Colour is voted over many
                            # frames and the name is frozen once settled, so one
                            # physical object keeps ONE memory record (identity.py).
                            sig = get_unified_chroma_signature(crop) if crop.size > 0 else None
                            color_now = get_dominant_color_name(crop, winner_name) if crop.size > 0 else ""
                            eid = resolver.resolve(tid, winner_name, sig, color_now,
                                                   (center_x, center_y), current_time,
                                                   learn=camera_is_stable)
                            display_name = resolver.display_label(eid, winner_name) if eid else winner_name.capitalize()
                            entity_settled = eid is not None and resolver.name_of(eid) is not None

                # "Find my ..." guidance: the detector's own box (not ByteTrack's
                # Kalman-smoothed one, which lags behind while you walk or turn)
                gb = raw_detection_box(cand["box"], cand["lookup_conf"], cand["cls_id"])
                gb = (max(0, gb[0]), max(0, gb[1]), min(frame_width, gb[2]), min(frame_height, gb[3]))
                g_est = est if winner_name == "person" else distance.object_distance(
                    winner_name, gb, frame_width, frame_height, f_px, focal_unc=FOCAL_UNC)
                guide_seen.append({"names": {display_name.lower(), winner_name}, "cls": winner_name,
                                   "person": verified if winner_name == "person" else None,
                                   "angle": spatial.pixel_to_angle((gb[0] + gb[2]) / 2, frame_width),
                                   "dist_m": g_est.metres,
                                   "max_m": g_est.high if g_est.upper_bound_only else None,
                                   "filled": distance.clipped_edges(gb, frame_width, frame_height) >= {"left", "right"}})

                dist_feet = distance.feet_or_none(est)     # None when unknown
                dist_phrase = distance.phrase(est)         # a range or a band, never false precision
                if qa is not None:   # read-only copy of this sighting for questions (interactive/)
                    qa.see(tid, winner_name, display_name, verified if winner_name == "person" else None,
                           (x1, y1, x2, y2), crop, dist_phrase, est.metres, frame_width, frame_height)

                # Update Live Memory (Roadmap E4: every observation gets a WORLD angle)
                if camera_is_stable and display_name == "Person":
                    # unnamed people are counted per track, not merged under one name
                    live_people[tid] = {"last_seen": current_time, "zone": zone, "dist_phrase": dist_phrase}
                elif camera_is_stable:
                    is_trackable = entity_settled
                    obs_angle = spatial.world_angle(center_x, frame_width, cumulative_camera_heading)

                    # One physical object, one live entry: when its confirmed class flips
                    # (phone -> remote) the old name is dropped at once instead of being
                    # listed beside the new one for 2.5 s ("I see a phone and a remote")
                    # (tools/stress_detection.py, announce area: 14% of flickering objects)
                    for _stale in [k for k, v in live_memory.items() if v.get("tid") == tid and k != display_name]:
                        del live_memory[_stale]
                    live_memory[display_name] = {
                        "last_zone": zone,
                        "last_seen": current_time,
                        "dist_feet": dist_feet,
                        "dist_phrase": dist_phrase,
                        "last_x": center_x,
                        "last_y": center_y,
                        "world_angle": obs_angle,
                        "category": winner_name,
                        "tid": tid,
                    }

                    if is_trackable:
                        # Events and SQLite writes happen once per frame below (E2)
                        frame_observations[display_name] = {
                            "zone": zone, "world_angle": obs_angle,
                            "x": center_x, "y": center_y, "dist_feet": dist_feet,
                            "box": (x1, y1, x2, y2), "category": winner_name,   # for whereabouts/
                            "tid": tid,                                          # for changes/ ("looks like yours")
                        }

                # Visual Rendering
                if is_custom_item:
                    box_color = (0, 255, 120)  # Green: Personal item or known person!
                elif winner_name == "person":
                    box_color = (0, 165, 255)  # Orange: Unfamiliar person
                else:
                    box_color = (0, 220, 255)  # Cyan: Color-tagged generic object

                tag_status = f"({dist_phrase})" if camera_is_stable else "(CAM MOVING)"
                cv2.rectangle(frame, (x1, y1), (x2, y2), box_color, 2)
                cv2.putText(
                    frame, 
                    f"{display_name} {tag_status}", 
                    (x1, max(25, y1 - 8)), 
                    cv2.FONT_HERSHEY_SIMPLEX, 
                    0.55, 
                    box_color,
                    2
                )

        # -------------------------------------------------------------
        # SUB-SYSTEM D.1: EVENTS, MEMORY WRITES & NOTIFICATIONS (Roadmap E2/E3)
        # The state machine in events.py waits GONE_AFTER_S before declaring
        # an item gone, and tells "gone" apart from "you turned away"
        # (OUT_OF_VIEW) using the heading. SQLite is written on events, and
        # otherwise at most once per second per item (was: every frame).
        # -------------------------------------------------------------
        new_events = event_tracker.update(frame_observations, current_time,
                                          camera_is_stable, cumulative_camera_heading)
        moved_now = set()
        for ev in new_events:
            handle_event(ev)
            if ev["type"] == "MOVED":
                moved_now.add(ev["name"])

        if camera_is_stable:
            event_names = {ev["name"] for ev in new_events}
            for name, obs in frame_observations.items():
                if name in event_names or current_time - last_db_write.get(name, 0) >= DB_WRITE_INTERVAL_S:
                    memory_db.save_object_observation(
                        name.lower(), obs["zone"], obs["x"], obs["y"],
                        status="MOVED" if name in moved_now else "VISIBLE",
                        world_angle=obs["world_angle"], session_id=SESSION_ID,
                        dist_feet=obs["dist_feet"], seen_at=current_time)
                    last_db_write[name] = current_time
                    if home_map is not None:
                        try:
                            cur_room = home_map.current_room(current_time)
                            if cur_room and "id" in cur_room:
                                change_watch.on_room(name.lower(), obs.get("category"),
                                                     home_map.objects.get(name.lower()), cur_room,
                                                     current_time, obs.get("zone"))
                                home_map.objects.set(name.lower(), cur_room["id"], session_id=SESSION_ID, now=current_time)
                        except Exception:
                            pass
        item_whereabouts.observe(frame_observations, current_time, frame_width, frame_height, camera_is_stable)
        personal_items.end_frame(current_time, camera_is_stable)
        turn_estimator.note_seen(frame_observations)
        if home_map is not None:   # room views while teaching + which room this is (mapping/, every 10th steady frame)
            map_msg = home_map.observe(raw_frame, boxes, model.names, cumulative_camera_heading, camera_is_stable,
                                       current_time, can_speak=not is_listening and not is_speaking())
            if map_msg:
                speak(map_msg)
        if lost_found is not None and not is_listening:   # arrived where the lost item was: camera takes over
            lost_item = lost_found.poll(current_time)
            if lost_item:
                start_find(f"find {lost_item.lower()}", current_time, walk=False)

        # Persist newly named object identities (rare) and free old track buffers
        for old_name, new_name in resolver.pop_renamed():   # colour re-read: keep memory and history
            try:
                memory_db.rename(old_name, new_name)
                print(f"🎨 Renamed '{old_name}' -> '{new_name}' (colour re-read)")
            except Exception as e:  # noqa: BLE001
                print(f"Rename note: {e}")
        for eid, ent in resolver.pop_dirty():
            if ent.get("name"):
                memory_db.save_entity(eid, ent["name"], ent["category"], ent["color"], ent["sig"], ent["last_seen"])
        resolver.prune_tracks(current_time)
        person_gate.prune(current_time)
        for old_tid in [t for t, (ts, _) in face_eye_px.items() if current_time - ts > 3]:
            del face_eye_px[old_tid]
        if enrolment is not None and enrol_candidates:
            # the biggest clear face this frame, whatever its track id (see Enrolment)
            _, enrol_tid, enrol_emb = max(enrol_candidates, key=lambda c: c[0])
            enrolment.add(enrol_emb)
            enrolment.track_id = enrol_tid
        if enrolment is not None and enrolment.finished(current_time):
            finish_enrolment(current_time)
        for old_tid in [t for t, d in live_people.items() if current_time - d["last_seen"] > 5]:
            del live_people[old_tid]

        # "Find my ..." guidance: feed it this frame's sightings of the target.
        # Only on frames where a detector ran (a skipped frame is not "not seen").
        if should_run_yolo:
            last_guide_seen = (current_time, guide_seen)
            if qa is not None:
                qa.frame_done(current_time, frame_width, frame_height, frame_gray, raw_frame)
            if guide.active and guide_target["kind"] in ("item", "person"):
                guide.observe(current_time, [o for o in guide_seen if guide_matches(o)], cumulative_camera_heading)
        if guide.active and guide_target["kind"] in ("door", "stairs") and scene_hazards is not None \
                and scene_objects.last_update == current_time:
            guide.observe(current_time, [
                {"angle": spatial.pixel_to_angle((o.box[0] + o.box[2]) / 2, frame_width),
                 "dist_m": o.current_distance(current_time), "max_m": None, "filled": o.filled}
                for o in scene_objects.visible(current_time) if o.cls == guide_target["kind"]],
                cumulative_camera_heading)

        # Roadmap E3: speak at most one (merged) announcement, only if it matters.
        # While guiding, only safety alerts (P1) are spoken; other news waits.
        # Reminders wait for silence and never talk over a safety warning, but are never dropped.
        # Field test (17 Dec): a 2-minute reminder was never said. It was asked AFTER the
        # news: each time SENSE went quiet, the next "Orange Chair is no longer in front of
        # you" took the gap first, so the reminder waited forever. Now a due reminder goes
        # before ordinary news (P2/P3); safety warnings (P1) still come first.
        reminder_now = routine.tick(current_time, can_speak=not is_speaking() and not is_listening
                                    and notifier.safety_clear())
        if not reminder_now:   # the nightly diary: same rules (silence, nothing unsafe), never in quiet mode
            reminder_now = day_diary.tick(current_time, can_speak=not is_speaking() and not is_listening
                                          and notifier.safety_clear() and not guide.active,
                                          quiet=notifier.level == "quiet")
        if reminder_now:
            speak(reminder_now)
            spoken_now = reminder_now
        else:
            spoken_now = notifier.tick(camera_moving=is_camera_moving, hold=is_listening or guide.active)
        if guide.active:
            # Guidance never talks over anything and always yields to hazards:
            # it speaks only when SENSE is silent and no safety alert is pending
            # or was said in the last 2 s.
            can_guide = (spoken_now is None and not is_speaking() and not is_listening
                         and notifier.safety_clear())
            if not can_guide:
                ping_player.stop()       # a ping still sounding must not run into a warning or an answer
            cue = guide.poll(current_time, cumulative_camera_heading, can_speak=can_guide)
            if cue:
                print(f"🧭 Guide: {cue}")
                ping_player.stop()
                speak(cue)
            # Spatial sound: a soft ping from the item's direction in the silence between
            # cues (same safety rule as the words: never over speech or a hazard alert).
            ping = ping_pacer.tick(current_time, guide.ping_target(current_time, cumulative_camera_heading),
                                   can_ping=can_guide and not cue and guide.active)
            if ping:
                ping_player.play(ping)
        elif ping_pacer.pings or ping_pacer.last_mode:
            ping_pacer.reset()
            ping_player.stop()
        if qa is not None:   # held answers / local AI model reply; waits while a safety alert talks
            qa.poll(current_time)
        approach.prune(current_time)
        # Stress test (10,000 frames): track_votes / track_conf kept one entry per
        # ByteTrack id ever seen and never shrank. Forget ids unseen for 30 s.
        for old_tid in [t for t, ts in track_last_seen.items() if current_time - ts > 30]:
            del track_last_seen[old_tid]
            track_votes.pop(old_tid, None)
        for old_tid in [t for t in track_conf if t not in track_votes and t not in track_last_seen]:
            del track_conf[old_tid]

        # -------------------------------------------------------------
        # SUB-SYSTEM E: HEADS-UP DISPLAY (HUD)
        # -------------------------------------------------------------
        heading_display = f"HEAD: {int(cumulative_camera_heading)}°"
        if guide.active:
            cv2.putText(frame, f"FINDING: {guide.label} ({guide.state})", (20, 65),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 200, 0), 2)
        if is_camera_moving:
            cv2.putText(frame, f"CAM MOVING ({heading_display})", (20, 35), 
                        cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 0, 255), 2)
        elif is_listening:
            cv2.putText(frame, "STATUS: LISTENING... SPEAK NOW!", (20, 35), 
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
        else:
            cv2.putText(frame, f"SENSE BRAIN ACTIVE ({heading_display})", (20, 35), 
                        cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 0), 2)

        if scene_hazards is not None:   # doors / stairs in purple
            for hz_name, hx1, hy1, hx2, hy2 in scene_hazards.boxes:
                cv2.rectangle(frame, (hx1, hy1), (hx2, hy2), (200, 0, 200), 2)
                cv2.putText(frame, hz_name.title(), (hx1, max(15, hy1 - 8)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (200, 0, 200), 2)
            for (bx1, by1, _, _), label in door_ranger.hud_labels(current_time):   # estimated, not measured
                cv2.putText(frame, label, (int(bx1), int(by1) + 22), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (200, 0, 200), 2)
        if ocr is not None:   # text boxes, only for a few seconds after "read this" / R
            ocr.draw(frame, current_time)
        if guardian_hooks is not None:   # dashboard sync + heartbeat (throttled inside)
            guardian_hooks.per_frame(current_time, raw_frame, guardian_status)
        if depth_overlay is not None:
            depth_overlay.draw(frame)
        if is_network:   # only the window is made smaller; detection used the full picture above
            stream_line = stream_report.tick(current_time, camera.received, frame_width, frame_height)
            if stream_line:
                print(stream_line)
            shown_size = window_size(frame_width, frame_height)
            if shown_size != (frame_width, frame_height):
                frame = cv2.resize(frame, shown_size, interpolation=cv2.INTER_AREA)
        cv2.imshow("SENSE Master Assistive System", frame)

        key = cv2.waitKey(1) & 0xFF
        if key == ord('q'):
            platform_audio.stop_speech()
            break
        elif key == ord(' '):
            trigger_voice()
        elif key == ord('r') and ocr is not None:   # read the text in front of the camera
            speak(ocr.handle_command("read this", current_time))
        elif key == ord('m') and ocr is not None:   # which rupee note is in front of the camera
            speak(ocr.handle_command("how much is this note", current_time))
        elif key == ord('e') and ocr is not None:   # the expiry date on a medicine strip or box
            speak(ocr.handle_command("when does this expire", current_time))

except KeyboardInterrupt:
    print("\nShutting down SENSE...")
finally:
    platform_audio.stop_speech()
    platform_audio.close_voice()
    # Save the learned appearance of every named object identity, then close the DB
    for eid, ent in resolver.entities.items():
        if ent.get("name"):
            memory_db.save_entity(eid, ent["name"], ent["category"], ent["color"], ent["sig"], ent["last_seen"])
    personal_items.flush()
    ping_player.close()
    memory_db.close()
    if ocr is not None:
        ocr.close()
    if qa is not None:
        qa.close()

    camera_guard.release()
    cv2.destroyAllWindows()
