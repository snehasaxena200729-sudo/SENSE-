#!/bin/bash
# SENSE's own installer on a running emulator, used as a person does: choose the zip in Downloads, then "Install".
# installer.sh <SENSE.apk> <SENSE-installer.apk>
APP=app.sense.phone
failed=0
dump() { adb shell uiautomator dump /sdcard/ui.xml > /dev/null 2>&1; adb shell cat /sdcard/ui.xml; }
screen() { dump | grep -o 'text="[^"]*"' | grep -v 'text=""' | tr '\n' ' '; echo; }
tap() {   # tap <words on the button>
  dump | python3 -c '
import re, sys
for m in re.finditer(r"<node[^>]*>", sys.stdin.read()):
    n = m.group(0)
    if re.search(r"text=\"(%s)\"" % sys.argv[1], n, re.I):
        x1, y1, x2, y2 = map(int, re.search(r"bounds=\"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", n).groups())
        print((x1 + x2) // 2, (y1 + y2) // 2); break' "$1" | while read -r x y; do adb shell input tap "$x" "$y" < /dev/null; echo "tapped $1"; done
}
wait_for() { for _ in $(seq 1 "$2"); do sleep 3; s=$(screen); echo "$s" | grep -qiE "$1" && return 0; done; return 1; }
choose() {  # choose <file>: the installer, and this file in Downloads
  adb push "$1" /data/local/tmp/x > /dev/null
  adb shell "rm -f /sdcard/Download/*; cp /data/local/tmp/x '/sdcard/Download/$(basename "$1")'; rm /data/local/tmp/x"
  adb shell content call --uri content://media --method scan_file --arg "/storage/emulated/0/Download/$(basename "$1")" > /dev/null
  adb shell am force-stop app.sense.installer
  adb shell am start -W -n app.sense.installer/.MainActivity > /dev/null
  wait_for "Choose the SENSE file" 5
  tap "Choose the SENSE file"
  if ! wait_for "$(basename "$1")" 5; then                         # another folder is shown first
    adb shell input tap 70 200; sleep 2; tap "Downloads"; wait_for "$(basename "$1")" 5
  fi
  tap "$(basename "$1")"
}
end() { if [ "$1" = 0 ]; then echo "OK: $2"; else echo "FAILED: $2. The screen says: $(screen)"; failed=1; fi; }

work=$(mktemp -d); cp "$1" "$work/SENSE.apk"; (cd "$work" && zip -q SENSE.zip SENSE.apk)
adb uninstall $APP > /dev/null
adb install -r "$2"
adb shell appops set app.sense.installer REQUEST_INSTALL_PACKAGES allow
adb shell settings put global package_verifier_user_consent -1

choose "$work/SENSE.zip"
wait_for '"(Install|Update)"' 30; tap "Install|Update"
wait_for "SENSE is installed" 40; end $? "the installer installs SENSE from the zip"
adb shell dumpsys package $APP | grep -m1 versionName
adb exec-out screencap -p > installer.png

python3 - "$work" <<'P'
import sys
data = bytearray(open(sys.argv[1] + "/SENSE.apk", "rb").read())
data[len(data) // 2:len(data) // 2 + 4096] = b"\0" * 4096
open(sys.argv[1] + "/damaged.apk", "wb").write(data)
P
adb uninstall $APP > /dev/null
choose "$work/damaged.apk"
wait_for "it is damaged" 30; end $? "a damaged file is recognised"
rm -r "$work"
exit $failed
