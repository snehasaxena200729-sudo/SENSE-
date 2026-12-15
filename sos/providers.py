"""Ways to reach the guardian. Plain HTTPS with the standard library: no new
packages. Each provider's send() returns (ok, message); messages never contain
tokens (URLs with the bot token are not logged or stored)."""

import base64
import json
import os
import ssl
import urllib.error
import urllib.parse
import urllib.request
import uuid

TIMEOUT_S = 10


class Provider:
    name = "provider"

    def send(self, text, photo_path=None):
        raise NotImplementedError


def _post(url, data, headers, timeout):
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    ctx = ssl.create_default_context() if url.startswith("https://") else None
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def _multipart(fields, file_field=None, file_path=None):
    boundary = uuid.uuid4().hex
    out = []
    for k, v in fields.items():
        out += [f"--{boundary}".encode(), f'Content-Disposition: form-data; name="{k}"'.encode(), b"",
                str(v).encode("utf-8")]
    if file_field and file_path:
        with open(file_path, "rb") as f:
            blob = f.read()
        out += [f"--{boundary}".encode(),
                f'Content-Disposition: form-data; name="{file_field}"; filename="snapshot.jpg"'.encode(),
                b"Content-Type: image/jpeg", b"", blob]
    out += [f"--{boundary}--".encode(), b""]
    return b"\r\n".join(out), f"multipart/form-data; boundary={boundary}"


class TelegramProvider(Provider):
    """Telegram Bot API: sendPhoto with the alert as caption, or sendMessage."""
    name = "telegram"

    def __init__(self, token, chat_id, api_base="https://api.telegram.org", timeout=TIMEOUT_S):
        self.token, self.chat_id, self.api_base, self.timeout = token, str(chat_id), api_base.rstrip("/"), timeout

    def _call(self, method, body, ctype):
        url = f"{self.api_base}/bot{self.token}/{method}"
        try:
            status, raw = _post(url, body, {"Content-Type": ctype}, self.timeout)
        except (urllib.error.URLError, OSError, ssl.SSLError) as e:
            reason = getattr(e, "reason", e)
            return False, f"no connection ({type(reason).__name__})"
        try:
            data = json.loads(raw.decode("utf-8") or "{}")
        except ValueError:
            data = {}
        if status == 200 and data.get("ok"):
            return True, "delivered"
        desc = str(data.get("description") or f"HTTP {status}")[:160]
        return False, desc.replace(self.token, "***")

    def send(self, text, photo_path=None):
        if photo_path and os.path.isfile(photo_path):
            body, ctype = _multipart({"chat_id": self.chat_id, "caption": text[:1024]}, "photo", photo_path)
            ok, msg = self._call("sendPhoto", body, ctype)
            if ok:
                return True, "delivered with snapshot"
            # The photo failed (too big, bad file...): the words matter most
            ok2, msg2 = self._call("sendMessage", urllib.parse.urlencode(
                {"chat_id": self.chat_id, "text": text}).encode(), "application/x-www-form-urlencoded")
            return ok2, ("delivered without snapshot (" + msg + ")") if ok2 else msg2
        return self._call("sendMessage", urllib.parse.urlencode({"chat_id": self.chat_id, "text": text}).encode(),
                          "application/x-www-form-urlencoded")


class TwilioSMSProvider(Provider):
    """SMS through Twilio's REST API (text only: SMS carries no photo)."""
    name = "sms"

    def __init__(self, account_sid, auth_token, from_number, to_number,
                 api_base="https://api.twilio.com", timeout=TIMEOUT_S):
        self.sid, self.token = account_sid, auth_token
        self.from_number, self.to_number = from_number, to_number
        self.api_base, self.timeout = api_base.rstrip("/"), timeout

    def send(self, text, photo_path=None):
        url = f"{self.api_base}/2010-04-01/Accounts/{urllib.parse.quote(self.sid)}/Messages.json"
        auth = base64.b64encode(f"{self.sid}:{self.token}".encode()).decode()
        body = urllib.parse.urlencode({"From": self.from_number, "To": self.to_number, "Body": text[:1500]}).encode()
        try:
            status, raw = _post(url, body, {"Content-Type": "application/x-www-form-urlencoded",
                                            "Authorization": f"Basic {auth}"}, self.timeout)
        except (urllib.error.URLError, OSError, ssl.SSLError) as e:
            return False, f"no connection ({type(getattr(e, 'reason', e)).__name__})"
        if 200 <= status < 300:
            return True, "delivered"
        try:
            msg = json.loads(raw.decode("utf-8")).get("message") or f"HTTP {status}"
        except ValueError:
            msg = f"HTTP {status}"
        return False, str(msg)[:160].replace(self.token, "***")


def from_config(cfg, api_bases=None):
    """Providers that have complete settings, Telegram first."""
    api_bases = api_bases or {}
    out = []
    if cfg.get("telegram_bot_token") and cfg.get("telegram_chat_id"):
        out.append(TelegramProvider(cfg["telegram_bot_token"], cfg["telegram_chat_id"],
                                    api_base=api_bases.get("telegram", "https://api.telegram.org")))
    if all(cfg.get(k) for k in ("twilio_account_sid", "twilio_auth_token", "twilio_from", "twilio_to")):
        out.append(TwilioSMSProvider(cfg["twilio_account_sid"], cfg["twilio_auth_token"], cfg["twilio_from"],
                                     cfg["twilio_to"], api_base=api_bases.get("sms", "https://api.twilio.com")))
    return out
