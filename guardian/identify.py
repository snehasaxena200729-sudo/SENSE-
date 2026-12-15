"""Dashboard side of guardian-assisted identification.

Every function takes an open sqlite3 connection (the dashboard's own) and
works only on the household database and the private photo folder. Nothing is
sent anywhere. Faces are registered exactly the way "This is Sneha" does it:
rows in face_profiles (name, SFace embedding). The running main loop notices
the change through store.bump_profiles_version() and reloads its faces, so a
newly named person is recognised without restarting SENSE.

Errors are raised as GuardianError(message, status) with a message that can
be shown to the guardian as it is.
"""

import re
import time

import face_id
from guardian import paths, store

NAME_RE = re.compile(r"^[A-Za-zÀ-ɏऀ-ॿ][A-Za-zÀ-ɏऀ-ॿ .'-]{0,39}$")
MIN_SAMPLES = 3
PRESENT_S = 10.0       # "here now" if SENSE saw them this recently (and SENSE is running)


class GuardianError(Exception):
    def __init__(self, message, status=400, extra=None):
        super().__init__(message)
        self.message, self.status, self.extra = message, status, extra or {}


# ---------------------------------------------------------------- helpers
def clean_name(name):
    n = " ".join(str(name or "").split())
    if not NAME_RE.match(n):
        raise GuardianError("Please enter a name using letters only (up to 40 characters).")
    return n.title()      # face_profiles names are title case ("This is sneha" -> "Sneha")


def clean_relationship(rel):
    r = str(rel or "").strip().title()
    if not r:
        return None
    if r not in store.RELATIONSHIPS:
        raise GuardianError("Choose a relationship from the list, or leave it empty.")
    return r


def _registered_names(conn):
    names = set()
    for table in ("face_profiles", "people_profiles", "person_details"):
        try:
            names |= {r[0] for r in conn.execute(f"SELECT DISTINCT name FROM {table}")}
        except Exception:  # noqa: BLE001  (table may not exist yet)
            pass
    return {n for n in names if n}


def _find_name(conn, name):
    low = name.lower()
    return next((n for n in _registered_names(conn) if n.lower() == low), None)


def _similarity(a, b):
    if not len(a) or not len(b):
        return 0.0
    return float(sum(max(face_id.cosine(x, y) for y in b) for x in a) / len(a))


def _lookalikes(conn, embs, exclude=None):
    """Registered people whose faces match these samples, best first."""
    out = []
    for name, pe in store.registered_profiles(conn).items():
        if exclude and name.lower() == exclude.lower():
            continue
        s = _similarity(embs, list(pe))
        if s >= face_id.MATCH_THRESHOLD:
            out.append({"name": name, "score": round(s, 3)})
    return sorted(out, key=lambda d: -d["score"])


def _unknown_row(conn, unknown_id):
    row = conn.execute("SELECT id, first_seen, last_seen, room, photo_file, sightings, status, "
                       "identified_name, possible_match_kind, possible_match_ref, possible_match_score "
                       "FROM unknown_people WHERE id = ?", (int(unknown_id),)).fetchone()
    if row is None:
        raise GuardianError("That unknown person record no longer exists.", 404)
    keys = ("id", "first_seen", "last_seen", "room", "photo_file", "sightings", "status",
            "identified_name", "possible_match_kind", "possible_match_ref", "possible_match_score")
    return dict(zip(keys, tuple(row)))


def sense_running(conn, now=None, max_age_s=8.0):
    """True if the main loop wrote its status heartbeat recently."""
    import json
    now = time.time() if now is None else now
    raw = store.get_setting(conn, "sense_status")
    try:
        return raw is not None and now - float(json.loads(raw).get("ts", 0)) <= max_age_s
    except (ValueError, TypeError):
        return False


