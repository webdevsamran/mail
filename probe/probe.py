#!/usr/bin/env python3
"""What one click does in the app before and after the fix for #1497, on an
emulator. A mouse and a touchpad made in the kernel (pointer.c) go through
Android's own input code. Fingers and a cancelled drag are injected
(Pointer.java).

Usage: probe.py OUT POINTER POINTER_JAR BEFORE_APK AFTER_APK

PROBE_ONLY=keyboard repeats what the on-screen keyboard answers to instead, a
double click in the subject at several speeds, and a letter typed after a word
that the keyboard has marked. PROBE_ONLY=clicks needs an app that logs each
press. It repeats a double click in the subject and a triple click in the
message, some of them with the app stopped for a moment before the last click,
and notes what the app counted and what the keyboard said. TEST_APK names the
app's own tests to run at the end.
"""
import json
import os
import queue
import re
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import traceback

from PIL import Image, ImageChops

import ocr

OUT, POINTER, JAR = sys.argv[1:4]
# Without a file name, the app before the fix is left out.
APPS = {app: apk for app, apk in (("before", sys.argv[4]), ("after", sys.argv[5])) if not apk.endswith("/")}
HERE = os.path.dirname(os.path.abspath(__file__))
PACKAGE = "com.flectar.mail"
ACTIVITY = PACKAGE + "/.FlectarActivity"
# The phone the emulator is, and a tablet wide enough for the wide layout.
LAYOUTS = {"phone": None, "wide": (1800, 2400, 280)}
# What selected text stands on in the composer, a plain field and a letter.
SELECTED = [(120, 173, 235), (180, 213, 255), (10, 108, 226), (187, 214, 244)]
# The round button that opens the composer.
COMPOSE = (9, 105, 218)
ACTIONS = {
    "0": "DOWN", "1": "UP", "2": "MOVE", "3": "CANCEL", "7": "HOVER_MOVE", "8": "SCROLL",
    "9": "HOVER_ENTER", "10": "HOVER_EXIT", "11": "BUTTON_PRESS", "12": "BUTTON_RELEASE",
}

size = panel = (1080, 2400)
density = 420
# How far one count of the mouse moves the pointer.
gain = 1.0
api = 0
prefix = ""
database = ""
results = []
number = 0
only = os.environ.get("PROBE_ONLY", "")


def log(text):
    line = time.strftime("[%H:%M:%S] ") + text
    print(line, flush=True)
    with open(f"{OUT}/steps.txt", "a") as f:
        f.write(line + "\n")


def adb(*args, timeout=180):
    return subprocess.run(["adb", *args], capture_output=True, timeout=timeout).stdout


def sh(command, timeout=180):
    return adb("shell", command, timeout=timeout).decode(errors="replace").replace("\r", "")


def dp(length):
    return round(length * density / 160)


# --- the devices


