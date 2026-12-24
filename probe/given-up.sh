#!/usr/bin/env bash
# film-keyboard.sh <apk> <tests apk> <out folder> <mailbox.db.gz>
#
# On a running emulator with a phone's screen: the Material look with mail in
# it. The colors come from the wallpaper and follow it while the app is open, a
# press shows, the bars follow the list, and menus and questions have room for
# a finger. The package holds the Material look under both libraries' names.
set -uo pipefail
out="$3"; mailbox="$4"
here="$(dirname "$0")"
source "$here/android-lib.sh"
api="$(adb shell getprop ro.build.version.sdk | tr -d '\r')"
density="$(adb shell wm density | tr -d '\r' | sed -n 's/.*: //p' | tail -1)"
note "API $api, $(adb shell wm size | tr -d '\r'), density $density"

px() { echo $(($1 * density / 160)); }
insets() {
  local all
  all="$(adb shell dumpsys window | tr -d '\r')"
  top="$(grep -oE '(statusBars|ITYPE_STATUS_BAR)[^[]*frame=\[0,0\]\[[0-9]+,[0-9]+\]' <<< "$all" | head -1 | sed -E 's/.*,([0-9]+)\]$/\1/')"
  bottom="$(grep -oE '(navigationBars|ITYPE_NAVIGATION_BAR)[^[]*frame=\[0,[0-9]+\]' <<< "$all" | head -1 | sed -E 's/.*,([0-9]+)\]$/\1/')"
  note "the app's part of the screen goes from ${top:=0} to ${bottom:=0}"
}
# A place in the app, in the app's own pixels: from its top, or below 0 from
# its bottom.
at() {
  if (($2 >= 0)); then echo "$(px "$1") $((top + $(px "$2")))"; else echo "$(px "$1") $((bottom + $(px "$2")))"; fi
}
tap() {
  local x y
  read -r x y < <(at "$1" "$2")
  adb shell input tap "$x" "$y"
  sleep "${3:-1.5}"
}
back() { adb shell input keyevent KEYCODE_BACK; sleep "${1:-1.5}"; }
color() {
  adb shell cmd overlay lookup --user 0 android "android:color/system_$1" 2>&1 | tr -d '\r' | tail -1
}
# What the look takes for a role, by the system's own names (m3.slint).
role() {
  local name="$1" scheme="$2"
  if ((api >= 34)); then color "${name}_$scheme"; return; fi
  ((api >= 31)) || return 0
  case "$name-$scheme" in
    primary-light) color accent1_600 ;;
    primary-dark) color accent1_200 ;;
    primary_container-light) color accent1_100 ;;
    primary_container-dark) color accent1_700 ;;
  esac
}
draws() {
  local found
  [[ -n "$2" ]] || return 1
  found="$(python3 "$here/color.py" "$out/$1.png" "$2")"
  note "$1 has $found of $2"
  ((${found%% *} > ${3:-2000}))
}
# The color of a place in a picture.
pixel() { python3 "$here/pixel.py" "$out/$1.png" "$2" "$3"; }
instrument() {
  adb shell am instrument -w -e class com.flectar.mail.WallpaperColorsTest \
    com.flectar.mail.test/androidx.test.runner.AndroidJUnitRunner 2>&1 | tr -d '\r' > "$out/instrument-$1.log"
  check "the instrumented test, $1" grep -q '^OK (' "$out/instrument-$1.log"
}
choose() {
  adb shell "settings put secure theme_customization_overlay_packages '{\"android.theme.customization.system_palette\":\"$1\",\"android.theme.customization.color_source\":\"preset\",\"android.theme.customization.theme_style\":\"TONAL_SPOT\"}'"
}
night() {
  adb shell cmd uimode night "$1" >> "$out/probe.log" 2>&1
  sleep 5
}
# Waits for a color of the system's to differ from $2 and prints it.
changed() {
  local now
  for _ in $(seq 1 40); do
    now="$(role "$1" "$3")"
    [[ -n "$now" && "$now" != "$2" ]] && { echo "$now"; return 0; }
    sleep 1
  done
  echo "$now"
  return 1
}
in_front() { [[ "$(adb shell dumpsys activity activities | grep -E 'mResumedActivity|topResumedActivity|ResumedActivity')" == *"$pkg/"* ]]; }
relaunched() {
  for _ in $(seq 1 25); do
    adb logcat -d > "$out/logcat-relaunch.txt"
    grep -q 'finishDrawing of relaunch' "$out/logcat-relaunch.txt" && return 0
    [[ -n "$(adb logcat -b events -d | grep -E 'wm_relaunch(_resume)?_activity.*com.flectar.mail')" ]] && return 0
    sleep 1
  done
  return 1
}
# Between the clock and the camera.
strip() { pixel "$1" "$(px 120)" "$((top / 2))"; }
# Where the keyboard starts on the screen, or nothing while it's away.
keyboard_top() {
  adb shell dumpsys window | tr -d '\r' | grep -E 'type=(ime|ITYPE_IME) ' | grep 'visible=true' | head -1 |
    sed -nE 's/.*[^e][fF]rame=\[0,([0-9]+)\].*/\1/p'
}
# Its left, top, right and bottom, on a phone held sideways too.
keyboard_frame() {
  adb shell dumpsys window | tr -d '\r' | grep -E 'type=(ime|ITYPE_IME) ' | grep 'visible=true' | head -1 |
    sed -nE 's/.*[^e][fF]rame=\[(-?[0-9]+),([0-9]+)\]\[([0-9]+),([0-9]+)\].*/\1 \2 \3 \4/p'
}
# How high it stands, 0 while it's away.
keyboard_height() {
  local from="" to=""
  read -r _ from _ to <<< "$(keyboard_frame)" || true
  echo "$((${to:-0} - ${from:-0}))"
}
# Whether the second picture has more in it than the first, above that height.
shows_more() {
  python3 - "$out/$1.png" "$out/$2.png" "$3" <<'PY' | tee -a "$out/probe.log"
import sys
from PIL import Image, ImageChops
a, b = (Image.open(p).convert("L") for p in sys.argv[1:3])
box = (0, 0, a.width, max(1, int(sys.argv[3])))
n = sum(p > 40 for p in ImageChops.difference(a.crop(box), b.crop(box)).getdata())
print("==", n, "pixels changed above", sys.argv[3])
sys.exit(0 if n > 800 else 1)
PY
  return "${PIPESTATUS[0]}"
}
# The emulator's own keyboard can take every touch while it shows nothing, so
# it is away as a whole where none is meant to be there.
keyboards_away() {
  local keyboard
  for keyboard in "${keyboards[@]}"; do
    adb shell ime disable "$keyboard" >> "$out/install.log" 2>&1
    adb shell pm disable-user --user 0 "${keyboard%%/*}" >> "$out/install.log" 2>&1
  done
  # Some systems bring their own keyboard back at once.
  adb shell settings put secure show_ime_with_hard_keyboard 0
  sleep 2
}
# Waits for the keyboard to stand on the screen and says where it starts.
keyboard_stands() {
  local over
  for _ in $(seq 1 25); do
    over="$(keyboard_top)"
    [[ -n "$over" ]] && ((over < bottom)) && { echo "$over"; return 0; }
    sleep 1
  done
  return 1
}
# The bar with Send stands on the same ground as the head, unlike the text.
send_stands_above() {
  local picture="$1" over="$2" head foot
  head="$(pixel "$picture" "$(px 200)" "$((top + $(px 6)))")"
  foot="$(pixel "$picture" "$(px 4)" "$((over - $(px 6)))")"
  note "$picture: the head is $head, and right above the keyboard is $foot"
  check "$picture: the bar with Send stands right above the keyboard" test "$head" = "$foot"
  check "$picture: and not the text" test "$foot" != "$(pixel "$picture" "$(px 4)" "$((over - $(px 90)))")"
}
# The strip behind the status bar has the bar's color, and that is a role's.
bars() {
  local picture="$1" name="$2" strip bar
  strip="$(strip "$picture")"
  bar="$(pixel "$picture" "$(px 5)" "$((top + $(px 5)))")"
  note "$picture: the strip is $strip, the bar $bar, $name is $(color "$name")"
  check "$picture: the strip behind the status bar goes with the bar" test "$strip" = "$bar"
  ((api < 34)) || check "$picture: the bar is $name" test "$bar" = "$(color "$name" | sed -E 's/^#(ff)?/#/')"
}
# Whether Subject holds what was typed: its hint reaches further than "Launch".
written() {
  python3 - "$out/$1.png" "$(px 160)" "$((top + $(px 158)))" "$(px 215)" "$((top + $(px 176)))" <<'PY'
import sys
from PIL import Image
im = Image.open(sys.argv[1]).convert("L").crop(tuple(map(int, sys.argv[2:6])))
light = max(im.getdata())
sys.exit(1 if sum(p < light - 60 for p in im.getdata()) > 30 else 0)
PY
}
# Whether the answer of the open question that destroys has the color $2.
answer_is() {
  local found
  [[ -n "$2" ]] || return 1
  found="$(python3 - "$out/$1.png" "$2" "$(px 300)" "$((top + $(px 460)))" "$(px 370)" "$((top + $(px 500)))" <<'PY'
import sys
from PIL import Image
want = tuple(bytes.fromhex(sys.argv[2][-6:]))
im = Image.open(sys.argv[1]).convert("RGB").crop(tuple(map(int, sys.argv[3:7])))
print(sum(all(abs(a - b) <= 6 for a, b in zip(p, want)) for p in im.getdata()))
PY
)"
  note "the answer in $1 has $found pixels of $2"
  ((found > 40))
}