# ---------------------------------------------------------------- unknown people
def list_unknown(conn, now=None, include_resolved=False, limit=100):
    now = time.time() if now is None else now
    running = sense_running(conn, now)
    q = ("SELECT id FROM unknown_people " + ("" if include_resolved else "WHERE status = 'PENDING' ")
         + "ORDER BY last_seen DESC LIMIT ?")
    out = []
    for (uid,) in conn.execute(q, (int(limit),)).fetchall():
        r = _unknown_row(conn, uid)
        hist = conn.execute("SELECT ts, room FROM unknown_sightings WHERE unknown_id = ? ORDER BY ts DESC LIMIT 20",
                            (uid,)).fetchall()
        n_samples = conn.execute("SELECT COUNT(*) FROM unknown_face_samples WHERE unknown_id = ?",
                                 (uid,)).fetchone()[0]
        r.update({
            "present": bool(running and now - (r["last_seen"] or 0) <= PRESENT_S and r["status"] == store.PENDING),
            "has_photo": bool(r["photo_file"]),
            "face_samples": n_samples,
            "can_register": n_samples >= MIN_SAMPLES,
            "history": [{"ts": t, "room": rm} for t, rm in hist],
        })
        r.pop("photo_file", None)          # the browser asks for the photo by record id only
        out.append(r)
    return out


def unknown_photo_path(conn, unknown_id, base=None):
    row = conn.execute("SELECT photo_file FROM unknown_people WHERE id = ?", (int(unknown_id),)).fetchone()
    if not row or not row[0]:
        return None
    return paths.resolve(paths.UNKNOWN_FACES, row[0], base)


def preview_identify(conn, unknown_id, name, relationship=None):
    """What would happen (the confirmation step). Changes nothing."""
    r = _unknown_row(conn, unknown_id)
    if r["status"] != store.PENDING:
        raise GuardianError("This person has already been handled.", 409)
    name = clean_name(name)
    rel = clean_relationship(relationship)
    embs = store.samples_for(conn, r["id"])
    if len(embs) < MIN_SAMPLES:
        raise GuardianError("SENSE does not have enough clear views of this face to recognise it. "
                            "Dismiss this record; SENSE will save a new one next time it sees them clearly.", 422)
    existing = _find_name(conn, name)
    looks = _lookalikes(conn, embs)
    return {"unknown_id": r["id"], "name": name, "relationship": rel,
            "existing_person": existing,              # name already registered
            "lookalikes": looks,                      # faces already registered that look similar
            "face_samples": len(embs)}


def identify(conn, unknown_id, name, relationship=None, confirm=False, add_to_existing=False,
             base=None, now=None):
    """Register an unknown person under `name` (guardian-confirmed).

    confirm=True is required (the dashboard shows preview_identify() first).
    If `name` is already registered, add_to_existing=True adds these face
    samples to that person (more ways to recognise them) instead of creating a
    second identity with the same name. If the face looks like a DIFFERENT
    registered person, the guardian must have seen that warning (confirm=True).
    """
    now = time.time() if now is None else now
    p = preview_identify(conn, unknown_id, name, relationship)
    if not confirm:
        raise GuardianError("Please confirm before registering.", 409, {"preview": p})
    if p["existing_person"] and not add_to_existing:
        raise GuardianError(f"{p['existing_person']} is already registered. Add this face to "
                            f"{p['existing_person']}, or use a different name.", 409, {"preview": p})
    final = p["existing_person"] or p["name"]
    embs = store.samples_for(conn, p["unknown_id"])
    row = _unknown_row(conn, p["unknown_id"])
    with conn:
        conn.executemany("INSERT INTO face_profiles (name, embedding, created_at) VALUES (?, ?, ?)",
                         [(final, store.to_blob(e), now) for e in embs])
        cur = conn.execute("SELECT relationship, photo_file FROM person_details WHERE name = ?", (final,)).fetchone()
        if cur is None:
            conn.execute("INSERT INTO person_details (name, relationship, photo_file, source, created_at, updated_at) "
                         "VALUES (?, ?, ?, 'guardian', ?, ?)", (final, p["relationship"], row["photo_file"], now, now))
        else:
            conn.execute("UPDATE person_details SET relationship = COALESCE(?, relationship), "
                         "photo_file = COALESCE(photo_file, ?), updated_at = ? WHERE name = ?",
                         (p["relationship"], row["photo_file"], now, final))
            if cur[1] and row["photo_file"] and cur[1] != row["photo_file"]:
                paths.remove_private(paths.UNKNOWN_FACES, row["photo_file"], base)   # keep one photo per person
        conn.execute("DELETE FROM unknown_face_samples WHERE unknown_id = ?", (p["unknown_id"],))
        conn.execute("UPDATE unknown_people SET status = ?, identified_name = ?, resolved_at = ? WHERE id = ?",
                     (store.IDENTIFIED, final, now, p["unknown_id"]))
        store.bump_profiles_version(conn, now)
    return {"name": final, "relationship": p["relationship"], "added_to_existing": bool(p["existing_person"]),
            "face_samples": len(embs)}


