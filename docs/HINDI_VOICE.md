# Hindi and Hinglish voice

SENSE can be asked questions in Hindi (Devanagari) or Hinglish (Roman Hindi), and can answer
in Hindi with the macOS voice **Lekha**. English works exactly as before, and English stays the default.

## Any wording (hindi_translate.py)

The word list below only knows the sentences somebody thought of. With the translator installed, SENSE
translates the **whole** Hindi or Hinglish sentence into English on the laptop, and the English sentence takes
the path an English question takes. Answers that have no hand-written Hindi are translated back.

```bash
pip install ctranslate2 sentencepiece
python -m hindi_translate prepare                                # once, about 1.3 GB, then no internet is needed
python -m hindi_translate "मुझे अपना फोन कहीं नहीं मिल रहा"         # what SENSE makes of a sentence
```

* **Emergencies never wait for it.** The SOS words are fixed and checked first. A fall or an injury that has just
  happened is one too ("main gir gayi hoon", "mujhe chot lagi hai"); "phone gir gaya" and "kal main gir gayi thi" are not.
* **Warnings are never machine translated.** They come from the checked table, or are said in English. So do "reach out"
  and the other find-my-things cues, money and medicine.
* **A reply must keep its facts.** If a number, left / right, in front / behind or a "not" is missing from the Hindi, the
  English sentence is said instead.
* **A slip never deletes anything.** "Forget" and "rename" need the Hindi word for it in what was said.
* The models (IndicTrans2 by AI4Bharat, MIT licence) run in their own process on the processor: about 0.2 s for a sentence
  and 1.5 GB of memory. The camera loop never waits for them. Without them, the word list works as before.

## Switching language

| How | What to do |
| --- | --- |
| Voice | Press space and say **"Hindi mode"**, **"Hinglish mode"** or **"English mode"** (also "हिंदी मोड", "हिंदी में बोलो", "English mein bolo") |
| Dashboard | Settings → How Sense speaks → Language |
| Terminal | `python -m language_config set hindi` (or `english`, `hinglish`); `python -m language_config show` |

The choice is saved in the `voice_language` setting and kept between runs. SENSE never
switches language on its own.

**Voices.** Hindi and Hinglish are both spoken by Lekha from Devanagari text. (Roman Hinglish read
aloud, by Lekha or an English voice, was hard to understand in the first Mac test.) If you
download **Lekha (Enhanced)** or **Lekha (Premium)**, SENSE uses it automatically; it sounds much
clearer. English uses the Mac's **System voice**, as it always has. To keep SENSE's English voice fixed even when
the System voice is changed:

```bash
python -m language_config english-voice Samantha   # any name from: say -v '?'
python -m language_config english-voice            # back to the System voice
```

**Names in Hindi script.** Whisper writes names in Devanagari in Hindi mode ("शनेहा कहा है?").
SENSE matches them against the people and items it already knows ("शनेहा" sounds like "Sneha"), so
"where is Sneha" works. A name it doesn't know is never invented: SENSE asks you to repeat. To
introduce a **new** person, say "This is <name>" in English mode.

| Mode | Listening (Whisper) | Answers |
| --- | --- | --- |
| English | `tiny`, as before | English, default voice, as before |
| Hindi | `small`, picks English or Hindi for each question | Hindi (Devanagari) with Lekha |
| Hinglish | `small`, picks English or Hindi for each question | Hindi with everyday English words ("गार्डियन", "इमरजेंसी", "मेमोरी"), spoken by Lekha |

**Questions in Hindi or Hinglish work in every mode.** If the transcript contains Devanagari or a Hindi word,
it is understood. The mode only changes the Whisper model and the answer language.

**English still works in Hindi mode.** For each question Whisper decides whether it is English or Hindi
(Urdu counts as Hindi). Forcing Hindi, as the first version did, turned "English mode" and
"where is Sneha" into Devanagari nonsense.

