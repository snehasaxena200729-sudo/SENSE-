"""Money ("how much is this note?") and medicine expiry dates.

Fast tests use a fake engine and a fake clock. The Real* tests run the real
Tesseract on rendered pictures (ocr/tests/fake_notes.py) and are skipped when
Tesseract is not installed. Rendered pictures are not real notes or strips:
see docs/MONEY_AND_MEDICINE.md for the checks only a real camera can do.
"""
import time
import unittest
from datetime import date

import cv2
import numpy as np

from ocr import medicine, money
from ocr.config import OCRConfig
from ocr.ocr_controller import OCRController
from ocr.ocr_engine import Word, find_tesseract
from ocr.tests import fake_notes as F
from ocr.tests.helpers import Clock, FakeEngine, scene

TODAY = date(2026, 12, 20)
CFG = OCRConfig()


def W(text, conf=95, height=40):
    """'line one\\nline two' -> Word list (one Tesseract line per text line)."""
    out = []
    for li, line in enumerate(text.split("\n")):
        for i, t in enumerate(line.split()):
            out.append(Word(t, conf, 1, 1, li + 1, i + 1, 60 * i, 50 * li, 50, height))
    return out


def dates(text, conf=95):
    return medicine.find_dates(W(text, conf), CFG)


def expiry(text, conf=95, today=TODAY):
    return medicine.expiry_sentence(dates(text, conf), today)


class FindDates(unittest.TestCase):
    def test_label_formats(self):
        for text, ym in [("EXP. 03/2027", (2027, 3)), ("Exp.Date: MAR.2027", (2027, 3)), ("EXPIRY 12-26", (2026, 12)),
                         ("USE BEFORE 01 2027", (2027, 1)), ("EXP03/2027", (2027, 3)), ("Exp: Sept 2027", (2027, 9)),
                         ("EXP.\n02/2027", (2027, 2)), ("EXP O3/2O27", (2027, 3)), ("Expiry Date 15/01/2027", (2027, 1)),
                         ("EXP 03/27", (2027, 3)), ("B.B. 06/2027", (2027, 6)), ("Exp Dt. 11.2027", (2027, 11)),
                         # month glued to the year: the month's letters must not become digits
                         ("Exp: OCT.2026", (2026, 10)), ("EXP DEC.2024", (2024, 12)), ("Exp FEB.2027", (2027, 2)),
                         ("EXP SEP.2028", (2028, 9)), ("Exp.Date: NOV.2O26", (2026, 11)), ("EXP03/2O27", (2027, 3))]:
            found = [d for d in dates(text) if d.kind == "expiry"]
            self.assertTrue(found, text)
            self.assertEqual((found[0].year, found[0].month), ym, text)

    def test_manufacturing_date_is_not_the_expiry(self):
        found = dates("MFG. 04/2025 EXP. 03/2027")
        self.assertEqual([(d.kind, d.year, d.month) for d in found], [("expiry", 2027, 3), ("mfg", 2025, 4)])

    def test_numbers_that_are_not_dates(self):
        for text in ("Mfg. Lic. No. 12/UA/2019", "B.No. AB1234 M.R.P. Rs 25.00", "Expected 03/2027", "EXP 13/2027",
                     "03/2027", "PARACETAMOL 500 mg", "Export 03/2027", "EXP 31/02/2027", "EXP 03/1999"):
            self.assertFalse([d for d in dates(text) if d.kind == "expiry"], text)

    def test_best_before_months_from_manufacture(self):
        found = dates("Mfd: APR 2025\nBEST BEFORE 24 MONTHS FROM MFG")
        self.assertEqual((found[0].kind, found[0].year, found[0].month), ("expiry", 2027, 3))

    def test_unsure_when_tesseract_was_unsure(self):
        self.assertTrue(dates("EXP. 03/2027", conf=95)[0].sure)
        self.assertFalse(dates("EXP. 03/2027", conf=70)[0].sure)


