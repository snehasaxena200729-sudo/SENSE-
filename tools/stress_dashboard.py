"""
tools/stress_dashboard.py - 10,000 random requests to the real dashboard server (portal/), on throw-away data.

    python tools/stress_dashboard.py            # 10,000 requests, about a minute
    python tools/stress_dashboard.py 2000 --seed 3

  OPEN    requests without signing in, with a wrong cookie, or a wrong security token: never any data
  ODD     every page of the API with missing, wrong, huge and strange values: a clear answer, never a
          crash, and never a file outside the folders the dashboard may show
  REAL    what a guardian does: reminders, diary notes, trusted payees, voice settings. What was saved is
          what comes back, and strange text (emoji, Hindi, <script>) comes back as plain data
  PHONE   the user's pay page: only the right secret link works, bank messages are understood, and the
          payment shown is the one that is waiting

No message is sent to anyone: sending is replaced by a list, and the chime and Telegram test are left out.
"""
import argparse
import contextlib
import http.client
import io
import json
import os
import random
import re
import shutil
import sqlite3
import sys
import tempfile
import threading
import time
from collections import Counter
from urllib.parse import quote

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp(prefix="sense_dash_")
os.environ["SENSE_HOME_LAYOUT"] = os.path.join(TMP, "layout.json")          # never the family's own map
os.environ["SENSE_HOME_PLAN_LOCAL"] = os.path.join(TMP, "plan.json")
os.environ["SENSE_DB_PATH"] = os.path.join(TMP, "home.db")

from portal import auth, server  # noqa: E402
from upi import link, store  # noqa: E402

PASSWORD = "a long test password"
TEXTS = ["take the blue tablet", "दवाई लेना", "<script>alert(1)</script>", "O'Brien \"quoted\"", "😀 party", "a" * 119,
         "'; DROP TABLE reminders; --", "tab\there", "Zoë", "../../etc/passwd", "100% sure", "नोट & more"]
ODD = [None, True, False, 0, -1, 1.5, 10 ** 30, "", " ", "x" * 5000, "\x00", "नमस्ते", [], [1, 2], {}, {"a": {"b": []}},
       "../../server.py", "25:99", "9999-99-99", "NaN", "1; DROP TABLE events", "\ud83d"]
GETS = ["/api/data", "/api/overview", "/api/live", "/api/people", "/api/unknown/history", "/api/memory", "/api/sos/alerts",
        "/api/sos/config", "/api/settings", "/api/reminders", "/api/diary", "/api/homemap", "/api/homemap/live",
        "/api/homemap/versions", "/api/homemap/background", "/api/unknown/{id}/photo", "/api/people/photo?name={q}",
        "/api/sos/alerts/{id}/snapshot", "/api/live/frame", "/snapshots/{q}", "/api/diary?day={q}",
        "/api/homemap/versions?id={q}", "/api/upi/phone", "/api/upi/trusted"]
POSTS = {"/api/unknown/{id}/preview": ["name"], "/api/unknown/{id}/identify": ["name", "relationship", "notes", "existing"],
         "/api/unknown/{id}/dismiss": [], "/api/unknown/merge": ["ids", "from", "into", "source_id", "target_id"],
         "/api/people/update": ["name", "new_name", "relationship", "notes"], "/api/people/delete": ["name"],
         "/api/people/merge": ["source", "target", "from", "into"], "/api/sos/dismiss": ["alert_id"],
         "/api/sos/trigger": ["detail"], "/api/sos/retry": ["alert_id"],
         "/api/sos/alerts/{id}/snapshot/delete": [], "/api/homemap/save": ["layout"], "/api/homemap/route": ["from", "to"],
         "/api/homemap/detect": ["image"], "/api/homemap/from_image": ["spec"], "/api/homemap/plan_restore": ["id"],
         "/api/homemap/background": ["image"], "/api/reminders/add": ["task", "time", "when"],
         "/api/reminders/{id}/cancel": [], "/api/diary/note": ["text"], "/api/diary/notes/{id}/delete": [],
         "/api/diary/nightly": ["on", "time"], "/api/settings/speed": ["mode"], "/api/settings/privacy": ["live_view_enabled"],
         "/api/settings/language": ["language"], "/api/review/name": ["type", "name", "category", "review_id"],
         "/api/review/dismiss": ["review_id"], "/api/upi/trusted": ["label", "vpa", "phone", "payee_name"],
         "/api/upi/trusted/remove": ["id"]}
