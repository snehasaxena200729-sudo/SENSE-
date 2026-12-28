#!/bin/bash
# The app's tests on a running emulator, then a crash on purpose: SENSE must come back by itself.
log() { adb logcat -d -s PhoneTest Sense python.stdout python.stderr AndroidRuntime TestRunner DEBUG ActivityTaskManager:W; }
APP=app.sense.phone
adb logcat -G 16M
adb logcat -c
failed=0
adb shell wm size "$2"; adb shell wm density "$3"           # the screen of the phone, see android.yml
./gradlew --no-daemon -Pabis=x86_64 :app:connectedDebugAndroidTest || failed=1
log > logcat.txt
tail -n 400 logcat.txt

echo "== crash on purpose"
adb logcat -c
adb install -r -g app/build/outputs/apk/debug/app-debug.apk
adb shell am start -W -n $APP/app.sense.HomeActivity
sleep 3
adb shell am crash $APP                              # on the start page: the page with the reason must open
sleep 6
adb logcat -d -s Sense | grep -q "report page open" && echo "OK: a crash opens the page with the reason" || { echo "FAILED: no page with the reason"; failed=1; }
adb exec-out screencap -p > report.png
adb shell am force-stop $APP
adb shell am start -W -n $APP/app.sense.HomeActivity
sleep 45
seen() { adb logcat -d -s Sense | grep -c "$1"; }
need() { if [ "$(seen "$1")" -gt "${2:-0}" ]; then echo "OK: $3"; else echo "FAILED: $3"; failed=1; fi; }
size=$(adb shell wm size | grep -o "[0-9]*x[0-9]*" | tail -1)
for _ in $(seq 1 40); do [ "$(seen "speech model en loaded")" -gt 0 ] && break; sleep 5; done     # it comes from the internet first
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
sleep 5                                                    # a slow machine needs a moment to show the app again
old=$(adb shell pidof $APP)
adb shell run-as $APP kill -9 "$old"
sleep 40
new=$(adb shell pidof $APP)
log | grep -v python.stdout | tail -n 60
adb exec-out screencap -p > crash.png
adb shell dumpsys meminfo $APP | grep -i "TOTAL PSS\|Native Heap\|Java Heap"
echo "process before: $old, after: $new"
if [ -z "$old" ] || [ -z "$new" ] || [ "$old" = "$new" ] || ! adb shell dumpsys activity services $APP | grep -q SenseService; then
  echo "SENSE did not come back"; failed=1
fi

echo "== 60 cold starts"
bad=0
for n in $(seq 1 60); do
  adb shell am force-stop $APP; adb logcat -c
  adb shell am start -W -n $APP/app.sense.HomeActivity > /dev/null
  sleep $((n % 4 + 1))                                    # closed again at different moments, also while it starts
  if [ $((n % 10)) = 0 ]; then                              # now and then it may go on until it really runs
    for _ in $(seq 1 30); do [ "$(seen "pictures a second")" -gt 1 ] && break; sleep 2; done
    [ "$(seen "pictures a second")" -gt 1 ] || { echo "start $n: SENSE does not run"; bad=$((bad + 1)); }
  fi
  adb shell pidof $APP > /dev/null && ! adb logcat -d -s AndroidRuntime DEBUG | grep -q "FATAL\|signal" ||
    { echo "start $n: closed by itself"; adb logcat -d -s AndroidRuntime DEBUG | head -30; bad=$((bad + 1)); }
done
if [ $bad = 0 ]; then echo "OK: 60 of 60 cold starts"; else echo "FAILED: $bad of 60 cold starts"; failed=1; fi

echo "== the phone's file, installed over the app that is there"
if ! adb shell getprop ro.product.cpu.abilist | grep -q arm64; then echo "this emulator takes no phone files"
elif adb install -r "$RUNNER_TEMP/SENSE.apk"; then
  echo "OK: the phone's file installs over another build"
  # The emulator translates the phone's processor code, which is slow and not the same as a phone: only told, no failure
  adb shell am force-stop $APP; adb logcat -c
  adb shell am start -W -n $APP/app.sense.HomeActivity > /dev/null
  for _ in $(seq 1 60); do [ "$(seen "[1-9] pictures a second")" -gt 1 ] && break; sleep 3; done
  if [ "$(seen "[1-9] pictures a second")" -gt 1 ]; then echo "OK: the phone's own file runs (translated)"
  else echo "NOTE: the phone's own file did not run on the translated processor"; adb logcat -d -s Sense AndroidRuntime DEBUG | tail -n 25; fi
else echo "FAILED: the phone's file does not install over another build"; failed=1; fi

if [ "$1" = 36 ]; then
  echo "== the installer"
  bash tests/installer.sh "$RUNNER_TEMP/SENSE.apk" "$RUNNER_TEMP/SENSE-installer.apk" || failed=1
fi

log | grep "graphics chip" ; echo "== pictures"
pip install -q pillow
python - <<'P'
import base64, glob, io
from PIL import Image
for p in sorted(glob.glob("app/build/outputs/connected_android_test_additional_output/**/*.png", recursive=True)) + ["report.png", "crash.png"] + glob.glob("installer.png"):
    im = Image.open(p).convert("RGB")
    im.thumbnail((400, 860))
    b = io.BytesIO()
    im.save(b, "JPEG", quality=72)
    print("PICTURE", p.split("/")[-1], base64.b64encode(b.getvalue()).decode())
P
exit $failed