class ExpirySentences(unittest.TestCase):
    def test_future(self):
        self.assertEqual(expiry("EXP 08/2027"), ("It expires in August 2027.", False))
        self.assertEqual(expiry("EXP 03/2027"), ("It expires in March 2027, in about 3 months.", False))
        self.assertEqual(expiry("EXP 01/2027"), ("It expires in January 2027, in about 1 month.", False))

    def test_this_month_is_not_expired(self):
        # Indian labels: "EXP 12/2026" = use until the end of December 2026
        s, expired = expiry("EXP 12/2026")
        self.assertFalse(expired)
        self.assertIn("end of this month", s)

    def test_expired_is_a_warning(self):
        s, expired = expiry("EXP 11/2026")
        self.assertTrue(expired)
        self.assertTrue(s.startswith("Careful, this medicine has expired"))
        s, expired = expiry("EXP 19/12/2026")
        self.assertTrue(expired)

    def test_unsure_reading_says_check(self):
        s, expired = expiry("EXP 11/2026", conf=70)
        self.assertTrue(expired)
        self.assertIn("may have expired", s)
        self.assertIn("please check", s)
        self.assertIn("please check", expiry("EXP 08/2027", conf=70)[0])

    def test_two_different_expiry_dates_are_unsure(self):
        self.assertIn("please check", expiry("EXP 08/2027\nEXP 09/2027")[0])

    def test_only_manufacturing_date(self):
        s, expired = expiry("MFG 05/2025")
        self.assertIn("manufacturing date, May 2025, but not the expiry date", s)
        self.assertFalse(expired)

    def test_nothing(self):
        self.assertEqual(expiry("PARACETAMOL 500 mg"), (None, False))


class NoteValues(unittest.TestCase):
    def test_value_tokens(self):
        for tok, v in [("500", 500), ("₹500", 500), ("Rs.100", 100), ("200/-", 200), ("2000", 2000), ("%50", 50),
                       ("(10)", 10), ("10.", 10)]:
            self.assertEqual(money.value_of(tok), v, tok)
        for tok in ("5000", "512240", "2017", "050", "25", "1", "", "6EK", "Rs", "1000"):
            self.assertIsNone(money.value_of(tok), tok)

    def test_colour_of_each_rendered_note_fits_its_value(self):
        for v in money.DENOMINATIONS:
            colour = money.note_colour(F.note_frame(v, seed=v), None)
            self.assertTrue(money.colour_fits(v, colour), (v, colour))

    def test_grey_fits_only_500(self):
        grey = ("grey", None)
        self.assertTrue(money.colour_fits(500, grey))
        self.assertFalse(money.colour_fits(100, grey))
        self.assertIsNone(money.colour_fits(100, None))

    def test_questions(self):
        for t in ("how much is this note", "which note is this?", "what currency is this", "how much money is this",
                  "is this a 500 rupee note", "check this note", "identify this note", "count this cash"):
            self.assertTrue(money.is_money_question(t), t)
        for t in ("where is my cash", "find my money", "take a note", "what is this", "read this",
                  "remind me to withdraw cash at 5 pm", "how much time is left", "notebook",
                  "read this note", "what does this note say", "read the note",
                  "pay 500 rupees", "did my payment of 500 rupees go through"):   # UPI help (upi/)
            self.assertFalse(money.is_money_question(t), t)


def votes_from(*reads, frame=None):
    v = money.MoneyVotes()
    for text in reads:
        v.add(W(text), frame, 75)
    return v


