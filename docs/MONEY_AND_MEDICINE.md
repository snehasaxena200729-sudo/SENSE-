# Money and medicine labels

Two additions to text reading (`docs/OCR.md`), both offline and both in the `ocr/` folder:

- **"How much is this note?"** names an Indian rupee note (₹10, ₹20, ₹50, ₹100, ₹200, ₹500, ₹2000).
- **"When does this expire?"** finds the expiry date on a medicine strip or box. Plain **"read this"** on a
  medicine label now also says the expiry date, and an **expired** medicine is said first, as a warning.

They need Tesseract, like "read this" (`brew install tesseract`). Nothing new to install or download.
Without Tesseract SENSE says "Text reading is not set up", as before. Nothing else in SENSE changed.

## What you can say

| Say (or press) | What SENSE does |
| --- | --- |
| "How much is this note?" / "Which note is this?" / "What currency is this?" / key **M** | "Checking the note. Hold it flat and steady in front of the camera." Then, within about 1 to 6 seconds: "This is a 500 rupee note." |
| "Yeh kitne ka note hai?" / "ये कौनसा नोट है?" / "Kitne rupaye ka note hai?" | The same, in Hindi or Hinglish ("यह 500 रुपये का नोट है।") |
| "When does this expire?" / "Is this medicine expired?" / "What is the expiry date?" / key **E** | "Looking for the expiry date..." then "It expires in March 2027, in about 3 months." or "Careful, this medicine has expired. The expiry date is June 2026." |
| "Expiry kab hai?" / "इस दवाई की एक्सपायरी कब है?" | The same in Hindi or Hinglish |
| "Read this" / "What medicine is this?" / "Read the medicine" / "Yeh kaun si dawai hai?" / key **R** | Reads the label as before ("It says: PARACETAMOL TABLETS IP 500 mg ..."), then adds "It expires in March 2027." when a date is printed. An expired medicine starts with "Careful, this medicine has expired." |

## Honest answers

SENSE never guesses an amount or a date. What it says depends on how sure it is:

| SENSE says | When |
| --- | --- |
| "This is a 500 rupee note." | The value was read in two frames (or twice in one), words only a note carries were read ("Reserve Bank", "promise", "bearer", "guaranteed", "governor"), and the colour does not disagree |
| "This looks like a 500 rupee note, but I can't see enough of the note to be sure, so please check it." | The value, but none of those words (a bus number "500" or a price tag "Rs. 100" would look like this) |
| "This looks like a 500 rupee note, but I read the number only once, so please check it." | Read once in 6 seconds |
| "This looks like a 500 rupee note, but its colour doesn't look like one, so please check it." | The number and the colour disagree (or the light is very warm or coloured) |
| "This looks like a 20 rupee note, but it could be 200 rupees, so please check it." / "... but its colour is close to a 200 rupee note ..." | The last 0 of a bigger note may be hidden by a finger or the edge of the picture |
| "I can see more than one note: 100 and 50 rupees. Hold up one note at a time." | Two values, both printed large, both read in several frames |
| "I can see a note, but I can't read the amount." + tip | "Reserve Bank of India" was read, but no value |
| "I can see the number 200, but this doesn't look like a rupee note." + tip | A number with no bank words and the wrong colour (a notebook saying "200 pages") |
| "I can't see a rupee note." + tip | Nothing |
| "It expires in March 2027." | A date right after EXP / Expiry / Use before / Best before, read clearly |
| "... I'm not sure I read the date right, so please check it." | Tesseract was unsure of a digit, or two different expiry dates were read |
| "Careful, this may have expired. I read the expiry date as June 2026, but I'm not sure, so please check it." | An expired date that was not read clearly |
| "I can see the manufacturing date, May 2025, but not the expiry date." | Only MFG was found |
| "I can read some text, but I can't find an expiry date on this side ..." | Text but no labelled date: turn it over |

## How it works

### Notes (`ocr/money.py`)

