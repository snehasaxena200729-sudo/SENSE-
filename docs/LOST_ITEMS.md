# "Where did I leave my keys?" (lostfound/)

SENSE already remembered **when** it last saw each item, **where in the room**
("on the table, to the left of the laptop", see `docs/WHEREABOUTS.md`) and
**which room** it was in (`mapping/objects.py`). Now it also **walks you back
to it** over the home's floor plan, then finds it with the camera.

## Try it

1. Put your phone on the kitchen slab, with the camera looking at it for a few
   seconds. SENSE must know it is in the kitchen: you taught the kitchen by
   sight (`docs/HOME_MAP.md`), said "this room is the kitchen", or SENSE walked
   you there.
2. Go to another room. Ask **"Where did I leave my phone?"**
   > "In the kitchen, your phone was on the table, 2 hours ago. ... You are
   > currently in your room. Say take me there, and I'll walk you to it."
3. Say **"Take me there"** (or "yes" within 45 seconds, "wahan le chalo").
   > "Your phone was in the kitchen, on the table, 2 hours ago. I'll take you to
   > the kitchen slab. Okay, the kitchen slab. You seem to be in your room.
   > Where in it? Say the door or your bed."
4. The usual floor-plan directions follow (`docs/HOME_NAVIGATION.md`): "Stand in
   the doorway... Walk straight about 3 steps...". "Next", "repeat", "how many
   steps left" and "stop" work as always.
5. On **"You have arrived at the kitchen slab."** SENSE starts **"find my phone"**
   by itself: "a little to your left... your phone should be within reach".

You can skip step 2: **"Take me to my phone"**, "guide me to where I left my
keys", "lead me back to my bottle", "mere phone tak le chalo", "मेरी चाबी के पास ले चलो".
**"Find my phone"** also walks you there first when SENSE knows you are in a
different room; when it doesn't know which room you are in, it searches with
the camera as before and adds "Say take me there".

## Where it walks you

The room is the one the item was **last** seen in. Inside that room it walks you
to the one place on the plan that fits what the item was on or next to:

| Seen | Walks to |
| --- | --- |
| on the bed, in your room | your bed |
| on the bed, in your parents' room | your parents' bed |
| on the table, in your room | your study table |
| on the table (counter), in the kitchen | the kitchen slab |
| next to the fridge / sink, in the kitchen | the kitchen fridge / kitchen sink |
| on the sofa, in your parents' room | your parents' sofa |
| on a table or sofa in the hall | the hall (three tables, two sofas: it never guesses which) |
| anything else | the middle of that room |

Doors, the main gate and the mandir are never a goal for a lost item.

## When it does not walk (honest by design)

* **It's in view now**: the camera guidance runs, as before.
* **Same room** and SENSE has a direction from this run ("turn 60 degrees left"):
  the camera guidance is better. After a restart (no direction) it can walk you
  to the place inside the room ("your bed").
* **The room is not certain.** A room tag counts only if it was made around the
  last sighting (within a minute). If the phone was seen later somewhere SENSE
  couldn't name, the old room is not used, and "where is my phone?" no longer
  says "in the kitchen" from that old tag (this fixes an old wording bug too).
* **No record**: "I have no record of ..." as before.
* People are never walked to (they move), nor furniture (it is on the plan:
  "take me to my bed").
* It says when the memory is weak: "It disappeared while I was watching, so it
  may have been moved." or, after 12 hours, "That was a while ago."

On arrival SENSE notes that you are now in that room, so things it sees next
are tagged with the right room.

## Limits

* **Keys and wallets** are only seen with the household model (`household.py`).
  With the standard YOLO model use a phone, remote, bottle, cup, book, laptop,
  bag or an item you taught.
* The room must be known when the item is seen (taught by sight, or named in the
  last 30 minutes).
* Not tested in the real house yet. The walk is the same one `stress_navigation.py`
  checks; the first real tries will show which step counts to adjust.

## Files

* `lostfound/phrases.py`: which sentences are "take me to my X" / "take me there" / "yes"
* `lostfound/places.py`: room + "on the bed" -> the plan place to walk to
* `lostfound/guide.py`: `LostFound` (offer, handle, poll). No thread, no camera, no new table.
* `mapping/navigate.py`: one addition, `Navigator.arrived` (the goal the last walk reached)
* `sense_master.py`: the voice hook (after the room commands, before "find"), the
  offer in the "where is" answer, "find my X" in another room, and the hand-over
  to the camera on arrival.

## Tests

    python -m pytest lostfound                     # 29 tests (incl. sense_master's helpers on a real database)
    python tools/stress_lostfound.py               # 10,000 cases

The stress test records sightings in the real SQLite tables, asks in English,
Hinglish or Hindi, and has a simulated person walk the directions with a noisy,
drifting camera heading. It checks they end on the goal, in the room where the
item was last seen, that the camera search starts on arrival, and that SENSE
leaves every other command alone. 10,000 cases on 5 seeds: 0 failures.