class MoneyAnswers(unittest.TestCase):
    NOTE = "RESERVE BANK OF INDIA"

    def test_two_reads_agree(self):
        v = votes_from(f"500 {self.NOTE}", "₹500")
        self.assertTrue(v.confident())
        self.assertEqual(v.answer(), "This is a 500 rupee note.")

    def test_once_is_not_sure(self):
        v = votes_from(f"500 {self.NOTE}", self.NOTE)
        self.assertFalse(v.confident())
        self.assertIn("please check", v.answer())
        self.assertIn("500 rupee note", v.answer())

    def test_twice_in_one_read_is_sure(self):
        self.assertEqual(votes_from(f"500 {self.NOTE} ₹500").answer(), "This is a 500 rupee note.")

    def test_wrong_colour_never_sure(self):
        frame = F.note_frame(100, seed=1)        # a lavender note, but "500" was read
        v = votes_from(f"500 {self.NOTE}", "500", frame=frame)
        self.assertIn("colour doesn't look like one", v.answer())

    def test_two_notes(self):
        v = votes_from("100 50", "100 50", "100 50")
        self.assertIn("more than one note: 100 and 50 rupees", v.answer())

    def test_a_small_stray_number_is_not_a_second_note(self):
        v = money.MoneyVotes()
        for i in range(6):
            ws = W(f"20 {self.NOTE}", height=60)
            if i % 2:
                ws.append(Word("10", 90, 1, 1, 9, 1, 0, 300, 20, 14))     # small print misread
            v.add(ws, None, 75)
        self.assertEqual(v.answer(), "This is a 20 rupee note.")

    def test_lookalikes_fold_into_the_stronger(self):
        v = votes_from(f"2000 {self.NOTE}", "2000", "200")
        self.assertEqual(v.answer(), "This is a 2000 rupee note.")

    def test_not_a_note(self):
        self.assertIn("doesn't look like a rupee note", votes_from("Ruled 200 pages", "200 pages").answer())
        self.assertIn("can't read the amount", votes_from(self.NOTE).answer())
        self.assertIn("can't see a rupee note", votes_from("", "hello").answer())

    def test_low_confidence_values_are_ignored(self):
        v = money.MoneyVotes()
        v.add(W("500 RESERVE BANK", conf=60), None, 75)
        self.assertNotIn("500", v.answer())


def make(result_words, **cfg):
    clock = Clock()
    eng = FakeEngine(clock, result_words, delay=0.3)
    ctrl = OCRController(config=OCRConfig(use_text_detection=False, **cfg), engine=eng, clock=clock,
                         log=lambda *_: None, today=lambda now: TODAY)
    return ctrl, eng, clock


def run(ctrl, clock, frame, seconds=10.0, dt=0.1, moving=False):
    for _ in range(int(seconds / dt)):
        clock.t += dt
        ctrl.feed(frame, clock.t, camera_moving=moving)
        msg = ctrl.poll(clock.t)
        if msg:
            return msg
    return None


FRAME = F.note_frame(500, seed=5)


