# SENSE: Context-Aware Environmental Memory for the Visually Impaired

SENSE is an offline assistive companion. A camera watches the user's surroundings, and SENSE
**remembers** what it saw, **notices** what changed, and **answers questions** about it by voice.
It says how sure it is, and it only speaks up when something matters.

Everything runs locally: YOLO + ByteTrack, OpenCV, SQLite, Whisper and the computer's own voice.
On a computer with an NVIDIA card SENSE picks bigger, more accurate models by itself (`hardware.py`,
[docs/WINDOWS.md](docs/WINDOWS.md)).

## Run it

```bash
brew install portaudio            # macOS, needed by PyAudio
pip install -r requirements.txt
python tools/doctor.py            # is this Mac ready? camera, mic, voices, models, database (read-only)
python sense_master.py            # webcam 0
python sense_master.py --source clip.mp4   # replay a recorded video (repeatable tests)
python portal/server.py           # guardian dashboard, http://localhost:8000 (sign-in required)
```

> **Windows 10/11:** SENSE also runs on Windows (built-in PowerShell `System.Speech` and `winsound` earcons). See [docs/WINDOWS.md](docs/WINDOWS.md) for `.venv` setup, `PyAudio`/`ffmpeg`/Tesseract notes, and Windows test commands.

Press **space** to talk and **q** to quit (**R** reads text, **M** checks a rupee note, **E** finds an expiry date). SENSE beeps; start speaking after the beep. You have
about 5 seconds to start and 5 seconds to speak. The terminal prints how long each step took.

