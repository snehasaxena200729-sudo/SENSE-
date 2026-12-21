# Daily memory diary

"Tell me about my day" and SENSE tells you, in time order, what it wrote down today:

> Here is your day so far. At 9:02 AM, you took your medicine. At 11 AM, you noted: you paid the
> milkman 60 rupees. At 1:05 PM, you paid 250 rupees to Sharma Stores. At 4 PM, Riya was here.
> At 6 PM, the reminder to call mom got no answer. Altogether, you paid 310 rupees today.

## What you can say

| Say | What SENSE does |
| --- | --- |
| "Tell me about my day" / "How was my day?" / "What did I do today?" / "Read my diary" / "Aaj kya kya hua?" / "Mera din kaisa raha?" / "आज क्या हुआ?" | Says the day so far, six sentences at a time |
| "Tell me more" / "Aur batao" | The next six (for 3 minutes after) |
| "How was yesterday?" / "Kal kya hua tha?" | Yesterday |
| "Did I take my medicine?" / "Kya maine dawai li?" | "Yes. At 9:02 AM, you took your medicine." or "Not yet. Your reminder to take your medicine is at 9 PM." or which reminder got no answer |
| "How much did I spend today?" / "Aaj kitne paise diye?" | The total and each payment |
| "Note that I paid the milkman 60 rupees" / "Add to my diary: ..." / "Diary mein likho ..." | Writes a note into today. "Add to my diary" alone asks what to write |
| "Delete my diary notes" | Deletes today's notes |
| "Tell me about my day every night at 9" / "Roz raat 9 baje diary sunana" | Says the day once every evening (5 PM to midnight) |
| "Stop reading my diary at night" | Turns that off |

## Where it comes from

The diary only **reads** what SENSE already keeps, so nothing new is recorded about the home:

| Entry | Source |
| --- | --- |
| Reminder done / no answer / missed while SENSE was off | `reminder_log` (new, written by `reminders/`; every-day reminders kept no record of a finished day before) |
| People it recognised by face, split into visits 45 minutes apart; "on and off" after 3 visits | `events` + `face_profiles` (only sightings after the face was taught) and strangers a guardian named later |
| Unfamiliar people, grouped by the hour | `unknown_people` |
| Paid, received, refund, failed, money request | `upi_confirmations` (payment messages from the phone) |
| A payment opened on the phone with no bank message within 20 minutes | `upi_handoffs`: said as "no message that it went through", never as paid |
| Emergency alerts | `sos_alerts` |
| Notes (voice or dashboard) | `diary_notes` (new) |

## Rules

* It never guesses: an unanswered medicine reminder is never "taken", an opened payment is never "paid".
* The nightly diary is off by default. When on, it is said once a day, only when SENSE is silent, no
  safety warning is waiting, no guidance is running and SENSE is not in quiet mode; not if you asked for
  the diary in the hour before, and not more than 3 hours late.
* Hindi and Hinglish: every diary sentence has a translation (`diary/hindi.py`), so the whole reply is
  said with the Hindi voice; names, tasks and notes stay as you said them.
* Dashboard: **Daily Diary** page with the timeline for any of the last 60 days, the words SENSE says,
  a guardian note ("your guardian noted: ..."), and the nightly setting.

## Checks

```bash
python -m unittest discover -s diary/tests -t .
python tools/stress_diary.py        # 10,000 random cases
```