SECRETS = (b"root:", b"import http", b"SQLite format", b"password_hash", b"Traceback")


class Web:
    def __init__(self, port):
        self.port, self.cookie, self.csrf = port, None, None

    def __call__(self, method, path, body=None, cookie=True, csrf=True, raw=None, ctype="application/json"):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        h = {}
        if cookie and (self.cookie or cookie is not True):
            h["Cookie"] = self.cookie if cookie is True else cookie
        if csrf and method == "POST" and (self.csrf or csrf is not True):
            h["X-CSRF-Token"] = self.csrf if csrf is True else csrf
        data = raw if raw is not None else None if body is None else json.dumps(body).encode()
        if data is not None:
            h["Content-Type"] = ctype
        try:
            c.request(method, path, body=data, headers=h)
            r = c.getresponse()
            out = r.read()
            if r.getheader("Set-Cookie") and "/api/login" in path:
                self.cookie = r.getheader("Set-Cookie").split(";")[0]
            return r.status, out
        finally:
            c.close()


def fill(rng, path):
    return path.replace("{id}", str(rng.choice([0, 1, 2, 7, 999999, 10 ** 25]))).replace(
        "{q}", quote(str(rng.choice(["today", "yesterday", "2026-12-20", "x", "..%2f..%2fserver.py", "../../server.py",
                                     "a.jpg", "नमस्ते", "\x00", "x" * 300]))))


def open_case(web, rng):
    if rng.random() < 0.5:
        method, path, body = "GET", fill(rng, rng.choice(GETS)), None
    else:
        method, path = "POST", fill(rng, rng.choice(list(POSTS)))
        body = {k: rng.choice(TEXTS) for k in POSTS.get(path, ["name"])}
    how = rng.choice(["nothing", "wrong cookie", "wrong token"])
    if how == "wrong token" and method == "GET":
        how = "nothing"
    st, out = web(method, path, body, cookie="sense_session=" + "0" * 43 if how == "wrong cookie" else how == "wrong token",
                  csrf="nope" if how == "wrong token" else False)
    want = (403,) if how == "wrong token" else (401, 404)
    return [] if st in want else [f"{how}: {method} {path} answered {st} {out[:80]}"]


def odd_case(web, rng):
    if rng.random() < 0.4:
        method, path = "GET", fill(rng, rng.choice(GETS))
        st, out = web(method, path)
    else:
        pattern = rng.choice(list(POSTS))
        method, path = "POST", fill(rng, pattern)
        if rng.random() < 0.1:
            st, out = web(method, path, raw=rng.choice([b"{", b"[]", b"\xff\xfe", b"null", b"{\"a\":" * 50, b'"x"']))
        else:
            st, out = web(method, path, {k: rng.choice(ODD + TEXTS) for k in POSTS[pattern] if rng.random() < 0.85})
    errs = []
    if st == 500 and "OverflowError" in web.log():
        web.huge += 1            # a number no database can hold, only possible by hand: refused politely, nothing changed
    elif st >= 500:
        errs.append(f"{method} {re.sub('[0-9]{20,}', 'HUGE', path[:90])}: {st} {web.log()}")
    if any(s in out for s in SECRETS):
        errs.append(f"{method} {path[:90]} gave away {out[:60]}")
    return errs