class Devices:
    """The mouse and the touchpad in the kernel."""

    def __init__(self):
        self.process = subprocess.Popen(
            ["adb", "shell", "/data/local/tmp/pointer 2>&1"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1,
        )
        self.lines = queue.Queue()
        threading.Thread(target=self.read, daemon=True).start()
        self.expect("ready")

    def read(self):
        for line in self.process.stdout:
            self.lines.put(line.strip())

    def expect(self, word):
        end = time.time() + 40
        while time.time() < end:
            try:
                line = self.lines.get(timeout=1)
            except queue.Empty:
                continue
            if line.startswith(word):
                return
            log(f"pointer says {line}")
        raise RuntimeError(f"no {word} from the devices")

    def do(self, command):
        self.process.stdin.write(command + "\n")
        self.process.stdin.flush()
        self.expect("done")


devices = None


def motions():
    """The pointer events Android dispatched last, oldest first."""
    found = []
    dump = sh("dumpsys input")
    recent = dump.rfind("RecentQueue")
    for line in dump[max(recent, 0):].splitlines():
        if "MotionEvent(" not in line:
            continue
        source = re.search(r"source=(\w+)", line)
        action = re.search(r"\baction=(\w+)", line)
        changed = re.search(r"\bactionButton=(?:0x)?([0-9a-fA-F]+)", line)
        buttons = re.search(r"buttonState=(?:0x)?([0-9a-fA-F]+)", line)
        place = re.search(r"pointers=\[0: \((-?[\d.]+), (-?[\d.]+)\)", line)
        age = re.search(r"age=([\d.]+)ms", line)
        if not (source and action and place):
            continue
        name = source.group(1)
        mouse = "MOUSE" in name or (name.startswith("0x") and int(name, 16) & 0x2002 == 0x2002)
        state = int(buttons.group(1), 16) if buttons else -1
        what = ACTIONS.get(action.group(1), action.group(1))
        if what == "UNKNOWN":
            # Android 11 has no name for these.
            changed = int(changed.group(1), 16) if changed else 0
            what = "HOVER" if not changed else "BUTTON_PRESS" if state & changed else "BUTTON_RELEASE"
        found.append({
            "mouse": mouse,
            "action": what,
            "buttons": state,
            "at": (float(place.group(1)), float(place.group(2))),
            "age": float(age.group(1)) if age else 0.0,
        })
    return found


def pointer_at():
    mouse = [m for m in motions() if m["mouse"]]
    if not mouse:
        return None
    x, y = mouse[-1]["at"]
    if api < 31:
        return x, y
    # Newer versions log where the pointer is on the panel, not on the display
    # of another size that is fitted into it.
    scale = min(panel[0] / size[0], panel[1] / size[1])
    return ((x - (panel[0] - size[0] * scale) / 2) / scale,
            (y - (panel[1] - size[1] * scale) / 2) / scale)


def aim(x, y):
    """Moves the mouse there, watching where Android says it is."""
    global gain
    devices.do("rel 4 4")
    before, asked = None, (0, 0)
    for _ in range(12):
        time.sleep(0.15)
        at = pointer_at()
        if at is None:
            devices.do("rel -4 -4")
            continue
        for axis in (0, 1):
            if before and abs(asked[axis]) >= 40:
                gain = min(max((at[axis] - before[axis]) / asked[axis], 0.3), 5.0)
        dx, dy = x - at[0], y - at[1]
        if abs(dx) <= 2 and abs(dy) <= 2:
            return
        asked = round(dx / gain), round(dy / gain)
        before = at
        devices.do(f"rel {asked[0]} {asked[1]}")
    log(f"the pointer is at {pointer_at()} and not at {x},{y}")


def inject(*args):
    out = sh(f"CLASSPATH=/data/local/tmp/pointer.jar app_process / Pointer {' '.join(map(str, args))}")
    if "REFUSED" in out or "Exception" in out:
        log(f"injector: {out.strip()[-400:]}")


# --- the screen


def shot(name):
    path = f"{OUT}/{prefix}{name}.png"
    for cache in (path + ".tsv", path + ".inv.png", path + ".inv.png.tsv"):
        if os.path.exists(cache):
            os.remove(cache)
    raw = adb("exec-out", "screencap", "-p")
    raw = raw[max(raw.find(b"\x89PNG"), 0):]
    with open(path, "wb") as f:
        f.write(raw)
    image = Image.open(path).convert("RGB")
    if image.size != size:
        # Android fits a display of another size into the panel.
        scale = min(image.width / size[0], image.height / size[1])
        width, height = round(size[0] * scale), round(size[1] * scale)
        left, top = (image.width - width) // 2, (image.height - height) // 2
        image.crop((left, top, left + width, top + height)).resize(size, Image.LANCZOS).save(path)
    return path


def boxes(path, words, below=0, left=0):
    """Where each word first stands on the screen, right of and below a point."""
    found = {}
    for word in words:
        for box in ocr.matches(path, word):
            if box[1] >= below and box[0] >= left:
                found[word] = box
                break
        else:
            log(f"can't read '{word}'")
    return found


def again(name, places):
    """Where the words are now, as the keyboard or the focus can move them."""
    path = shot(name)
    now = boxes(path, list(places))
    if len(now) < len(places):
        return places
    moved = max((now[word][1] - places[word][1] for word in places), key=abs)
    if abs(moved) > 3:
        log(f"{prefix}the text moved by {moved} px")
    return now


def middle(box):
    return (box[0] + box[2]) // 2, (box[1] + box[3]) // 2


def selected(path, words):
    """The words that stand on the color of a selection."""
    image = Image.open(path).convert("RGB")
    pixels = image.load()

    def lit(x, y):
        return any(all(abs(c - w) <= 8 for c, w in zip(pixels[x, y], color)) for color in SELECTED)

    chosen = []
    for word, (left, top, right, bottom) in words.items():
        rows = range(max(top - 5, 0), min(bottom + 5, image.height))
        columns = range(left, min(right, image.width))
        share = sum(sum(lit(x, y) for y in rows) >= 4 for x in columns) / len(columns)
        if share >= 0.9:
            chosen.append(word)
        elif share >= 0.1:
            chosen.append(f"part of {word}")
    return chosen


def moved(path, words):
    """As `selected`, after a dialog went up or down by less than half of the screen's keyboard."""
    image = Image.open(path).convert("RGB")
    best = []
    for color in SELECTED:
        mask = None
        for channel, wanted in zip(image.split(), color):
            near = channel.point([255 * (abs(value - wanted) <= 8) for value in range(256)])
            mask = near if mask is None else ImageChops.darker(mask, near)
        for by in range(-480, 484, 4):
            found = []
            for word, (left, top, right, bottom) in words.items():
                strip = mask.crop((left, top + by - 5, right, bottom + by + 5))
                # How much of each column is lit.
                columns = strip.resize((strip.width, 1), Image.BOX).tobytes()
                if sum(v * strip.height >= 4 * 255 for v in columns) >= 0.9 * len(columns):
                    found.append(word)
            best = max(best, found, key=len)
    return best


def answer_dialogs():
    dump = sh("uiautomator dump /sdcard/ui.xml > /dev/null 2>&1; cat /sdcard/ui.xml")
    button = re.search(r'text="(?:Wait|Got it|GOT IT)"[^>]*bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', dump)
    if button:
        l, t, r, b = map(int, button.groups())
        log("answering a dialog of the system")
        sh(f"input tap {(l + r) // 2} {(t + b) // 2}")
        time.sleep(2)


def wait_for(name, phrase, seconds=60):
    end = time.time() + seconds
    while True:
        path = shot(name)
        if ocr.pick(path, phrase, 1):
            return path
        if time.time() > end:
            log(f"no '{phrase}' on the screen")
            return None
        answer_dialogs()
        time.sleep(2)


def ready(name, seconds=60):
    """Waits for the list, or for the letter that was open before."""
    end = time.time() + seconds
    while True:
        path = shot(name)
        if letters(path) or opened(path):
            return path
        if time.time() > end:
            log("neither the list nor a letter on the screen")
            return None
        answer_dialogs()
        time.sleep(2)


def opened(path):
    """The number of the letter that is open."""
    for line in ocr.lines(path):
        words = [ocr.norm(w["text"]) for w in line["words"]]
        for i in range(len(words) - 3):
            if words[i:i + 3] == ["this", "is", "letter"]:
                digits = re.sub(r"\D", "", words[i + 3])
                return int(digits) if digits else 0
    return None


def windows():
    path = f"{OUT}/windows.txt"
    with open(path, "w") as f:
        f.write(sh("dumpsys window windows"))
    found = ocr.popups(path) or []
    return {
        "handles": [p[1:] for p in found if p[0] == "handle"],
        "panels": [p[1:] for p in found if p[0] == "panel"],
    }


def magnifier():
    return "magnifier" in sh("dumpsys SurfaceFlinger --list").lower()


# --- the cases


def case(name, do, words, expected=None, menu=None, look=None):
    """Does something, then notes what is selected and what Android sent.

    `expected` is what it selects with the fix, or a check of that. `menu` is a
    phrase of the menu it opens. `do` may return more to note, and so may
    `look`, which gets the screenshot.
    """
    global number
    number += 1
    started = time.time()
    extra = do() or {}
    time.sleep(1.0)
    path = shot(f"{number:03}-{name}")
    recent = motions()
    elapsed = (time.time() - started) * 1000
    note = {"api": api, "app": prefix.split("-")[0], "layout": prefix.split("-")[1], "case": name}
    note["selected"] = selected(path, words)
    if menu and words and not note["selected"]:
        # The menu takes the focus, which closes the keyboard, and then the dialog moves.
        note["selected"] = moved(path, words)
    note.update(windows())
    if len(note["handles"]) == 1 and not note["panels"]:
        # The handle of a cursor, which has the color of a selection.
        note["selected"] = [word for word in note["selected"] if not word.startswith("part of ")]
    note["events"] = [
        f"{m['action']}/{m['buttons']}" for m in recent
        if m["mouse"] and m["age"] <= elapsed and "MOVE" not in m["action"] and "HOVER" not in m["action"]
    ]
    note["touches"] = [
        m["action"] for m in recent
        if not m["mouse"] and m["age"] <= elapsed and "MOVE" not in m["action"]
    ] if name.startswith("finger") else []
    if menu:
        note["menu"] = ocr.pick(path, menu, 1) is not None
        if not note["menu"]:
            time.sleep(1.5)
            path = shot(f"{number:03}-{name}")
            note["menu"] = ocr.pick(path, menu, 1) is not None
    if look:
        extra = {**extra, **look(path)}
    note.update(extra)
    if expected is not None:
        fits = expected(note["selected"]) if callable(expected) else note["selected"] == expected
        note["ok"] = fits and note.get("menu", True)
    results.append(note)
    log(f"{prefix}{name}: selected {note['selected']}"
        + (f", menu {note['menu']}" if menu else "")
        + "".join(f", {k} {v}" for k, v in extra.items() if k != "trace")
        + f", handles {len(note['handles'])}, panels {len(note['panels'])}, {' '.join(note['events'] + note['touches'])}"
        + ("" if expected is None else "  OK" if note["ok"] else
           f"  EXPECTED {'something else' if callable(expected) else expected}"))
    with open(f"{OUT}/results.json", "w") as f:
        json.dump(results, f, indent=1)
    return note


def mouse_click(box, count=1, button="left"):
    def do():
        aim(*middle(box))
        time.sleep(0.8)
        devices.do(f"click {button} {count}")
    return do


def mouse_drag(start, end, name=None):
    def do():
        aim(*start)
        time.sleep(0.8)
        devices.do("down left")
        aim(*end)
        time.sleep(0.6)
        held = {"magnifier": magnifier()}
        if name:
            shot(f"{number:03}-{name}-held")
        devices.do("up left")
        return held
    return do


def mouse_hold(box):
    def do():
        aim(*middle(box))
        time.sleep(0.8)
        devices.do("down left")
        time.sleep(1.2)
        devices.do("up left")
    return do


def pad(box, command, release=None, name=None):
    def do():
        aim(*middle(box))
        time.sleep(0.8)
        devices.do(command)
        if release:
            time.sleep(0.4)
            held = {"magnifier": magnifier()}
            shot(f"{number:03}-{name}-held")
            devices.do(release)
            return held
    return do


def autoclick(box):
    def do():
        aim(*middle(box))
        time.sleep(0.5)
        sh("settings put secure accessibility_autoclick_enabled 1")
        time.sleep(1.5)
        # Only a move of more than 20 pixels starts the wait for the click.
        devices.do("rel -60 0")
        devices.do("rel 60 0")
        time.sleep(1.6)
        sh("settings put secure accessibility_autoclick_enabled 0")
    return do


def finger_drag(start, end, name):
    def do():
        process = subprocess.Popen(
            ["adb", "shell", "CLASSPATH=/data/local/tmp/pointer.jar app_process / Pointer finger drag "
             f"{start[0]} {start[1]} {end[0]} {end[1]} 3500"],
            stdout=subprocess.PIPE, text=True, bufsize=1,
        )
        for line in process.stdout:
            if line.startswith("held"):
                break
        time.sleep(0.4)
        held = {"magnifier": magnifier()}
        shot(f"{number:03}-{name}-held")
        process.communicate(timeout=30)
        return held
    return do


def letters(path):
    """The rows of the list on the screen, each letter's number and place."""
    found = []
    for line in ocr.lines(path):
        words = line["words"]
        for i, (a, b) in enumerate(zip(words, words[1:])):
            digits = re.sub(r"\D", "", b["text"])
            if ocr.norm(a["text"]) == "letter" and len(digits) == 2 and b["l"] - a["r"] < dp(20):
                if i == 0 or ocr.norm(words[i - 1]["text"]) != "is":
                    found.append((int(digits), (a["l"], a["t"], b["r"], b["b"])))
    # A tab and the reader name a letter too, but the list has the most.
    lefts = [box[0] for _, box in found]
    column = max(lefts, key=lambda l: sum(abs(l - other) <= dp(5) for other in lefts), default=0)
    rows = {}
    for n, box in found:
        if abs(box[0] - column) <= dp(5):
            rows.setdefault(n, box)
    return rows if len(rows) > 1 else {}


def compose_button(path):
    """Where the button that opens the composer is, wide or round."""
    box = ocr.pick(path, "New email", 1)
    if box:
        return box
    pixels = Image.open(path).convert("RGB").load()
    spots = [
        (x, y) for x in range(size[0] * 7 // 10, size[0], 4) for y in range(size[1] * 6 // 10, size[1], 4)
        if all(abs(c - w) <= 8 for c, w in zip(pixels[x, y], COMPOSE))
    ]
    if len(spots) < 50:
        return None
    x, y = (sum(axis) // len(spots) for axis in zip(*spots))
    return x - 4, y - 4, x + 4, y + 4


def starred():
    """How many letters have a star, by the app's own database."""
    with tempfile.TemporaryDirectory() as folder:
        for suffix in ("", "-wal", "-shm"):
            adb("pull", f"{database}{suffix}", f"{folder}/now.db{suffix}")
        try:
            db = sqlite3.connect(f"{folder}/now.db")
            return db.execute("SELECT count(*) FROM messages WHERE is_starred").fetchone()[0]
        except sqlite3.Error as error:
            return f"unknown, {error}"


def scrolled(name, do):
    """How far the list moves, in pixels up."""
    global number
    number += 1
    before = letters(shot(f"{number:03}-{name}-from"))
    extra = do() or {}
    time.sleep(1.2)
    after = letters(shot(f"{number:03}-{name}"))
    both = sorted(set(before) & set(after))
    moved = before[both[0]][1] - after[both[0]][1] if both else "out of sight"
    note = {"api": api, "app": prefix.split("-")[0], "layout": prefix.split("-")[1],
            "case": name, "moved": moved, "first": min(after, default=None), **extra}
    results.append(note)
    log(f"{prefix}{name}: the list moved {moved} px, first is {note['first']}"
        + "".join(f", {k} {v}" for k, v in extra.items()))
    with open(f"{OUT}/results.json", "w") as f:
        json.dump(results, f, indent=1)


def list_cases():
    path = ready("list")
    if not letters(path):
        # The phone's reader hides the list.
        sh("input keyevent 4")
        time.sleep(1.5)
        path = shot("list")
    rows = letters(path)
    log(f"rows {sorted(rows)}")
    column = rows[min(rows)][0]
    x, y = column + dp(60), size[1] // 2

    def over(command):
        def do():
            aim(x, y)
            devices.do(command)
        return do

    def top():
        aim(x, y)
        devices.do("wheel 30")
        time.sleep(0.8)

    scrolled("list-wheel", over("wheel -4"))
    top()
    scrolled("list-pad-scroll", over("padscroll -240"))
    top()
    scrolled("list-finger-drag", lambda: inject("finger", "drag", x, y, x, y - dp(160), 300))
    top()
    scrolled("list-mouse-drag", mouse_drag((x, y), (x, y - dp(160)), "list-mouse-drag"))
    top()

    def back_to_list(name):
        """Closes what a right click opened, however much that is."""
        for _ in range(6):
            path = shot(name)
            if not (ocr.pick(path, "Move to trash", 1) or ocr.pick(path, "New message", 1)
                    or (layout == "phone" and opened(path))):
                break
            sh("input keyevent 4")
            time.sleep(1.5)
        return path

    layout = prefix.split("-")[1]
    path = shot("list-again")
    rows = letters(path)
    if 5 in rows:
        # A right click on a letter opens its menu, not the letter.
        case("list-right-click", mouse_click(rows[5], 1, "right"), {}, menu="Move to trash",
             look=lambda path: {"letter": opened(path)})
        path = back_to_list("list-after-menu")
    button = compose_button(path)
    if button:
        # Nor does one on a button do what the button does.
        case("button-right-click", mouse_click(button, 1, "right"), {},
             look=lambda path: {"composer": ocr.pick(path, "New message", 1) is not None})
        path = back_to_list("list-after-button")
    target = ocr.pick(path, "Starred", 1) if layout == "wide" else None
    rows = letters(path)
    if target and 6 in rows:
        # As on a computer, the mouse takes a letter to a folder.
        def drop():
            mouse_drag(middle(rows[6]), middle(target), "list-mouse-drop")()
            time.sleep(1.5)
            return {"starred": starred()}
        case("list-mouse-drop", drop, {})
        aim(x, y)
        path = shot("list-after-drop")
    rows = letters(path)
    row = rows.get(3) or rows[min(rows)]
    case("list-mouse-click", mouse_click(row), {}, menu="This is letter")


def reader_cases():
    path = wait_for("reader", "This is letter", 20)
    if not path:
        return
    first = ocr.pick(path, "This is letter", 1)

    def read(path):
        top = ocr.pick(path, "This is letter", 1)
        return boxes(path, ["paper", "window", "garden", "bridge", "silver"], top[3], top[0] - dp(12))

    line = read(path)
    if len(line) < 5:
        return
    blank = (line["silver"][2] + dp(30), middle(line["silver"])[1])

    def reset():
        nonlocal line
        inject("finger", "tap", *blank, 1)
        time.sleep(1.0)
        fresh = read(shot("reader-now"))
        line = fresh if len(fresh) == 5 else line

    # The first tap gives the letter the focus, which may scroll it.
    reset()
    path = shot("reader-tapped")
    log(f"{prefix}reader: the first tap moved the letter by "
        f"{first[1] - ocr.pick(path, 'This is letter', 1)[1]} px")
    line = read(path)
    if len(line) < 5:
        return
    blank = (line["silver"][2] + dp(30), middle(line["silver"])[1])

    for name, do, expected in [
        ("reader-mouse-click", lambda at: mouse_click(at), []),
        ("reader-mouse-double", lambda at: mouse_click(at, 2), ["garden"]),
        ("reader-pad-click", lambda at: pad(at, "padclick 1"), []),
        ("reader-finger-tap", lambda at: lambda: inject("finger", "tap", *middle(at), 1), []),
    ]:
        reset()
        case(name, do(line["garden"]), line, expected)
    reset()
    case("reader-mouse-drag", mouse_drag(
        (line["window"][0] + 2, middle(line["window"])[1]),
        (line["bridge"][2] - 1, middle(line["bridge"])[1]), "reader-mouse-drag"), line)
    reset()


def compose():
    """Opens a new message and fills it. Returns its shot and where its words are."""
    inject("keys", 113, 42)
    path = wait_for("composer", "Write your message", 12)
    if not path:
        log("no composer after Ctrl+N, so its button")
        for up in (44, 92, 140):
            inject("finger", "tap", size[0] - dp(44), size[1] - dp(up), 1)
            path = wait_for("composer", "Write your message", 6)
            if path:
                break
        else:
            return None
    subject = ocr.pick(path, "What is this email about", 1)
    inject("finger", "tap", *middle(ocr.pick(path, "Write your message", 1)), 1)
    time.sleep(1.5)
    sh("input text candle%splanet%sribbon%smarket%svelvet")
    sh("input keyevent 66")
    sh("input text copper%smeadow")
    if subject:
        inject("finger", "tap", *middle(subject), 1)
        time.sleep(1)
        sh("input text marble%sforest%stunnel")
    time.sleep(1.5)
    path = shot("composer-text")
    line = boxes(path, ["candle", "planet", "ribbon", "market", "velvet"])
    second = boxes(path, ["copper", "meadow"])
    if len(line) < 5 or len(second) < 2:
        return None
    return path, line, second, subject


def tap_below(second):
    """Puts the cursor behind the message with a tap below it."""
    for _ in range(3):
        inject("finger", "tap", second["copper"][0] + dp(24), second["copper"][3] + dp(56), 1)
        time.sleep(1.0)
        if not windows()["panels"]:
            return
        # Too busy to see the finger lift in time, the app took the tap for a long press.
        log(f"{prefix}the tap opened the text menu")


def composer_cases():
    filled = compose()
    if not filled:
        return
    path, line, second, subject = filled
    three = ["planet", "ribbon", "market"]
    field = boxes(path, ["marble", "forest", "tunnel"]) if subject else {}

    def reset():
        """Puts the cursor below the text."""
        nonlocal line, second, field
        tap_below(second)
        now = again("composer-now", {**line, **second, **field})
        line, second, field = ({word: now[word] for word in part} for part in (line, second, field))

    def cases():
        """Each with where the words are now."""
        ribbon = line["ribbon"]
        start = (line["planet"][0] + 1, middle(line["planet"])[1])
        end = (line["market"][2], middle(line["market"])[1])

        def cancelled():
            inject("mouse", "cancel", *start, *end)
            time.sleep(0.8)
            inject("mouse", "tap", *middle(ribbon), 1)

        def hover_after_cancel():
            inject("mouse", "cancel", *start, *end)
            time.sleep(0.8)
            # Only a pressed button selects.
            aim(*middle(line["candle"]))
            aim(*middle(line["velvet"]))

        found = [
            ("mouse-click", mouse_click(ribbon), []),
            ("mouse-double", mouse_click(ribbon, 2), ["ribbon"]),
            ("mouse-triple", mouse_click(ribbon, 3), list(line)),
            ("mouse-drag", mouse_drag(start, end, "mouse-drag"), three),
            ("pad-click", pad(ribbon, "padclick 1"), []),
            ("pad-double", pad(ribbon, "padclick 2"), ["ribbon"]),
            ("pad-tap", pad(ribbon, "padtap"), []),
            ("pad-drag", pad(line["planet"], "padhold 240", "padrelease", "pad-drag"), None),
            ("mouse-cancel-click", cancelled, []),
            # Android drops the last moves before a cancel, so the end may be short.
            ("mouse-cancel-hover", hover_after_cancel,
             lambda got: got[:1] == three[:1] and not any(w in g for w in ("candle", "velvet") for g in got)),
            ("mouse-hold", mouse_hold(ribbon), []),
            ("finger-tap", lambda: inject("finger", "tap", *middle(ribbon), 1), []),
            ("finger-double", lambda: inject("finger", "tap", *middle(ribbon), 2), ["ribbon"]),
            ("finger-long", lambda: inject("finger", "long", *middle(ribbon), 900), ["ribbon"]),
            ("finger-drag", finger_drag(start, end, "finger-drag"), three),
        ]
        if api <= 30:
            found.insert(8, ("autoclick", autoclick(ribbon), []))
        if len(field) == 3:
            forest = field["forest"]
            found += [
                ("subject-click", mouse_click(forest), []),
                ("subject-double", mouse_click(forest, 2), ["forest"]),
                ("subject-pad-click", pad(forest, "padclick 1"), []),
                # Slint 1.19 has no double tap in its own text fields.
                ("subject-finger-double", lambda: inject("finger", "tap", *middle(forest), 2), None),
            ]
        return found

    for i in range(len(cases())):
        reset()
        name, do, expected = cases()[i]
        case(name, do, field if name.startswith("subject") else line, expected)
    # A right click leaves a selection alone, so its menu can copy it.
    reset()
    inject("keys", 113, 29)
    time.sleep(0.8)
    case("mouse-right-on-all", mouse_click(line["ribbon"], 1, "right"), {**line, **second},
         # The menu can cover the others.
         lambda got: got[:2] == ["candle", "planet"] and got[-2:] == ["copper", "meadow"],
         menu="Paste as plain text")


def told():
    """What Android's side of the keyboard connection holds. The app may show something else."""
    found = dict(re.findall(r"mCursor(SelStart|SelEnd|CandStart|CandEnd)=(-?\d+)", sh("dumpsys input_method")))
    return {"keyboard": f"{found.get('SelStart')}..{found.get('SelEnd')} marks "
                        f"{found.get('CandStart')}..{found.get('CandEnd')}"}


def subject_cases():
    """A double click in the subject, many times, with the cursor in the message before each."""
    filled = compose()
    if not filled or not filled[3]:
        return
    path, line, second, subject = filled
    field = boxes(path, ["marble", "forest", "tunnel"])

    def twice(gap):
        def do():
            aim(*middle(field["forest"]))
            time.sleep(0.8)
            if gap == 160:
                devices.do("click left 2")
                return
            for pause in (gap / 1000 - 0.06, 0):
                devices.do("down left")
                time.sleep(0.06)
                devices.do("up left")
                time.sleep(pause)
        return do

    for gap in (160, 220, 300):
        for turn in range(1, 9):
            tap_below(second)
            now = again("composer-now", {**second, **field})
            second, field = ({word: now[word] for word in part} for part in (second, field))
            case(f"subject-{gap}-{turn}", twice(gap), field, ["forest"], look=lambda path: told())


def trace(path):
    """What the app logged since the case began, and how far apart Android's presses were."""
    downs = [m["age"] for m in motions() if m["mouse"] and m["action"] == "DOWN"]
    said = re.findall(r"^ *\d+(\d\d\.\d{3}) .*?((?:window|editor|keyboard|connection|told|Slint) .*)$",
                      sh("logcat -d -v epoch -s probe:I flectar-mail:I"), re.M)
    return {"sent": [round(a - b) for a, b in zip(downs, downs[1:])], "trace": [f"{at} {text}" for at, text in said],
            **told()}


def counted(note, who):
    """How the app counted each press."""
    return [int(n) for text in note["trace"] for n in re.findall(rf"{who} press .*?count (\d+)", text)]


def click_cases():
    """Double clicks in the subject and triple clicks in the message, with what the app logged."""
    filled = compose()
    if not filled or not filled[3]:
        return
    path, line, second, subject = filled
    field = boxes(path, ["marble", "forest", "tunnel"])

    def clicks(box, count, gap=160, stopped=False):
        def do():
            aim(*middle(box))
            time.sleep(0.8)
            sh("logcat -c")
            if stopped:
                # Android's presses stay close together. The app is late for the last one.
                devices.do(f"click left {count - 1}")
                sh(f"kill -STOP $(pidof {PACKAGE})")
                devices.do("click left 1")
                sh(f"sleep 0.4; kill -CONT $(pidof {PACKAGE})")
            elif gap == 160:
                devices.do(f"click left {count}")
            else:
                for turn in range(count):
                    devices.do("down left")
                    time.sleep(0.06)
                    devices.do("up left")
                    time.sleep(gap / 1000 - 0.06 if turn < count - 1 else 0)
        return do

    turns = [("double", gap, turn % 12 == 0) for turn in range(1, 13) for gap in (160, 220, 300)]
    turns += [("triple", 160, turn % 5 == 0) for turn in range(1, 31)]
    late = wrong = 0
    for number, (what, gap, stopped) in enumerate(turns, 1):
        tap_below(second)
        now = again("composer-now", {**line, **second, **field})
        line, second, field = ({word: now[word] for word in part} for part in (line, second, field))
        words, box, count = (field, field["forest"], 2) if what == "double" else (line, line["ribbon"], 3)
        note = case(f"{what}-{gap}{'-stopped' if stopped else ''}-{number}", clicks(box, count, gap, stopped), words,
                    look=trace)
        # Slint counts from 0, the editor from 1.
        counts = [n + 1 for n in counted(note, "window")] if what == "double" else counted(note, "editor")
        want = [[], ["forest"] if what == "double" else [], list(line)][(counts or [1])[-1] - 1]
        if what == "triple" and counts and counts[-1] == 2:
            want = ["ribbon"]
        in_time = counts == list(range(1, count + 1))
        note["counts"], note["in_time"], note["ok"] = counts, in_time, note["selected"] == want
        late += not in_time
        wrong += not note["ok"]
        log(f"{prefix}{what} {number}: counted {counts}{'' if in_time else ', late'}, "
            f"{'right' if note['ok'] else 'WRONG'} for that")
    log(f"{prefix}clicks: {len(turns)} done, {late} counted late, {wrong} wrong for what was counted")
    with open(f"{OUT}/results.json", "w") as f:
        json.dump(results, f, indent=1)


def row_text(path, box):
    """What stands in the row of a box, beside its label."""
    row = middle(box)[1]
    words = [w for line in ocr.lines(path) for w in line["words"] if w["t"] <= row <= w["b"]]
    words = sorted({(w["l"], w["text"]) for w in words})
    return " ".join(text for _, text in words if ocr.norm(text) != "subject")


def typing_cases():
    """A letter on the keyboard after the cursor left the word that the keyboard has marked."""
    filled = compose()
    if not filled or not filled[3]:
        return
    path, line, second, subject = filled
    places = boxes(path, ["marble", "forest", "tunnel"])
    # The letter x of the phone's keyboard, which looks the same on all of these versions.
    key = round(size[0] * 0.3), round(size[1] * 0.846)

    def start():
        """Fills the subject again and puts the cursor behind its last word."""
        nonlocal places, second
        inject("finger", "tap", *middle(subject), 1)
        time.sleep(0.8)
        inject("keys", 113, 29)
        time.sleep(0.4)
        sh("input text marble%sforest%stunnel")
        time.sleep(0.6)
        tap_below(second)
        now = again("composer-now", {**second, **places})
        second, places = ({word: now[word] for word in part} for part in (second, places))

    def then_types(move):
        def do():
            before = move()
            time.sleep(0.8)
            after = told()["keyboard"]
            inject("finger", "tap", *key, 1)
            return {"keyboard": f"{before}, then {after}"}
        return do

    def by_mouse():
        """Selects the last two words from their end."""
        end = places["tunnel"][2] + 3, middle(places["tunnel"])[1]
        aim(*end)
        time.sleep(0.8)
        devices.do("click left 1")
        time.sleep(1.2)
        before = told()["keyboard"]
        devices.do("down left")
        aim(places["forest"][0] + 1, end[1])
        time.sleep(0.4)
        devices.do("up left")
        return before

    def by_handle():
        """Drags the cursor's handle into the first word."""
        end = places["tunnel"][2] + 3, middle(places["tunnel"])[1]
        inject("finger", "tap", *end, 1)
        time.sleep(1.2)
        before = told()["keyboard"]
        handles = windows()["handles"]
        if len(handles) == 1:
            x, y = middle(handles[0])
            inject("finger", "drag", x, y, x - (end[0] - middle(places["marble"])[0]), y, 900)
        else:
            log(f"{len(handles)} handles")
        return before

    mine = sh("settings get secure default_input_method").strip()
    others = [name for name in sh("ime list -a -s").split() if name != mine]
    log(f"the keyboard is {mine}, others are {others}")

    def restarts():
        """As after an update of the keyboard's app, or when it crashed."""
        sh(f"kill -9 $(pidof {mine.split('/')[0]})")

    def switches():
        """To another keyboard and back, as with the picker in the navigation bar."""
        sh(f"ime enable {others[0]}; ime set {others[0]}")
        time.sleep(3)
        shot("other-keyboard")
        sh(f"ime set {mine}")

    def after(change):
        def do():
            end = places["tunnel"][2] + 3, middle(places["tunnel"])[1]
            inject("finger", "tap", *end, 1)
            time.sleep(1.2)
            change()
            time.sleep(4)
            for _ in range(8):
                if "mInputShown=true" in sh("dumpsys input_method"):
                    break
                time.sleep(1.5)
            else:
                log("the keyboard stays away, so one more tap")
                inject("finger", "tap", *end, 1)
            time.sleep(2.5)
            shot("keyboard-again")
            before = told()["keyboard"]
            inject("finger", "tap", *key, 1)
            return {"keyboard": before}
        return do

    turns = [(f"{name}-{turn}", then_types(move), gone, stay) for turn in range(1, 7)
             for name, move, gone, stay in (("mouse", by_mouse, ["forest", "tunnel"], ["marble"]),
                                            ("handle", by_handle, [], ["forest", "tunnel"]))]
    turns += [(f"{name}-{turn}", after(change), [], ["marble"]) for turn in range(1, 4)
              for name, change in (("restart", restarts), ("switch", switches)) if change is restarts or others]
    for name, do, gone, stay in turns:
        start()
        said = {}

        def look(path):
            said["typed"] = row_text(path, places["marble"])
            return said

        def right(_):
            text = said["typed"].lower()
            return ("x" in text and all(word in text for word in stay)
                    and not any(word in text for word in gone))

        case(f"type-after-{name}", do, {}, right, look=look)


def own_tests(apk):
    """The app's tests of its Java side of the keyboard connection."""
    log("install " + adb("install", "-r", "-t", "-g", apk, timeout=600).decode().strip())
    runner = re.search(rf"instrumentation:(\S+) \(target={PACKAGE}\)", sh("pm list instrumentation"))
    said = sh(f"am instrument -w -e class dev.slint.android.InputConnectionTest {runner.group(1)}", timeout=300)
    with open(f"{OUT}/own-tests.txt", "w") as f:
        f.write(said)
    log("own tests: " + " ".join(said.split())[-300:])


# --- the app


def screen(layout):
    global size, density, panel
    if layout:
        sh(f"wm size {layout[0]}x{layout[1]}")
        sh(f"wm density {layout[2]}")
    else:
        sh("wm size reset")
        sh("wm density reset")
    time.sleep(3)
    sizes = [tuple(map(int, found)) for found in re.findall(r"(\d+)x(\d+)", sh("wm size"))]
    panel, size = sizes[0], sizes[-1]
    density = int(re.findall(r"(\d+)", sh("wm density"))[-1])
    log(f"screen {size} at {density}")


def start():
    sh(f"am force-stop {PACKAGE}")
    time.sleep(1.5)
    sh("cmd statusbar collapse")
    sh(f"am start -W -n {ACTIVITY}")


def set_up(apk):
    global database
    adb("uninstall", PACKAGE)
    log("install " + adb("install", "-r", "-g", apk, timeout=600).decode().strip())
    start()
    wait_for("first-start", "Connect another provider", 120)
    find = f"find /data/data/{PACKAGE} -name flectar-mail.db"
    paths = sh(find).strip().splitlines()
    if not paths:
        raise RuntimeError("no database")
    database = paths[0]
    time.sleep(3)
    sh(f"am force-stop {PACKAGE}")
    time.sleep(2)
    local = f"{OUT}/flectar-mail.db"
    for suffix in ("", "-wal", "-shm"):
        if os.path.exists(local + suffix):
            os.remove(local + suffix)
        adb("pull", database + suffix, local + suffix)
    seeded = subprocess.run([sys.executable, f"{HERE}/seed.py", local], capture_output=True, text=True)
    log("seed " + (seeded.stdout + seeded.stderr).strip().replace("\n", ", "))
    owner = sh(f"stat -c %u:%g {database}").strip()
    sh(f"rm -f {database}-wal {database}-shm")
    adb("push", local, database)
    sh(f"chown {owner} {database}; restorecon {database}")


def main():
    global api, prefix, devices
    os.makedirs(OUT, exist_ok=True)
    adb("root")
    time.sleep(4)
    adb("wait-for-device")
    api = int(sh("getprop ro.build.version.sdk"))
    log(f"API {api}, {sh('uname -r').strip()}, {sh('id').strip()}")
    sh("settings put global hide_error_dialogs 1")
    adb("push", POINTER, "/data/local/tmp/pointer")
    adb("push", JAR, "/data/local/tmp/pointer.jar")
    sh("chmod 755 /data/local/tmp/pointer")
    log(sh("ls -lZ /dev/uinput /data/local/tmp").strip())
    devices = Devices()
    with open(f"{OUT}/input.txt", "w") as f:
        f.write(sh("dumpsys input"))
    for app, apk in APPS.items():
        prefix = f"{app}-phone-"
        screen(LAYOUTS["phone"])
        set_up(apk)
        for layout, shape in LAYOUTS.items():
            if only and shape:
                continue
            prefix = f"{app}-{layout}-"
            if shape:
                screen(shape)
            sh("logcat -c")
            start()
            groups = {"keyboard": (subject_cases, typing_cases), "clicks": (click_cases,)}
            for group in groups.get(only, (list_cases, reader_cases, composer_cases)):
                try:
                    if group not in (list_cases, reader_cases):
                        start()
                        ready("list-before-composer")
                    group()
                except Exception:
                    log(f"{group.__name__} failed\n{traceback.format_exc()}")
                    shot(f"{group.__name__}-failed")
            with open(f"{OUT}/{prefix}logcat.txt", "w") as f:
                f.write(sh("logcat -d | grep -iE 'FATAL|panick|AndroidRuntime|flectar|slint' | tail -n 3000"))
    summary()
    if os.environ.get("TEST_APK"):
        own_tests(os.environ["TEST_APK"])


def summary():
    """A table with one row per case, before beside after."""
    table = {}
    for note in results:
        got = note.get("selected")
        if got is None:
            text = f"moved {note['moved']}"
        else:
            text = ", ".join(got) or "none"
            if "menu" in note:
                text += ", menu" if note["menu"] else ", no menu"
        if note.get("magnifier"):
            text += ", magnifier"
        for key in ("letter", "composer", "starred", "typed", "keyboard"):
            if key in note:
                text += f", {key} {note[key]}"
        if note.get("ok") is False:
            text = f"**{text}**"
        table.setdefault((note["layout"], note["case"]), {})[note["app"]] = (text, note.get("events", []))
    lines = [f"### API {api}", "", "| Layout | Case | Before | After | Events |", "|---|---|---|---|---|"]
    for (layout, name), row in table.items():
        before, after = row.get("before", ("", []))[0], row.get("after", ("", []))[0]
        lines.append(f"| {layout} | {name} | {before} | {after} | {' '.join(row.get('after', ('', []))[1])} |")
    if only:
        for app in APPS:
            for gap in (160, 220, 300):
                turns = [n for n in results if n["app"] == app and n["case"].startswith(f"subject-{gap}-")]
                lines += ["", f"{app}, {gap} ms apart: {sum(n['ok'] for n in turns)} of {len(turns)} selected the word"]
            for name in ("mouse", "handle", "restart", "switch"):
                turns = [n for n in results if n["app"] == app and n["case"].startswith(f"type-after-{name}-")]
                lines += ["", f"{app}, a letter after a {name}: {sum(n['ok'] for n in turns)} of {len(turns)} right"]
    wrong = [n["case"] for n in results if n["app"] == "after" and n.get("ok") is False]
    lines += ["", f"After the fix, {len(wrong)} cases differ from what they should do. {', '.join(wrong)}"]
    text = "\n".join(lines) + "\n"
    print(text)
    with open(f"{OUT}/table.md", "w") as f:
        f.write(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            f.write(text)


def shrink():
    """Shots as JPEG, so the results are small enough to download."""
    for name in os.listdir(OUT):
        path = f"{OUT}/{name}"
        if name.endswith((".tsv", ".inv.png")) or name.startswith("flectar-mail.db"):
            os.remove(path)
        elif name.endswith(".png"):
            Image.open(path).convert("RGB").save(path[:-4] + ".jpg", quality=72)
            os.remove(path)


if __name__ == "__main__":
    try:
        main()
    finally:
        shrink()
