#!/bin/bash
# The app's tests on a running emulator, then a crash on purpose: SENSE must come back by itself.
log() { adb logcat -d -s PhoneTest Sense python.stdout python.stderr AndroidRuntime TestRunner DEBUG ActivityTaskManager:W; }
adb logcat -G 16M
adb logcat -c
failed=0
./gradlew --no-daemon -Pabis=x86_64 connectedDebugAndroidTest || failed=1
log > logcat.txt
tail -n 400 logcat.txt

echo "== crash on purpose"
adb logcat -c
adb install -r -g app/build/outputs/apk/debug/app-debug.apk
adb shell am start -W -n app.sense/.HomeActivity
sleep 45
old=$(adb shell pidof app.sense)
adb shell run-as app.sense kill -9 "$old"
sleep 40
new=$(adb shell pidof app.sense)
log | grep -v python.stdout | tail -n 60
adb exec-out screencap -p > crash.png
adb shell dumpsys meminfo app.sense | grep -i "TOTAL PSS\|Native Heap\|Java Heap"
echo "process before: $old, after: $new"
if [ -z "$old" ] || [ -z "$new" ] || [ "$old" = "$new" ] || ! adb shell dumpsys activity services app.sense | grep -q SenseService; then
  echo "SENSE did not come back"; failed=1
fi

echo "== pictures"
pip install -q pillow
python - <<'P'
import base64, glob, io
from PIL import Image
for p in sorted(glob.glob("app/build/outputs/connected_android_test_additional_output/**/*.png", recursive=True)) + ["crash.png"]:
    im = Image.open(p).convert("RGB")
    im.thumbnail((400, 860))
    b = io.BytesIO()
    im.save(b, "JPEG", quality=72)
    print("PICTURE", p.split("/")[-1], base64.b64encode(b.getvalue()).decode())
P
exit $failed
