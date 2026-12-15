"""guardian/ - what the guardian (caregiver) dashboard and the main loop share.

* paths          where private household files live (never in git)
* store          the additive SQLite tables for unknown people and person details
* unknown_tracker main-loop side: one record per unfamiliar person, one photo each
* identify       dashboard side: identify, edit, delete and merge people
* sync           main-loop side: notice dashboard changes without new threads
* live_status    main-loop side: a small status heartbeat (and an opt-in preview frame)

Nothing here talks to the internet. Face embeddings come from the existing
face_id.py (OpenCV YuNet + SFace, offline); this package only stores and
compares them.
"""
