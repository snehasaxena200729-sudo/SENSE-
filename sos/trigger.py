"""Start an SOS: record it, keep one snapshot, start the sending process.

Used by the main loop (voice "help me") and the dashboard (SOS button).
Returns quickly: sending happens in `python -m sos.dispatch`, a separate
process (no thread is added to SENSE).
"""

import os
import shutil
import subprocess
import sys
import time

import platform_audio
from guardian import paths
from sos import config, store

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def spawn_dispatch(db_path, alert_id, private_base=None):
    cmd = [sys.executable, "-m", "sos.dispatch", "--db", os.path.abspath(db_path), "--alert", str(int(alert_id))]
    if private_base:
        cmd += ["--private-dir", private_base]
    return subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            stdin=subprocess.DEVNULL, **platform_audio.detached_popen_kwargs())


def trigger(conn, db_path, source, detail, room=None, frame=None, snapshot_from=None, private_base=None,
            now=None, spawn=spawn_dispatch):
    """Returns {'alert': row, 'new': bool, 'configured': bool, 'sending': bool}.

    frame: an OpenCV image to attach (main loop), or snapshot_from: an existing
    private JPEG to copy (dashboard: the latest live-view frame, if fresh).
    A repeated trigger within store.DEDUP_S joins the active alert: nothing is
    sent twice, but a FAILED or unconfigured delivery is tried again.
    """
    now = time.time() if now is None else now
    store.migrate(conn)
    alert, is_new = store.create(conn, source, detail, room, now)
    if is_new:
        fname = f"sos_{alert['id']}.jpg"
        dest = os.path.join(paths.subdir(paths.SOS_SNAPSHOTS, private_base), fname)
        try:
            paths.ensure_private_dir(private_base)
            saved = False
            if frame is not None:
                saved = paths.write_private_jpeg(dest, frame, quality=85, max_width=1280)
            elif snapshot_from and os.path.isfile(snapshot_from):
                shutil.copyfile(snapshot_from, dest)
                paths._chmod(dest, 0o600)
                saved = True
            if saved:
                store.set_snapshot(conn, alert["id"], fname)
        except Exception as e:  # noqa: BLE001  (an alert without a photo is still an alert)
            print(f"🚨 SOS snapshot not saved: {e}")
    configured = config.any_ready(config.load(private_base))
    sending = False
    current = store.get(conn, alert["id"])
    if current["delivery_status"] in (store.PENDING, store.FAILED, store.NOT_CONFIGURED) and configured:
        try:
            spawn(db_path, alert["id"], private_base)
            sending = True
        except Exception as e:  # noqa: BLE001
            store.finish_delivery(conn, alert["id"], store.FAILED, {"error": f"could not start sender: {e}"})
    elif current["delivery_status"] == store.PENDING and not configured:
        store.finish_delivery(conn, alert["id"], store.NOT_CONFIGURED,
                              {"error": "No guardian contact is set up (Telegram or SMS)."})
    return {"alert": store.get(conn, alert["id"]), "new": is_new, "configured": configured, "sending": sending}


def spoken_reply(result):
    """What SENSE says right after the user asks for help (honest about delivery)."""
    if not result["new"]:
        if result["alert"]["delivery_status"] in (store.SENT, store.PARTIAL):
            return "Your emergency alert is already active, and your guardian has been told."
        if result["sending"]:
            return "Your emergency alert is already active. I'm trying to reach your guardian again."
    if result["sending"]:
        return "Emergency alert triggered. Sending an alert to your guardian now."
    return ("Emergency alert triggered, but no guardian contact is set up yet, so I could not send a message. "
            "The alert is showing on the dashboard. If you can, call someone for help.")


def delivery_reply(status):
    """What SENSE says when the sending process has finished."""
    if status in (store.SENT, store.PARTIAL):
        return "Your guardian has been alerted."
    if status == store.FAILED:
        return ("I could not send the emergency message. Check the internet connection. "
                "If you can, call someone for help.")
    return None