def dismiss_unknown(conn, unknown_id, base=None):
    """Delete an unknown-person record, its face samples, history and photo."""
    r = _unknown_row(conn, unknown_id)
    with conn:
        in_use = conn.execute("SELECT 1 FROM person_details WHERE photo_file = ?", (r["photo_file"],)).fetchone() \
            if r["photo_file"] else None
        if r["photo_file"] and not in_use:
            paths.remove_private(paths.UNKNOWN_FACES, r["photo_file"], base)
        conn.execute("DELETE FROM unknown_face_samples WHERE unknown_id = ?", (r["id"],))
        conn.execute("DELETE FROM unknown_sightings WHERE unknown_id = ?", (r["id"],))
        conn.execute("DELETE FROM unknown_people WHERE id = ?", (r["id"],))
        conn.execute("UPDATE unknown_people SET possible_match_kind = NULL, possible_match_ref = NULL, "
                     "possible_match_score = NULL WHERE possible_match_kind = 'unknown' AND possible_match_ref = ?",
                     (str(r["id"]),))
    return {"deleted": r["id"]}


def merge_unknown(conn, source_id, target_id, base=None):
    """The guardian says two unknown records are the same person: keep `target`."""
    s, t = _unknown_row(conn, source_id), _unknown_row(conn, target_id)
    if s["id"] == t["id"]:
        raise GuardianError("Choose two different records to merge.")
    if s["status"] != store.PENDING or t["status"] != store.PENDING:
        raise GuardianError("Only people still waiting for review can be merged.", 409)
    a, b = store.samples_for(conn, s["id"]), store.samples_for(conn, t["id"])
    with conn:
        conn.execute("UPDATE unknown_face_samples SET unknown_id = ? WHERE unknown_id = ?", (t["id"], s["id"]))
        conn.execute("UPDATE unknown_sightings SET unknown_id = ? WHERE unknown_id = ?", (t["id"], s["id"]))
        keep_source_photo = (s["photo_file"] and (not t["photo_file"]))
        conn.execute("UPDATE unknown_people SET first_seen = MIN(first_seen, ?), last_seen = MAX(last_seen, ?), "
                     "sightings = sightings + ?, photo_file = COALESCE(photo_file, ?), "
                     "possible_match_kind = NULL, possible_match_ref = NULL, possible_match_score = NULL "
                     "WHERE id = ?", (s["first_seen"], s["last_seen"], s["sightings"] or 1,
                                       s["photo_file"] if keep_source_photo else None, t["id"]))
        if s["photo_file"] and not keep_source_photo:
            paths.remove_private(paths.UNKNOWN_FACES, s["photo_file"], base)
        conn.execute("DELETE FROM unknown_people WHERE id = ?", (s["id"],))
    return {"kept": t["id"], "removed": s["id"], "similarity": round(_similarity(a, b), 3)}