class MoneyController(unittest.TestCase):
    def test_commands(self):
        ctrl, _, _ = make([])
        for t, cmd in [("how much is this note", "MONEY"), ("which note is this", "MONEY"),
                       ("when does this expire", "EXPIRY"), ("is this medicine expired", "EXPIRY"),
                       ("what is the expiry date", "EXPIRY"), ("what medicine is this", "ONCE"),
                       ("read the medicine", "ONCE"), ("read this", "ONCE"), ("stop reading", "STOP"),
                       ("read this note", "ONCE"), ("what does this note say", "ONCE")]:
            self.assertEqual(ctrl.match_command(t), cmd, t)

    def test_answers_after_two_agreeing_reads(self):
        ctrl, eng, clock = make(W("500 RESERVE BANK OF INDIA"))
        self.assertIn("Checking the note", ctrl.handle_command("how much is this note", clock.t))
        msg = run(ctrl, clock, FRAME)
        self.assertEqual(msg.text, "This is a 500 rupee note.")
        self.assertTrue(msg.is_answer)
        self.assertEqual(eng.starts, 2)
        self.assertFalse(ctrl.active)
        self.assertEqual(eng.psms, [11, 11])

    def test_gives_up_after_the_wait(self):
        ctrl, eng, clock = make(W("hello"))
        start = clock.t
        ctrl.handle_command("which note is this", clock.t)
        msg = run(ctrl, clock, FRAME, seconds=15)
        self.assertIn("can't see a rupee note", msg.text)
        self.assertLess(clock.t - start, ctrl.config.money_wait_s + 1.0)
        self.assertGreater(eng.starts, 3)

    def test_waits_while_camera_moves_then_reads_anyway(self):
        ctrl, eng, clock = make(W("500 RESERVE BANK"))
        ctrl.handle_command("how much is this note", clock.t)
        run(ctrl, clock, FRAME, seconds=1.0, moving=True)
        self.assertEqual(eng.starts, 0)
        self.assertIn("500 rupee note", run(ctrl, clock, FRAME, moving=True).text)

    def test_stop_cancels(self):
        ctrl, eng, clock = make(W("500"))
        ctrl.handle_command("how much is this note", clock.t)
        run(ctrl, clock, FRAME, seconds=0.2)
        ctrl.handle_command("stop reading", clock.t)
        self.assertFalse(ctrl.active)
        self.assertIsNone(run(ctrl, clock, FRAME, seconds=3))

    def test_unavailable(self):
        clock = Clock()
        ctrl = OCRController(config=OCRConfig(use_text_detection=False),
                             engine=FakeEngine(clock, [], available=False), clock=clock, log=lambda *_: None)
        self.assertIn("not set up", ctrl.handle_command("how much is this note", 0))

    def test_engine_error_still_answers(self):
        clock = Clock()
        eng = FakeEngine(clock, [], error="boom")
        ctrl = OCRController(config=OCRConfig(use_text_detection=False), engine=eng, clock=clock, log=lambda *_: None)
        ctrl.handle_command("how much is this note", clock.t)
        self.assertIn("can't see a rupee note", run(ctrl, clock, FRAME, seconds=15).text)

    def test_never_starts_a_thread(self):
        import threading
        before = threading.active_count()
        ctrl, _, clock = make(W("500 500"))
        ctrl.handle_command("how much is this note", clock.t)
        run(ctrl, clock, FRAME)
        self.assertEqual(threading.active_count(), before)


class ExpiryController(unittest.TestCase):
    def test_expiry_question_answers_only_the_date(self):
        ctrl, eng, clock = make(W("PARACETAMOL 500 mg\nMFG. 04/2025 EXP. 03/2027"))
        self.assertIn("expiry date", ctrl.handle_command("when does this expire", clock.t))
        msg = run(ctrl, clock, scene(["EXP 03/2027"]))
        self.assertEqual(msg.text, "It expires in March 2027, in about 3 months.")
        self.assertEqual(eng.psms, [ctrl.config.expiry_psm_modes[0]])

    def test_tries_the_other_layout_when_no_date(self):
        ctrl, eng, clock = make(W("PARACETAMOL 500 mg"))
        ctrl.handle_command("check the expiry", clock.t)
        msg = run(ctrl, clock, scene(["X"]))
        self.assertEqual(msg.text, medicine.NO_EXPIRY_REPLY)
        self.assertEqual(eng.psms, list(ctrl.config.expiry_psm_modes))

    def test_no_text(self):
        ctrl, _, clock = make(W("q", conf=20))
        ctrl.handle_command("is this expired", clock.t)
        self.assertEqual(run(ctrl, clock, scene(["X"])).text, medicine.NO_TEXT_EXPIRY_REPLY)

    def test_expired_medicine_warning_comes_first_in_read_this(self):
        ctrl, _, clock = make(W("PARACETAMOL 500 mg\nEXP. 06/2026"))
        ctrl.handle_command("read this", clock.t)
        msg = run(ctrl, clock, scene(["X"]))
        self.assertTrue(msg.text.startswith("Careful, this medicine has expired. The expiry date is June 2026. It says:"),
                        msg.text)

    def test_read_this_adds_the_date_after_the_text(self):
        ctrl, _, clock = make(W("PARACETAMOL 500 mg\nEXP. 08/2027"))
        ctrl.handle_command("read this", clock.t)
        self.assertEqual(run(ctrl, clock, scene(["X"])).text,
                         "It says: PARACETAMOL 500 mg. EXP. 08/2027. It expires in August 2027.")

    def test_read_this_without_a_date_is_unchanged(self):
        ctrl, _, clock = make(W("WET FLOOR"))
        ctrl.handle_command("read this", clock.t)
        self.assertEqual(run(ctrl, clock, scene(["X"])).text, "It says: WET FLOOR")


