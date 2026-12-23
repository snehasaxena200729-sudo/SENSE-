"""SENSE guardian dashboard server.

    python portal/server.py                    # http://localhost:8000 and your Wi-Fi address
    python portal/server.py --host 127.0.0.1   # this computer only
    python -m portal.auth set-password <name>  # create / reset a guardian account

Security model
* Every page and API except the sign-in screen and its static files needs a
  signed-in guardian (portal/auth.py). Photos, household records and SOS
  information are only served to a valid session.
* State-changing requests need the session's CSRF token, JSON bodies, and (if
  the browser sends one) a same-origin Origin header. No CORS: other web
  sites can't call this API from a guardian's browser.
* Only files under portal/static are served. Nothing else in the project
  folder (such as sense_memory.db) can be downloaded. Images are looked up by
  record id inside private_data/, never by a path from the browser.
* Request logs show the method and path only, never cookies or bodies.

This is a separate process from SENSE. It may use the standard library's
threaded HTTP server; the two-thread limit applies to SENSE itself.
"""

import argparse
import http.server
import json
import mimetypes
import os
import re
import sys
import time
import urllib.parse
from http import HTTPStatus

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from guardian import paths  # noqa: E402
from portal import api, auth  # noqa: E402
from portal.db import connect, db_path  # noqa: E402

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")
STATIC_DIR = os.path.join(BASE_DIR, "static")
MAX_BODY = 64 * 1024
LOCAL_ADDRS = {"127.0.0.1", "::1", "::ffff:127.0.0.1"}

CSP = ("default-src 'self'; img-src 'self' blob: data:; style-src 'self'; script-src 'self'; "
       "connect-src 'self'; font-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; "
       "form-action 'self'")


def _static_files():
    out = {}
    for dirpath, _, files in os.walk(STATIC_DIR):
        for f in files:
            full = os.path.join(dirpath, f)
            out["/static/" + os.path.relpath(full, STATIC_DIR).replace(os.sep, "/")] = full
    return out


class Route:
    def __init__(self, method, pattern, handler, public=False, kind="json", max_body=None):
        self.method, self.regex, self.handler = method, re.compile("^" + pattern + "$"), handler
        self.public, self.kind = public, kind
        self.max_body = max_body or MAX_BODY


def _id(fn):
    return lambda ctx, m: fn(ctx, int(m.group(1)))