```
"how much is this note?" -> OCRController MONEY mode (no new thread: Tesseract runs as its own process)
   every frame while waiting: one read at a time, a different picture each time (money.READ_PLAN):
       plain gray 1280 | background-flattened 1280 | flattened 800 | flattened (wider) 800 | plain 800
   each read: Tesseract sparse-text mode (psm 11) -> tokens that are EXACTLY a note value
       ("500", "₹500", "Rs.100", "200/-"); serial numbers, years and long numbers never count
   + colour of the note area (around the words that were read), checked against the note's colour
   + bank words ("Reserve Bank", "India", "rupees", "promise", "bearer"...)
   -> answer as soon as one value was read in 2 frames, a note word was read and nothing else looks
      like a second note, or after 6 seconds with whatever was seen
```

**One press (21 Dec).** A note held in the hand is tilted, and straight reads of Sneha's ₹100 found
nothing, so M needed several presses. Now each read takes the next view of `money.VIEWS`: straight, and
turned 8, 15 and 25 degrees both ways (on a canvas that keeps the corners, where the big number is).
When the detector sees a flat thing held up ("book", "medicine strip", "wallet"), SENSE reads only that
part of the picture, larger, and judges its colour on the whole frame. Upside down or sideways works too: until a value or bank words are read, the reads also try the
picture turned 180 and 90 degrees both ways (`money.SEARCH_VIEWS`); once something is read, the check
keeps to that way up. Test notes at 180, 170, 90 and -90 degrees: 16 of 16 "This is a ... note" (0 before);
Sneha's ₹100 screenshot turned upside down: "This is a 100 rupee note." in about 5 seconds. The check reads for up to 8
seconds, and up to 13 when it has seen part of a note (a value once, or bank words). On tilted test
notes the right value now comes in 12 of 12 cases (5 before), "This is a ... note" in 7 of 12 (1 before).

"Background flattening" divides the picture by a blurred copy of itself. The smooth colour and wave pattern
of the note turns white and the printed digits stay dark. Dark notes (₹10 brown, ₹2000 magenta) were
unreadable without it in testing. CLAHE (the contrast step "read this" uses) is **not** used: on notes it
made stray "10"s.

Before the colour is checked, the light is corrected from the room around the note ("grey world": the
area outside the note should average grey), so a yellow lamp doesn't turn a grey ₹500 orange.

Colours checked (current Mahatma Gandhi New Series): ₹10 chocolate brown, ₹20 greenish yellow, ₹50 fluorescent
blue, ₹100 lavender (the older ₹100 blue-green also fits), ₹200 bright yellow, ₹500 stone grey, ₹2000 magenta.
Colour alone **never** names a note. It can only make SENSE say "please check". On the rendered notes, the
colour told apart the pairs a misread can mix up: ₹500 and ₹50, ₹2000 and ₹20 or ₹200, ₹100 and ₹10.

### Medicine dates (`ocr/medicine.py`)

Only a date that comes right after a label word counts: EXP, Exp. Date, Expiry, Use before, Best before, B.B.
(expiry) and MFG, Mfd, M. Date, Manufactured, Packed (manufacturing). Formats: `03/2027`, `03-27`, `03 2027`,
`MAR.2027`, `Sept 2027`, `15/01/2027`, `EXP03/2027`, and "best before 24 months from MFG" with a MFG date.
Letters OCR mixes up with digits are fixed only inside numbers (`O3/2O27` -> `03/2027`). A licence number
("Mfg. Lic. No. 12/UA/2019") is never taken as a date: only punctuation or "date" may stand between the label
and the date.

A month-and-year expiry means "use until the end of that month" (Indian labels), so "EXP 12/2026" in December
2026 is "It expires at the end of this month", not "expired".

"When does this expire?" reads the **whole** picture enlarged to 2200 px wide (expiry dates are small print,
often far from the big medicine name), sparse-text mode first, then automatic layout if no date was found.
"Read this" reads the chosen label as before and adds the date if the label has one.

**Headings above the dates (24 Dec).** Many strips print "MFG.  EXP." side by side with the two dates underneath.
Read in order, the date after EXP is then the *manufacturing* date, and SENSE called good medicines expired. Now
the first date goes with the first heading and the second with the second. If a heading may have been missed, or the
expiry date is before the manufacturing date, SENSE says it isn't sure. Also read now: `2027-03`, `03 / 2027`,
"E.D.", "Do not use after", "Valid up to", "best before 2 years", and dates and labels printed without a space.

### One fix to "read this"

