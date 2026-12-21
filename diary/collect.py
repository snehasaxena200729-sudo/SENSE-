"""diary/collect.py - what happened in one day, read from the tables SENSE already keeps.

gather(conn, start, end) -> a time-ordered list of entries (dicts with "ts" and "kind").
Every source is optional: a table that does not exist yet (that part of SENSE was never
used) is simply skipped, and a broken row never stops the rest of the day being read.

  kind          from                                   fields
  done          reminder_log outcome done              task
  no_answer     reminder_log outcome no_answer         task
  missed        reminder_log outcome missed            task
  visit         events (APPEARED/RETURNED) of a face   name
                the user taught; unknown_people a
                guardian named afterwards
  regular       the same person, more than MAX_VISITS  name
                separate visits in one day
  stranger      unknown_people still unnamed           count
  paid / received / refund / failed / request
                upi_confirmations                      amount (string, "250.00"), party
  opened        upi_handoffs opened on the phone with  amount, party
                no "paid" message within PAY_MATCH_S
  sos           sos_alerts                             source, delivery
  note          diary_notes                            text, id, by
"""

from . import store

VISIT_GAP_S = 45 * 60        # seen again within 45 minutes = the same visit
MAX_VISITS = 3               # more separate visits than this in a day: "on and off"
STRANGER_GROUP_S = 3600      # unfamiliar people within an hour are said together
PAY_MATCH_S = 20 * 60        # a "paid" message this long after a payment was opened on the phone
ARRIVALS = ("APPEARED", "RETURNED")
PAY_KINDS = ("paid", "received", "refund", "failed", "request")


def _safe(fn, *args):
    try:
        return fn(*args)
    except Exception as e:  # noqa: BLE001  (a broken source never hides the rest of the day)
        print(f"📔 Diary: skipped {fn.__name__} ({e!r})")
        return []


def _reminders(conn, start, end):
    if not store.table_exists(conn, "reminder_log"):
        return []
    rows = conn.execute("SELECT reminder_id, task, due, at, outcome FROM reminder_log "
                        "WHERE outcome IN ('done', 'no_answer', 'missed') AND "
                        "((outcome = 'done' AND at >= ? AND at < ?) OR (outcome != 'done' AND due >= ? AND due < ?)) "
                        "ORDER BY id", (start, end, start, end)).fetchall()
    out, seen = [], set()
    for rid, task, due, at, outcome in rows:
        key = (rid, round(due), outcome)
        if key in seen or not (task or "").strip():
            continue
        seen.add(key)
        out.append({"ts": float(at if outcome == "done" else due), "kind": outcome, "task": " ".join(task.split())})
    return out


def known_faces(conn):
    """{lower-case name: (name as taught, first enrolment time)} for faces taught to SENSE."""
    if not store.table_exists(conn, "face_profiles"):
        return {}
    out = {}
    for name, created in conn.execute("SELECT name, MIN(created_at) FROM face_profiles GROUP BY name"):
        if name and name.strip():
            out[name.strip().lower()] = (name.strip(), float(created or 0))
    return out


def _arrivals(conn, start, end):
    """{name as taught: [arrival times]} from events and from strangers named later."""
    faces = known_faces(conn)
    seen = {}
    if faces and store.table_exists(conn, "events"):
        marks = ",".join("?" * len(faces))
        rows = conn.execute(f"SELECT name, ts FROM events WHERE ts >= ? AND ts < ? AND event IN ('APPEARED', 'RETURNED') "
                            f"AND name IN ({marks}) ORDER BY ts", (start, end, *faces)).fetchall()
        for name, ts in rows:
            shown, since = faces[name]
            if ts >= since:              # sightings before the face was taught came from clothing colour
                seen.setdefault(shown, []).append(float(ts))
    if store.table_exists(conn, "unknown_people"):
        rows = conn.execute("SELECT first_seen, identified_name FROM unknown_people WHERE first_seen >= ? "
                            "AND first_seen < ? AND status IN ('IDENTIFIED', 'MATCHED') AND identified_name IS NOT NULL",
                            (start, end)).fetchall()
        for ts, name in rows:
            if not (name or "").strip():
                continue
            shown = faces.get(name.strip().lower(), (name.strip(), 0))[0]
            seen.setdefault(shown, []).append(float(ts))
    return seen


