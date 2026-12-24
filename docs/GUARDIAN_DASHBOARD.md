# Guardian dashboard, unknown people and SOS alerts

The guardian dashboard is a web page for a family member or caregiver. It shows what SENSE is doing,
lets the guardian name people SENSE does not know, and receives emergency alerts. It runs as its own
process next to SENSE, on the same computer, and reads the same `sense_memory.db`.

```bash
python sense_master.py          # SENSE itself (terminal 1)
python portal/server.py         # the dashboard (terminal 2), http://localhost:8000
```

The menu has six pages:

| Page | What is on it |
| --- | --- |
| **Now** | Where they are, what Sense last said, what is around them, what needs your help, today so far |
| **Home** | House map (3D), Change the map (2D), Camera and things (camera picture, rooms, everything Sense remembers) |
| **People** | Visitors to name, people Sense knows, look-alikes, earlier visitors |
| **Diary** | The day as Sense remembers it, your notes, the evening diary, reminders |
| **Emergency** | Raise or end an SOS, earlier alerts, how alerts reach you |
| **Settings** | Voice, privacy, emergency alerts, payments, your password |

Old links such as `#/live`, `#/memory` and `#/reminders` still open the right page. The round button with
your initial (bottom left, or top right on a phone) holds **Watch the story** and **Sign out**.

Move through the story with the button, by scrolling or swiping, or with the arrow keys. It plays soft music once you press **Begin the walk**. **Sound on / Sound off** at the top right turns it
off, and your choice is remembered on that computer.

`python portal/server.py --host 127.0.0.1` makes it reachable from this computer only. The default
(`0.0.0.0`) also lets a phone on the same Wi-Fi open `http://<computer-ip>:8000`, but only after signing in.

## 1. Create the guardian account

On the SENSE computer, do one of these:

* Open `http://localhost:8000` **on that computer** and fill in "Make your account". This screen
  only appears while no account exists, and only to a browser on that computer, so nobody else on the
  Wi-Fi can create the first account.
* Or run `python -m portal.auth set-password <username>` in a terminal. This is also how you add another
  guardian or reset a forgotten password. Resetting a password signs that account out everywhere.

Passwords need at least 10 characters. They are stored as salted scrypt hashes, never as plain text.

| Protection | How |
| --- | --- |
| Every page, API call and photo needs a signed-in guardian | Session cookie (HttpOnly, SameSite=Strict); the database stores only a SHA-256 of the token |
| Sessions end | After 2 hours without use, 12 hours at most, or on Sign out |
| Guessing passwords | Five wrong passwords from one address lock sign-in there for 15 minutes; the error never says whether the username exists |
| Other web sites acting as the guardian | Every change needs a per-session CSRF token and a same-origin request; no CORS |
| Downloading files | Only `portal/static/` is served. Photos are looked up by record id inside `private_data/` |
| Logs | Method and path only, never passwords, cookies or tokens |

**Limit:** the dashboard uses plain HTTP. On your own home Wi-Fi that is usually acceptable, but on a
shared or public network someone could read the traffic. Use `--host 127.0.0.1` there.

## 2. Unknown people: guardian-assisted identification

1. SENSE's face check (YuNet + SFace, offline) says "unknown" for a clear face. After **3 clear
   unknown views of the same track** that look like one person, SENSE saves one record with **one photo**
   (head and shoulders) and up to 5 face samples in `private_data/unknown_faces/`. The photo is replaced
   by a clearly better one, never duplicated. Nothing is spoken; the user still hears "a person".
2. The record never comes from clothing, colour, the back of a head or a dark or turned-away face.
3. If ByteTrack renumbers the same person within 5 seconds (same run, strong face match), the record
   continues. A face seen again later gets a **new** record that is only flagged as a possible duplicate.
   SENSE never decides on its own that two detections are the same person.
4. If the identity gate later names the track (a registered person after all), the record is marked
   "Someone Sense knew" and its photo and face samples are deleted.
5. On the dashboard, open **People → To name**, then **Say who it is**. Enter a name
   and, if you like, a relationship (Friend, Relative, Neighbour, Caregiver, Other). Press **Continue** to
   see the confirmation, then press **Yes, this is <name>**.
   * If the name already exists, the face is **added** to that person. No second identity is created.
   * If the face looks like a different registered person, the confirmation warns you.
6. Registration writes the face samples to `face_profiles`, the same table and format that
   "This is Sneha" uses. Within about 2 seconds the running SENSE reloads faces, with no restart.
   From then on the person is named by the existing 3-of-5 identity gate, also after restarts.

Other actions: **Remove** deletes the record, its photo, face samples and history. **People Sense knows**
lets you edit a name or relationship, or remove a person (face, photo and sighting history, the same as
saying "forget <name>"). **Same person?** lists registered people whose faces match, and flagged
unknown records, with buttons to join them. **Earlier visitors** lists every unknown-person record and how it
ended.

Older snapshots from the first dashboard (in `portal/snapshots/`) have no face data. They are listed so
you can dismiss them, which deletes the photo. They cannot be registered.

## 3. SOS alerts by Telegram (or SMS)

When the user says "help me", "emergency" or "SOS", or a guardian presses **Raise an SOS**:

1. SENSE records the alert in `sos_alerts`, keeps **one** snapshot in `private_data/sos_snapshots/`, and
   tells the user honestly what happens next:
   * "Sending an alert to your guardian now." when a contact is set up.
   * "No guardian contact is set up yet, so I could not send a message…" when none is.
