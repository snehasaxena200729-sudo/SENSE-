"""The words of an SOS alert."""

import time


def build_text(alert, user_name=None):
    t = time.localtime(alert["created_at"])
    when = time.strftime("%I:%M %p", t).lstrip("0") + time.strftime(", %d %b %Y", t)
    who = f"{user_name} has" if user_name else "The SENSE user has"
    source = {"voice": "by voice", "dashboard": "from the dashboard"}.get(alert.get("source") or "", "")
    lines = [
        "🚨 SENSE EMERGENCY ALERT",
        f"An SOS has been triggered{(' ' + source) if source else ''}.",
        f"Room: {alert.get('room') or 'Unknown'}",
        f"Time: {when}",
        "Status: Emergency assistance required.",
    ]
    if alert.get("detail"):
        lines.append(f"Details: {alert['detail'][:200]}")
    lines.append(f"{who} asked for help. Please check on them immediately.")
    return "\n".join(lines)
