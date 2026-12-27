#!/bin/bash
# Installs published app files the way a person does: opened from Downloads, through Android's own install screen.
cd "$RUNNER_TEMP/apk"
version() { adb shell dumpsys package app.sense.phone | grep -m1 -o "versionName=[0-9.]*" || echo "not installed"; }
screen() { adb shell uiautomator dump /sdcard/ui.xml > /dev/null 2>&1; adb shell cat /sdcard/ui.xml | grep -o 'text="[^"]*"' | grep -v 'text=""' | tr '\n' ' '; echo; }
tap() {   # tap <words on the button>
  adb shell uiautomator dump /sdcard/ui.xml > /dev/null 2>&1
  adb shell cat /sdcard/ui.xml | python3 -c '
import re, sys
for m in re.finditer(r"<node[^>]*>", sys.stdin.read()):
    n = m.group(0)
    if re.search(r"text=\"(%s)\"" % sys.argv[1], n, re.I):
        x1, y1, x2, y2 = map(int, re.search(r"bounds=\"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", n).groups())
        print((x1 + x2) // 2, (y1 + y2) // 2); break' "$1" | while read -r x y; do adb shell input tap "$x" "$y" < /dev/null; echo "tapped $1"; done
}
by_hand() {   # by_hand <file>: opens it with the install screen and prints what the screen says
  adb push "$1" /data/local/tmp/x.apk > /dev/null
  adb shell "rm -f /sdcard/Download/*.apk; cp /data/local/tmp/x.apk /sdcard/Download/$1; rm /data/local/tmp/x.apk"
  adb shell content call --uri content://media --method scan_file --arg "/storage/emulated/0/Download/$1" > /dev/null
  sleep 3
  id=$(adb shell "content query --uri content://media/external/file --projection _id:_display_name" | grep "$1" | tail -1 | grep -o "_id=[0-9]*" | cut -d= -f2)
  adb logcat -c
  adb shell am start -a android.intent.action.VIEW -d "content://media/external/file/$id" -t application/vnd.android.package-archive --grant-read-uri-permission
  sleep 12; adb shell dumpsys activity activities | grep -m2 "topResumedActivity\|ResumedActivity"; adb logcat -d | grep -i "InstallStart\|InstallStaging\|packageinstaller\|Permission Denial\|SecurityException" | head -12; screen; tap "install|update|continue|install anyway"
  for _ in $(seq 1 16); do sleep 5; s=$(screen); echo "$s" | grep -qi "not installed\|app installed\|updated\|open\"" && break; done
  echo "SCREEN SAYS: $s"
  tap "done|ok|close"
  adb logcat -d | grep -i "INSTALL_\|PackageInstaller.*fail\|signature\|PackageManager.*app.sense" | tail -6
  adb shell am force-stop com.google.android.packageinstaller; adb shell input keyevent HOME
  echo "NOW: $(version)"
}
adb shell getprop ro.build.version.release; adb shell getprop ro.product.cpu.abilist
adb shell pm list packages | grep -i installer
adb shell appops set com.android.shell REQUEST_INSTALL_PACKAGES allow
adb shell settings put global verifier_verify_adb_installs 0
failed=0
installed() { adb shell pm list packages | tr -d '\r' | grep -qx "package:$1"; }
say() { if [ "$1" = 0 ]; then echo "OK: $2"; else echo "FAILED: $2"; failed=1; fi; }
for old in v1.1 v1.2.24; do
  echo "== next to $old"; adb install $old.apk; by_hand new.apk
  installed app.sense.phone && installed app.sense; say $? "installs through the phone's own install screen while $old is still there"
  adb uninstall app.sense.phone; adb uninstall app.sense
done
echo "== a phone without SENSE"; by_hand new.apk; installed app.sense.phone; say $? "installs on a phone without SENSE"
adb shell pm grant app.sense.phone android.permission.CAMERA
adb shell dumpsys package app.sense.phone | grep -E "versionName|primaryCpuAbi|codePath"
adb uninstall app.sense.phone
echo "== 100 times"; good=0
for n in $(seq 1 100); do
  adb install new.apk > /tmp/said 2>&1 && adb uninstall app.sense.phone > /dev/null && good=$((good + 1)) || { echo "time $n"; cat /tmp/said; adb uninstall app.sense.phone; }
done
[ $good = 100 ]; say $? "$good of 100 installations"
exit $failed