# Writes a subject and asks to discard the message: a menu, then a question.
open_question() {
  tap 326 -108 2.5
  tap 200 167 1
  adb shell input text "Launch"
  sleep 1.5
  shot "$1-composer"
  check "$1: what is typed after a tap on Subject arrives there" written "$1-composer"
  tap 385 -27 1.5
  shot "$1-composer-menu"
  tap 260 -80 1.5
  shot "$1-question"
}

# The emulator's own apps can hang while it starts, and a box about that lies
# over the app.
quiet() {
  for _ in 1 2 3 4 5; do
    [[ "$(adb shell dumpsys window)" == *'Application Not Responding'* ]] || return 0
    note "a box about an app of the emulator's closes"
    adb shell am broadcast -a android.intent.action.CLOSE_SYSTEM_DIALOGS >> "$out/probe.log" 2>&1
    sleep 2
  done
}
adb shell settings put global hide_error_dialogs 1
adb shell cmd uimode night yes > /dev/null 2>&1
sleep 2
adb shell cmd uimode night no > /dev/null 2>&1

install_fresh "$1"
adb install -r "$2" >> "$out/install.log" 2>&1
((api < 33)) || adb shell pm grant "$pkg" android.permission.POST_NOTIFICATIONS
instrument default
# Text comes from adb, so that no keyboard covers the page. One comes back
# for the page about it.
for keyboard in $(adb shell pm list packages -d | tr -d '\r' | sed -n 's/^package://p' | grep -i inputmethod); do
  adb shell pm enable "$keyboard" >> "$out/install.log" 2>&1