def _visits(conn, start, end):
    out = []
    for name, times in _arrivals(conn, start, end).items():
        times.sort()
        visits = [times[0]]
        last = times[0]
        for t in times[1:]:
            if t - last > VISIT_GAP_S:
                visits.append(t)
            last = t
        if len(visits) > MAX_VISITS:
            out.append({"ts": visits[0], "kind": "regular", "name": name})
        else:
            out.extend({"ts": t, "kind": "visit", "name": name} for t in visits)
    return out


def _strangers(conn, start, end):
    if not store.table_exists(conn, "unknown_people"):
        return []
    times = [float(r[0]) for r in conn.execute(
        "SELECT first_seen FROM unknown_people WHERE first_seen >= ? AND first_seen < ? AND status = 'PENDING' "
        "ORDER BY first_seen", (start, end))]
    out = []
    for t in times:
        if out and t - out[-1]["ts"] <= STRANGER_GROUP_S:
            out[-1]["count"] += 1
        else:
            out.append({"ts": t, "kind": "stranger", "count": 1})
    return out


def _amount_ok(a):
    try:
        return a is not None and float(a) > 0
    except (TypeError, ValueError):
        return False


def _payments(conn, start, end):
    out = []
    if store.table_exists(conn, "upi_confirmations"):
        for ts, kind, amount, party in conn.execute(
                "SELECT received, kind, amount, party FROM upi_confirmations WHERE received >= ? AND received < ? "
                "ORDER BY received, id", (start, end)):
            if kind not in PAY_KINDS or (kind != "request" and not _amount_ok(amount)):
                continue
            out.append({"ts": float(ts), "kind": kind, "amount": amount if _amount_ok(amount) else None,
                        "party": " ".join((party or "").split()) or None})
    if store.table_exists(conn, "upi_handoffs"):
        paid = [p["ts"] for p in out if p["kind"] == "paid"]
        for opened, name, vpa, amount in conn.execute(
                "SELECT opened_at, name, vpa, amount FROM upi_handoffs WHERE state = 'opened' AND opened_at >= ? "
                "AND opened_at < ? ORDER BY opened_at", (start, end)):
            if any(0 <= t - opened <= PAY_MATCH_S for t in paid):
                continue                 # the bank's message is in the diary already
            out.append({"ts": float(opened), "kind": "opened", "amount": amount if _amount_ok(amount) else None,
                        "party": " ".join((name or "").split()) or vpa or None})
    return out


def _sos(conn, start, end):
    if not store.table_exists(conn, "sos_alerts"):
        return []
    return [{"ts": float(ts), "kind": "sos", "source": source or "voice", "delivery": delivery or "PENDING"}
            for ts, source, delivery in conn.execute(
                "SELECT created_at, source, delivery_status FROM sos_alerts WHERE created_at >= ? AND created_at < ? "
                "ORDER BY created_at", (start, end))]


def _notes(conn, start, end):
    if not store.table_exists(conn, "diary_notes"):
        return []
    return [{"ts": n["ts"], "kind": "note", "text": n["text"], "id": n["id"], "by": n["source"]}
            for n in store.notes(conn, start, end) if n["text"]]


SOURCES = (_reminders, _visits, _strangers, _payments, _sos, _notes)


def gather(conn, start, end):
    entries = []
    for src in SOURCES:
        entries.extend(_safe(src, conn, float(start), float(end)))
    entries.sort(key=lambda e: e["ts"])
    return entries


def day_bounds(ts, offset_days=0, localtime=None, mktime=None):
    """(start, end) of the local day containing ts, moved by offset_days (-1 = yesterday)."""
    import time
    localtime, mktime = localtime or time.localtime, mktime or time.mktime
    lt = localtime(ts)
    start = mktime((lt.tm_year, lt.tm_mon, lt.tm_mday + offset_days, 0, 0, 0, 0, 0, -1))
    end = mktime((lt.tm_year, lt.tm_mon, lt.tm_mday + offset_days + 1, 0, 0, 0, 0, 0, -1))
    return start, end
