"""Guard: household data must never be tracked by git.

sense_memory.db (faces, people, rooms, history), photos of family members and
visitors, SOS snapshots and voice recordings stay on the user's computer. This
test fails if any of them is staged or committed, so `git add .` mistakes are
caught by `python -m unittest discover -s tests` and tools/run_checks.py.
"""

import os
import subprocess
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PRIVATE_SUFFIXES = (".db", ".sqlite", ".sqlite3", ".db-wal", ".db-shm", ".db-journal",
                    ".bak", ".wav", ".jpg", ".jpeg", ".png", ".heic")
PRIVATE_DIRS = ("private_data/", "portal/snapshots/", "portal/live/", "backups/", "tests/audio/")
PRIVATE_NAMES = ("sos_config.json", ".env")
# Files that look private by extension but are app resources. Add to this list
# only after checking the file holds nothing about a real household.
ALLOWED = {
    # Dashboard screenshots for the public showcase page (site/). They were taken
    # with the fake household from mapping/tests/fixture_db.py: placeholder
    # avatars, made-up names, no camera frames.
    "site/img/desktop_overview.png",
    "site/img/desktop_live.png",
    "site/img/desktop_people.png",
    "site/img/desktop_memory.png",
    "site/img/desktop_sos.png",
    "site/img/mobile_overview.png",
    # The dashboard's own mouse pointer (a drawn arrow).
    "portal/static/img/cursor-arrow.png",
    "portal/static/img/cursor-arrow@2x.png",
    "portal/static/img/cursor-press.png",
    "portal/static/img/cursor-press@2x.png",
}


def tracked_files():
    out = subprocess.run(["git", "ls-files", "--cached"], cwd=ROOT, capture_output=True,
                         text=True, check=True).stdout
    return [line for line in out.splitlines() if line]


@unittest.skipUnless(os.path.isdir(os.path.join(ROOT, ".git")), "not a git checkout")
class PrivateDataNotTracked(unittest.TestCase):
    def test_no_household_data_in_git(self):
        bad = []
        for f in tracked_files():
            low = f.lower()
            if f in ALLOWED:
                continue
            if (low.endswith(PRIVATE_SUFFIXES) or low.startswith(PRIVATE_DIRS)
                    or os.path.basename(low) in PRIVATE_NAMES):
                bad.append(f)
        self.assertEqual(bad, [], "Private household data is tracked by git. Run: "
                         "git rm --cached " + " ".join(bad))

    def test_gitignore_covers_runtime_data(self):
        probes = ["sense_memory.db", "sense_memory.db-wal", "private_data/unknown_faces/u1.jpg",
                  "portal/snapshots/person_1.jpg", "private_data/sos_snapshots/sos_1.jpg",
                  "sos_config.json", "backups/sense_memory_2026.db"]
        out = subprocess.run(["git", "check-ignore", "--no-index", *probes], cwd=ROOT,
                             capture_output=True, text=True).stdout.split()
        self.assertEqual(sorted(out), sorted(probes))


if __name__ == "__main__":
    unittest.main()