# ---------------------------------------------------------------- registered people
def list_people(conn, now=None):
    """Registered people: face identities, plus older clothing-only names (legacy)."""
    now = time.time() if now is None else now
    faces = {}
    try:
        for name, n, since in conn.execute("SELECT name, COUNT(*), MIN(created_at) FROM face_profiles GROUP BY name"):
            faces[name] = {"face_samples": n, "since": since}
    except Exception:  # noqa: BLE001
        pass
    details = {}
    try:
        for name, rel, photo, src in conn.execute("SELECT name, relationship, photo_file, source FROM person_details"):
            details[name.lower()] = {"relationship": rel, "has_photo": bool(photo), "source": src}
    except Exception:  # noqa: BLE001
        pass
    last_seen = {}
    try:
        for name, ts in conn.execute("SELECT LOWER(name), MAX(ts) FROM events GROUP BY LOWER(name)"):
            last_seen[name] = ts
    except Exception:  # noqa: BLE001
        pass
    out = []
    for name, f in sorted(faces.items(), key=lambda kv: kv[0].lower()):
        d = details.get(name.lower(), {})
        out.append({"name": name, "recognised_by": "face", "face_samples": f["face_samples"],
                    "since": f["since"], "relationship": d.get("relationship"),
                    "has_photo": d.get("has_photo", False), "last_seen": last_seen.get(name.lower())})
    try:
        legacy = [r[0] for r in conn.execute("SELECT name FROM people_profiles")]
    except Exception:  # noqa: BLE001
        legacy = []
    for name in sorted(legacy, key=str.lower):
        if name and name.lower() not in {n.lower() for n in faces}:
            d = details.get(name.lower(), {})
            out.append({"name": name, "recognised_by": "none", "face_samples": 0, "since": None,
                        "relationship": d.get("relationship"), "has_photo": d.get("has_photo", False),
                        "last_seen": last_seen.get(name.lower()),
                        "note": "Saved by an older version without a face. SENSE cannot recognise this "
                                "person until they are identified again from a photo."})
    return out


def person_photo_path(conn, name, base=None):
    row = conn.execute("SELECT photo_file FROM person_details WHERE name = ?", (str(name),)).fetchone()
    if not row or not row[0]:
        return None
    return paths.resolve(paths.UNKNOWN_FACES, row[0], base)


def update_person(conn, name, new_name=None, relationship=None, now=None):
    """Rename a registered person and/or change the relationship."""
    now = time.time() if now is None else now
    current = _find_name(conn, str(name or ""))
    if current is None:
        raise GuardianError("That person is not registered.", 404)
    target = clean_name(new_name) if new_name else current
    rel = clean_relationship(relationship) if relationship is not None else None
    clash = _find_name(conn, target)
    if clash is not None and clash.lower() != current.lower():
        raise GuardianError(f"{clash} is already registered. To combine the two, use Merge in "
                            "Possible duplicates.", 409)
    with conn:
        if target != current:
            for table in ("face_profiles", "people_profiles", "person_details"):
                try:
                    conn.execute(f"UPDATE {table} SET name = ? WHERE LOWER(name) = ?", (target, current.lower()))
                except Exception:  # noqa: BLE001
                    pass
            try:
                conn.execute("UPDATE events SET name = ? WHERE LOWER(name) = ?", (target.lower(), current.lower()))
            except Exception:  # noqa: BLE001
                pass
            conn.execute("UPDATE unknown_people SET identified_name = ? WHERE LOWER(identified_name) = ?",
                         (target, current.lower()))
        exists = conn.execute("SELECT 1 FROM person_details WHERE name = ?", (target,)).fetchone()
        if exists:
            if relationship is not None:
                conn.execute("UPDATE person_details SET relationship = ?, updated_at = ? WHERE name = ?",
                             (rel, now, target))
        else:
            conn.execute("INSERT INTO person_details (name, relationship, source, created_at, updated_at) "
                         "VALUES (?, ?, 'guardian', ?, ?)", (target, rel, now, now))
        store.bump_profiles_version(conn, now)
    return {"name": target, "relationship": rel if relationship is not None else None, "renamed": target != current}


