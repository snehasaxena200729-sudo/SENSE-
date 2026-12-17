# Routine reminders

    "Remind me to take my medicine at 9 PM."
    → "Okay. I'll remind you to take your medicine at 9 PM."
    ... at 9 PM ...
    → "Reminder: take your medicine. Say done to dismiss it, or snooze for 10 minutes."
    "Done."  → "Okay."

## What you can say

| Say | What happens |
| --- | --- |
| "Remind me to take my medicine at 9 PM", "Remind me at 9:30 to call mom" | One reminder at that time. "At 7" without AM/PM means the next 7 o'clock |
| "Remind me in 10 minutes to drink water", "in half an hour", "in an hour", "in 2 hours" | One reminder after that long |
| "Remind me tomorrow at 7 to call papa" | Tomorrow |
| "Remind me every day at 8 AM to take my tablet", "every evening at 6" | Every day |
| "Remind me to call mom" | SENSE asks "When should I remind you?"; answer "at 9 PM" or "in 10 minutes" |
| Hinglish: "9 baje dawai lene ki yaad dilana", "10 minute baad paani peene ki yaad dilao", "roz subah 8 baje dawai ki yaad dilana", "kal subah 7 baje ..." | The same (subah = morning, shaam/raat = evening/night, roz = every day, kal = tomorrow) |
| Hindi: "मुझे 9 बजे दवाई की याद दिलाना", "रोज़ सुबह 8 बजे दवाई लेने की याद दिलाना", "10 मिनट बाद पानी पीने की याद दिलाओ", "हो गया" | The same. In Hindi or Hinglish mode SENSE answers in Hindi with Lekha: "ठीक है। मैं आपको रात 9 बजे दवाई की याद दिलाऊँगी।", "याद दिला रही हूँ: दवाई। हो जाए तो 'हो गया' कहिए।" |
| "What are my reminders?" | Lists them (up to 5) |
| "Cancel the medicine reminder", "Cancel reminder" (when there is one), "Cancel all reminders" | Cancels. The record is kept in the database (marked cancelled), nothing is deleted |
| While a reminder is being said: "done", "okay", "got it", "I took it", "ho gaya" | Stops it. An every-day reminder comes back tomorrow |
| While a reminder is being said: "snooze", "later", "remind me again in 5 minutes" | Moves it (10 minutes by default) |

## From the guardian dashboard

The dashboard has a **Reminders** page:
- It lists what is coming up, and which reminders were done, cancelled or missed.
- A guardian can add a reminder for the user (what, time, today / tomorrow / every day) or cancel one.
- SENSE says a new one aloud once within a few seconds: "Your guardian added a reminder: take your medicine, every day at 9 PM." It then says it again at that time.

## How it behaves

- **Never over a safety warning.** A reminder waits while SENSE is speaking,
  while the microphone is open, and while a hazard warning is waiting or was
  said in the last 2 seconds. Unlike other news, it is never dropped: it is said
  at the first quiet moment.
- **Said up to 3 times**, 5 minutes apart, until you say "done".
- **Survives restarts** (table `reminders` in `sense_memory.db`). If SENSE was
  off when a reminder was due, the start greeting mentions one missed in the
  last 2 hours: "You missed a reminder at 9 PM: take your medicine."
- **Local only.** No internet, no calendar account. Uses the Mac's clock and time zone.

## Limits

- The list of reminders ("what are my reminders?", "मेरे रिमाइंडर") is spoken
  in English, also in Hindi mode. Every other reminder sentence is in Hindi.
- Only "every day" repeats (not "every Monday").
- The reminder is spoken, not shown, so SENSE must be running. Use the phone's
  own alarm for anything critical, such as a medicine that must not be missed.

## Tests

    python -m unittest reminders.tests.test_reminders     # 19 tests
    python tools/stress_reminders.py                      # 10,000 random cases

The stress test covers:
- wordings, with the task and time checked exactly;
- SENSE's other commands, which must never become reminders;
- random timelines, where a reminder is never said early, is never late once
  SENSE may speak, and is said at most 3 times a day.