done
sleep 3
mapfile -t keyboards < <(adb shell ime list -a -s | tr -d '\r')
note "the keyboards: ${keyboards[*]}"
keyboards_away

note "the first start, in Flectar Mail's own choice"
launch
finished
stop
save_look material
python3 - "$mailbox" "$out/seed.db" <<'PY'
import gzip, json, shutil, sqlite3, sys
with gzip.open(sys.argv[1]) as source, open(sys.argv[2], "wb") as target:
    shutil.copyfileobj(source, target)
con = sqlite3.connect(sys.argv[2])
con.execute("INSERT OR REPLACE INTO app_settings (key, value) VALUES ('settings', ?)", (json.dumps({"undoSendSeconds": 10, "theme": "system"}),))
con.commit(); con.close()
PY
adb push "$out/seed.db" /data/local/tmp/seed.db >> "$out/install.log" 2>&1
adb shell "run-as $pkg sh -c 'rm -f files/data/flectar-mail.db-wal files/data/flectar-mail.db-shm; cp /data/local/tmp/seed.db files/data/flectar-mail.db'"
rm "$out/seed.db"; files
adb shell cmd uimode night no >> "$out/probe.log" 2>&1
launch
check "the Material library alone is loaded" material
check "the start finishes" finished
sleep 6
quiet
insets
shot 01-list-light
if ((api >= 31)); then
  check "the button to write has the wallpaper's color, light" draws 01-list-light "$(role primary_container light)"
  bars 01-list-light surface_light