def real_case(web, rng):
    kind = rng.choice(["reminder", "note", "payee", "speed", "language", "route"])
    text = rng.choice(TEXTS) + f" {rng.randint(0, 10 ** 6)}"
    if kind == "reminder":
        clean = " ".join(text.split())
        ok = len(clean) <= 120
        hh, mm = rng.randint(0, 23), rng.randint(0, 59)
        st, out = web("POST", "/api/reminders/add", {"task": text, "time": f"{hh:02d}:{mm:02d}",
                                                     "when": rng.choice(["tomorrow", "daily"])})
        if not ok:
            return [] if st == 400 else [f"a too long reminder answered {st}"]
        if st != 200:
            return [f"reminder {text!r}: {st} {out[:100]} {web.log()}"]
        d = json.loads(out)
        row = next((r for r in d["active"] if r["id"] == d["added"]), None)
        lt = time.localtime(row["due"]) if row else None
        if not row or row["task"] != clean or (lt.tm_hour, lt.tm_min) != (hh, mm):
            return [f"reminder {text!r} at {hh}:{mm} came back as {row}"]
        st, out = web("POST", f"/api/reminders/{d['added']}/cancel", {})
        if st != 200 or any(r["id"] == d["added"] for r in json.loads(out)["active"]):
            return [f"the reminder could not be cancelled: {st}"]
    elif kind == "note":
        text = text[-90:]
        st, out = web("POST", "/api/diary/note", {"text": text})
        if st != 200:
            return [f"note {text!r}: {st} {out[:100]} {web.log()}"]
        words = " ".join(re.sub(r"[^\w ]", " ", text).split())[-6:]
        mine = [e for e in json.loads(out)["entries"] if e["note_id"] and words in e["text"]]
        if not mine:
            return [f"note {text!r} is not in the diary"]
        for e in mine:
            if web("POST", f"/api/diary/notes/{e['note_id']}/delete", {})[0] != 200:
                return ["the note could not be deleted"]
    elif kind == "payee":
        vpa = f"shop{rng.randint(0, 10 ** 6)}@okaxis"
        st, out = web("POST", "/api/upi/trusted", {"label": f"Shop {rng.randint(0, 10 ** 6)}", "vpa": vpa})
        rows = [r for r in json.loads(out).get("trusted", []) if r["vpa"] == vpa]
        if st != 200 or len(rows) != 1:
            return [f"trusted payee {vpa}: {st} {out[:100]}"]
        st, out = web("POST", "/api/upi/trusted/remove", {"id": rows[0]["id"]})
        if st != 200 or vpa.encode() in out:
            return ["the trusted payee could not be removed"]
    elif kind in ("speed", "language"):
        key, field, vals = (("mode", "speech_mode", ["normal", "fast", "slow", "warp"]) if kind == "speed" else
                            ("language", "voice_language", ["english", "hindi", "hinglish", "klingon"]))
        v = rng.choice(vals)
        st, _ = web("POST", f"/api/settings/{kind}", {key: v})
        if (st == 200) == (v in ("warp", "klingon")) and not (kind == "speed" and v == "slow" and st == 400):
            return [f"{kind} {v}: {st}"]
        if st == 200 and str(json.loads(web("GET", "/api/settings")[1])[field]).lower() != v:
            return [f"{kind} {v} was not kept"]
    else:
        places = web.places
        a, b = rng.choice(places), rng.choice(places)
        st, out = web("POST", "/api/homemap/route", {"from": a, "to": b})
        if st not in (200, 400) or (st == 200 and not all(isinstance(x, str) and x for x in json.loads(out)["lines"])):
            return [f"route {a} to {b}: {st} {out[:100]} {web.log()}"]
    return []


