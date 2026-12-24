#!/usr/bin/env python3
"""The first Korean word with an input method that has just been started, in a small window whose view takes text
as winit's does, in several variants, beside AppKit's own text view."""
from kit import *

KOREAN = "com.apple.inputmethod.Korean.2SetKorean"
VIEW = OUT.parent / "Cold.app/Contents/MacOS/Cold"


def cold(mode, kill, wait=0.5):
    log, text = OUT / f"{mode}-{kill}.log", OUT / f"{mode}.txt"
    text.unlink(missing_ok=True)
    program = subprocess.Popen([str(VIEW), mode, str(log), str(text)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.5)
    if kill:
        for old in run("pgrep", "-f", "KoreanIM").split():
            run("kill", "-9", old)
        time.sleep(0.8)
    tool("layout", "com.apple.inputmethod.Korean", check=False)
    tool("layout", KOREAN, check=False)
    run("open", "-a", "Finder")
    time.sleep(0.8)
    tool("front", program.pid)
    time.sleep(wait)
    x, y, w, h = front_window(program)
    tool("click", x + w / 2, y + h / 2)
    time.sleep(0.6)
    if kill:
        screen(f"{mode}")
        if "window is key" not in log.read_text():
            say("not in front:", tool("frontmost"), "|", tool("layers", program.pid), "| click at", x + w / 2, y + h / 2)
    tool("codes", "gksrmf")
    time.sleep(0.8)
    first = text.read_text() if text.exists() else ""
    tool("codes", "gksk")
    time.sleep(0.8)
    second = text.read_text() if text.exists() else ""
    verdict(second == "한글하나", f"{mode}, the input method {'just started' if kill else 'as it was'}:", repr(first), repr(second))
    program.kill()
    tool("layout", "com.apple.keylayout.US", check=False)
    time.sleep(0.4)
    return log


say(run("sw_vers"), "|", tool("facts"))
logs = []
for mode in ("own", "plain", "caret", "activate", "again", "coordinates", "attributes"):
    for kill in (1, 0):
        try:
            logs.append(cold(mode, kill))
        except Exception as error:
            say("ERROR", mode, kill, repr(error))
for log in logs[:6]:
    print("-----", log.name)
    print(log.read_text())
say("done")