fi

if ((api < 30)); then top="$(px 24)"; bottom=$((2400 - $(px 48))); fi
note "the on-screen keyboard"
adb shell settings put secure show_ime_with_hard_keyboard 1
for keyboard in "${keyboards[@]}"; do
  [[ "$keyboard" == *[Vv]oice* ]] && continue
  adb shell pm enable "${keyboard%%/*}" >> "$out/install.log" 2>&1
  sleep 3
  adb shell ime enable "$keyboard" >> "$out/install.log" 2>&1
  adb shell ime set "$keyboard" >> "$out/install.log" 2>&1
  break
done
if ((api >= 30)); then
  stands() { [[ -n "$(keyboard_frame)" ]]; }
else
  stands() { [[ "$(adb shell dumpsys input_method)" == *mInputShown=true* ]]; }
fi
away() { ! stands; }
stands_soon() { for _ in $(seq 1 20); do stands && return 0; sleep 1; done; return 1; }
rows() { adb shell dumpsys input_method | tr -d '\r' | grep -E '^ *#[0-9]+|reason=|time=' | tail -"${1:-24}" >> "$out/ime-history.txt"; echo "---- $2" >> "$out/ime-history.txt"; }
# The mailbox, read from a copy of its files.
ask() {
  local copy _
  for _ in 1 2 3 4; do
    copy="$(mktemp -d)"
    adb exec-out run-as "$pkg" cat files/data/flectar-mail.db > "$copy/m.db"
    if adb shell run-as "$pkg" ls files/data | tr -d '\r' | grep -qx 'flectar-mail.db-wal'; then
      adb exec-out run-as "$pkg" cat files/data/flectar-mail.db-wal > "$copy/m.db-wal"
    fi
    if python3 - "$copy/m.db" "$1" 2>> "$out/ask-errors.log" <<'PY'
import json, sqlite3, sys
print(json.dumps(sqlite3.connect(sys.argv[1]).execute(sys.argv[2]).fetchall(), ensure_ascii=False))
PY
    then rm -rf "$copy"; return 0; fi
    rm -rf "$copy"; sleep 1
  done
  return 1
}
# The newest draft's subject and text, as one line.
draft() { ask "select lower(trim(coalesce(m.subject, ''))) || '|' || lower(trim(coalesce(b.text_body, ''))) from messages m left join message_bodies b on b.message_id = m.id where m.is_draft = 1 order by m.id desc limit 1"; }
all_mail() { ask "select folder_id, sum(is_read), sum(is_starred), count(*) from messages where is_draft = 0 group by 1 order by 1"; }
home() { adb shell input keyevent KEYCODE_HOME; sleep "${1:-3}"; }
turned() { adb shell settings put system accelerometer_rotation 0; adb shell settings put system user_rotation "$1"; sleep 3.5; }

