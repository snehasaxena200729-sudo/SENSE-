# UPI payments: "scan the QR code"

SENSE helps a blind user pay at a shop. It finds the shop's UPI QR code with the camera, says
who it pays, and hands the payment to the user's own phone. The user finishes in their own UPI
app (Google Pay, PhonePe, Paytm, BHIM...) with their PIN, as always. Blind users already use
these apps with TalkBack (Android) or VoiceOver (iPhone).

**SENSE never moves money.** It never asks for or hears a PIN, and it never opens a website
from a QR code. The `upi/` package only reads the code, checks it and passes it on.

## What the user says

| Say | What SENSE does |
| --- | --- |
| "Scan the QR code" / "Who am I paying?" / "I want to pay" / "QR code padho" / "क्यूआर कोड स्कैन करो" | "Hold the QR code in front of the camera, about a foot away." Looks for up to 25 seconds, with hints: "Bring it closer, slowly", "The code is on your left. Turn a little to the left", "Hold it still for a moment" |
| (code read) | "UPI payment code. Pay to Sharma Stores. UPI ID: sharma, at ok axis. Amount: 250 rupees." Then the hand-off (below), and always: "Check the name your UPI app shows before you enter your PIN." |
| "Pay 100 rupees" / "Pay Rs 250" / "Pay two hundred" / "100 rupaye bhejo" (also when Whisper hears "rubles") | "Okay, 100 rupees. Hold the QR code in front of the camera..." Then, after the code is read: no amount in the code: "I've filled in 100 rupees for you" (the phone's UPI app opens with 100 filled in); same amount: "That matches the 100 rupees you said"; a different amount: "Careful: you said 100 rupees, but this code asks for 250 rupees." A signed shop code is never changed: "Type 100 rupees in your UPI app." |
| "Spell it" | "The UPI ID is: S, H, A, R, M, A, at, O, K, A, X, I, S." (to type it in the app) |
| "Repeat the UPI ID" | Says the payment again |
| "Send it to my phone" | Sends the last scanned payment to the phone again (within 5 minutes) |
| "Did my payment go through?" / "Payment hua kya?" | The last payment message, or "I haven't had a payment message yet..." |
| "Cancel the payment" / "Stop scanning" | Stops scanning and takes the payment off the phone page |

Not a payment code? SENSE says so and does nothing else:

* a website: "This QR code is a website link to example dot com, not a payment code. I won't open it."
* a **collect request** (`upi://collect`): "Careful. This code asks you to approve a money request
  or an auto pay. Scanning a QR code never gives you money. Don't enter your PIN unless you meant to pay."
  This is the most common UPI scam ("scan to receive money").
* a card-only Bharat QR, plain text, a code without a valid UPI ID: said as such.

Both kinds of shop code are read: a UPI link (`upi://pay?pa=...&pn=...&am=...`) and a Bharat QR
(EMVCo text whose account field holds the UPI ID).

## The hand-off to the phone

**With a linked phone (recommended).** On the guardian dashboard: **Settings → Phone for UPI
payments → Link a phone**. Scan the code it shows with the user's phone camera (or open the
link), and add the page to the home screen. The phone and the SENSE computer must be on the
same Wi-Fi, and `python portal/server.py` must be running.

When SENSE reads a code, the phone page says "Payment ready. Pay Sharma Stores, 250 rupees.
Double-tap Pay to open your UPI app", vibrates, and puts focus on one big **Pay** button, so a
single double-tap opens the UPI app with the payee and amount filled in.

* Android: the button opens `upi://pay?...`, which shows the installed UPI apps.
* iPhone: a plain `upi://` link shows no app picker, so the page shows **Pay with Google Pay**,
  **PhonePe** and **Paytm** buttons (each app's own link).
* SENSE says "I've sent it to your phone" (or, if the page isn't open, "open the SENSE pay page
  on your phone in the next 5 minutes"), and "Your UPI app is opening on your phone" once the
  user taps Pay.
* A payment waits 5 minutes on the phone, then disappears. "Not now" removes it.

**Without a phone link**, SENSE says the UPI ID and "To pay, open your UPI app and choose pay to
UPI ID. Say: spell it, to hear the UPI ID letter by letter."

The phone gets a link **rebuilt from the checked fields only** (UPI ID, name, amount, note, shop
category, bill number, and a verified shop's signature fields). A web address or anything else
in the code never reaches the phone.

## Payment messages read aloud

After paying, the bank sends an SMS and the UPI app shows a notification. The phone can forward
them to SENSE, which says:

* "250 rupees paid to Sharma Stores. That matches the code you scanned."
* "Careful: the code you scanned said 250 rupees, this message says 2,500 rupees."
* "Careful: the code you scanned was for Sharma Stores, not Other Shop."
* "500 rupees received from Ram Kumar." / "The payment of 250 rupees to Sharma Stores failed..."
* For a money request: "Careful. This is a request for 5,000 rupees from ..., not money coming to
  you. If you enter your PIN, the money leaves your account."

OTP messages are ignored. Messages older than 10 minutes (SENSE was off) are not said.

**How to forward** (each posts the message text to the phone link + `/message`):

* **Android:** any SMS-forwarding app that can send a message to a web address (a "webhook"),
  for example an open-source "SMS to URL forwarder". URL: `http://<SENSE computer>:8000/pay/<secret>/message`,
  method POST, body JSON `{"text": "%message%"}` (or plain text, or a form field called `text`, `message`, `msg` or `body`).
  Filter on words like "debited", "credited", "paid", "UPI".
* **iPhone:** Shortcuts → Automation → Message, "Message contains: debited" (and one for
  "credited") → *Get Contents of URL*, method POST, Request Body JSON, key `text` = Shortcut Input.
* **By hand:** the phone page has "Tell SENSE about a payment message": paste and send.

Understood bank formats include SBI, HDFC, ICICI, Axis, Kotak, PNB and Bank of Baroda style SMS
("Sent Rs.250.00 From HDFC Bank A/C *1234 To SHARMA STORES", "UPI/P2M/4356.../RAMESH TEA STALL",
"Acct XX123 debited for Rs 250.00; SHARMA STORES credited") and app notifications ("You paid ₹250
to Sharma Stores").

## Privacy and security

* The phone link holds a long random secret. It is shown once on the dashboard and stored
  hashed. "Make a new phone link" or "Unlink phone" stops the old one. Wrong secrets count
  towards the dashboard's 15-minute lockout. The secret is never written to the server log.
* Only the kind, amount and name of a payment message are stored (never the SMS text, account
  number, balance or reference number), and they are deleted after a week.
* Everything stays on the home network. Nothing is sent to the internet.

## Files

| File | Role |
| --- | --- |
| `upi/link.py` | Reads a QR payload (UPI link or Bharat QR), rebuilds a clean link, says amounts and UPI IDs |
| `upi/scanner.py` | Finds and reads a QR code in a camera frame (OpenCV), and the "move it" hints |
| `upi/confirm.py` | Reads bank SMS / app notifications and compares them with the scanned code |
| `upi/store.py` | The tables SENSE and the dashboard share: hand-offs, payment messages, phone link |
| `upi/helper.py` | The voice commands and the per-frame scanning, wired into `sense_master.py` |
| `portal/templates/pay.html`, `portal/static/js/pay.js` | The phone page |

Tests: `python -m unittest discover -s upi/tests -t .` and `portal/tests/test_upi_phone.py`.
Real app on a clip: `python tools/smoke_run.py clip.mp4 210 "scan the qr code@30" "spell it@170"`.