REAL_OK = find_tesseract(CFG) is not None


def ask_real(question, frame, limit_s=20.0):
    ctrl = OCRController(config=OCRConfig(use_east=False), log=lambda *_: None, today=lambda now: TODAY)
    try:
        start = time.time()
        ctrl.handle_command(question, start)
        while time.time() - start < limit_s:
            now = time.time()
            ctrl.feed(frame, now)
            msg = ctrl.poll(now)
            if msg is not None:
                return msg.text
            time.sleep(0.02)
        return None
    finally:
        ctrl.close()


@unittest.skipUnless(REAL_OK, "tesseract not installed")
class RealMoney(unittest.TestCase):
    def test_every_note_front(self):
        for v in money.DENOMINATIONS:
            self.assertEqual(ask_real("how much is this note", F.note_frame(v, "front", seed=v)),
                             f"This is a {v} rupee note.", v)

    def test_tilted_note_in_one_press(self):
        """21 Dec: a ₹100 held at a slant needed several presses of M. Straight reads got
        nothing; the note check now also reads the picture turned both ways."""
        for v in (100, 500, 2000):
            frame = cv2.resize(money.rotate(F.note_frame(v, "front", seed=v), 20), (1280, 720))
            self.assertEqual(ask_real("how much is this note", frame), f"This is a {v} rupee note.", v)

    def test_upside_down_and_sideways(self):
        """21 Dec: "what if the note is upside down?" Half and quarter turns are tried too."""
        for v, angle in ((100, 180), (500, 90), (2000, -90), (10, 170)):
            frame = money.rotate(F.note_frame(v, "front", seed=v), angle)
            frame = cv2.resize(frame, (1280, 720) if abs(angle) > 135 else (720, 1280))
            self.assertEqual(ask_real("how much is this note", frame), f"This is a {v} rupee note.", (v, angle))

    def test_way_up(self):
        self.assertEqual([money.way_up(a) for a in (0, 15, -25, 165, 195, 90, 105, -75, -90)],
                         [0, 0, 0, 180, 180, 90, 90, -90, -90])
        self.assertEqual(money.view_angle(2), (180, 1))          # searching: upside down early
        self.assertEqual(money.view_angle(2, base=180), (195, 1))  # found upside down: small turns round it

    def test_held_box_reads_the_note_bigger(self):
        """A small note in a big picture: the detector's held box (round the note) is where it reads."""
        note = cv2.resize(money.rotate(F.note_frame(100, "front", seed=100), -15), (520, 300))
        frame = np.full((720, 1280, 3), 175, np.uint8)
        frame[300:600, 700:1220] = note
        ctrl = OCRController(config=OCRConfig(use_east=False), log=lambda *_: None, today=lambda now: TODAY)
        try:
            start = time.time()
            ctrl.handle_command("how much is this note", start)
            msg = None
            while msg is None and time.time() - start < 20:
                now = time.time()
                ctrl.set_held_box((812, 374, 1108, 524), now)   # the note in that picture
                ctrl.feed(frame, now)
                msg = ctrl.poll(now)
                time.sleep(0.02)
        finally:
            ctrl.close()
        self.assertEqual(msg.text, "This is a 100 rupee note.")

    def test_back_of_a_500(self):
        self.assertEqual(ask_real("which note is this", F.note_frame(500, "back", seed=501)),
                         "This is a 500 rupee note.")

    def test_dim_dark_note(self):
        self.assertEqual(ask_real("how much is this note", F.note_frame(10, seed=7, light=0.6)),
                         "This is a 10 rupee note.")

    def test_no_note_is_never_named(self):
        blank = np.full((720, 1280, 3), 120, np.uint8)
        self.assertIn("can't see a rupee note", ask_real("how much is this note", blank))
        book = F.strip_frame(["NOTEBOOK", "Ruled 200 pages"], seed=3, foil=False)
        self.assertNotIn("This is a", ask_real("how much is this note", book))