On rendered foil strips, all three contrast recipes of "read this" read **nothing** (CLAHE turned the foil's
shine pattern into noise). A fourth recipe, **plain** (the crop as it is), is now tried, but only when the
other recipes read nothing. Labels that were read before are read exactly as before.

## Tests

```bash
python -m unittest ocr.tests.test_money_medicine      # 46 tests: dates, notes, controller flows, real Tesseract
python -m unittest tests.test_multilingual_money_medicine    # Hindi / Hinglish questions, SOS, Hindi answers
python tools/stress_new_features.py --only money medicine   # 10,000 random cases each (no Tesseract)
python tools/money_eval.py                            # every rendered note and label through the real controller
python tools/money_eval.py --save /tmp/notes          # ... and save the pictures to look at
```

The test pictures are **rendered** (`ocr/tests/fake_notes.py`): a card in the note's colour with the value where
notes print it, the bank's name, a serial number and a wave pattern, pasted into a webcam-like frame and degraded
(small, tilted, dim, coloured light, blur, noise, JPEG). They are **not photos of real notes**: real notes have a
portrait, fine print, a watermark, a security thread and see-through numerals that these don't.

Measured 20 Dec 2026 in the cloud (Linux, Tesseract 5.3.4, OpenCV 4.14), `tools/money_eval.py`:

| Set | Right | Right but "please check" | Missed (honest "can't read") | Wrong, with "please check" | Wrong and sure |
| --- | --- | --- | --- | --- | --- |
| 27 fixed note pictures (7 notes front and back, 10 hard cases, 2 notes at once, a notebook, a wall) | 26 | 0 | 1 (₹200 with heavy blur) | 0 | **0** |
| 60 random notes (`--random 60`: size 380 to 1000 px, tilt up to 12°, light 50 to 120%, coloured light, blur, noise) + 7 non-notes with a note value (price tag, room number, bus number, sale sign...) | 46 | 12 | 7 | 2 (₹2000 read as 20 in dim blur; "MRP Rs. 100" tag) | **0** |
| 8 medicine labels (foil strips, a box, expired, this month, best-before, licence number only) | 8 | 0 | 0 | 0 | **0** |

A note is usually named in 0.3 to 1 second. "When does this expire?" takes about 3 seconds (two reads of a big
picture, in Tesseract's own process, so the camera never waits).

## Physical tests (only you can run these, on the Mac)

1. Hold a real ₹500 note 25 to 35 cm from the camera, front side, press **M**. Note what SENSE says and how long it took.
2. The same with the back of the note, then with every note you have (₹10, ₹20, ₹50, ₹100, ₹200).
3. A folded or crumpled note, a note held at an angle, and one in dim light. "Please check" or "can't read" is fine; a wrong "This is a ... note" is not. Write down any wrong answer.
4. Two different notes side by side. SENSE should say "more than one note" or name only one with "please check".
5. A notebook or a printed page with a number on it: SENSE must not say "This is a ... rupee note".
6. A real medicine strip, printed side with the date to the camera: say "when does this expire?" (or press **E**). Compare with the date printed. Try the front (name side) too: SENSE should say it can't find the date and ask you to turn it over.
7. An expired strip if you have one (or write "EXP 06/2026" on a paper): SENSE must start with "Careful".
8. "Read this" (R) on a medicine box: the text, then the expiry date.
9. In Hindi mode: "yeh kitne ka note hai?" and "expiry kab hai?". The answers should be in Hindi.
10. While checking a note, walk towards a chair: the proximity warning must still be spoken.

If a real note is misread, save the camera frame (the terminal prints each read as `📖 Money read N: values [...]`)
and add it to a test, so the fix can be checked.

## Known limits

- Only Indian rupee notes, and only the values 10, 20, 50, 100, 200, 500 and 2000. Coins are not recognised.
- It reads the printed number, so the number must face the camera. Folded notes, a thumb over the number, or very dim light give "can't read".
- Colour depends on the light. Under warm yellow lamps a ₹500 note may get "please check".
- Two notes side by side are usually caught, but if only one is readable SENSE names that one.
- It tells the value. It cannot tell a fake note from a real one.
- Expiry dates printed only by embossing (pressed into foil, no ink) are very hard for a camera to read.
- English digits only: Devanagari numerals (५००) are not read, but every note also prints Western digits.
