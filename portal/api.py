"""Dashboard API handlers.

Each handler takes a Ctx (database connection, private folder, request body,
query) and returns a JSON-serialisable dict, or raises ApiError. The HTTP
details (routing, sign-in, CSRF, headers) live in server.py, so these are
easy to test directly.

Endpoints that existed before the redesign (/api/data, /api/sos/trigger,
/api/sos/dismiss, /api/settings/speed, /api/ping, /api/review/name and
/snapshots/<file>) keep their paths and response fields.
"""

import json
import os
import subprocess
import time

import language_config
from guardian import identify as G
from guardian import live_status, paths, store as gstore
from portal.db import table_exists
from sos import config as sos_config, providers as sos_providers, store as sos_store, trigger as sos_trigger

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEGACY_SNAPSHOTS = os.path.join(ROOT, "portal", "snapshots")
SPEECH_MODES = ("slow", "normal", "fast")
LIVE_FRESH_S = 5.0


class ApiError(Exception):
    def __init__(self, message, status=400, extra=None):
        super().__init__(message)
        self.message, self.status, self.extra = message, status, extra or {}


class Ctx:
    def __init__(self, conn, db_path, private_base=None, body=None, query=None, now=None, username=None,
                 spawn=None):
        self.conn, self.db_path, self.base = conn, db_path, private_base
        self.body = body or {}
        self.query = query or {}
        self.now = time.time() if now is None else now
        self.username = username
        self.spawn = spawn or sos_trigger.spawn_dispatch


def migrate(conn):
    """Every table the dashboard reads or writes (all additive, all IF NOT EXISTS)."""
    gstore.migrate(conn)
    sos_store.migrate(conn)
    from reminders.manager import migrate as reminders_migrate
    reminders_migrate(conn)
    from diary.store import migrate as diary_migrate
    diary_migrate(conn)
    conn.execute("""CREATE TABLE IF NOT EXISTS pending_reviews (
        id INTEGER PRIMARY KEY AUTOINCREMENT, type TEXT, category TEXT, snapshot_path TEXT,
        timestamp REAL, room TEXT, status TEXT DEFAULT 'PENDING')""")
    for k, v in (("speech_mode", "normal"), ("sos_active", "0"), ("sos_detail", ""), ("sos_timestamp", "0")):
        conn.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v))
    conn.commit()


# ------------------------------------------------------------------ helpers
def _settings(conn):
    return {k: v for k, v in conn.execute("SELECT key, value FROM settings")}


