# Home directions: "Take me to the kitchen"

SENSE now knows the floor plan of the house, from Sneha's hand-drawn sketch. It
can walk you from one place to another with spoken, step-by-step directions. It
runs fully offline and adds no thread and no camera access.

## Try it

1. Say **"Take me to the kitchen."**
   - If SENSE knows which room you are in (you taught the room by sight, or said
     "this room is my room"), it asks **"You seem to be in your room. Where in it?"**
     Say "the door", or a place in that room such as "on the bed". "Bed" then
     means the bed in that room.
   - Otherwise it asks **"Where are you now?"**. Answer with a place, for
     example "at the main gate", "near the mandir", "in my room", or a whole
     sentence like "I'm in my room on the bed". A word that fits more than one
     place ("bed", "sofa", "room", "cupboard") gets a short question back:
     "Which bed: your bed or your parents' bed?". If you name the room too
     ("on the sofa in my parents' room"), it doesn't need to ask.
   - Every room and every place on the plan works as a starting point, for
     every destination (checked by the tests).
   - You can also say both at once: "take me to the stove from the main gate".
2. SENSE tells you where to stand, for example "Stand with your back to the main
   gate. Then say ready." Get into place, then say **"ready"**.
   It waits for this because it can only track your turns from the moment you
   stand where it said.
3. Then you get one straight stretch at a time:
   > "Okay. Walk straight about 4 steps, to the pillar. Then turn about 45 degrees to your right."

   Count your steps. When you turn, the camera notices it and SENSE gives the
   next stretch by itself:
   > "Good. Now walk about 7 steps, through the kitchen door. Then turn about 45 degrees to your right."
4. Say **"I'm here"** at the end. If the destination is a room SENSE has learned
   by sight, it also confirms it on its own: "Yes, this looks like the kitchen."

| Say while walking | What happens |
| --- | --- |
| "next", "okay", "done", "ready", "I'm here" (also "aage", "haan") | Next stretch. Use it when you turned but SENSE didn't notice |
| "repeat", "say that again" (also "dobara bolo") | Says the current stretch again |
| "how many steps left" | "About 7 steps left to the kitchen." |
| "stop", "cancel" (also "ruko", "bas") | Ends the directions |
| Anything else ("what is in front of me", "where is my phone", "help") | Works as usual. The directions keep going |

If you turn the wrong way, SENSE says **"Other way. Turn right."** once. If
there is no progress for 5 minutes, the directions end quietly.

### Where you can go

- **Rooms:** the hall, the kitchen, my room (also "Sneha's room"), parents' room
  (also "mummy papa room", "mom's room").
- **Hall:** main gate (main door), pillar, mandir, hall sofa, TV cabinet, corner
  table, balcony door, wooden table, computer table, and the three room doors.
- **Kitchen:** kitchen cupboard, kitchen fridge, stove (gas), kitchen slab, kitchen sink.
- **My room:** my washroom, my study table, my bed, dressing table, mother's
  cupboard, clothes cupboard (wardrobe).
- **Parents' room:** parents' bed, parents' study table, parents' sofa, parents' washroom.

"Bedroom", "washroom" and "study table" exist twice, so SENSE asks which one
("yours or your parents'?").

**Words that stay with "find".** "Take me to the door", "the bed", "the chair",
"the table", "the fridge", "the sink" or "the sofa" still go to the existing
find command, which guides you with the camera as before. Say which one to get
the floor-plan route: "the kitchen sink", "my bed", "the hall sofa", "the
kitchen fridge". If you named something yourself (say a bottle called
"mandir"), your name wins.

**Hindi and Hinglish.** "Kitchen le chalo", "मुझे मंदिर ले चलो", "मेरे कमरे में
ले चलो", "मम्मी पापा के कमरे में ले चलो", "main gate par hoon" (as the answer
to "where are you?"). The directions themselves are spoken in English for now,
in the English voice, because the Hindi voice only speaks sentences it can
translate completely.

## The plan file

`mapping/home_plan.json` is a list of straight walks, in your own steps, with
directions as on the sketch held with the hall on the left: **up** = towards the
TV cabinet, **down** = towards the main gate, **right** = towards the bedrooms
and kitchen, **left** = towards the balcony. Half-way directions work too:
**up-right**, **down-right**, **down-left**, **up-left** (45 degrees). For
example, the walk from the pillar to the kitchen door, measured by Sneha:

    ["hall_pillar", "up-right", 7, "kitchen_door"]

    ["gate", "up", 4, "hall_pillar"]