@unittest.skipUnless(REAL_OK, "tesseract not installed")
class RealMedicine(unittest.TestCase):
    STRIP = ["PARACETAMOL TABLETS IP 500 mg", "B.No. PT2381", "EXP. 01/2027"]

    def test_expiry_small_print_on_foil(self):
        frame = F.strip_frame(self.STRIP, sizes={1: 24, 2: 24}, seed=4)
        self.assertEqual(ask_real("when does this expire", frame), "It expires in January 2027, in about 1 month.")

    def test_expired_box(self):
        frame = F.strip_frame(["AZITHROMYCIN 500", "EXP 11/2026"], foil=False, seed=2)
        self.assertIn("expired", ask_real("is this expired", frame))

    def test_read_this_on_foil(self):
        # every contrast recipe read nothing on foil until the "plain" recipe was added
        frame = F.strip_frame(["PARACETAMOL TABLETS IP 500 mg", "EXP. 03/2027"], seed=1)
        reply = ask_real("read this", frame)
        self.assertIn("PARACETAMOL", reply)
        self.assertIn("March 2027", reply)


class TenThousandCaseFindings(unittest.TestCase):
    """Mistakes tools/stress_new_features.py found on 24 Dec."""

    def test_headings_above_the_dates(self):
        for text in ("MFG. EXP.\n04/2025 03/2028", "MFG.\nEXP.\n04/2025\n03/2028", "EXP. MFG.\n03/2028 04/2025",
                     "B.No. MFG. EXP. M.R.P.\nAB12 04/2025 03/2028 25.00"):
            self.assertEqual(expiry(text), ("It expires in March 2028.", False), text)

    def test_a_missed_heading_is_never_sure(self):
        ws = W("MFG EXP\n04/2025 03/2028")
        ws[0] = ws[0]._replace(conf=10) if hasattr(ws[0], "_replace") else Word("MFG", 10, 1, 1, 1, 1, 0, 0, 50, 40)
        self.assertIn("not sure", medicine.expiry_sentence(medicine.find_dates(ws, CFG), TODAY)[0])

    def test_expiry_before_manufacture_is_a_misread(self):
        self.assertIn("may have expired", expiry("MFG 04/2025 EXP 03/2024")[0])

    def test_more_ways_to_print_it(self):
        for text in ("EXP 2028-03", "EXP: 03 / 2028", "E.D. 03/2028", "DO NOT USE AFTER 03/2028", "MFD.04/2025EXP.03/2028",
                     "MFG 04/2026 BEST BEFORE 2 YEARS FROM MFG"):
            self.assertIn("March 2028", expiry(text)[0], text)

    def test_a_hidden_last_zero(self):
        note = MoneyAnswers.NOTE
        a = votes_from(f"200 {note}", "20", "20").answer()                     # a finger over the last 0
        self.assertIn("looks like a 200 rupee note", a)
        yellow = money.MoneyVotes()
        for _ in range(2):
            yellow.add(W(f"20 {note}"), None, 75, colour=("hue", 24))          # yellow as a 200, not green as a 20
        self.assertIn("please check", yellow.answer())

    def test_a_number_cut_by_the_edge_is_not_counted(self):
        frame = F.note_frame(200, seed=1)
        v = money.MoneyVotes()
        edge = Word("20", 95, 1, 1, 1, 1, frame.shape[1] - 50, 300, 50, 60)
        self.assertEqual(v.add([edge], frame, 75), [])


if __name__ == "__main__":
    unittest.main()