The first run needs internet once, to download the Whisper `tiny` model, the door/stairs model, the two face
models (YuNet 0.2 MB + SFace 37 MB, checksum-verified, into `models/`) (and `lap` if it's missing). After that SENSE works fully offline.

### Using a phone as the camera

You can stream video from a phone over Wi-Fi and pass the stream URL with `--source`:

```bash
python sense_master.py --source http://192.168.1.20:8080/video
```

- **Connection & resolution:** Connect the laptop to the **phone's hotspot** (lower latency than shared Wi-Fi) and set the phone stream to **720p**. SENSE treats `http://`, `https://`, `rtsp://`, and `rtmp://` URLs as live cameras (reconnecting on dropouts) and always uses the newest picture, skipping any it was too slow for (`latest_frame.py`), so a slow laptop does not fall behind the phone.
- **Still delayed?** What is left comes from the phone app and the Wi-Fi: lower the resolution, picture quality or frame rate in the phone app. Use 1080p at most; 4K arrives faster than a laptop can unpack it. Every 10 seconds the terminal prints how many pictures arrive and how many SENSE uses.
- **Zoomed in?** SENSE never crops the picture; some phone apps crop it at small sizes such as 640x480 or with video stabilisation on. Distances are wrong while it is cropped.
- **Calibrate distance:** SENSE assumes a 65° field of view by default. Re-run `tools/validate_distance.py` with photos from the phone at tape-measured distances (`python tools/validate_distance.py --images calib --person-height 1.70 --save`) so distances match your phone's lens.
- **Heading limitation:** Turn and heading estimates still come from **optical flow** on the video frames because the video stream carries no gyroscope data.

## Private data (read before `git pull`)

Everything SENSE learns about a home is private and stays on the computer it runs on:

| Private, never in git | App resources, tracked |
| --- | --- |
| `sense_memory.db` (+ `-wal`, `-shm`): faces, people, rooms, objects, history, settings | `yolov8n.pt`, `yolov8s.pt` (model weights) |
| `private_data/`: photos of unknown people, SOS snapshots, live-view frame, guardian alert config | Code, docs, tests |
| `portal/snapshots/` (older review photos), voice recordings, backups | `mapping/tests/fixture_db.py` builds a fake household for tests |

`.gitignore` covers all of these, and `tests/test_private_data.py` fails if any of them is ever tracked.

**Upgrading from a version that still tracked `sense_memory.db`:** git deletes a file from your
folder when a pulled commit stops tracking it. Back it up first and put it back afterwards:

```bash
cp sense_memory.db ~/sense_memory_backup.db
git pull
cp ~/sense_memory_backup.db sense_memory.db
```

## What you can say

| Say | What SENSE does |
| --- | --- |
| "What do you see?" | Lists what is visible right now, with distance. With `SENSE_SCENE=on`: hazards first, then things grouped and placed ("a table in front of you, with two cups on it; a bottle left of the laptop"); "Describe the room in detail" for more, optionally by an offline picture model (`SENSE_VISION=on`). See `docs/SCENE_DESCRIPTION.md` |
| "Where is my phone?" | Answers live if it's visible. Otherwise gives the last place it was seen, the direction from where you face *now* ("turn about 90 degrees to your right"), a nearby object ("next to the laptop"), and how sure it is |
| "Where did I leave my keys?" → "Take me there" / "Take me to my phone" / "Mere phone tak le chalo" | **Walks you back to it.** Says the room and place it was last seen in and how long ago, then walks you there over the floor plan ("I'll take you to the kitchen slab"), and starts the camera's find guidance on arrival. Only when it was last seen in another room SENSE can name. See `docs/LOST_ITEMS.md` |
| "Find my bottle" / "Help me find my phone" / "Take me to the door" | **Guides you to it** with short cues as you turn and walk: "a little to your left", "straight ahead, a few steps away", then "your bottle should be within reach". If it is not in view, it uses memory ("I last saw it 2 minutes ago, on your left, next to the laptop. Turn about 90 degrees to your left") and updates the turn as you turn. Hazard warnings always come first. With earphones, a soft **ping comes from the item's direction** and speeds up as you get closer ("pings off" for words only). See `docs/FIND_MODE.md`, `docs/SPATIAL_SOUND.md` |
| "Where is the door?" | "The door is approximately 5 feet ahead on your right." If it is out of view: "I can't see the door right now. When I last saw it, 20 seconds ago, it was approximately 5 feet away. From where you face now, it is to your left." Never a number it can't back up: "There is a door ahead, but I cannot estimate its distance reliably." |
| "Stop looking" / "Cancel" / "I found it" | Ends the guidance |
| "Take me to the kitchen" / "How do I get to the mandir from the main gate?" / "Kitchen le chalo" | **Walks you there from the floor plan** (`mapping/home_plan.json`), one straight stretch at a time: "Stand with your back to the main gate. Say ready." → "Walk straight about 6 steps. After 4 steps, the pillar is on your right. Then turn right." The camera notices the turn and gives the next stretch. "Next", "repeat", "how many steps left", "stop". See `docs/HOME_NAVIGATION.md` |
| "What changed?" | Summarises what moved, disappeared or appeared since you last asked (max 30 minutes back) |
| "Where was my bottle before?" | Uses the event history to say where it was before it moved |
| "When did you last see my keys?" | Gives the time of the last sighting |
| "Who was here today?" | Lists people recognised **by face** today |
| "What did you see?" | Lists things seen in the last 10 minutes that are not visible now |
| "This is my water bottle" | Teaches a personal item |
| "This is the other side of my phone" (or "this is also my phone") | Adds one more look of an item already taught, so it is recognised from that side too (up to 5 extra looks) |
| "This is Sneha" | Learns Sneha's **face** (look at the camera for about 2 seconds). Everyone else stays "a person" |
| "Rename my bottle to my medicine" / "Change my bottle to medicine" | Renames a taught item or person; it keeps its look, place and history |
| "Help" / "Help me" / "Emergency" / "SOS" | Records an alert, keeps one snapshot and sends it to the guardian by **Telegram or SMS** (set up in the dashboard). Says honestly whether it was sent. See `docs/GUARDIAN_DASHBOARD.md` |
| "Remind me to take my medicine at 9 PM" / "Remind me in 10 minutes to drink water" / "Remind me every day at 8 AM to take my tablet" / "Roz subah 8 baje dawai ki yaad dilana" | **Routine reminders.** Said at the time ("Reminder: take your medicine. Say done to dismiss it, or snooze for 10 minutes."), again after 5 minutes up to twice until you say "done" or "dismiss". "Snooze" (or "snooze for 20 minutes") moves it. "What are my reminders?", "Cancel the medicine reminder". They survive restarts; one missed while SENSE was off in the last 2 hours is mentioned at start. Never over a safety warning. See `docs/REMINDERS.md` |
| "Read this" / "What medicine is this?" / key **R** | Reads the label or sign you hold up. On a medicine label it also says the expiry date, and an expired medicine comes first: "Careful, this medicine has expired". See `docs/OCR.md` |
| "When does this expire?" / "Is this medicine expired?" / "Expiry kab hai?" / key **E** | Finds the expiry date on a medicine strip or box: "It expires in March 2027, in about 3 months." Says "please check" when unsure, and asks you to turn it over when no date is on that side. See `docs/MONEY_AND_MEDICINE.md` |
| "How much is this note?" / "Which note is this?" / "Yeh kitne ka note hai?" / key **M** | Names an Indian rupee note from its printed value, checked against its colour: "This is a 500 rupee note." Never guesses: "please check" or "I can't read the amount" when unsure. See `docs/MONEY_AND_MEDICINE.md` |
| "Scan the QR code" / "Who am I paying?" / "QR code padho" | **UPI payment help.** Reads a shop's UPI QR aloud: "Pay to Sharma Stores. UPI ID: sharma, at ok axis. Amount: 250 rupees." and puts it on the user's phone page, where one double-tap opens their own UPI app with it filled in (they check the name and enter their PIN there; SENSE never moves money). "Spell it", "send it to my phone", "did my payment go through?". Warns about money-request scams. Bank SMS forwarded by the phone are read aloud: "250 rupees paid to Sharma Stores. That matches the code you scanned." See `docs/UPI_PAYMENTS.md` |
| "Tell me about my day" / "How was my day?" / "Did I take my medicine?" / "How much did I spend today?" / "Note that I paid the milkman 60 rupees" / "Aaj kya kya hua?" | **Daily memory diary.** "Here is your day so far. At 9 AM, you took your medicine. At 1 PM, you paid 250 rupees to Sharma Stores. At 4 PM, Riya was here." Reads what SENSE already keeps (reminders, faces, payments, SOS, notes); never calls an unanswered reminder "taken". "Tell me about my day every night at 9" says it once each evening. Dashboard page "Daily Diary". See `docs/DIARY.md` |
| "Forget my bottle" / "Forget Sneha" | Deletes the profile, memory and history (privacy) |
| "Be quiet" / "Normal mode" / "Talk more" | Changes the alert level (saved between runs) |
| "Speak slower" / "Speak faster" | Changes the speech rate (saved between runs) |
| "Hindi mode" / "Hinglish mode" / "English mode" (or "हिंदी मोड") | Changes the answer language (saved between runs; also on the dashboard). Questions work in Hindi and Hinglish too: "मेरा फोन कहाँ है?", "Meri chabi kahan hai?", "Mujhe madad chahiye". See `docs/HINDI_VOICE.md` |

SENSE also speaks **on its own**:

- **Always:** a warning when you are walking into something ahead.
  - Doors, stairs, chairs, beds, tables, couches, people and the other walk-into classes keep **one identity** while
    you move (`continuity.py`), and you get **one** warning per approach, about 1.5 to 2 m before
    contact: "Careful, a chair in front of you, about 5 to 7 feet away". It is said again only after
    you have clearly moved away (beyond about 2.8 m) and come back. Standing still near something,
    turning your head past it, or someone reappearing closer does not trigger it.
  - A low object (a bed) that slides out of the bottom of the view while you walk towards it still
    gets a warning ("Careful, a bed in front of you, close ahead").
  - Other YOLO classes: a warning when the box grows quickly in the middle of the view.
  - A camera-only "looming" check (`hazards.py`) works even for things YOLO has no name for, such as
    walls or boxes, by measuring how fast the image expands (time to contact).
- **Normal mode:** your named items moving or disappearing, and known people arriving or leaving.
- **"Talk more" mode:** every change it notices.

## Architecture

| File | Role |
| --- | --- |
| `sense_master.py` | Main loop: camera → optical-flow heading → YOLOv8 + ByteTrack → identity → memory, events and alerts → HUD. Answers voice questions on the main thread |
| `identity.py` | **Stable object identity.** Colour is voted over time and the name is frozen, so one physical object = one memory. Re-identifies objects by appearance and position |
| `events.py` | **Event state machine:** APPEARED, MOVED, GONE, OUT_OF_VIEW, RETURNED. Debounced, and it tells "gone" apart from "you turned away" |
| `notifier.py` | **What to say, and when:** priorities, cooldowns, no talking over itself, quiet/normal/verbose |
| `multilingual_commands.py` | **Hindi / Hinglish questions** → the English command SENSE already understands (one execution path; English passes through unchanged) |
| `multilingual_tts.py` | **Hindi / Hinglish answers** with the macOS voice Lekha. Anything it cannot translate, and everything when Lekha is missing, is spoken in English |
| `language_config.py` | The `voice_language` setting (english / hindi / hinglish) and the Whisper model for Hindi |
| `hardware.py` | **Uses the computer it is on:** bigger models and every-frame detection with an NVIDIA card, the small models without one |
| `fast_objects.py`, `tools/speed_objects.py` | **Faster object finding:** the same YOLOv8s on the computer's fast engine, used only after it passed a check there ([docs/OBJECT_SPEED.md](docs/OBJECT_SPEED.md)) |
| `latest_frame.py` | **Newest picture first.** Reads a live camera on its own thread, so SENSE never works through a queue of old pictures |
| `speech_worker.py` | **Windows voice kept ready,** so a sentence starts about 25 ms after SENSE decides to say it instead of 300 ms |
| `spatial.py` | **World-anchored directions** (stored angle + heading), turn instructions, nearby-object relations |
| `answers.py` | **Intents, fuzzy name matching, confidence scoring** (confirmed / likely / uncertain) and wording |
| `hazards.py` | **Sudden-obstacle warnings:** time-to-contact from optical-flow divergence (any textured object) and box-growth checks for every YOLO class |
| `continuity.py` | **Object continuity + proximity.** Keeps one identity per object while you walk (camera-motion-compensated matching, ByteTrack id as a hint, no stale boxes), measures approach from the size trend along an axis that is not cut off, one alert per approach |
| `door_distance.py` | **Door distance narration.** Per tracked door: one measurement per sighting (door height if whole door is visible, else width; none if cut off at a side or not door-shaped), a Kalman filter on log(distance) with a walking-speed plausibility gate, and speech only on real change: "Door detected approximately 8 feet ahead" ... "The door is approximately 5 feet away". Calibrate with `tools/door_distance_test.py --calibrate` |
| `distance.py` | **Monocular distance with error ranges.** Focal length from resolution (or calibration), cut-off box detection, coarse spoken bands |
| `face_id.py` | **Face identity.** OpenCV YuNet finds the face, SFace turns it into 128 numbers; a name needs a likeness >= 0.40 (similarity beyond what a whole group of people shares, `face_averages.py`), a margin over everyone else, and a good frontal face. Enrolment collects 5 samples without blocking |
| `person_names.py` | **Names as they sound.** About 1,300 names, mostly Indian. "This is Vansh" heard as "one" or "bunch" is not saved: SENSE asks "Did you say Vansh?" first |
| `people.py` | **Person naming gate.** Detection (YOLO) and tracking (ByteTrack) never say who someone is; a name is spoken only after a verified identity check agrees 3 of the last 5 times |
| `guardian/` | **Guardian-assisted identification.** One private record and photo per clear unfamiliar face (never from clothing), guardian naming into `face_profiles`, live reload of faces, status heartbeat. Main thread only |
| `sos/` | **Real SOS alerts.** Alert records, de-duplication, Telegram and Twilio SMS, sent from a separate short-lived process |
| `changes/` | **Change awareness.** "Careful, the chair has been moved since this morning: it was next to the bed, now it is to the left of the table." Notices moves that happened while SENSE was not watching (other furniture, away from its landmark, another room), with strict rules against false alarms; "What changed since this morning?". See `docs/CHANGE_AWARENESS.md`. Two-minute demo script: `docs/DEMO.md` |
| `upi/` | **UPI payment help.** Reads UPI / Bharat QR codes (OpenCV), hands a clean `upi://pay` link to the user's phone page, reads payment SMS aloud and checks them against the scan. Never moves money |
| `diary/` | **Daily memory diary.** Reads the day from reminder_log, events, unknown_people, UPI and SOS tables plus its own notes; says it in time order, answers medicine and spending questions, optional nightly reading |
| `portal/` | **Guardian dashboard.** Sign-in (scrypt, sessions, CSRF), secured API, offline front end: overview, live environment, people & identity, environmental memory, SOS, settings. See `docs/GUARDIAN_DASHBOARD.md` |
| `memory_db.py` | SQLite tables: `environmental_memory` (latest state), `events` (history), `entities`, people and personal-item profiles, `settings` |
| `tests/` | Unit tests: `python -m unittest discover -s tests -v` |
| `tools/run_checks.py` | **All automated checks in one command**: unit + regression tests, and full-app scenarios on clips made by `tools/make_test_videos.py` (walk towards objects, stand still, turn the head, walk to a door, introduce someone / leave / come back / strangers) |
| `tools/smoke_run.py` | Runs the real app headless on a video and prints what it would have said (`--loop --stats-every 250 --json out.json` for long stress runs) |
| `tools/stress_detection.py` | 11,194 detection cases: real YOLO on COCO photos under 16 conditions (dark, blur, tilt, hand over it, far away ...), two-model merge, tracking on a moving camera, colour, distance, announcing, scene descriptions. Results and failure patterns: `docs/DETECTION_STRESS.md` |
| `tools/stress_upi_pay.py`, `tools/stress_new_features.py`, `tools/stress_dashboard.py` | 10,000 random cases each: UPI amounts, codes and bank messages; rupee notes, medicine dates, held things, camera drop-outs, depth and gas; the dashboard server |
| `tools/stress_logic.py` | 10,000 randomised iterations of the continuity, naming, notifier and database logic with invariant checks |


### Threads

| Thread | Purpose |
| --- | --- |
| Main thread | Camera loop, all memory, database writes, answers and alerts |
| Camera reader | Live cameras only: keeps the newest picture (`latest_frame.py`) |
| Voice output reader | Windows only: hears from the voice program when a sentence starts and ends (`speech_worker.py`) |
| Depth | Only with `SENSE_DEPTH=on`: computes the depth picture (`depth_cue.py`) |
| Voice listener | Started by the space key; records and transcribes only, then hands the text over through a `queue.Queue` |

The voice itself is a separate *process* (`say` on a Mac, PowerShell on Windows). SOS alerts are sent by a separate
short-lived `python -m sos.dispatch` *process*, and the guardian dashboard is its own process. Threads that libraries create
internally (PyTorch, OpenCV, PortAudio) are not managed by the app.

## Known limitations

- **If the camera drops out** (another app takes it, a USB camera is bumped), SENSE no longer
  quits. It says "I lost the camera picture, so I can't warn you about obstacles right now ...
  Voice commands still work", reconnects every 2 seconds, and says "The camera is back."
  "Help" still sends an SOS meanwhile. After 2 minutes without a picture it says so and stops
  (`camera_guard.py`).

- **Distances are coarse on purpose.** One camera cannot measure depth; SENSE infers it from an
  assumed size (eye spacing, body height, typical object size), so it speaks a range such as
  "about 4 to 6 feet away", "within arm's reach", "closer than about 7 feet" (when you are cut
  off by the frame edge) or "distance unclear". Calibrate your camera once and check the error
  with a tape measure: `python tools/validate_distance.py --live --person-height 1.70 --save`.
- **Doors are the weakest detection.** The main model (COCO) has no door class. The Open Images model
  does, but in synthetic tests a flush white door with a faint frame scored under 0.15, and a door cut
  off at the top scored near 0. A door handle inside a weak door box now counts as evidence. Measure
  your own door with `python tools/check_doors.py photos/ --models yolov8n-oiv7.pt yolov8s-oiv7.pt`;
  if the small model does better, start SENSE with `--scene-model yolov8s-oiv7.pt`.
- **People are "a person" unless their face is verified.** Earlier versions named people from the
  colour of their clothes, which matched different people (8 of 15 pairs in a test). Now only face
  recognition can name someone, and it needs a clear, roughly frontal face; turned away, in the dark
  or masked, SENSE says "a person". People taught with the old clothing method must be taught again.

- **If the microphone fails**, SENSE now says so ("Sorry, I couldn't use the microphone") instead
  of "trouble hearing", and on the second failure in a row tells you what to check: that the mic is
  connected and that Terminal has microphone permission (System Settings, Privacy and Security,
  Microphone). Obstacle warnings keep working. A speech-recognition failure is reported separately
  ("I had trouble understanding that"). See `ear_errors.py`.

- The heading comes from optical flow. It drifts over time and resets every run, so turn
  directions are only given for things seen in the current run.
- Distance is a rough single-camera estimate.
- Two identical objects (same class and colour) that are never seen together may be treated as one.
- Doors and stairs come from a second model (`yolov8n-oiv7.pt`, Open Images, about 7 MB; with an
  NVIDIA card `yolov8m-oiv7.pt`, 50 MB, which found 42% instead of 13% of stairs in test photos),
  downloaded once on the first run. It runs every 5th frame to keep SENSE fast, so a door warning can
  come up to a few tenths of a second later than other warnings. Without the model SENSE still runs,
  just without door/stairs warnings.
- Obstacle warnings need some texture or a known object: blank walls, glass and stairs going down
  can be missed, and sudden lighting changes can cause a false warning. They are an aid, not a
  safety guarantee.
- Proximity warnings rely on the detector seeing the object. Close up, detectors lose objects (the
  door model drops most doors within about 1.5 m), which is why the warning comes early. Objects YOLO
  does not know, glass, and blank walls rely on the looming check only.
