"""Send one SOS alert (runs as its own short-lived process).

    python -m sos.dispatch --db sense_memory.db --alert 12

Started by sos.trigger with subprocess.Popen, so the camera loop never waits
for the network. Tries every configured provider up to ATTEMPTS times with a
short back-off, then records the result in sos_alerts (SENT, PARTIAL,
FAILED or NOT_CONFIGURED) and in the 'sos_delivery' setting, which the main
loop and the dashboard watch.
"""

import argparse
import os
import sqlite3
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from guardian import paths  # noqa: E402
from sos import config, message, providers, store  # noqa: E402

ATTEMPTS = 3
BACKOFF_S = (0.0, 3.0, 8.0)


def api_bases_from_env():
    out = {}
    if os.environ.get("SENSE_TELEGRAM_API_BASE"):
        out["telegram"] = os.environ["SENSE_TELEGRAM_API_BASE"]
    if os.environ.get("SENSE_TWILIO_API_BASE"):
        out["sms"] = os.environ["SENSE_TWILIO_API_BASE"]
    return out


def deliver(conn, alert_id, private_base=None, cfg=None, sleep=time.sleep, api_bases=None, user_name=None):
    """Send the alert. Returns the final delivery status."""
    store.migrate(conn)
    if not store.claim_for_sending(conn, alert_id):
        return None                                  # already sent, or another sender is on it
    alert = store.get(conn, alert_id)
    cfg = config.load(private_base) if cfg is None else cfg
    provs = providers.from_config(cfg, api_bases if api_bases is not None else api_bases_from_env())
    if not provs:
        store.finish_delivery(conn, alert_id, store.NOT_CONFIGURED,
                              {"error": "No guardian contact is set up (Telegram or SMS)."})
        return store.NOT_CONFIGURED
    text = message.build_text(alert, user_name=user_name)
    photo = paths.resolve(paths.SOS_SNAPSHOTS, alert["snapshot_file"], private_base) if alert["snapshot_file"] else None
    results = {}
    for prov in provs:
        ok, msg = False, ""
        for i in range(ATTEMPTS):
            if BACKOFF_S[i]:
                sleep(BACKOFF_S[i])
            ok, msg = prov.send(text, photo)
            if ok:
                break
        results[prov.name] = {"ok": ok, "message": msg, "attempts": i + 1}
    n_ok = sum(1 for r in results.values() if r["ok"])
    status = store.SENT if n_ok == len(results) else store.PARTIAL if n_ok else store.FAILED
    store.finish_delivery(conn, alert_id, status, results)
    return status


def main(argv=None):
    ap = argparse.ArgumentParser(description="Send one SENSE SOS alert")
    ap.add_argument("--db", required=True)
    ap.add_argument("--alert", type=int, required=True)
    ap.add_argument("--private-dir", default=None)
    args = ap.parse_args(argv)
    conn = sqlite3.connect(args.db, timeout=10.0)
    try:
        status = deliver(conn, args.alert, args.private_dir)
    except Exception as e:  # noqa: BLE001  (record the failure; never leave it "SENDING")
        try:
            store.finish_delivery(conn, args.alert, store.FAILED, {"error": f"sender crashed: {type(e).__name__}"})
        except Exception:  # noqa: BLE001
            pass
        status = store.FAILED
    finally:
        conn.close()
    print(f"SOS alert {args.alert}: {status}")
    return 0 if status in (store.SENT, store.PARTIAL, None) else 1


if __name__ == "__main__":
    sys.exit(main())