# How high the keyboard was in each frame the app drew, from the lines its test build writes. $1 is the file, $2 is up or down.
heights() { python3 "$here/heights.py" "$out/$1" "$2" 2>&1 | tee -a "$out/probe.log"; }
note "a swipe for Back over the open keyboard, given up and then whole"
adb shell cmd overlay enable-exclusive --category com.android.internal.systemui.navbar.gestural >> "$out/overlay.log" 2>&1
sleep 5
# The finger's events, one right after the other: path DOWN 5 900 MOVE 30 900 ...
path() {
  local line=""
  while (($# >= 3)); do line+="input motionevent $1 $2 $3; "; shift 3; done
  adb shell "$line"
}
# What the app drew: how low the keyboard was in a frame, and how high it stood at the end.
lowest() {
  python3 - "$out/$1" <<'PY' | tee -a "$out/probe.log"
import re, sys
rows = [(float(m[1]), int(m[2])) for m in (re.match(r"\s*(\d+\.\d+).*DrawnFrame\s*: (-?\d+)", line) for line in open(sys.argv[1])) if m]
if not rows:
    sys.exit("== no frames were written down")
shown = [rows[0]] + [b for a, b in zip(rows, rows[1:]) if a[1] != b[1]]
print("   " + " ".join(f"{h}@{(t - rows[0][0]) * 1000:.0f}" for t, h in shown))
print(f"   {len(rows)} frames, the lowest is {min(h for _, h in rows)}, the last {rows[-1][1]}")
PY
}
stop
launch
finished
sleep 5
quiet
tap 326 -108 2.5
check "the keyboard comes with a new message" stands_soon
tap 200 300 2
dropped=0
rounds=10
y=900
for round in $(seq 1 $rounds); do
  adb logcat -c
  path DOWN 5 $y MOVE 30 $y MOVE 70 $y MOVE 120 $y MOVE 180 $y MOVE 240 $y MOVE 300 $y MOVE 340 $y \
    MOVE 340 $((y + 1)) MOVE 300 $y MOVE 240 $y MOVE 180 $y MOVE 120 $y MOVE 70 $y MOVE 30 $y MOVE 6 $y UP 6 $y
  ((round > 2)) || shot "given-up-$round"
  sleep 1.5
  adb logcat -d -v epoch -s DrawnFrame:V > "$out/frames-$round.txt"
  lowest "frames-$round.txt"
  if grep -qE 'DrawnFrame *: 0$' "$out/frames-$round.txt"; then dropped=$((dropped + 1)); note "round $round: a frame was drawn as if the keyboard were away"; fi
  stands || { note "round $round: the keyboard is away, a tap brings it back"; tap 200 300 2.5; }
done
shot after-all
note "in $dropped of $rounds swipes that were given up a frame was drawn without the keyboard"
check "no frame is drawn without the keyboard" test "$dropped" = 0
adb logcat -c
path DOWN 5 900 MOVE 30 900 MOVE 70 900 MOVE 120 900 MOVE 200 900 MOVE 300 900 MOVE 400 900 MOVE 500 900 UP 500 900
sleep 2
adb logcat -d -v epoch -s DrawnFrame:V > "$out/frames-whole.txt"
lowest frames-whole.txt
check "a whole swipe closes the keyboard" away
shot whole
check "and leaves the message open" in_front
adb logcat -d > "$out/logcat.txt"
check "no crash" bash -c "! grep -v 'Rejecting re-init' '$out/logcat.txt' | grep -E 'FATAL EXCEPTION|Fatal signal.*flectar|UnsatisfiedLinkError|NoClassDefFoundError|NoSuchMethodError|VerifyError|panicked at'"
note "done, failed=$failed"
exit "$failed"