ROUTES = [
    # sign-in (public)
    Route("GET", r"/api/session", "session_info", public=True),
    Route("POST", r"/api/login", "login", public=True),
    Route("POST", r"/api/setup", "setup", public=True),
    Route("POST", r"/api/logout", "logout", public=True),
    # data
    Route("GET", r"/api/data", lambda c, m: api.api_data(c)),                          # original dashboard call
    Route("GET", r"/api/overview", lambda c, m: api.overview(c)),
    Route("GET", r"/api/live", lambda c, m: api.live(c)),
    Route("GET", r"/api/people", lambda c, m: api.people(c)),
    Route("GET", r"/api/unknown/history", lambda c, m: api.unknown_history(c)),
    Route("GET", r"/api/memory", lambda c, m: api.memory(c)),
    Route("GET", r"/api/sos/alerts", lambda c, m: api.sos_alerts(c)),
    Route("GET", r"/api/sos/config", lambda c, m: api.sos_config_get(c)),
    Route("GET", r"/api/settings", lambda c, m: api.settings_get(c)),
    Route("GET", r"/api/reminders", lambda c, m: api.reminders_list(c)),
    Route("GET", r"/api/diary", lambda c, m: api.diary_get(c)),
    Route("GET", r"/api/homemap", lambda c, m: api.homemap(c)),
    Route("GET", r"/api/homemap/live", lambda c, m: api.homemap_live(c)),
    Route("GET", r"/api/homemap/versions", lambda c, m: api.homemap_versions(c)),
    Route("GET", r"/api/homemap/background", lambda c, m: api.homemap_background(c), kind="image"),
    # images (looked up by id, private folder only)
    Route("GET", r"/api/unknown/(\d+)/photo", lambda c, m: api.G.unknown_photo_path(c.conn, int(m.group(1)), c.base),
          kind="image"),
    Route("GET", r"/api/people/photo", lambda c, m: api.G.person_photo_path(c.conn, c.query.get("name", ""), c.base),
          kind="image"),
    Route("GET", r"/api/sos/alerts/(\d+)/snapshot", _id(api.sos_snapshot_path), kind="image"),
    Route("GET", r"/api/live/frame", lambda c, m: api.live_frame_path(c), kind="image"),
    Route("GET", r"/snapshots/([A-Za-z0-9_.-]+)", lambda c, m: api.legacy_snapshot_path(m.group(1)), kind="image"),
    # actions
    Route("POST", r"/api/unknown/(\d+)/preview", _id(api.unknown_preview)),
    Route("POST", r"/api/unknown/(\d+)/identify", _id(api.unknown_identify)),
    Route("POST", r"/api/unknown/(\d+)/dismiss", _id(api.unknown_dismiss)),
    Route("POST", r"/api/unknown/merge", lambda c, m: api.unknown_merge(c)),
    Route("POST", r"/api/people/update", lambda c, m: api.person_update(c)),
    Route("POST", r"/api/people/delete", lambda c, m: api.person_delete(c)),
    Route("POST", r"/api/people/merge", lambda c, m: api.person_merge(c)),
    Route("POST", r"/api/sos/trigger", lambda c, m: api.sos_trigger_api(c)),
    Route("POST", r"/api/sos/dismiss", lambda c, m: api.sos_dismiss(c)),
    Route("POST", r"/api/sos/retry", lambda c, m: api.sos_retry(c)),
    Route("POST", r"/api/sos/config", lambda c, m: api.sos_config_set(c)),
    Route("POST", r"/api/sos/test", lambda c, m: api.sos_test(c)),
    Route("POST", r"/api/sos/alerts/(\d+)/snapshot/delete", _id(api.sos_snapshot_delete)),
    Route("POST", r"/api/homemap/save", lambda c, m: api.homemap_save(c)),
    Route("POST", r"/api/homemap/route", lambda c, m: api.homemap_route(c)),
    Route("POST", r"/api/homemap/detect", lambda c, m: api.homemap_detect(c), max_body=3_500_000),
    Route("POST", r"/api/homemap/from_image", lambda c, m: api.homemap_from_image(c), max_body=256 * 1024),
    Route("POST", r"/api/homemap/plan_restore", lambda c, m: api.homemap_plan_restore(c)),
    Route("POST", r"/api/homemap/background", lambda c, m: api.homemap_background_set(c), max_body=3_500_000),
    Route("POST", r"/api/reminders/add", lambda c, m: api.reminders_add(c)),
    Route("POST", r"/api/reminders/(\d+)/cancel", _id(api.reminders_cancel)),
    Route("POST", r"/api/diary/note", lambda c, m: api.diary_note_add(c)),
    Route("POST", r"/api/diary/notes/(\d+)/delete", _id(api.diary_note_delete)),
    Route("POST", r"/api/diary/nightly", lambda c, m: api.diary_nightly_set(c)),
    Route("POST", r"/api/settings/speed", lambda c, m: api.set_speed(c)),
    Route("POST", r"/api/settings/privacy", lambda c, m: api.set_privacy(c)),
    Route("POST", r"/api/settings/language", lambda c, m: api.set_language(c)),
    Route("POST", r"/api/account/password", "password"),
    Route("POST", r"/api/ping", lambda c, m: api.ping(c)),
    Route("POST", r"/api/review/name", lambda c, m: api.review_name(c)),
    Route("POST", r"/api/review/dismiss", lambda c, m: api.review_dismiss(c)),
    # UPI: link the user's phone (the pay page below)
    Route("GET", r"/api/upi/phone", lambda c, m: api.upi_phone(c)),
    Route("POST", r"/api/upi/phone/new", lambda c, m: api.upi_phone_new(c)),
    Route("POST", r"/api/upi/phone/remove", lambda c, m: api.upi_phone_remove(c)),
    # UPI scam guard: trusted payees (upi/guard.py)
    Route("GET", r"/api/upi/trusted", lambda c, m: api.upi_trusted(c)),
    Route("POST", r"/api/upi/trusted", lambda c, m: api.upi_trusted_add(c)),
    Route("POST", r"/api/upi/trusted/remove", lambda c, m: api.upi_trusted_remove(c)),
]

