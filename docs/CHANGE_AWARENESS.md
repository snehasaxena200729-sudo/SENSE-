# Change awareness: "your chair has been moved since this morning"

When SENSE sees one of your things in a different place from where it was
before you looked away, or before SENSE was restarted, it tells you:

> "Careful, the chair has been moved since this morning: it was next to the
> bed, now it is to the left of the table."
>
> "Your bottle has been moved since yesterday evening: it was in the kitchen,
> now it is here in your room."

You can also ask: **"What changed since this morning?"** (moves, and things that
disappeared and were not seen again), "Has anything moved
since yesterday?", "What changed while I was away?" →
"Since this morning, one thing changed: the chair was moved, now to the left of the table."

In Hindi or Hinglish you can ask "**subah se kya badla?**", "कल से क्या बदला?",
"kal raat se kuch hila?", "kya kuch khiska?". In Hindi or Hinglish mode the warning is spoken in Hindi
("सावधान, आज सुबह से कुर्सी अपनी जगह से हटाई गई है: पहले वह बिस्तर के पास थी, अब मेज़ की बाईं ओर है").

## What it adds

SENSE already said "the cup was moved" when it **watched** the cup move
(`events.py`). It could not notice a move that happened while you were away:
turn angles restart at zero every run, so the old and new positions could not
be compared. Change awareness compares things that stay true after a restart:

| Kind of move | Example | Built on |
| --- | --- | --- |
| Onto other furniture | table → bed | `whereabouts/` surface ("on the table"), voted 3 of 5 |
| Away from its landmark | the chair is no longer next to the bed | `whereabouts/` landmark, checked in the **same picture** |
| Into another room | kitchen → your room | `mapping/` room recognition |

## Not crying wolf

A blind user will believe "your chair was moved", so a difference only counts
when a sighted friend would agree (`changes/rules.py`):

* **Only while unwatched.** The old place is from an earlier run, or was last
  confirmed at least 2 minutes ago. Moves SENSE saw happen are left to the
  existing "was moved" event, so nothing is said twice.
* **On the table → nothing under it** is not a move: the table may just be out
  of the picture. Both surfaces must be seen.
* **Away from a landmark** only when that landmark (bed, table, laptop, TV, a
  rarely moving thing) is in the same picture, clearly apart. Out of view says
  nothing. If its colour name came out differently after a restart ("green
  plant" / "gray plant"), the one thing of that kind in the picture is used;
  two of them says nothing. Left ↔ right swaps are ignored: walking round the table swaps them too.
* **Which one?** If another thing of the same kind is in the picture ("the
  chair" could be either chair), nothing is said. Your own taught items
  ("my bottle") are recognised by their look, so they are exempt.
* **Another room** is only believed for things there is usually one of (phone,
  laptop, remote, bag, mouse) and your own items; only across a restart or
  after 30 minutes (within a run you most likely carried it yourself); and only
  once the room you are in has been the same for 8 seconds (a guess right
  after a start can be wrong for a moment). The chair in the kitchen and
  the chair in the bedroom are two chairs, so furniture is only ever compared
  within one room.
* Each thing is announced at most once every 10 minutes.
* A moved chair (or table, couch, bench, suitcase, bicycle, plant, bed) is an
  obstacle in a new place, so it gets "Careful," and safety priority: it is
  said even in quiet mode. Other moves are said in normal mode, like your
  items' other news.
* After a restart the first look often sees too little (furniture is detected
  a moment later). The place from before is kept for up to a minute and each
  new look is compared with it, until one confirms or contradicts it.

**Your own items after a restart.** On purpose, SENSE does not call a phone
"your phone" after a restart until you teach it again (personal/: it could be
someone else's). It is "a phone that looks like yours". So for a taught item
SENSE compares the look-alike's place with YOUR phone's place from before, and
says only what it knows:

> "This morning, your phone was next to the green plant. A phone that looks
> like yours is now on the table, on your right. If it is yours, say: this is my phone."

This needs exactly one taught item it looks like, and that item not in view.
It is not logged as a move (it may be another phone), so "what changed?" does
not list it. While SENSE keeps running (look away 2+ minutes, come back), your
taught items are recognised and reported as moved like everything else.

Chairs now get a whereabouts anchor too ("where is the chair?" → "next to the
bed"), but never a surface: a chair is not *on* the table.

## Where it is stored

Nothing new to set up. A change is written to the existing `events` table as a
`MOVED` event, with `zone` = the new place and `detail` = "from" the old place.
So "what changed?", "where was my phone before?" and the dashboard's activity
list ("Chair moved (to the left of the table, from next to the bed)") show it
with no extra code. `item_anchors` gains a `room_id` column (added if missing;
nothing is reset).

## Files

```
changes/config.py     thresholds (min gap 120 s, repeat 600 s, room categories)
changes/timewords.py  "since this morning", "in the last 20 minutes"; parses "since yesterday"
changes/rules.py      when a difference counts (pure functions)
changes/watch.py      ChangeWatch: logs the change and says it
whereabouts/tracker.py  calls ChangeWatch.on_anchor when it confirms a new place
sense_master.py       creates the watch; calls on_room before writing an item's room
multilingual_tts.py   the Hindi / Hinglish sentence
```

## Tests

```
python -m pytest changes/tests        # 42 tests: time words, rules, two-run end-to-end, Hindi
python tools/change_awareness_e2e.py  # the REAL sense_master.py loop, quit and restart, 5 scenarios
```

`change_awareness_e2e.py` needs no camera or photos: synthetic clips with
coloured boxes, and `tools/fake_yolo.py` standing in for YOLO. Everything after
detection is SENSE's own code. It found two bugs the unit tests missed: after a
restart the first look (before the bed was detected) erased the old place, and
moving the phone along the same table was taken as "same table, nothing
moved". Both are fixed: the place from before is kept as a **baseline** for up
to a minute and every new look is compared with it, and "same surface" only
counts when the landmark check found no move.

## Mac test (5 minutes)

The MacBook is the camera, so it can't be the landmark: use a potted plant, a
TV or a chair, something that rarely moves.

1. Phone on the table with a potted plant beside it (a hand's width apart or
   less). Run `python sense_master.py`, hold the camera still on them for 3 s.
   The terminal shows a line like `📍 phone: on the table, to the left of the green plant`.
2. Quit (q). Move the phone well away from the plant (plant still in the
   picture), or onto the bed. Start SENSE again and point at it for 3 s.
   → "The phone was moved in the last 2 minutes: it was next to the green plant, now it is ..."
   and a `🔄 CHANGED:` line in the terminal.
3. Ask **"What changed today?"** → "Today, one thing changed: the phone was moved, ..."
4. Quit, change nothing, start again: nothing is said about the phone (it is where it was last time).
5. A chair: stand it next to the bed, show it for 3 s, quit, move it away from
   the bed (bed still in view), start again → "Careful, the chair has been moved ...".