def delete_person(conn, name, base=None, now=None):
    """Remove a registered person: face samples, legacy profile, details, photo and
    their sighting events (the same privacy rule as the voice command 'forget')."""
    current = _find_name(conn, str(name or ""))
    if current is None:
        raise GuardianError("That person is not registered.", 404)
    n = current.lower()
    with conn:
        row = conn.execute("SELECT photo_file FROM person_details WHERE LOWER(name) = ?", (n,)).fetchone()
        if row and row[0]:
            paths.remove_private(paths.UNKNOWN_FACES, row[0], base)
        for table in ("face_profiles", "people_profiles", "person_details"):
            try:
                conn.execute(f"DELETE FROM {table} WHERE LOWER(name) = ?", (n,))
            except Exception:  # noqa: BLE001
                pass
        try:
            conn.execute("DELETE FROM events WHERE LOWER(name) = ?", (n,))
        except Exception:  # noqa: BLE001
            pass
        store.bump_profiles_version(conn, now)
    return {"deleted": current}


def duplicates(conn):
    """Pairs that may be the same person: registered vs registered (faces match),
    and unknown records flagged when they were saved."""
    out = []
    profiles = store.registered_profiles(conn)
    names = sorted(profiles, key=str.lower)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            s = _similarity(list(profiles[a]), list(profiles[b]))
            if s >= face_id.MATCH_THRESHOLD:
                out.append({"kind": "registered", "a": a, "b": b, "score": round(s, 3)})
    rows = conn.execute("SELECT id, possible_match_kind, possible_match_ref, possible_match_score FROM unknown_people "
                        "WHERE status = 'PENDING' AND possible_match_kind IS NOT NULL").fetchall()
    for uid, kind, ref, score in rows:
        if kind == "unknown":
            other = conn.execute("SELECT status FROM unknown_people WHERE id = ?", (int(ref),)).fetchone()
            if not other or other[0] != store.PENDING:
                continue
        elif kind == "person" and _find_name(conn, ref) is None:
            continue
        out.append({"kind": "unknown_vs_" + kind, "a": uid, "b": ref, "score": round(score or 0, 3)})
    return out


def merge_people(conn, source, target, now=None, base=None):
    """Two registered names are the same person: move `source`'s faces to `target`."""
    s, t = _find_name(conn, str(source or "")), _find_name(conn, str(target or ""))
    if s is None or t is None:
        raise GuardianError("Both people must be registered.", 404)
    if s.lower() == t.lower():
        raise GuardianError("Choose two different people.")
    now = time.time() if now is None else now
    with conn:
        conn.execute("UPDATE face_profiles SET name = ? WHERE LOWER(name) = ?", (t, s.lower()))
        src = conn.execute("SELECT relationship, photo_file FROM person_details WHERE LOWER(name) = ?",
                           (s.lower(),)).fetchone()
        dst = conn.execute("SELECT relationship, photo_file FROM person_details WHERE LOWER(name) = ?",
                           (t.lower(),)).fetchone()
        if src is not None:
            if dst is None:
                conn.execute("UPDATE person_details SET name = ?, updated_at = ? WHERE LOWER(name) = ?",
                             (t, now, s.lower()))
            else:
                conn.execute("UPDATE person_details SET relationship = COALESCE(relationship, ?), "
                             "photo_file = COALESCE(photo_file, ?), updated_at = ? WHERE LOWER(name) = ?",
                             (src[0], src[1], now, t.lower()))
                if src[1] and dst[1]:
                    paths.remove_private(paths.UNKNOWN_FACES, src[1], base)
                conn.execute("DELETE FROM person_details WHERE LOWER(name) = ?", (s.lower(),))
        conn.execute("DELETE FROM people_profiles WHERE LOWER(name) = ?", (s.lower(),))
        try:
            conn.execute("UPDATE events SET name = ? WHERE LOWER(name) = ?", (t.lower(), s.lower()))
        except Exception:  # noqa: BLE001
            pass
        store.bump_profiles_version(conn, now)
    return {"kept": t, "merged": s}