2. A separate short-lived process (`python -m sos.dispatch`) sends the alert. The camera loop never waits.
   It retries 3 times (after 3 and 8 seconds), then records **Delivered**, **Partly delivered** or
   **Not delivered**.
3. SENSE then says "Your guardian has been alerted." or "I could not send the emergency message…".
4. Saying "help me" again within 2 minutes joins the same alert, so nothing is sent twice. If the first
   attempt failed, it tries again.
5. The dashboard shows a red banner on every page until a guardian presses **They are safe**.

The message looks like this, and the snapshot is attached as a photo:

```
🚨 SENSE EMERGENCY ALERT
An SOS has been triggered by voice.
Room: Living Room
Time: 10:42 AM, 15 Dec 2026
Status: Emergency assistance required.
The SENSE user has asked for help. Please check on them immediately.
```

### Set up Telegram (about 3 minutes)

1. In Telegram, open **@BotFather**, send `/newbot`, follow the steps and copy the **bot token**.
2. Open your new bot and press **Start**, or send it any message. A bot can only message people who
   have started it.
3. Get your **chat id**, for example by messaging **@userinfobot**. For a family group, add the bot to the
   group and use the group's id, which starts with `-`.
4. In the dashboard, go to **Settings → Emergency alerts**. Paste both values, press **Save Telegram**,
   then **Send a test**.

Alternatively, set environment variables before starting SENSE and the dashboard. These take priority
over saved values:

```bash
export SENSE_TELEGRAM_BOT_TOKEN="123456789:ABC..."
export SENSE_TELEGRAM_CHAT_ID="123456789"
```

### SMS (optional, Twilio)

Fill in Account SID, Auth token, the Twilio "from" number and the guardian's phone number in Settings,
or set `SENSE_TWILIO_ACCOUNT_SID`, `SENSE_TWILIO_AUTH_TOKEN`, `SENSE_TWILIO_FROM` and `SENSE_TWILIO_TO`.
SMS carries text only. When both Telegram and SMS are set up, both are sent.

Saved values live in `private_data/sos_config.json`. Only the owner can read it (permissions 0600), git
ignores it, and the dashboard never sends a saved token back to the browser.

**Privacy:** this is the only part of SENSE that uses the internet, and only for an SOS. One snapshot is
sent, only to the configured contacts. Object detection, face recognition and everything else stay offline.

## 4. Camera picture (off by default)

**Home → Camera and things** always shows SENSE's status: room, people in view, objects, face recognition on or
off. That data comes from a small heartbeat SENSE writes every 2 seconds. The camera picture is shown
only if a guardian switches **Live camera picture** on. SENSE then keeps one small frame (480 px wide)
in `private_data/live/`, replaced about once a second. Switching it off deletes it.

## 4b. Reminders

The **Diary** page also:
- lists the user's upcoming reminders, and the recent ones (done, cancelled or missed);
- lets you add one for them ("take your medicine", 21:00, every day) or cancel one.

SENSE says a new reminder aloud once, then again at that time. Times use the
SENSE computer's clock. See `docs/REMINDERS.md`.

## 4c. House map

**Home → House map** shows the home in 3D, built from the floor plan, with the room
SENSE last placed the user in. **Change the map** fixes room sizes and where furniture
stands; **Save map** is what SENSE then uses for "what is in the kitchen?" and "how big
is this room?". Walking directions never change from here. See docs/HOME_MAP.md.

## 4d. The walk on the Now page

While Sense is giving directions, **Now** shows the words it is saying and how many steps are left. They
come from the same status Sense writes every 2 seconds, on the Sense computer only.

## 5. What is stored where

| Data | Where | Deleted when |
| --- | --- | --- |
| Unknown people, sightings, face samples | `unknown_people`, `unknown_sightings`, `unknown_face_samples` tables | Remove; samples also after registration |
| Their photo | `private_data/unknown_faces/unknown_<id>.jpg` | Remove, or removing the registered person it became |
| Registered faces | `face_profiles` (existing table) | Remove person, or "forget <name>" |
| Relationship and photo link | `person_details` | Remove person |
| SOS alerts | `sos_alerts`, snapshot in `private_data/sos_snapshots/` | Kept as history |
| Guardian accounts and sessions | `guardian_accounts`, `portal_sessions` | Password reset (sessions) |

All new tables are added with `CREATE TABLE IF NOT EXISTS`. No existing table or record is changed by
the upgrade. The `private_data/` folder is created with permissions 0700 and its files with 0600.

## 6. How it fits into SENSE

* **Threads:** none added. The unknown-person tracker, the face reload, the status heartbeat and the SOS
  trigger all run on the main thread, with throttled database writes. SOS sending is a separate
  *process*, like the `say` process. The dashboard is its own process.
* **Dashboard changes reach SENSE** through the shared database: the main loop reads a few settings
  keys every 2 seconds (`face_profiles_version`, `live_view_enabled`, `sos_delivery`).
* **Safety first:** none of this can stop the main loop. Every hook is wrapped, and obstacle, door,
  stairs and person warnings are untouched.
* Files: `guardian/` (tracker, identification, sync, heartbeat, private paths), `sos/` (alerts, Telegram,
  SMS, sender process), `portal/` (server, auth, API, static front end).

Tests: `python -m unittest discover -s guardian/tests -t .`, the same for `sos/tests` and `portal/tests`.
`python tools/run_checks.py` runs all of them.