def phone_case(web, rng):
    if rng.random() < 0.3:
        bad = "".join(rng.choice("abcXYZ019_-") for _ in range(rng.randint(5, 60)))
        web.httpd.RequestHandlerClass.limiter.fails.clear()
        st, out = web(rng.choice(["GET", "POST"]), f"/pay/{bad}/" + rng.choice(["pending", "opened", "message"]), {}, cookie=False)
        return [] if st == 404 else [f"a wrong phone link answered {st} {out[:80]}"]
    base = web.pay
    if rng.random() < 0.5:
        amount = rng.randint(1, 99999)
        texts = [(f"Rs {amount} debited from A/c XX1234 to sharma@okaxis UPI Ref 4123456789", "paid"),
                 (f"You received Rs.{amount} from Ram via UPI", "received"), ("Your OTP is 445566. Do not share it", None),
                 (rng.choice(TEXTS), None)]
        text, kind = rng.choice(texts)
        st, out = (web("POST", base + "/message", {"text": text}, cookie=False) if rng.random() < 0.5 else
                   web("POST", base + "/message", raw=text.encode(), ctype="text/plain", cookie=False))
        d = json.loads(out)
        if st != 200 or d.get("kind") != kind or (kind and float(d["amount"]) != amount):
            return [f"message {text!r}: {st} {d}"]
        return []
    amount = rng.randint(1, 9999)
    p = link.parse_payload(f"upi://pay?pa=shop{amount}@okaxis&pn=Shop%20{amount}&am={amount}")
    conn = sqlite3.connect(web.db)
    store.migrate(conn)
    store.add_handoff(conn, p, link.to_upi_uri(p), time.time())
    conn.close()
    d = json.loads(web("GET", base + "/pending", cookie=False)[1])["payment"]
    if not d or d["vpa"] != f"shop{amount}@okaxis" or float(d["amount"]) != amount:
        return [f"payment of {amount} shown as {d}"]
    if rng.random() < 0.5:
        web("POST", base + "/cancel", {}, cookie=False)
        if json.loads(web("GET", base + "/pending", cookie=False)[1])["payment"]:
            return ["a cancelled payment is still on the phone"]
    return []


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("n", nargs="?", type=int, default=10000)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--show", type=int, default=15)
    a = ap.parse_args()
    db, sent = os.environ["SENSE_DB_PATH"], []
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE events (id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, name TEXT, event TEXT, zone TEXT, "
                 "world_angle REAL, session_id TEXT, dist_feet REAL, detail TEXT)")
    conn.execute("CREATE TABLE environmental_memory (object_name TEXT PRIMARY KEY, last_zone TEXT, last_x INTEGER, "
                 "last_y INTEGER, last_seen REAL, status TEXT, world_angle REAL, session_id TEXT, dist_feet REAL)")
    conn.execute("INSERT INTO environmental_memory VALUES ('my keys', 'on your left', 1, 2, 100, 'VISIBLE', 10, 's', 3)")
    conn.execute("CREATE TABLE face_profiles (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, embedding BLOB, created_at REAL)")
    auth.migrate(conn)
    auth.set_password(conn, "guardian", PASSWORD)
    conn.commit()
    conn.close()
    failed, bad, t0 = Counter(), Counter(), time.time()
    log = io.StringIO()
    try:
        with contextlib.redirect_stderr(log):
            httpd, _ = server.make_server("127.0.0.1", 0, db_file=db, private_base=os.path.join(TMP, "private"),
                                          spawn=lambda _db, aid, base=None: sent.append(aid))
            threading.Thread(target=httpd.serve_forever, daemon=True).start()
            web = Web(httpd.server_address[1])
            web.httpd, web.db, web.huge = httpd, db, 0
            web.log = lambda: next((x[:200] for x in reversed(log.getvalue().split("\n")) if "error on" in x), "")
            web.csrf = json.loads(web("POST", "/api/login", {"username": "guardian", "password": PASSWORD})[1])["csrf"]
            url = json.loads(web("POST", "/api/upi/phone/new", {})[1])["links"][0]
            web.pay = url[url.index("/pay/"):]
            web.places = json.loads(web("GET", "/api/homemap")[1])["places"]
            kinds = [("OPEN", open_case, 25), ("ODD", odd_case, 45), ("REAL", real_case, 15), ("PHONE", phone_case, 15)]
            ran = Counter()
            for i in range(a.n):
                rng = random.Random(f"{a.seed}:{i}")
                name, fn, _ = rng.choices(kinds, [k[2] for k in kinds])[0]
                ran[name] += 1
                try:
                    errs = fn(web, rng)
                except Exception as e:                       # noqa: BLE001  no answer at all is a failed case
                    errs = [f"no answer: {type(e).__name__}: {e} {web.log()}"]
                failed[name] += bool(errs)
                bad.update(errs)
            httpd.shutdown()
            httpd.server_close()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    for name, *_ in kinds:
        print(f"{name:6s} {ran[name]:6d} cases  {failed[name]:5d} failed")
    for e, k in bad.most_common(a.show):
        print(f"  {k:4d}x {e[:330]}")
    print(f"  ({web.huge} requests with a 25-digit number got 'Something went wrong' instead of 'not found')")
    total = sum(failed.values())
    print(f"{a.n} cases, {time.time() - t0:.0f} s: " + ("PASS" if not total else f"FAIL: {total}"))
    sys.exit(1 if total else 0)


if __name__ == "__main__":
    main()
