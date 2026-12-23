"""Where SENSE keeps private household files.

Everything lives under one folder, `private_data/` next to the code (or the
folder named by the SENSE_PRIVATE_DIR environment variable). It is ignored by
git, created with owner-only permissions (0700), and files in it are written
owner-read/write only (0600).

    private_data/
        unknown_faces/     one photo per unfamiliar person (guardian review)
        sos_snapshots/     the frame attached to an SOS alert
        live/              the opt-in dashboard preview frame (off by default)
        sos_config.json    guardian alert settings (Telegram/SMS), never in git
"""

import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

UNKNOWN_FACES = "unknown_faces"
SOS_SNAPSHOTS = "sos_snapshots"
LIVE = "live"
HOMEMAP = "homemap"            # the floor plan picture the guardian traces over
SUBDIRS = (UNKNOWN_FACES, SOS_SNAPSHOTS, LIVE, HOMEMAP)

_SAFE_FILE = re.compile(r"^[A-Za-z0-9_.-]{1,120}$")


def private_dir():
    return os.path.abspath(os.environ.get("SENSE_PRIVATE_DIR") or os.path.join(ROOT, "private_data"))


def ensure_private_dir(base=None):
    """Create the private folder tree with owner-only permissions. Returns its path."""
    base = base or private_dir()
    os.makedirs(base, mode=0o700, exist_ok=True)
    _chmod(base, 0o700)
    for sub in SUBDIRS:
        p = os.path.join(base, sub)
        os.makedirs(p, mode=0o700, exist_ok=True)
        _chmod(p, 0o700)
    return base


def subdir(name, base=None):
    if name not in SUBDIRS:
        raise ValueError(f"unknown private folder {name!r}")
    return os.path.join(base or private_dir(), name)


def safe_file(name):
    """True for a bare file name we created (no folders, no '..')."""
    return bool(name) and bool(_SAFE_FILE.match(name)) and name not in (".", "..")


def resolve(sub, name, base=None):
    """Absolute path of a private file, or None if the name is not a plain file
    name inside that folder (stops path tricks such as '../sense_memory.db')."""
    if not safe_file(name):
        return None
    folder = os.path.realpath(subdir(sub, base))
    path = os.path.realpath(os.path.join(folder, name))
    if os.path.normcase(os.path.dirname(path)) != os.path.normcase(folder):
        return None
    return path


def write_private_bytes(path, data):
    """Write a file atomically with 0600 permissions."""
    tmp = path + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
    except Exception:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    os.replace(tmp, path)
    _chmod(path, 0o600)


def write_private_jpeg(path, image, quality=85, max_width=None):
    """Encode an OpenCV image as JPEG and write it privately. Returns True on success."""
    import cv2
    if image is None or getattr(image, "size", 0) == 0:
        return False
    if max_width and image.shape[1] > max_width:
        scale = max_width / image.shape[1]
        image = cv2.resize(image, (max_width, max(1, int(image.shape[0] * scale))),
                           interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", image, [int(cv2.IMWRITE_JPEG_QUALITY), int(quality)])
    if not ok:
        return False
    write_private_bytes(path, buf.tobytes())
    return True


def remove_private(sub, name, base=None):
    """Delete one private file if it exists. Returns True if a file was removed."""
    path = resolve(sub, name, base)
    if path and os.path.isfile(path):
        os.remove(path)
        return True
    return False


def _chmod(path, mode):
    try:
        os.chmod(path, mode)
    except OSError:
        pass