**Speed and the camera.** Whisper runs once per question at temperature 0 with at most 96 tokens, so noise can't send it
into a long "पर पर पर…" loop. Repeated-word and silence hallucinations are dropped ("I didn't
hear a question"). While Whisper runs it uses half the CPU cores, leaving the rest for the camera, and
then gives them back. If answers are still too slow, `base` is about twice as fast:
`python -c "import memory_db; memory_db.set_setting('whisper_model_hindi', 'base')"`.

## What you can say

| Hindi | Hinglish | SENSE runs |
| --- | --- | --- |
| मेरा फोन कहाँ है? | Mera phone kahan hai? | where is my phone |
| मेरी चाबी कहाँ है? | Meri chabi kahan hai? | where is my keys |
| दरवाज़ा कहाँ है? | Darwaza kahan hai? | where is the door |
| मेरी बोतल ढूंढो | Meri botal dhundo | find my bottle |
| मुझे मदद चाहिए / मेरी मदद करो / बचाओ | Mujhe madad chahiye / Meri madad karo | **SOS** (as "I need help") |
| यह क्या है? | Ye kya hai? | what is this |
| कितनी कुर्सियाँ हैं? | Kitne log hain? | how many chairs / people |
| क्या बदला? | Kya badla? | what changed |
| बताओ यह कैसा है | Batao ye kaisa hai | describe this |
| यह मेरी बोतल है, याद रखना | Ye mera phone hai | this is my bottle / phone (teaches it) |
| आसपास क्या है? | Kya dikh raha hai? | what do you see |
| मैं कहाँ हूँ? | Main kahan hoon? | where am I |
| रुको | Ruko | stop looking |

Objects: phone (फोन), bottle (बोतल/botal), keys (चाबी/chabi), chair (कुर्सी/kursi), table (मेज/mez),
door (दरवाज़ा/darwaza), bag (बैग), bed (बिस्तर/bistar), shoes (जूते/joote), glasses (चश्मा/chashma),
plus cup, book (किताब), laptop, remote, mouse, stairs (सीढ़ियाँ), sofa. Common spelling variants
(kahaan/kaha/kidhar, fone, darwaja, ज़/ज, कहाँ/कहां) are understood. "Mera / meri / apna" becomes
"my", so personal items ("my bottle") work as in English.

If the words are clearly Hindi but SENSE cannot tell what you want, it says
"Sorry, I did not understand. Please say it again." (in your language) instead of guessing.

## How it works (and why English cannot break)

```
Whisper text ──> multilingual_commands.normalise() ──> English command ──> the existing answer_voice_query() path
                    English text: returned unchanged
English sentence ──> multilingual_tts.say_command() ──> say -v Lekha <Hindi>   (Hindi mode, everything known)
                                                    └─> say -r <rate> <English> (otherwise: the old command)
```

* **One execution path.** Hindi is rewritten into the English sentence SENSE already understands, before
  SOS, OCR, questions, rooms and memory. Nothing else in SENSE was changed. Database names are never
  translated.
* **English is untouched.** A test feeds more than 900 English phrases (all intent phrases plus every
  sentence in the existing tests and stress tools) through the normaliser and checks each comes back
  byte for byte identical. In English mode the `say` command and the Whisper call are the same as before.
* **Safety first.** Warnings are translated by a table lookup in memory (well under 1 ms, no
  network, no model). Priority, cooldowns, duplicate suppression and "no talking over" are still decided by
  `notifier.py`, before any language code runs. A warning is spoken in Hindi only when every part of it is
  known (object, direction, distance). Otherwise, or if Lekha is missing or fails to start, the original
  English sentence is spoken. A warning is never dropped or delayed because of the language.
* **Two threads.** No thread was added. The voice list (`say -v ?`) is read by a short background
  *process* and polled without waiting. Until it answers, English is used.
* **One Whisper model in memory.** When switching tiny ↔ small, the other model is released first.
  If the `small` model cannot load (for example, it was never downloaded and there is no internet),
  that question falls back to `tiny`.

### What is spoken in Hindi today

| Spoken in Hindi / Hinglish | Still English (falls back) |
| --- | --- |
| Hazard warnings: "Careful, a chair on your left, about 3 feet away", "Stop. Something is right in front of you", stairs, "Door detected …", door distance updates | Warnings that name a person ("Careful, Sneha …") or an object not in the table |
| Where-is answers: "I can see …", "I saw … 3 minutes ago. It is probably still there", "I last saw … but …", turn hints, "next to the laptop", known rooms (kitchen, bedroom, …) | Answers with custom names ("your white bottle"), unknown rooms, the whereabouts module's anchored answers, notes from the personal-items module |
| "I see …" / "Currently, I see …" lists with distances | Find-mode guidance cues, OCR reading, the local AI answers |
| SOS replies and delivery results, listening errors, quiet/normal/verbose, slower/faster, mode switch | Startup greeting, people-introduction dialogue, rename/forget confirmations |

Adding more is one line in `multilingual_tts.FIXED` or one pattern in `PATTERNS`, with a test.

## Setting up the Mac (one time)

1. **Install Lekha:** System Settings → Accessibility → Spoken Content → System voice → Manage Voices →
   Hindi → Lekha. Check it in Terminal:
   ```bash
   say -v '?' | grep -i lekha
   say -v Lekha "आपके सामने दरवाज़ा है।"
   ```
2. **Download Whisper `small` once (about 460 MB),** with internet:
   ```bash
   python -c "import whisper; whisper.load_model('small')"
   ```
3. **Measure the speed on this Mac** (see the trade-off below):
   ```bash
   python tools/whisper_benchmark.py
   ```

## The Whisper trade-off (please measure before relying on it)

`tiny` is fast but poor at Hindi. `small` is much better at Hindi, but it is about **6 times bigger**:

| Model | Parameters | Download | Memory (Whisper README) | Speed (Whisper README, relative to large) |
| --- | --- | --- | --- | --- |
| tiny (English mode, unchanged) | 39 M | ~75 MB | ~1 GB | ~10× |
| base | 74 M | ~140 MB | ~1 GB | ~7× |
| small (Hindi default) | 244 M | ~460 MB | ~2 GB | ~4× |

So `small` is roughly 2–3 times slower than `tiny`. The README figures are GPU numbers, and a laptop CPU
can differ, which is why the benchmark below matters.

**Measured on the SENSE MacBook Air (15 Dec 2026):** `small` loads in 2.0 s and transcribes a 5-second
question in about 1.7 s, using about 1.1 GB more memory than `tiny`. SpeechRecognition 3.18 (installed
there) reloads the model on every `recognize_whisper` call, so Hindi mode loads its model **once** and
reuses it (`language_config.WhisperCache`). Only the first Hindi question pays the 2 s load. English mode
still uses `recognize_whisper` exactly as before. Run `tools/whisper_benchmark.py` to check on another Mac.
It also prints the recording's sound level and saves `benchmark_recording.wav`, so a silent or blocked
microphone is easy to spot. If a question takes more than about 3 seconds to transcribe, use `base`:

```bash
python -c "import memory_db; memory_db.set_setting('whisper_model_hindi', 'base')"
```

Allowed values are `tiny`, `base`, `small`, `medium` and `turbo`. English mode always uses `tiny`.

## Test it on the Mac

1. `python sense_master.py`, then press space and say "Hindi mode". You should hear "हिंदी मोड चालू …" in Lekha's voice.
2. Say each of these and check the terminal line `🌐 hi: '…' -> '…'`:
   "मेरा फोन कहाँ है?", "मेरी चाबी कहाँ है?", "दरवाज़ा कहाँ है?", "Mera phone kahan hai?", "Darwaza kahan hai?".
3. **SOS (sends a real alert if Telegram/SMS is set up):** "मुझे मदद चाहिए" → you should hear the emergency reply.
4. Walk towards a chair or door. The warning should be in Hindi, and just as fast as in English.
5. Remove Lekha (or set `SENSE_HINDI_VOICE=Nobody`). Warnings must still be spoken, in English.
6. Say "English mode". Everything should be exactly as before.

## Files

| File | Role |
| --- | --- |
| `multilingual_commands.py` | Hindi/Hinglish → English command, mode switch detection, Hindi silence junk |
| `hindi_translate.py` | Any wording: Hindi/Hinglish → English, and answers → Hindi, offline, in its own process |
| `multilingual_tts.py` | English sentence → Hindi/Hinglish, voice list, `say` command with English fallback |
| `language_config.py` | `voice_language` setting, Whisper options, one-model-in-memory helper, CLI |
| `tests/test_multilingual_commands.py` | spec phrases, intents, objects, spelling, ambiguity, modes, English regression corpus |
| `tests/test_multilingual_tts.py` | spec safety sentences, real alerts, fallbacks, voice list, notifier behaviour, `speak()` |
| `tools/whisper_benchmark.py` | tiny vs small speed and memory on your Mac |

Changes to existing files: `sense_master.py` (speak() picks the voice, answer_voice_query() normalises first,
the listener gets the Whisper options from the main thread), `portal/` (Language buttons and
`POST /api/settings/language`), and the README.