Every walk works in both directions. Places name the spot where you stand and
which side the thing is on.

**If a walk feels too long or too short, change that one number.** Then check the plan:

    python -m mapping.floorplan check

It lists every room-to-room route. A broken plan (typo, unknown direction, a
spot that can't be reached) is refused, and SENSE runs with the old room
commands. To use a different file: `SENSE_HOME_PLAN=/path/plan.json`.

### What was read from the sketch, and what was guessed

| Distance | Source |
| --- | --- |
| Main gate to kitchen door: 11 steps (4 to the pillar, then 7 half right) | Sneha ("approx 11 12 steps"; "from the pillar kitchen is 45 degree right and then 7 8 steps") |
| Kitchen: door to cupboard 1, cupboard 4 long, door to sink 9, 3 wide | Sketch labels |
| My room: door to mother's cupboard 10 | Sketch label |
| Parents' room: door to study table 6, then to washroom door 6 | Sketch labels |
| Hall 10 wide, 15 long; pillar 4 steps from the main gate | Sketch labels |
| Hall paths: 3 steps from each room door to the middle of the hall; the room doors 2 steps apart (my room, kitchen) and 4 steps (kitchen, parents' room) | **Estimated** from the drawing. Please count them |
| Inside my room: washroom door 3 steps in and 3 to the left; bed and dressing table 6 steps in | **Estimated** from the drawing |

Real north is stored too (about 35 degrees right of "up" on the sketch). It isn't
used yet: the Mac has no compass, so SENSE says left and right.

## Limits (honest)

- **Steps are yours to count.** The Mac has no step counter. A stretch ends
  when you turn or say "next".
- **Turns come from the camera.** SENSE's heading comes from how the picture
  moves, and it often reads a real turn as smaller than it was. So a turn counts
  once the camera sees at least half of it (and at least 25 degrees) the right
  way, held for 0.4 seconds. A small glance to the side doesn't count. The
  heading also drifts while you walk, so while you walk straight between turns
  SENSE quietly re-measures from where you really face (only drift away from
  the next turn, never part of it). In the dark, or with the camera covered, it
  can miss a turn: say "next".
- **Whisper sometimes writes "ready" in Hindi letters** ("रेडी"), mostly when
  Hindi mode is on. That is understood too. If everything you say comes out in
  Hindi letters, say "English mode".
- **Knowing you're in the kitchen by sight needs teaching first.** Stand in the
  middle of the kitchen, say "this room is the kitchen", and turn slowly once
  (see `docs/HOME_MAP.md`). Do the same for each room. Without that, say "I'm here".
- **Not tested in the real house yet.** Everything below runs on a simulated
  walker. The first real walks will show which step counts to adjust.
- Hazard warnings come first, as always. Direction cues wait until SENSE is not
  speaking or listening.

## Tests

    python -m unittest mapping.tests.test_navigation     # 34 tests
    python tools/stress_navigation.py                     # 10,000 cases

The stress test has a simulated person who does **only what the spoken words
say**: stands where told, turns, counts steps. The heading SENSE sees is their
real turning plus noise, drift and glances to the side. They sometimes say
"next", "repeat" or "how many steps left" instead of waiting. It checks that
they end exactly on the goal, and that every "the pillar is on your right" is
true where it is said. It also checks that SENSE's other commands give exactly
the same reply with the plan as without it. 10,000 cases on 5 seeds: 0 failures.

## How it connects

- `mapping/floorplan.py`: loads and checks the plan. Shortest route in steps
  with a small cost per turn, merged into straight stretches.
- `mapping/navigate.py`: the spoken directions and turn tracking.
- `mapping/manager.py`: "take me to ..." goes to the plan first when the place
  is in it. Otherwise the old Phase 0 answer. `observe()` passes the heading
  to the directions every frame.
- `sense_master.py`: one addition. While directions are running,
  `home_map.guide()` gets the sentence first (after SOS, before OCR), so "next",
  "repeat" and "stop" reach it.
- `multilingual_commands.py`: Hindi and Hinglish "le chalo" requests, and "dobara" and "aage".