# The user's phone page (upi/): no guardian sign-in. The secret in the link is the key,
# checked on every request; wrong secrets count towards the sign-in lockout.
PHONE_TOKEN = r"/pay/([A-Za-z0-9_-]{20,100})"
PHONE_ROUTES = [
    Route("GET", PHONE_TOKEN, "page", kind="html"),
    Route("GET", PHONE_TOKEN + r"/pending", lambda c, m: api.pay_pending(c)),
    Route("POST", PHONE_TOKEN + r"/opened", lambda c, m: api.pay_opened(c)),
    Route("POST", PHONE_TOKEN + r"/cancel", lambda c, m: api.pay_cancel(c)),
    Route("POST", PHONE_TOKEN + r"/message", lambda c, m: api.pay_message(c)),
]
_TOKEN_IN_PATH = re.compile(r"^/pay/[^/]+")


class SensePortalHandler(http.server.BaseHTTPRequestHandler):
    server_version = "SENSE"
    sys_version = ""
    # set by make_server()
    db_file = None
    private_base = None
    limiter = None
    static = {}
    spawn = None

    # ---------------------------------------------------------------- plumbing
    def log_message(self, fmt, *args):   # method + path only: no query strings, cookies or bodies
        try:
            path = _TOKEN_IN_PATH.sub("/pay/<secret>", urllib.parse.urlparse(self.path).path)
        except Exception:  # noqa: BLE001
            path = "?"
        sys.stderr.write(f"{time.strftime('%H:%M:%S')} {self.command} {path} {args[1] if len(args) > 1 else ''}\n")

    def _headers(self, status, ctype, length, extra=None):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(length))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()

    def send_json(self, data, status=HTTPStatus.OK, extra=None):
        body = json.dumps(data).encode("utf-8")
        hdr = {"Cache-Control": "no-store"}
        hdr.update(extra or {})
        self._headers(status, "application/json; charset=utf-8", len(body), hdr)
        self.wfile.write(body)

    def send_err(self, status, message, extra=None):
        data = {"error": message}
        data.update(extra or {})
        self.send_json(data, status)

    def send_file(self, path, cache=False, ctype=None):
        with open(path, "rb") as f:
            body = f.read()
        ctype = ctype or mimetypes.guess_type(path)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript",):
            ctype += "; charset=utf-8"
        self._headers(HTTPStatus.OK, ctype, len(body),
                      {"Cache-Control": "private, max-age=300" if cache else "no-store, private"})
        self.wfile.write(body)

    def _conn(self):
        conn = connect(self.db_file)
        api.migrate(conn)
        auth.migrate(conn)
        return conn

    def _current_session(self, conn):
        return auth.session_for(conn, auth.token_from_cookie(self.headers.get("Cookie")))

    def _same_origin(self):
        origin = self.headers.get("Origin")
        if not origin:
            return True                  # older browsers / curl: CSRF token still required
        host = self.headers.get("Host", "")
        return urllib.parse.urlparse(origin).netloc == host

    def _body(self, limit=MAX_BODY):
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise api.ApiError("Invalid Content-Length", 400)
        if n > limit:
            raise api.ApiError("Request too large", 413)
        raw = self.rfile.read(n) if n > 0 else b""
        if not raw.strip():
            return {}
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ctype != "application/json":
            raise api.ApiError("Send JSON (Content-Type: application/json)", 415)
        try:
            data = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            raise api.ApiError("Invalid JSON payload", 400)
        if not isinstance(data, dict):
            raise api.ApiError("JSON payload must be an object", 400)
        return data

    # ---------------------------------------------------------------- verbs
    def do_GET(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def do_HEAD(self):
        self.send_err(HTTPStatus.METHOD_NOT_ALLOWED, "Not allowed")

    def do_OPTIONS(self):            # no CORS: cross-site callers get nothing
        self.send_err(HTTPStatus.METHOD_NOT_ALLOWED, "Not allowed")

    do_PUT = do_DELETE = do_PATCH = do_OPTIONS

    def _dispatch(self, method):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = {k: v[0] for k, v in urllib.parse.parse_qs(parsed.query).items()}
        if method == "GET" and path in ("/", "/index.html"):
            return self.send_file(os.path.join(TEMPLATES_DIR, "index.html"), ctype="text/html")
        if method == "GET" and path in self.static:
            return self.send_file(self.static[path], cache=True)
        route, match = None, None
        for r in ROUTES:
            if r.method == method:
                m = r.regex.match(path)
                if m:
                    route, match = r, m
                    break
        if route is None and path.startswith("/pay/"):
            return self._phone(method, path)
        if route is None:
            return self.send_err(HTTPStatus.NOT_FOUND, "Not found")
        conn = None
        try:
            conn = self._conn()
            if route.public:
                return getattr(self, "_" + route.handler)(conn)
            session = self._current_session(conn)
            if session is None:
                return self.send_err(HTTPStatus.UNAUTHORIZED, "Please sign in.")
            body = {}
            if method == "POST":
                if not self._same_origin() or not auth.csrf_ok(session, self.headers.get("X-CSRF-Token")):
                    return self.send_err(HTTPStatus.FORBIDDEN, "This request was blocked. Reload the page.")
                body = self._body(route.max_body)
            ctx = api.Ctx(conn, self.db_file, self.private_base, body=body, query=query,
                          username=session["username"], spawn=self.spawn)
            ctx.host, ctx.port = self.headers.get("Host"), self.server.server_address[1]
            if route.handler == "password":
                return self._password(conn, session, body)
            result = route.handler(ctx, match)
            if route.kind == "image":
                if not result or not os.path.isfile(result):
                    return self.send_err(HTTPStatus.NOT_FOUND, "No photo")
                return self.send_file(result, ctype="image/jpeg")
            return self.send_json(result)
        except api.ApiError as e:
            return self.send_err(e.status, e.message, e.extra)
        except auth.AuthError as e:
            return self.send_err(e.status, e.message)
        except Exception as e:  # noqa: BLE001
            sys.stderr.write(f"dashboard error on {method} {path}: {type(e).__name__}: {e}\n")
            return self.send_err(HTTPStatus.INTERNAL_SERVER_ERROR, "Something went wrong. Please try again.")
        finally:
            if conn is not None:
                conn.close()

    # ---------------------------------------------------------------- the user's phone (UPI pay page)
    def _phone_body(self):
        """JSON as everywhere, plus plain text and form posts: SMS-forwarding apps send those."""
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ctype in ("", "application/json"):
            return self._body()
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise api.ApiError("Invalid Content-Length", 400)
        if n > MAX_BODY:
            raise api.ApiError("Request too large", 413)
        raw = (self.rfile.read(n) if n > 0 else b"").decode("utf-8", "replace")
        if ctype == "text/plain":
            return {"text": raw}
        if ctype == "application/x-www-form-urlencoded":
            return {k: v[0] for k, v in urllib.parse.parse_qs(raw).items()}
        raise api.ApiError("Send JSON or plain text", 415)

    def _phone(self, method, path):
        from upi import store as upi_store
        route, match = None, None
        for r in PHONE_ROUTES:
            if r.method == method:
                m = r.regex.match(path)
                if m:
                    route, match = r, m
                    break
        if route is None:
            return self.send_err(HTTPStatus.NOT_FOUND, "Not found")
        addr = self.client_address[0]
        if self.limiter.locked(addr):
            return self.send_err(HTTPStatus.TOO_MANY_REQUESTS, "Too many wrong links. Wait 15 minutes.")
        conn = None
        try:
            conn = self._conn()
            upi_store.migrate(conn)
            if not upi_store.phone_token_ok(conn, match.group(1)):
                self.limiter.failed(addr)
                return self.send_err(HTTPStatus.NOT_FOUND, "This phone link is not valid. Make a new one in "
                                     "the Sense dashboard: Settings, Payments on their phone.")
            if route.kind == "html":
                return self.send_file(os.path.join(TEMPLATES_DIR, "pay.html"), ctype="text/html")
            body = {}
            if method == "POST":
                if not self._same_origin():
                    return self.send_err(HTTPStatus.FORBIDDEN, "This request was blocked. Reload the page.")
                body = self._phone_body()
            ctx = api.Ctx(conn, self.db_file, self.private_base, body=body, username=None, spawn=self.spawn)
            return self.send_json(route.handler(ctx, match))
        except api.ApiError as e:
            return self.send_err(e.status, e.message, e.extra)
        except Exception as e:  # noqa: BLE001
            sys.stderr.write(f"pay page error on {method}: {type(e).__name__}: {e}\n")
            return self.send_err(HTTPStatus.INTERNAL_SERVER_ERROR, "Something went wrong. Please try again.")
        finally:
            if conn is not None:
                conn.close()

    # ---------------------------------------------------------------- sign-in handlers
    def _is_local(self):
        return self.client_address[0] in LOCAL_ADDRS

    def _session_info(self, conn):
        s = self._current_session(conn)
        has = auth.has_accounts(conn)
        return self.send_json({"authenticated": bool(s), "username": s["username"] if s else None,
                               "csrf": s["csrf"] if s else None, "setup_required": not has,
                               "setup_allowed": (not has) and self._is_local()})

    def _login(self, conn):
        addr = self.client_address[0]
        if not self._same_origin():
            return self.send_err(HTTPStatus.FORBIDDEN, "This request was blocked. Reload the page.")
        if self.limiter.locked(addr):
            return self.send_err(HTTPStatus.TOO_MANY_REQUESTS,
                                 "Too many wrong attempts. Wait 15 minutes and try again.")
        body = self._body()
        try:
            token, csrf = auth.login(conn, body.get("username"), body.get("password"))
        except auth.AuthError as e:
            self.limiter.failed(addr)
            return self.send_err(e.status, e.message)
        self.limiter.succeeded(addr)
        return self.send_json({"authenticated": True, "username": str(body.get("username")), "csrf": csrf},
                              extra={"Set-Cookie": auth.cookie_header(token)})

    def _setup(self, conn):
        if not self._same_origin():
            return self.send_err(HTTPStatus.FORBIDDEN, "This request was blocked. Reload the page.")
        if auth.has_accounts(conn):
            return self.send_err(HTTPStatus.FORBIDDEN, "A guardian account already exists. Please sign in.")
        if not self._is_local():
            return self.send_err(HTTPStatus.FORBIDDEN, "Create the first account on the Sense computer itself "
                                 "(open http://localhost:8000 there), or run: python -m portal.auth set-password <name>")
        body = self._body()
        auth.set_password(conn, str(body.get("username") or ""), str(body.get("password") or ""))
        token, csrf = auth.login(conn, body.get("username"), body.get("password"))
        return self.send_json({"authenticated": True, "username": body.get("username"), "csrf": csrf},
                              extra={"Set-Cookie": auth.cookie_header(token)})

    def _logout(self, conn):
        auth.logout(conn, auth.token_from_cookie(self.headers.get("Cookie")))
        return self.send_json({"authenticated": False}, extra={"Set-Cookie": auth.clear_cookie_header()})

    def _password(self, conn, session, body):
        auth.change_password(conn, session["username"], str(body.get("current_password") or ""),
                             str(body.get("new_password") or ""))
        token, csrf = auth.login(conn, session["username"], str(body.get("new_password")))
        return self.send_json({"status": "ok", "csrf": csrf}, extra={"Set-Cookie": auth.cookie_header(token)})


def make_server(host="0.0.0.0", port=8000, db_file=None, private_base=None, spawn=None):
    handler = type("Handler", (SensePortalHandler,), {
        "db_file": db_file or db_path(),
        "private_base": private_base,
        "limiter": auth.LoginLimiter(),
        "static": _static_files(),
        "spawn": staticmethod(spawn) if spawn else None,
    })
    conn = connect(handler.db_file)
    try:
        api.migrate(conn)
        auth.migrate(conn)
        needs_setup = not auth.has_accounts(conn)
    finally:
        conn.close()
    paths.ensure_private_dir(private_base)
    return http.server.ThreadingHTTPServer((host, port), handler), needs_setup


def run_server(port=8000, host="0.0.0.0"):
    httpd, needs_setup = make_server(host, port)
    print("\n=======================================================")
    print("🛡️  SENSE Guardian Dashboard")
    print(f"   ► This computer : http://localhost:{port}")
    if host in ("0.0.0.0", "::"):
        print(f"   ► Home Wi-Fi    : http://<this-computer's-ip>:{port}  (sign-in required)")
    if needs_setup:
        print("   ► No guardian account yet. Open the address above ON THIS COMPUTER to create one,")
        print("     or run: python -m portal.auth set-password <username>")
    print("=======================================================\n")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down SENSE dashboard...")
        httpd.server_close()


def main(argv=None):
    import platform_audio
    platform_audio.ensure_utf8_console()
    ap = argparse.ArgumentParser(description="SENSE guardian dashboard")
    ap.add_argument("--host", default="0.0.0.0", help="0.0.0.0 = reachable on your Wi-Fi (default); "
                                                      "127.0.0.1 = this computer only")
    ap.add_argument("--port", type=int, default=8000)
    args = ap.parse_args(argv)
    run_server(args.port, args.host)


if __name__ == "__main__":
    main()
