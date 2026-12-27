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
sleep 3
adb shell am crash app.sense                              # on the start page: the page with the reason must open
sleep 6
adb logcat -d -s Sense | grep -q "report page open" && echo "OK: a crash opens the page with the reason" || { echo "FAILED: no page with the reason"; failed=1; }
adb exec-out screencap -p > report.png
adb shell am force-stop app.sense
adb shell am start -W -n app.sense/.HomeActivity
sleep 45
seen() { adb logcat -d -s Sense | grep -c "$1"; }
need() { if [ "$(seen "$1")" -gt "${2:-0}" ]; then echo "OK: $3"; else echo "FAILED: $3"; failed=1; fi; }
size=$(adb shell wm size | grep -o "[0-9]*x[0-9]*" | tail -1)
x=$((${size%x*} / 2)); y=$((${size#*x} / 3))
adb shell "input tap $x $y; input tap $x $y"          # double tap
sleep 25
need "listening, en-IN" 0 "double tap listens"
need "speech model en loaded" 0 "SENSE's own speech recognition is ready"
need "microphone gives no sound\|didn't hear anything\|heard: [A-Za-z]" 0 "the microphone was open"
adb shell input swipe $x $y $x $y 1500                # press and hold
sleep 12
need "हिंदी मोड" 0 "press and hold changes the language"
adb shell input swipe $x $y $x $y 1500
sleep 8
adb shell input keyevent KEYCODE_SLEEP                    # the screen off
sleep 6
before=$(seen "pictures a second"); zero=$(seen " 0.0 pictures a second")
sleep 15
need "pictures a second" $((before + 1)) "SENSE goes on with the screen off"
[ "$(seen " 0.0 pictures a second")" -gt $((zero + 1)) ] && { echo "FAILED: no pictures with the screen off"; failed=1; }
adb shell input keyevent KEYCODE_WAKEUP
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

echo "== the phone's file, installed over version 1.1"
old="$RUNNER_TEMP/old/SENSE.apk"; new=$(ls "$RUNNER_TEMP"/SENSE-*.apk)
version() { adb shell dumpsys package app.sense | grep -o "versionName=[0-9.]*"; }
adb shell getprop ro.product.cpu.abilist
adb uninstall app.sense
if [ ! -f "$old" ]; then echo "version 1.1 is not there any more"
elif ! adb shell getprop ro.product.cpu.abilist | grep -q arm64; then echo "this emulator takes no phone files"
elif adb install "$old" && version && adb install -r "$new" && version; then echo "OK: installs over version 1.1"
else echo "FAILED: does not install over version 1.1"; failed=1; fi

log | grep "graphics chip" ; echo "== pictures"
pip install -q pillow
python - <<'P'
import base64, glob, io
from PIL import Image
for p in sorted(glob.glob("app/build/outputs/connected_android_test_additional_output/**/*.png", recursive=True)) + ["report.png", "crash.png"]:
    im = Image.open(p).convert("RGB")
    im.thumbnail((400, 860))
    b = io.BytesIO()
    im.save(b, "JPEG", quality=72)
    print("PICTURE", p.split("/")[-1], base64.b64encode(b.getvalue()).decode())
P
exit $failed
