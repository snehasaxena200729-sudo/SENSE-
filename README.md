# SENSE, online demo

SENSE is a talking helper for blind people at home. It names what is around them, guides them
from room to room, remembers where their things are, and calls for help. Their family follows
along on a dashboard.

This is that dashboard, rebuilt as a [Serverpod](https://serverpod.dev) app so that anyone can
open it. **The family, the home and the camera pictures are invented.** SENSE itself runs in the
person's home, with a real camera and microphone. None of that is here.

## What you can try

- **Now:** watch the person rest, ask for the stove, and be walked there, step by step.
- **Home:** turn the house around in 3D, move the furniture, mark a hazard, and read the exact
  directions SENSE would speak. Save the map, and the next walk follows it.
- **People:** give a visitor a name, and SENSE knows them from then on.
- **Diary:** read the day, add a note, set a reminder.
- **Emergency:** raise an SOS and end it. Nothing is sent to any phone.

Each visitor gets a private copy of the home, with no sign-up. It is deleted when they sign out,
or after a day without use.

## How it is made

| Part | Where |
| --- | --- |
| Floor plan, home map and spoken directions | `sense_online_server/lib/src/home` |
| Database tables, the invented family, the day at home | `sense_online_server/lib/src/household` |
| What the pages ask for, under `/api/` | `sense_online_server/lib/src/web` |
| The pages | `sense_online_server/web` |

The directions are a Dart version of SENSE's own Python code. The tests compare the two, word
for word.

## Run it on your computer

You need the [Serverpod CLI](https://docs.serverpod.dev) 4.2.

    cd sense_online_server
    cp config/passwords.example.yaml config/passwords.yaml
    dart pub get
    serverpod start

Then open http://localhost:8082. To run the tests, use `dart test` in the same folder.

## Put it online

From this folder:

    serverpod cloud auth login
    serverpod cloud launch

Later changes go online with `serverpod cloud deploy`.
