import http.server
import json
import os
import sqlite3
import subprocess
import time
import urllib.parse
from http import HTTPStatus

# Paths: Connect to our shared database one folder up
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "..", "sense_memory.db")
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")
SNAPSHOTS_DIR = os.path.join(BASE_DIR, "snapshots")

def get_db():
    conn = sqlite3.connect(DB_PATH, timeout=5.0)
    conn.row_factory = sqlite3.Row
    return conn


def _table_exists(cursor, table_name):
    row = cursor.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (table_name,),
    ).fetchone()
    return row is not None

def init_portal_tables():
    """Ensures settings and review queue tables exist in SQLite."""
    conn = get_db()
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS pending_reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            type TEXT,          -- 'person' or 'object'
            category TEXT,      -- e.g. 'bottle', 'person'
            snapshot_path TEXT,
            timestamp REAL,
            room TEXT,
            status TEXT DEFAULT 'PENDING'
        )
    """)
    # Set default settings if not exists
    c.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('speech_mode', 'normal')")
    c.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('sos_active', '0')")
    c.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('sos_detail', '')")
    c.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('sos_timestamp', '0')")
    conn.commit()
    conn.close()

class SensePortalHandler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        # Enable CORS for local web development
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(HTTPStatus.NO_CONTENT)
        self.end_headers()

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        # 1. Serve the 3D HUD Webpage
        if path == "/" or path == "/index.html":
            html_file = os.path.join(TEMPLATES_DIR, "index.html")
            if os.path.exists(html_file):
                with open(html_file, "rb") as f:
                    content = f.read()
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                self.wfile.write(content)
            else:
                self.send_error(HTTPStatus.NOT_FOUND, "index.html template not found yet (coming in Step 3!)")
            return

        # 2. Serve Live SENSE Data from SQLite
        elif path == "/api/data":
            self.handle_api_data()
            return

        # 3. Serve Snapshot Images for Review Queue
        elif path.startswith("/snapshots/"):
            fname = os.path.basename(urllib.parse.unquote(path[len("/snapshots/"):]))
            snap_file = os.path.join(SNAPSHOTS_DIR, fname)
            if fname and os.path.isfile(snap_file):
                with open(snap_file, "rb") as f:
                    content = f.read()
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "image/jpeg")
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                self.wfile.write(content)
            else:
                self.send_error(HTTPStatus.NOT_FOUND, "Snapshot not found")
            return

        super().do_GET()

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        try:
            content_length = max(0, int(self.headers.get('Content-Length', 0) or 0))
        except (TypeError, ValueError):
            self.send_error(HTTPStatus.BAD_REQUEST, "Invalid Content-Length")
            return
        body = self.rfile.read(content_length).decode('utf-8', errors='replace') if content_length > 0 else "{}"
        try:
            payload = json.loads(body) if body.strip() else {}
        except Exception:
            self.send_error(HTTPStatus.BAD_REQUEST, "Invalid JSON payload")
            return
        if not isinstance(payload, dict):
            self.send_error(HTTPStatus.BAD_REQUEST, "JSON payload must be an object")
            return

        # SOS Emergency: Trigger
        if path == "/api/sos/trigger":
            conn = get_db()
            c = conn.cursor()
            current_time = time.time()
            raw_detail = payload.get("detail")
            detail = str(raw_detail).strip() if raw_detail is not None and str(raw_detail).strip() else "Emergency button pressed on Portal"
            c.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('sos_active', '1')")
            c.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('sos_detail', ?)", (detail,))
            c.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('sos_timestamp', ?)", (str(current_time),))
            conn.commit()
            conn.close()
            self.send_json({"status": "ok", "sos_active": True})

        # SOS Emergency: Dismiss
        elif path == "/api/sos/dismiss":
            conn = get_db()
            c = conn.cursor()
            c.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('sos_active', '0')")
            c.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('sos_detail', '')")
            conn.commit()
            conn.close()
            self.send_json({"status": "ok", "sos_active": False})

        # Speech Mode: Slow / Normal / Fast
        elif path == "/api/settings/speed":
            mode = str(payload.get("mode") or "normal").strip().lower()
            if mode in ["slow", "normal", "fast"]:
                conn = get_db()
                c = conn.cursor()
                c.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('speech_mode', ?)", (mode,))
                conn.commit()
                conn.close()
                self.send_json({"status": "ok", "speech_mode": mode})
            else:
                self.send_error(HTTPStatus.BAD_REQUEST, "Invalid mode")

        # Ping SENSE Device (Mac audio chime + spoken alert)
        elif path == "/api/ping":
            try:
                if os.path.exists("/System/Library/Sounds/Ping.aiff"):
                    subprocess.Popen(["afplay", "/System/Library/Sounds/Ping.aiff"],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                subprocess.Popen(["say", "Caregiver pinged your device."],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except Exception:
                pass
            conn = get_db()
            c = conn.cursor()
            c.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('last_ping_ts', ?)", (str(time.time()),))
            conn.commit()
            conn.close()
            self.send_json({"status": "ok", "pinged": True})

        # Caregiver Reviews & Names an Unfamiliar Face / Item
        elif path == "/api/review/name":
            item_type = str(payload.get("type") or "person").strip().lower()
            name = str(payload.get("name") or "").strip()
            category = str(payload.get("category") or "bottle").strip()
            review_id = payload.get("review_id")

            if item_type not in ("person", "object"):
                self.send_error(HTTPStatus.BAD_REQUEST, "Invalid item type")
                return
            if not name:
                self.send_error(HTTPStatus.BAD_REQUEST, "Name cannot be empty")
                return

            conn = get_db()
            c = conn.cursor()
            if item_type == "person":
                c.execute("""
                    CREATE TABLE IF NOT EXISTS people_profiles (
                        name TEXT PRIMARY KEY,
                        face_hist BLOB,
                        cloth_hist BLOB,
                        created_at REAL
                    )
                """)
                c.execute("""
                    INSERT INTO people_profiles (name, face_hist, cloth_hist, created_at)
                    VALUES (?, x'', x'', ?)
                    ON CONFLICT(name) DO UPDATE SET created_at = excluded.created_at
                """, (name.capitalize(), time.time()))
            else:
                c.execute("""
                    CREATE TABLE IF NOT EXISTS custom_object_profiles (
                        name TEXT PRIMARY KEY,
                        base_category TEXT,
                        signature BLOB,
                        created_at REAL
                    )
                """)
                c.execute("""
                    INSERT INTO custom_object_profiles (name, base_category, signature, created_at)
                    VALUES (?, ?, x'', ?)
                    ON CONFLICT(name) DO UPDATE SET base_category = excluded.base_category
                """, (name.lower(), category.lower(), time.time()))

            if review_id is not None and _table_exists(c, "pending_reviews"):
                try:
                    c.execute("UPDATE pending_reviews SET status = 'RESOLVED' WHERE id = ?", (int(review_id),))
                except (TypeError, ValueError):
                    pass

            conn.commit()
            conn.close()
            self.send_json({"status": "ok", "saved_name": name})

        else:
            self.send_error(HTTPStatus.NOT_FOUND, "API route not found")

    def handle_api_data(self):
        """Reads real SENSE SQLite tables and sends JSON to the browser."""
        try:
            conn = get_db()
            c = conn.cursor()

            # 1. Environmental Inventory (Objects seen)
            inventory = []
            if _table_exists(c, "environmental_memory"):
                c.execute("""
                    SELECT object_name, last_zone, last_seen, status, dist_feet, world_angle 
                    FROM environmental_memory 
                    ORDER BY last_seen DESC LIMIT 15
                """)
                for r in c.fetchall():
                    inventory.append({
                        "name": (r["object_name"] or "").title(),
                        "zone": r["last_zone"],
                        "last_seen": r["last_seen"],
                        "status": r["status"] or "VISIBLE",
                        "dist_feet": round(r["dist_feet"], 1) if r["dist_feet"] is not None else None,
                        "world_angle": round(r["world_angle"], 1) if r["world_angle"] is not None else 0.0
                    })

            # 2. Known People Profiles
            people = []
            if _table_exists(c, "people_profiles"):
                c.execute("SELECT name, created_at FROM people_profiles")
                people = [{"name": r["name"], "created_at": r["created_at"]} for r in c.fetchall()]

            # 3. Custom Personal Items
            custom_items = []
            if _table_exists(c, "custom_object_profiles"):
                c.execute("SELECT name, base_category, created_at FROM custom_object_profiles")
                custom_items = [{"name": (r["name"] or "").title(), "category": r["base_category"]} for r in c.fetchall()]

            # 4. Settings & SOS State
            settings = {}
            if _table_exists(c, "settings"):
                c.execute("SELECT key, value FROM settings")
                settings = {r["key"]: r["value"] for r in c.fetchall()}

            # 5. Recent Events
            events = []
            if _table_exists(c, "events"):
                c.execute("SELECT ts, name, event, zone, detail FROM events ORDER BY ts DESC LIMIT 5")
                for r in c.fetchall():
                    events.append({
                        "timestamp": r["ts"],
                        "name": r["name"],
                        "event": r["event"],
                        "zone": r["zone"],
                        "detail": r["detail"]
                    })

            # 6. Home Mapping & Rooms
            rooms_list = []
            cur_active_room = None
            max_declared_at = 0
            if _table_exists(c, "rooms"):
                c.execute("SELECT id, name, created_at, last_declared_at FROM rooms ORDER BY name")
                for r in c.fetchall():
                    r_name = (r["name"] or "").title()
                    rooms_list.append({
                        "id": r["id"],
                        "name": r_name,
                        "last_declared_at": r["last_declared_at"]
                    })
                    if r["last_declared_at"] and r["last_declared_at"] > max_declared_at:
                        max_declared_at = r["last_declared_at"]
                        cur_active_room = r_name

            obj_to_room = {}
            if _table_exists(c, "object_rooms") and _table_exists(c, "rooms"):
                c.execute("""
                    SELECT o.object_name, r.name as room_name 
                    FROM object_rooms o
                    JOIN rooms r ON r.id = o.room_id
                """)
                obj_to_room = {(r["object_name"] or "").lower(): (r["room_name"] or "").title() for r in c.fetchall()}

            for item in inventory:
                item["room"] = obj_to_room.get(item["name"].lower(), "Unassigned")

            # 7. Pending Reviews Queue
            pending_reviews = []
            if _table_exists(c, "pending_reviews"):
                c.execute("""
                    SELECT id, type, category, snapshot_path, timestamp, room
                    FROM pending_reviews
                    WHERE status = 'PENDING'
                    ORDER BY timestamp DESC LIMIT 5
                """)
                for r in c.fetchall():
                    snap_name = os.path.basename(r["snapshot_path"]) if r["snapshot_path"] else ""
                    pending_reviews.append({
                        "id": r["id"],
                        "type": r["type"] or "person",
                        "category": r["category"] or "person",
                        "snapshot_url": f"/snapshots/{snap_name}" if snap_name else "",
                        "timestamp": r["timestamp"],
                        "room": r["room"] or "Unknown"
                    })

            conn.close()

            self.send_json({
                "inventory": inventory,
                "people": people,
                "custom_objects": custom_items,
                "events": events,
                "rooms": rooms_list,
                "current_room": cur_active_room or "Unassigned",
                "pending_reviews": pending_reviews,
                "settings": {
                    "speech_mode": settings.get("speech_mode", "normal"),
                    "sos_active": settings.get("sos_active", "0") == "1",
                    "sos_detail": settings.get("sos_detail", ""),
                    "sos_timestamp": float(settings.get("sos_timestamp", "0") or "0"),
                    "last_voice_query": settings.get("last_voice_query", ""),
                    "last_voice_reply": settings.get("last_voice_reply", ""),
                    "last_voice_ts": float(settings.get("last_voice_ts", "0") or "0")
                },
                "server_time": time.time()
            })

        except Exception as e:
            self.send_error(HTTPStatus.INTERNAL_SERVER_ERROR, f"Database error: {e}")

    def send_json(self, data):
        content = json.dumps(data).encode('utf-8')
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

def run_server(port=8000):
    init_portal_tables()
    server_address = ('0.0.0.0', port)
    httpd = http.server.ThreadingHTTPServer(server_address, SensePortalHandler)
    print(f"\n=======================================================")
    print(f"🚀 SENSE 3D Spatial Caregiver Portal running live at:")
    print(f"   ► Local Computer : http://localhost:{port}")
    print(f"   ► Home Wi-Fi / Phone: http://<your-mac-ip>:{port}")
    print(f"=======================================================\n")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down SENSE Portal gracefully...")
        httpd.server_close()

if __name__ == "__main__":
    run_server(8000)