"""Guardian alert settings.

Sources, highest priority first:
1. Environment variables
       SENSE_TELEGRAM_BOT_TOKEN, SENSE_TELEGRAM_CHAT_ID
       SENSE_TWILIO_ACCOUNT_SID, SENSE_TWILIO_AUTH_TOKEN, SENSE_TWILIO_FROM, SENSE_TWILIO_TO
2. private_data/sos_config.json (owner-only file, ignored by git), which the
   dashboard's Settings page writes.

Secrets are never sent back to the browser: masked() reports only whether a
value is set and the last digits of the chat id / phone number.
"""

import json
import os

from guardian import paths

FILE = "sos_config.json"

FIELDS = {
    "telegram_bot_token": "SENSE_TELEGRAM_BOT_TOKEN",
    "telegram_chat_id": "SENSE_TELEGRAM_CHAT_ID",
    "twilio_account_sid": "SENSE_TWILIO_ACCOUNT_SID",
    "twilio_auth_token": "SENSE_TWILIO_AUTH_TOKEN",
    "twilio_from": "SENSE_TWILIO_FROM",
    "twilio_to": "SENSE_TWILIO_TO",
}
SECRET = {"telegram_bot_token", "twilio_auth_token"}


def _path(base=None):
    return os.path.join(base or paths.private_dir(), FILE)


def load_file(base=None):
    try:
        with open(_path(base), encoding="utf-8") as f:
            data = json.load(f)
        return {k: str(v) for k, v in data.items() if k in FIELDS and v}
    except (OSError, ValueError):
        return {}


def load(base=None, env=None):
    env = os.environ if env is None else env
    cfg = load_file(base)
    for key, var in FIELDS.items():
        if env.get(var):
            cfg[key] = env[var].strip()
    return cfg


def from_env(env=None):
    env = os.environ if env is None else env
    return {k for k, var in FIELDS.items() if env.get(var)}


def save(updates, base=None):
    """Merge `updates` into the private file. Empty string removes a value."""
    paths.ensure_private_dir(base)
    cfg = load_file(base)
    for k, v in updates.items():
        if k not in FIELDS:
            continue
        v = str(v or "").strip()
        if v:
            cfg[k] = v
        else:
            cfg.pop(k, None)
    paths.write_private_bytes(_path(base), json.dumps(cfg, indent=2).encode("utf-8"))
    return cfg


def telegram_ready(cfg):
    return bool(cfg.get("telegram_bot_token") and cfg.get("telegram_chat_id"))


def sms_ready(cfg):
    return all(cfg.get(k) for k in ("twilio_account_sid", "twilio_auth_token", "twilio_from", "twilio_to"))


def any_ready(cfg):
    return telegram_ready(cfg) or sms_ready(cfg)


def _tail(v, n=4):
    v = str(v or "")
    return ("…" + v[-n:]) if len(v) > n else ("set" if v else "")


def masked(cfg, env_keys=()):
    return {
        "telegram": {"ready": telegram_ready(cfg), "token_set": bool(cfg.get("telegram_bot_token")),
                     "chat_id": _tail(cfg.get("telegram_chat_id")),
                     "from_environment": bool({"telegram_bot_token", "telegram_chat_id"} & set(env_keys))},
        "sms": {"ready": sms_ready(cfg), "account_set": bool(cfg.get("twilio_account_sid")),
                "token_set": bool(cfg.get("twilio_auth_token")), "from": _tail(cfg.get("twilio_from")),
                "to": _tail(cfg.get("twilio_to")),
                "from_environment": bool({"twilio_account_sid", "twilio_auth_token"} & set(env_keys))},
        "any_ready": any_ready(cfg),
    }