def _float(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _status(conn, now):
    raw = gstore.get_setting(conn, live_status.STATUS_KEY)
    try:
        st = json.loads(raw) if raw else {}
    except ValueError:
        st = {}
    age = now - _float(st.get("ts"), 0.0) if st else None
    st["running"] = age is not None and age <= 8.0
    st["age_s"] = round(age, 1) if age is not None else None
    if not st["running"]:
        st["camera"] = "off"
    return st


def _room_rows(conn):
    if not table_exists(conn, "rooms"):
        return [], None
    rooms, current, latest = [], None, 0
    for rid, name, last in conn.execute("SELECT id, name, last_declared_at FROM rooms ORDER BY name"):
        rooms.append({"id": rid, "name": (name or "").title(), "last_declared_at": last})
        if last and last > latest:
            latest, current = last, (name or "").title()
    return rooms, current


def _object_rooms(conn):
    if not (table_exists(conn, "object_rooms") and table_exists(conn, "rooms")):
        return {}
    return {(o or "").lower(): (r or "").title() for o, r in conn.execute(
        "SELECT o.object_name, r.name FROM object_rooms o JOIN rooms r ON r.id = o.room_id")}


def _inventory(conn, limit=200):
    if not table_exists(conn, "environmental_memory"):
        return []
    obj_room = _object_rooms(conn)
    out = []
    for name, zone, seen, status, dist, angle in conn.execute(
            "SELECT object_name, last_zone, last_seen, status, dist_feet, world_angle FROM environmental_memory "
            "ORDER BY last_seen DESC LIMIT ?", (int(limit),)):
        out.append({"name": (name or "").title(), "zone": zone, "last_seen": seen, "status": status or "VISIBLE",
                    "dist_feet": round(dist, 1) if dist is not None else None,
                    "world_angle": round(angle, 1) if angle is not None else 0.0,
                    "room": obj_room.get((name or "").lower(), "Unassigned")})
    return out


def _events(conn, limit=20):
    if not table_exists(conn, "events"):
        return []
    return [{"timestamp": ts, "name": n, "event": e, "zone": z, "detail": d} for ts, n, e, z, d in conn.execute(
        "SELECT ts, name, event, zone, detail FROM events ORDER BY ts DESC LIMIT ?", (int(limit),))]


def _legacy_reviews(conn, kind=None, limit=20):
    if not table_exists(conn, "pending_reviews"):
        return []
    q = "SELECT id, type, category, snapshot_path, timestamp, room FROM pending_reviews WHERE status = 'PENDING'"
    args = []
    if kind:
        q += " AND type = ?"
        args.append(kind)
    q += " ORDER BY timestamp DESC LIMIT ?"
    args.append(int(limit))
    out = []
    for rid, typ, cat, snap, ts, room in conn.execute(q, args):
        name = os.path.basename(snap) if snap else ""
        out.append({"id": rid, "type": typ or "person", "category": cat or "person",
                    "snapshot_url": f"/snapshots/{name}" if name else "", "timestamp": ts, "room": room or "Unknown"})
    return out


def _bad(msg, status=400):
    raise ApiError(msg, status)


def _guardian_call(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except G.GuardianError as e:
        raise ApiError(e.message, e.status, e.extra)


# ------------------------------------------------------------------ legacy: /api/data
def api_data(ctx):
    """The original dashboard's single data call (fields unchanged; 'people' now
    lists face-registered people too)."""
    c = ctx.conn
    settings = _settings(c)
    rooms, current = _room_rows(c)
    people = [{"name": p["name"], "created_at": p["since"]} for p in G.list_people(c)]
    custom = []
    if table_exists(c, "custom_object_profiles"):
        custom = [{"name": (n or "").title(), "category": cat}
                  for n, cat in c.execute("SELECT name, base_category FROM custom_object_profiles")]
    return {
        "inventory": _inventory(c, 15),
        "people": people,
        "custom_objects": custom,
        "events": _events(c, 5),
        "rooms": rooms,
        "current_room": current or "Unassigned",
        "pending_reviews": _legacy_reviews(c, limit=5),
        "settings": {
            "speech_mode": settings.get("speech_mode", "normal"),
            "sos_active": settings.get("sos_active", "0") == "1",
            "sos_detail": settings.get("sos_detail", ""),
            "sos_timestamp": _float(settings.get("sos_timestamp")),
            "last_voice_query": settings.get("last_voice_query", ""),
            "last_voice_reply": settings.get("last_voice_reply", ""),
            "last_voice_ts": _float(settings.get("last_voice_ts")),
        },
        "server_time": ctx.now,
    }


# ------------------------------------------------------------------ overview
def overview(ctx):
    c = ctx.conn
    settings = _settings(c)
    status = _status(c, ctx.now)
    rooms, declared = _room_rows(c)
    people = G.list_people(c)
    unknown = G.list_unknown(c, ctx.now)
    alerts = sos_store.history(c, 1)
    return {
        "status": status,
        "current_room": status.get("room") or declared,
        "rooms": rooms,
        "people_in_view": status.get("people_in_view", 0) if status["running"] else 0,
        "named_in_view": status.get("named_in_view", []) if status["running"] else [],
        "registered_count": sum(1 for p in people if p["recognised_by"] == "face"),
        "unknown_count": len(unknown),
        "unknown_present": sum(1 for u in unknown if u["present"]),
        "events": _events(c, 12),
        "sos": {"active": settings.get("sos_active", "0") == "1", "detail": settings.get("sos_detail", ""),
                "timestamp": _float(settings.get("sos_timestamp")), "latest": alerts[0] if alerts else None,
                "guardian_contact_ready": sos_config.any_ready(sos_config.load(ctx.base))},
        "voice": {"query": settings.get("last_voice_query", ""), "reply": settings.get("last_voice_reply", ""),
                  "ts": _float(settings.get("last_voice_ts"))},
        "speech_mode": settings.get("speech_mode", "normal"),
        "server_time": ctx.now,
    }


def live(ctx):
    c = ctx.conn
    status = _status(c, ctx.now)
    frame = paths.resolve(paths.LIVE, live_status.LIVE_FILE, ctx.base)
    fresh = bool(frame and os.path.isfile(frame) and ctx.now - os.path.getmtime(frame) <= LIVE_FRESH_S)
    return {"status": status, "live_view_enabled": gstore.get_setting(c, live_status.LIVE_KEY) == "1",
            "frame_available": fresh, "visible": [i for i in _inventory(c, 60) if i["status"] == "VISIBLE"],
            "server_time": ctx.now}


def live_frame_path(ctx):
    if gstore.get_setting(ctx.conn, live_status.LIVE_KEY) != "1":
        return None
    p = paths.resolve(paths.LIVE, live_status.LIVE_FILE, ctx.base)
    return p if p and os.path.isfile(p) and ctx.now - os.path.getmtime(p) <= LIVE_FRESH_S else None


# ------------------------------------------------------------------ people & identity
def people(ctx):
    return {"registered": G.list_people(ctx.conn, ctx.now),
            "unknown": G.list_unknown(ctx.conn, ctx.now),
            "older_snapshots": _legacy_reviews(ctx.conn, "person", 50),
            "duplicates": G.duplicates(ctx.conn),
            "relationships": list(gstore.RELATIONSHIPS),
            "sense_running": G.sense_running(ctx.conn, ctx.now)}


def unknown_history(ctx):
    return {"items": G.list_unknown(ctx.conn, ctx.now, include_resolved=True, limit=200)}


def unknown_preview(ctx, uid):
    return _guardian_call(G.preview_identify, ctx.conn, uid, ctx.body.get("name"), ctx.body.get("relationship"))


def unknown_identify(ctx, uid):
    return _guardian_call(G.identify, ctx.conn, uid, ctx.body.get("name"), ctx.body.get("relationship"),
                          confirm=ctx.body.get("confirm") is True,
                          add_to_existing=ctx.body.get("add_to_existing") is True, base=ctx.base, now=ctx.now)


def unknown_dismiss(ctx, uid):
    return _guardian_call(G.dismiss_unknown, ctx.conn, uid, base=ctx.base)


def unknown_merge(ctx):
    return _guardian_call(G.merge_unknown, ctx.conn, _int(ctx.body.get("source")), _int(ctx.body.get("target")),
                          base=ctx.base)


def person_update(ctx):
    rel = (ctx.body.get("relationship") or "") if "relationship" in ctx.body else None   # "" clears it
    return _guardian_call(G.update_person, ctx.conn, ctx.body.get("name"), new_name=ctx.body.get("new_name"),
                          relationship=rel, now=ctx.now)


def person_delete(ctx):
    if ctx.body.get("confirm") is not True:
        _bad("Please confirm before deleting.", 409)
    return _guardian_call(G.delete_person, ctx.conn, ctx.body.get("name"), base=ctx.base, now=ctx.now)


def person_merge(ctx):
    return _guardian_call(G.merge_people, ctx.conn, ctx.body.get("source"), ctx.body.get("target"),
                          now=ctx.now, base=ctx.base)


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        _bad("Missing or invalid id.")


# ------------------------------------------------------------------ environmental memory
def memory(ctx):
    c = ctx.conn
    inv = _inventory(c, 500)
    rooms, current = _room_rows(c)
    by_room = {}
    for item in inv:
        by_room.setdefault(item["room"], []).append(item)
    custom = []
    if table_exists(c, "custom_object_profiles"):
        custom = [{"name": (n or "").title(), "category": cat}
                  for n, cat in c.execute("SELECT name, base_category FROM custom_object_profiles")]
    return {"items": inv, "by_room": by_room, "rooms": rooms, "current_room": current,
            "events": _events(c, 100), "personal_items": custom,
            "object_reviews": _legacy_reviews(c, "object", 20)}


# ------------------------------------------------------------------ SOS
def sos_trigger_api(ctx):
    detail = str(ctx.body.get("detail") or "").strip()[:300] or "Emergency button pressed on the dashboard"
    st = _status(ctx.conn, ctx.now)
    snap = live_frame_path(ctx)
    r = sos_trigger.trigger(ctx.conn, ctx.db_path, "dashboard", detail, room=st.get("room"),
                            snapshot_from=snap, private_base=ctx.base, now=ctx.now, spawn=ctx.spawn)
    return {"status": "ok", "sos_active": True, "alert_id": r["alert"]["id"], "new": r["new"],
            "sending": r["sending"], "guardian_contact_ready": r["configured"]}


def sos_dismiss(ctx):
    aid = ctx.body.get("alert_id")
    sos_store.migrate(ctx.conn)
    sos_store.dismiss(ctx.conn, _int(aid) if aid is not None else None, now=ctx.now)
    return {"status": "ok", "sos_active": gstore.get_setting(ctx.conn, "sos_active") == "1"}


def sos_retry(ctx):
    aid = _int(ctx.body.get("alert_id"))
    a = sos_store.get(ctx.conn, aid)
    if not a:
        _bad("That alert does not exist.", 404)
    if a["delivery_status"] in (sos_store.SENT, sos_store.SENDING):
        _bad("This alert has already been sent.", 409)
    if not sos_config.any_ready(sos_config.load(ctx.base)):
        _bad("Set up Telegram or SMS in Settings first.", 409)
    ctx.spawn(ctx.db_path, aid, ctx.base)
    return {"status": "sending", "alert_id": aid}


def sos_alerts(ctx):
    return {"alerts": sos_store.history(ctx.conn, 50),
            "config": sos_config.masked(sos_config.load(ctx.base), sos_config.from_env())}


def sos_snapshot_path(ctx, aid):
    a = sos_store.get(ctx.conn, aid)
    if not a or not a["snapshot_file"]:
        return None
    return paths.resolve(paths.SOS_SNAPSHOTS, a["snapshot_file"], ctx.base)


def sos_snapshot_delete(ctx, aid):
    """Delete one alert's snapshot photo. The alert itself stays in the history."""
    a = sos_store.get(ctx.conn, aid)
    if not a:
        _bad("That alert does not exist.", 404)
    if not a["snapshot_file"]:
        _bad("This alert has no snapshot.", 404)
    if a["delivery_status"] in (sos_store.PENDING, sos_store.SENDING):
        _bad("This snapshot is being sent right now. Try again in a moment.", 409)
    path = paths.resolve(paths.SOS_SNAPSHOTS, a["snapshot_file"], ctx.base)
    if path and os.path.exists(path):
        os.remove(path)
    sos_store.set_snapshot(ctx.conn, aid, None)
    return {"status": "ok", "alert_id": aid}


def sos_config_get(ctx):
    return sos_config.masked(sos_config.load(ctx.base), sos_config.from_env())


def sos_config_set(ctx):
    updates = {}
    for k in sos_config.FIELDS:
        if k in ctx.body:
            v = str(ctx.body.get(k) or "").strip()
            if len(v) > 200:
                _bad("That value is too long.")
            if k == "telegram_chat_id" and v and not v.lstrip("-").isdigit():
                _bad("A Telegram chat id is a number, such as 123456789.")
            if k in ("twilio_from", "twilio_to") and v and not (v.startswith("+") and v[1:].isdigit()):
                _bad("Phone numbers need the international format, such as +919876543210.")
            updates[k] = v
    sos_config.save(updates, ctx.base)
    return sos_config_get(ctx)


def sos_test(ctx):
    """Send a test message (no alert is recorded). Runs in this request; the
    dashboard is its own process, so SENSE is never held up."""
    cfg = sos_config.load(ctx.base)
    provs = sos_providers.from_config(cfg, _api_bases())
    if not provs:
        _bad("Set up Telegram or SMS first.", 409)
    results = {}
    for p in provs:
        ok, msg = p.send("✅ SENSE test message: emergency alerts from SENSE will arrive here.")
        results[p.name] = {"ok": ok, "message": msg}
    return {"results": results, "ok": all(r["ok"] for r in results.values())}


def _api_bases():
    from sos.dispatch import api_bases_from_env
    return api_bases_from_env()


# ------------------------------------------------------------------ settings
def settings_get(ctx):
    s = _settings(ctx.conn)
    base = ctx.base or paths.private_dir()
    counts = {}
    for sub in paths.SUBDIRS:
        d = os.path.join(base, sub)
        counts[sub] = len([f for f in os.listdir(d) if f.endswith(".jpg")]) if os.path.isdir(d) else 0
    return {"speech_mode": s.get("speech_mode", "normal"),
            "live_view_enabled": s.get(live_status.LIVE_KEY) == "1",
            "alert_level": s.get("notify_level", "normal"),
            "voice_language": language_config.normalise_choice(s.get(language_config.SETTING_KEY))
            or language_config.DEFAULT,
            "voice_languages": list(language_config.LANGUAGES),
            "username": ctx.username,
            "sos": sos_config.masked(sos_config.load(ctx.base), sos_config.from_env()),
            "privacy": {"photos": counts, "stored_on": "this computer only"}}


def set_speed(ctx):
    mode = str(ctx.body.get("mode") or "normal").strip().lower()
    if mode not in SPEECH_MODES:
        _bad("Invalid mode")
    gstore.set_setting(ctx.conn, "speech_mode", mode)
    ctx.conn.commit()
    return {"status": "ok", "speech_mode": mode}


def set_language(ctx):
    """English / Hindi / Hinglish for SENSE's spoken answers (language_config.py).
    SENSE reads the setting each time it speaks; safety warnings fall back to English
    whenever a sentence or the Hindi voice is not available."""
    lang = language_config.normalise_choice(ctx.body.get("language"))
    if lang is None:
        _bad("Invalid language")
    gstore.set_setting(ctx.conn, language_config.SETTING_KEY, lang)
    ctx.conn.commit()
    return {"status": "ok", "voice_language": lang}


def set_privacy(ctx):
    if "live_view_enabled" in ctx.body:
        on = ctx.body.get("live_view_enabled") is True
        gstore.set_setting(ctx.conn, live_status.LIVE_KEY, "1" if on else "0")
        ctx.conn.commit()
    return settings_get(ctx)


def ping(ctx):
    """Unchanged: a chime and a spoken line on the SENSE computer (macOS)."""
    try:
        if os.path.exists("/System/Library/Sounds/Ping.aiff"):
            subprocess.Popen(["afplay", "/System/Library/Sounds/Ping.aiff"], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
        subprocess.Popen(["say", "Caregiver pinged your device."], stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
    except Exception:  # noqa: BLE001  (not a Mac)
        pass
    gstore.set_setting(ctx.conn, "last_ping_ts", ctx.now)
    ctx.conn.commit()
    return {"status": "ok", "pinged": True}


# ------------------------------------------------------------------ legacy review queue
def review_name(ctx):
    """Original 'name this snapshot' action. Objects work as before. People are
    now named through Unknown People, which registers the FACE; the old
    snapshots have no face data, so naming them could never be recognised."""
    item_type = str(ctx.body.get("type") or "person").strip().lower()
    name = str(ctx.body.get("name") or "").strip()
    category = str(ctx.body.get("category") or "bottle").strip()
    review_id = ctx.body.get("review_id")
    if item_type not in ("person", "object"):
        _bad("Invalid item type")
    if not name:
        _bad("Name cannot be empty")
    if item_type == "person":
        _bad("People are now named in People & Identity > Unknown People, which teaches SENSE their face. "
             "This older snapshot has no face data; dismiss it.", 409)
    c = ctx.conn
    c.execute("""CREATE TABLE IF NOT EXISTS custom_object_profiles (
        name TEXT PRIMARY KEY, base_category TEXT, signature BLOB, created_at REAL)""")
    c.execute("""INSERT INTO custom_object_profiles (name, base_category, signature, created_at)
                 VALUES (?, ?, x'', ?) ON CONFLICT(name) DO UPDATE SET base_category = excluded.base_category""",
              (name.lower()[:60], category.lower()[:40], ctx.now))
    if review_id is not None:
        c.execute("UPDATE pending_reviews SET status = 'RESOLVED' WHERE id = ?", (_int(review_id),))
    c.commit()
    return {"status": "ok", "saved_name": name}


def review_dismiss(ctx):
    rid = _int(ctx.body.get("review_id"))
    row = ctx.conn.execute("SELECT snapshot_path FROM pending_reviews WHERE id = ?", (rid,)).fetchone()
    if not row:
        _bad("That snapshot no longer exists.", 404)
    p = legacy_snapshot_path(os.path.basename(row[0] or ""))
    if p:
        os.remove(p)
    ctx.conn.execute("UPDATE pending_reviews SET status = 'DISMISSED' WHERE id = ?", (rid,))
    ctx.conn.commit()
    return {"status": "ok"}


# ------------------------------------------------------------------ routine reminders
_TIME = __import__("re").compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")
REMINDER_WHEN = ("today", "tomorrow", "daily")


def _reminders(ctx):
    from reminders.manager import Reminders
    return Reminders(ctx.conn, clock=lambda: ctx.now)


def _reminder_row(r, now):
    from reminders import parse as RP
    when = (f"every day at {RP.clock_words(r['due'])}" if r["repeat"] == "daily"
            else RP.say_time(r["due"], now))
    return {"id": r["id"], "task": r["task"], "due": r["due"], "repeat": r["repeat"], "when": when,
            "state": r.get("state", "active"), "source": r.get("source")}


def reminders_list(ctx):
    rem = _reminders(ctx)
    src = dict(ctx.conn.execute("SELECT id, source FROM reminders").fetchall())
    active = [dict(r, source=src.get(r["id"])) for r in rem.active()]
    return {"active": [_reminder_row(r, ctx.now) for r in active],
            "recent": [_reminder_row(r, ctx.now) for r in rem.recent(20)]}


def reminders_add(ctx):
    """{task, time "HH:MM" (24 h, the SENSE computer's clock), when: today|tomorrow|daily}"""
    task = " ".join(str(ctx.body.get("task") or "").split())
    task = "".join(ch for ch in task if ch.isprintable())
    if not task or len(task) > 120:
        _bad("Write what to remind about (at most 120 characters).")
    m = _TIME.match(str(ctx.body.get("time") or "").strip())
    if not m:
        _bad("Choose a time.")
    when = str(ctx.body.get("when") or "today").lower()
    if when not in REMINDER_WHEN:
        _bad("Choose today, tomorrow or every day.")
    lt = time.localtime(ctx.now)
    day = lt.tm_mday + (1 if when == "tomorrow" else 0)
    due = time.mktime((lt.tm_year, lt.tm_mon, day, int(m.group(1)), int(m.group(2)), 0, 0, 0, -1))
    if when == "daily":
        while due <= ctx.now + 30:
            due += 86400
    elif due <= ctx.now + 30:
        _bad("That time has already passed today. Choose tomorrow.")
    rid = _reminders(ctx).add(task, due, "daily" if when == "daily" else "none", ctx.now, source="guardian")
    out = reminders_list(ctx)
    out["added"] = rid
    return out


def reminders_cancel(ctx, rid):
    if not _reminders(ctx).cancel(rid):
        _bad("No such reminder.", 404)
    return reminders_list(ctx)


# ------------------------------------------------------------------ daily memory diary
_DAY = __import__("re").compile(r"^(\d{4})-(\d{2})-(\d{2})$")
DIARY_KINDS = {"done": "reminder", "no_answer": "reminder", "missed": "reminder", "visit": "people",
               "regular": "people", "stranger": "people", "paid": "money", "received": "money", "refund": "money",
               "failed": "money", "request": "money", "opened": "money", "sos": "sos", "note": "note"}


def _diary(ctx):
    from diary import Diary
    return Diary(ctx.conn, clock=lambda: ctx.now)


def _diary_offset(ctx):
    """?day=today | yesterday | YYYY-MM-DD (up to 60 days back) -> whole days before today."""
    day = str(ctx.query.get("day") or "today").strip().lower()
    if day in ("today", ""):
        return 0
    if day == "yesterday":
        return -1
    m = _DAY.match(day)
    if not m:
        _bad("Choose a day.")
    try:
        ts = time.mktime((int(m.group(1)), int(m.group(2)), int(m.group(3)), 12, 0, 0, 0, 0, -1))
    except (OverflowError, ValueError):
        _bad("Choose a day.")
    lt = time.localtime(ctx.now)
    noon = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 12, 0, 0, 0, 0, -1))
    off = int(round((ts - noon) / 86400))
    if off > 0 or off < -60:
        _bad("Choose a day in the last 60 days.")
    return off


def diary_get(ctx):
    d = _diary(ctx)
    off = _diary_offset(ctx)
    rep = d.report(ctx.now, off)
    start, _ = d.bounds(ctx.now, off)
    lt = time.localtime(start + 43200)
    on, minutes = d.nightly()
    entries = []
    for e, line in zip(rep["entries"], d.sentences(rep["entries"])):
        entries.append({"ts": e["ts"], "kind": e["kind"], "group": DIARY_KINDS.get(e["kind"], "other"), "text": line,
                        "note_id": e.get("id") if e["kind"] == "note" else None})
    counts = {}
    for x in entries:
        counts[x["group"]] = counts.get(x["group"], 0) + 1
    return {"date": f"{lt.tm_year:04d}-{lt.tm_mon:02d}-{lt.tm_mday:02d}", "offset": off,
            "label": "Today" if off == 0 else "Yesterday" if off == -1 else time.strftime("%A %d %B", lt),
            "entries": entries, "spoken": rep["spoken"], "spent": rep["spent"], "counts": counts,
            "nightly": {"on": on, "time": f"{minutes // 60:02d}:{minutes % 60:02d}"}}


def diary_note_add(ctx):
    """{text}: a note in today's diary, said as "your guardian noted: ..."."""
    from diary.store import NOTE_MAX, clean_note
    text = clean_note(ctx.body.get("text"))
    if not text:
        _bad(f"Write the note (at most {NOTE_MAX} characters).")
    _diary(ctx).add_note(text, ctx.now, source="guardian")
    ctx.query = {"day": "today"}
    return diary_get(ctx)


def diary_note_delete(ctx, nid):
    from diary.store import delete_note
    if not delete_note(ctx.conn, nid):
        _bad("No such note.", 404)
    return diary_get(ctx)


def diary_nightly_set(ctx):
    """{on: bool, time: "HH:MM" between 17:00 and 23:59}"""
    on = bool(ctx.body.get("on"))
    m = _TIME.match(str(ctx.body.get("time") or "21:00").strip())
    if not m:
        _bad("Choose a time.")
    minutes = int(m.group(1)) * 60 + int(m.group(2))
    try:
        _diary(ctx).set_nightly(on, minutes)
    except ValueError:
        _bad("Choose a time between 5 PM and midnight.")
    ctx.query = {"day": "today"}
    return diary_get(ctx)


# ------------------------------------------------------------------ home map (2D editor + 3D view)
def _home_model():
    from mapping.floorplan import PlanError
    from mapping.home_model import HomeModel
    try:
        return HomeModel.load()
    except (OSError, ValueError, PlanError) as e:
        raise ApiError(f"The floor plan could not be read: {e}", 500)


def _home_live(ctx):
    """Where SENSE is now, the directions it is giving, and where it last saw things."""
    status = _status(ctx.conn, ctx.now)
    _, declared = _room_rows(ctx.conn)
    nav = status.get("nav") if status.get("running") and isinstance(status.get("nav"), dict) else None
    return {"current_room": (status.get("room") if status.get("running") else None) or declared,
            "running": bool(status.get("running")), "nav": nav,
            "objects": _home_objects(ctx.conn), "server_time": ctx.now}


def _home_objects(conn, limit=60):
    """SENSE's object memory for the map: name, room, when, and the last few sightings."""
    out = []
    for o in _inventory(conn, limit):
        hist = []
        if table_exists(conn, "events"):
            hist = [{"ts": ts, "event": e, "zone": z} for ts, e, z in conn.execute(
                "SELECT ts, event, zone FROM events WHERE lower(name) = ? ORDER BY ts DESC LIMIT 5",
                (o["name"].lower(),))]
        out.append({"name": o["name"], "room": o["room"], "last_seen": o["last_seen"], "zone": o["zone"],
                    "status": o["status"], "dist_feet": o["dist_feet"], "history": hist})
    return out


def _home_payload(ctx, model):
    from mapping.home_model import versions
    out = model.to_json()
    out.update(_home_live(ctx))
    out["places"] = sorted({r["name"] for r in model.plan.rooms.values()}
                           | {p["name"] for p in model.plan.places.values()})
    out["versions"] = versions()[:20]
    from mapping.floorplan import local_plan_path
    from mapping.plan_from_image import plans
    out["plans"] = plans()
    out["plan_from_picture"] = os.path.isfile(local_plan_path())
    out["has_background"] = bool(_background_path(ctx, must_exist=True))
    return out


def homemap(ctx):
    return _home_payload(ctx, _home_model())


def homemap_live(ctx):
    return _home_live(ctx)


def homemap_route(ctx):
    """'Test a route': the exact words SENSE would speak from one place to another."""
    from mapping.navigate import Navigator
    model = _home_model()
    plan = model.plan
    src, dst = str(ctx.body.get("from") or "")[:80], str(ctx.body.get("to") or "")[:80]
    a, b = plan.find(src), plan.find(dst)
    if a is None or b is None:
        raise ApiError(f"SENSE doesn't know '{src if a is None else dst}'. Pick a place from the list.")
    if a.kind == "ambiguous" or b.kind == "ambiguous":
        raise ApiError("That name fits more than one place. Pick a place from the list.")
    nav = Navigator(plan, model.hazard_walks())
    first = nav.go(b, start=a)
    if nav.state != "guiding":
        hint = first if nav.state is None else (f"From {a.name}, SENSE needs a place to start, like a door or a thing "
                                                 f"in it. Pick one of those instead.")
        return {"lines": [hint], "route": [], "steps": 0}
    lines = [first] + [st.text for st in nav.steps[1:]]
    return {"lines": lines, "route": nav.spots(), "steps": round(sum(l.steps for l in nav.route.legs), 1),
            "hazards": sorted({w for lst in model.hazard_walks().values() for w in lst if any(w in ln for ln in lines)})}


def homemap_versions(ctx):
    from mapping.home_model import load_version, versions
    vid = ctx.query.get("id")
    if vid:
        layout = load_version(vid)
        if layout is None:
            raise ApiError("That earlier map was not found.", 404)
        return {"id": vid, "layout": layout}
    return {"versions": versions()}


BACKGROUND_FILE = "background.jpg"


def _background_path(ctx, must_exist=False):
    p = paths.resolve(paths.HOMEMAP, BACKGROUND_FILE, ctx.base)
    if must_exist and not (p and os.path.isfile(p)):
        return None
    return p


def homemap_background(ctx):
    return _background_path(ctx, must_exist=True)


def _jpeg_from_body(ctx):
    import base64
    raw = ctx.body.get("image")
    prefix = "data:image/jpeg;base64,"
    if not isinstance(raw, str) or not raw.startswith(prefix):
        raise ApiError("Send the floor plan picture as a JPEG.")
    try:
        data = base64.b64decode(raw[len(prefix):], validate=True)
    except ValueError:
        raise ApiError("The picture could not be read.")
    if not data.startswith(b"\xff\xd8") or len(data) > 2_500_000:
        raise ApiError("The picture must be a JPEG under 2.5 MB.")
    return data


def homemap_detect(ctx):
    """New map from a picture, step 1: keep the picture and say what was found in it."""
    from mapping.floorplan import PlanError
    from mapping.plan_from_image import detect
    data = _jpeg_from_body(ctx)
    try:
        found = detect(data)
    except PlanError as e:
        raise ApiError(str(e))
    except ImportError:
        raise ApiError("Reading floor plans needs OpenCV (pip install opencv-python).", 500)
    paths.ensure_private_dir(ctx.base)
    paths.write_private_bytes(_background_path(ctx), data)
    found["version"] = int(ctx.now)
    return found


def homemap_from_image(ctx):
    """New map from a picture, step 2: the rooms and doors the guardian checked become the map."""
    from mapping.floorplan import PlanError
    from mapping.plan_from_image import build, install
    try:
        plan, layout = build(ctx.body.get("spec"))
        model = install(plan, layout)
    except PlanError as e:
        raise ApiError(str(e))
    return _home_payload(ctx, model)


def homemap_plan_restore(ctx):
    from mapping.floorplan import PlanError
    from mapping.plan_from_image import restore
    try:
        restore(ctx.body.get("id"))
    except PlanError as e:
        raise ApiError(str(e), 404)
    return _home_payload(ctx, _home_model())


def homemap_background_set(ctx):
    """A photo or scan of the floor plan to trace over (JPEG, made small in the browser)."""
    import base64
    raw = ctx.body.get("image")
    if raw is None:                                     # remove it
        p = _background_path(ctx, must_exist=True)
        if p:
            os.remove(p)
        return {"ok": True}
    prefix = "data:image/jpeg;base64,"
    if not isinstance(raw, str) or not raw.startswith(prefix):
        raise ApiError("Send the floor plan picture as a JPEG.")
    try:
        data = base64.b64decode(raw[len(prefix):], validate=True)
    except ValueError:
        raise ApiError("The picture could not be read.")
    if not data.startswith(b"\xff\xd8") or len(data) > 2_500_000:
        raise ApiError("The picture must be a JPEG under 2.5 MB.")
    paths.ensure_private_dir(ctx.base)
    paths.write_private_bytes(_background_path(ctx), data)
    return {"ok": True, "version": int(ctx.now)}


def homemap_save(ctx):
    """Save the guardian's room and furniture shapes. The walks (and every spoken route) never change."""
    from mapping.floorplan import PlanError
    layout = ctx.body.get("layout")
    if not isinstance(layout, dict):
        raise ApiError("Send the layout to save.")
    try:
        model = _home_model().save(layout)
    except PlanError as e:
        raise ApiError(str(e))
    return _home_payload(ctx, model)


def legacy_snapshot_path(name):
    """A file in portal/snapshots (older review photos), traversal-safe."""
    if not paths.safe_file(name):
        return None
    folder = os.path.realpath(LEGACY_SNAPSHOTS)
    p = os.path.realpath(os.path.join(folder, name))
    return p if os.path.dirname(p) == folder and os.path.isfile(p) else None


# ------------------------------------------------------------------ UPI phone page (upi/ package)
def _lan_addresses():
    """This computer's address on the home Wi-Fi (no packet is sent: a UDP 'connect' only picks a route)."""
    import socket
    out = []
    for probe in ("10.255.255.255", "192.168.255.255"):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect((probe, 1))
            ip = s.getsockname()[0]
            if ip and not ip.startswith("127.") and ip not in out:
                out.append(ip)
        except OSError:
            pass
        finally:
            s.close()
    return out


def upi_phone(ctx):
    from upi import store as U
    U.migrate(ctx.conn)
    seen = U.phone_last_seen(ctx.conn)
    return {"linked": U.has_phone(ctx.conn), "last_seen": seen or None,
            "online": U.phone_online(ctx.conn, ctx.now)}


def upi_phone_new(ctx):
    """A new phone link (the old one stops working). The secret is shown once, here."""
    from upi import store as U
    U.migrate(ctx.conn)
    token = U.new_phone_token(ctx.conn)
    port = str(getattr(ctx, "port", None) or 8000)
    host = getattr(ctx, "host", None) or ""
    links = [f"http://{ip}:{port}/pay/{token}" for ip in _lan_addresses()]
    if host and not host.split(":")[0] in ("localhost", "127.0.0.1", "[::1]"):
        own = f"http://{host}/pay/{token}"
        if own not in links:
            links.insert(0, own)
    out = upi_phone(ctx)
    out["links"] = links or [f"http://<this-computer's-ip>:{port}/pay/{token}"]
    out["qr"] = _qr_data_url(links[0]) if links else None   # scan it with the user's phone camera
    return out


def _qr_data_url(text):
    """A QR picture of the phone link (OpenCV, already installed for SENSE), as a data: URL."""
    try:
        import base64
        import cv2
        img = cv2.QRCodeEncoder.create().encode(text)
        img = cv2.resize(img, None, fx=6, fy=6, interpolation=cv2.INTER_NEAREST)
        ok, png = cv2.imencode(".png", img)
        return "data:image/png;base64," + base64.b64encode(png.tobytes()).decode() if ok else None
    except Exception:  # noqa: BLE001  (no OpenCV here: the link text is enough)
        return None


def upi_phone_remove(ctx):
    from upi import store as U
    U.migrate(ctx.conn)
    U.remove_phone(ctx.conn)
    U.cancel_handoffs(ctx.conn)
    return upi_phone(ctx)


def pay_pending(ctx):
    """For the phone page: the payment waiting to be opened, rebuilt from checked fields."""
    from upi import link as L, store as U
    U.phone_seen(ctx.conn, ctx.now)
    h = U.phone_handoff(ctx.conn, ctx.now)
    if h is None:
        return {"payment": None}
    uri = h["uri"] if h["uri"].startswith("upi://pay?") else ""
    if not uri:
        return {"payment": None}
    return {"payment": {"id": h["id"], "name": h["name"] or "", "vpa": h["vpa"], "amount": h["amount"] or "",
                        "amount_words": L.rupees(h["amount"]) if h["amount"] else "",
                        "uri": uri, "opened": h["opened"], "apps": [{"name": n, "uri": u} for n, u in L.app_links(uri)],
                        "warning": h.get("warning") or "",
                        "expires_in": max(0, int(h["created"] + U.HANDOFF_TTL_S - ctx.now))}}


def pay_opened(ctx):
    from upi import store as U
    hid = _int(ctx.body.get("id"))
    return {"ok": U.mark_opened(ctx.conn, hid, ctx.now)}


def pay_cancel(ctx):
    from upi import store as U
    U.cancel_handoffs(ctx.conn)
    return {"ok": True}


def upi_trusted(ctx):
    """The scam guard's trusted payees (upi/guard.py), for the dashboard."""
    from upi import store as U
    U.migrate(ctx.conn)
    rows = U.list_trusted(ctx.conn)
    paid = {}
    for h in U.paid_history(ctx.conn, ctx.now - U.PAID_KEEP_S):
        paid[h["vpa"]] = paid.get(h["vpa"], 0) + 1
    return {"trusted": [{"id": r["id"], "label": r["label"], "vpa": r["vpa"] or "",
                         "phone": ("•••••" + r["phone"][-4:]) if r["phone"] else "",
                         "payee_name": r["payee_name"] or "", "source": r["source"],
                         "times_paid": paid.get((r["vpa"] or "").lower(), 0)} for r in rows]}


def upi_trusted_add(ctx):
    from upi import store as U
    U.migrate(ctx.conn)
    b = ctx.body
    try:
        U.add_trusted(ctx.conn, str(b.get("label") or ""), vpa=str(b.get("vpa") or ""),
                      phone=str(b.get("phone") or ""), payee_name=str(b.get("payee_name") or ""),
                      source="dashboard", now=ctx.now)
    except ValueError as e:
        _bad(str(e))
    return upi_trusted(ctx)


def upi_trusted_remove(ctx):
    from upi import store as U
    U.migrate(ctx.conn)
    U.remove_trusted(ctx.conn, tid=_int(ctx.body.get("id")))
    return upi_trusted(ctx)


MESSAGE_KEYS = ("text", "message", "msg", "body", "sms", "content", "notification")


def pay_message(ctx):
    """A bank SMS / UPI app notification from the user's phone (an SMS-forwarding app,
    an iPhone Shortcut, or pasted on the phone page). Only the kind, amount and name
    are kept; the text itself is not stored."""
    from upi import confirm as C, store as U
    text = ""
    for k in MESSAGE_KEYS:
        v = ctx.body.get(k)
        if isinstance(v, str) and v.strip():
            text = v
            break
    if not text:
        _bad("Send the message text as {\"text\": \"...\"}.")
    c = C.parse_message(text[:1000])
    if c is None:
        return {"ok": True, "understood": False}
    U.add_confirmation(ctx.conn, c, ctx.now)
    return {"ok": True, "understood": True, "kind": c.kind, "amount": c.amount}
