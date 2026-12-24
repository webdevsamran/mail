#!/usr/bin/env python3
"""Leaving the app with an event that isn't saved, and the Windows look over Mica, in the real app on Windows.

Usage: python capture_leave.py PART OUT_DIR APP_EXE SEED_DB
PART is close, beside, tray or mica."""
import ctypes
import json
import shutil
import subprocess
import time
from ctypes import wintypes

import numpy as np
from PIL import ImageGrab

import capture_finish as f
from capture_finish import EXE, OUT, PART, at, c, check, click, find, middle, move, press, question, say, shot, tap, user32

ASKS, KEEP, DISCARD = "Discard event changes?", "Keep editing", "Discard changes"
user32.FindWindowExW.restype = wintypes.HWND
user32.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]


def write_event(app, hwnd):
    """The calendar with a new event that has a title."""
    click(app, hwnd, 24, 108, 1.8)
    button = find(hwnd, "New event", "Button")
    if not button:
        shot(hwnd, "no-new-event")
        return check("the calendar has New event", False)
    c.click(*middle(button))
    app.drain(1.6)
    field = find(hwnd, "Event title", "Edit")
    if not field:
        shot(hwnd, "no-event-title")
        return check("the event's form is open", False, names=[n["name"] for n in f.tree(hwnd) if n["kind"] == "Edit"])
    c.click(*middle(field))
    app.drain(0.4)
    for letter in "DENTIST":
        tap(app, letter, 0.05)
    app.drain(0.5)
    return written(hwnd).lower() == "dentist"


def written(hwnd):
    import uiautomation as auto
    for control, _ in auto.WalkControl(auto.ControlFromHandle(hwnd), maxDepth=80):
        if control.ControlTypeName == "EditControl" and control.Name == "Event title":
            return control.GetValuePattern().Value
    return ""


def alt_f4(app, hwnd):
    f.front(hwnd)
    user32.keybd_event(0x12, 0x38, 0, None)
    time.sleep(0.05)
    user32.keybd_event(0x73, 0x3E, 0, None)
    time.sleep(0.05)
    user32.keybd_event(0x73, 0x3E, 2, None)
    user32.keybd_event(0x12, 0x38, 2, None)


def close_button(app, hwnd):
    c.click(*at(hwnd, -23, 16))


def taskbar(app, hwnd):
    """What "Close window" on the taskbar sends to a window that is minimized."""
    user32.ShowWindow(wintypes.HWND(hwnd), 6)
    app.drain(1.2)
    say("minimized", iconic=bool(user32.IsIconic(wintypes.HWND(hwnd))))
    user32.PostMessageW(wintypes.HWND(hwnd), 0x0112, 0xF060, 0)


def main_window(app):
    return next((w for w in c.app_windows(app.process.pid) if f.title(w).startswith("Flectar Mail")), None)


def answer(app, hwnd, name):
    asked = question(hwnd, ASKS)
    button = next((b for b in asked["buttons"] if b["name"] == name), None) if asked else None
    if button:
        c.click(*middle(button))
    return bool(button)


def ended(app, seconds=12):
    began = time.monotonic()
    try:
        app.process.wait(timeout=seconds)
        return round(time.monotonic() - began, 2)
    except subprocess.TimeoutExpired:
        return None


def asked_first(app, hwnd, tag, act):
    """The way out asks, the window stays in front with it, and "Keep editing" goes on with the event."""
    act(app, hwnd)
    app.drain(1.8)
    hwnd = main_window(app) or hwnd
    asked = question(hwnd, ASKS)
    shot(hwnd, f"{tag}-asks")
    check(f"{tag}: asks about the event", app.process.poll() is None and bool(asked), says=asked["says"] if asked else None,
          buttons=[b["name"] for b in asked["buttons"]] if asked else None, windows=[f.title(w) for w in c.app_windows(app.process.pid)])
    check(f"{tag}: the window shows", bool(user32.IsWindowVisible(wintypes.HWND(hwnd))) and not user32.IsIconic(wintypes.HWND(hwnd)),
          front=f.title(user32.GetForegroundWindow()))
    answer(app, hwnd, KEEP)
    app.drain(1.2)
    check(f"{tag}: Keep editing goes on with it", app.process.poll() is None and not question(hwnd, ASKS) and written(hwnd).lower() == "dentist",
          title=written(hwnd))
    return hwnd


def close():
    """The window's ways out where closing it ends the app."""
    for tag, act in (("Alt+F4", alt_f4), ("the close button", close_button), ("the taskbar", taskbar)):
        name = tag.replace(" ", "-")
        app, hwnd = f.start(theme="light", keepRunningOnClose=False)
        if write_event(app, hwnd):
            hwnd = asked_first(app, hwnd, name, act)
            act(app, hwnd)
            app.drain(1.8)
            hwnd = main_window(app) or hwnd
            pressed = answer(app, hwnd, DISCARD)
            after = ended(app)
            check(f"{name}: Discard changes ends the app without another click", pressed and after is not None and app.process.returncode == 0,
                  after=after, code=app.process.returncode)
            if after is None:
                shot(hwnd, f"{name}-still-there")
                say("still there", windows=f.every_window(app.process.pid))
        say(f"{name}: the log", lines=app.log())
        app.close()
    beside()


def beside():
    """A message in a window of its own stays, and the app ends with it."""
    app, hwnd = f.start(theme="light", keepRunningOnClose=False, composeInWindow=True)
    # The app opens where it was left, and that was the calendar.
    click(app, hwnd, 24, 68, 1.2)
    shot(hwnd, "beside-a-message-before")
    composer, _, _ = f.opened_by(app, {hwnd}, lambda: c.click(*at(hwnd, 168, 67)))
    if composer:
        user32.SetWindowPos(wintypes.HWND(composer), None, 1500, 500, 400, 420, 0x0004 | 0x0010)
        f.front(hwnd)
        app.drain(0.6)
        if write_event(app, hwnd):
            alt_f4(app, hwnd)
            app.drain(1.8)
            shot(hwnd, "beside-a-message-asks")
            pressed = answer(app, hwnd, DISCARD)
            app.drain(2.5)
            left = [f.title(w) for w in c.app_windows(app.process.pid)]
            check("beside a message: Discard changes closes the main window and leaves the message",
                  pressed and app.process.poll() is None and c.app_windows(app.process.pid) == [composer], left=left)
            user32.PostMessageW(wintypes.HWND(composer), c.WM_CLOSE, 0, 0)
            after = ended(app)
            check("beside a message: the app ends with that window", after is not None and app.process.returncode == 0, after=after)
    else:
        check("a message opens in its own window", False)
    app.close()


def tray_menu(app, entry):
    """The menu of the icon near the clock, opened by what the shell sends for a right click, and its entry clicked."""
    icon = None
    while True:
        icon = user32.FindWindowExW(None, icon, "SlintSystemTrayWindow", None)
        if not icon:
            return check("the app has an icon near the clock", False, windows=f.every_window(app.process.pid))
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(wintypes.HWND(icon), ctypes.byref(owner))
        if owner.value == app.process.pid:
            break
    user32.SetCursorPos(1500, 900)
    time.sleep(0.2)
    user32.PostMessageW(wintypes.HWND(icon), 0x8001, 1, 0x0205)
    began, menu = time.monotonic(), None
    while not menu and time.monotonic() - began < 5:
        app.drain(0.2)
        menu = user32.FindWindowExW(None, None, "#32768", None)
        if menu and not user32.IsWindowVisible(wintypes.HWND(menu)):
            menu = None
    if not menu:
        return check("its menu opens", False)
    app.drain(0.4)
    ImageGrab.grab(all_screens=True).save(OUT / "tray-menu.png")
    box = wintypes.RECT()
    user32.GetWindowRect(wintypes.HWND(menu), ctypes.byref(box))
    height = (box.bottom - box.top) / 2
    c.click((box.left + box.right) // 2, round(box.top + height * (0.5 if entry == "Show" else 1.5)))
    return True


def tray():
    """Quit in the menu near the clock, with the window hidden."""
    app, hwnd = f.start(theme="light", keepRunningOnClose=True, showTrayIcon=True)
    if write_event(app, hwnd):
        for turn in ("first", "second"):
            f.front(hwnd)
            app.drain(0.5)
            close_button(app, hwnd)
            app.drain(1.8)
            check(f"{turn}: the close button hides the window and asks nothing", app.process.poll() is None and not c.app_windows(app.process.pid),
                  windows=[f.title(w) for w in c.app_windows(app.process.pid)])
            tray_menu(app, "Quit")
            app.drain(2.5)
            hwnd = main_window(app)
            asked = question(hwnd, ASKS) if hwnd else None
            if hwnd:
                shot(hwnd, f"tray-{turn}")
            check(f"{turn}: Quit brings the window back with the question", app.process.poll() is None and bool(asked),
                  front=f.title(user32.GetForegroundWindow()), windows=f.every_window(app.process.pid))
            if not asked:
                break
            if turn == "first":
                answer(app, hwnd, KEEP)
                app.drain(1.2)
                check("Keep editing goes on with it", app.process.poll() is None and written(hwnd).lower() == "dentist", title=written(hwnd))
            else:
                pressed = answer(app, hwnd, DISCARD)
                after = ended(app)
                left = subprocess.run(["tasklist", "/FI", "IMAGENAME eq flectar-mail.exe", "/NH"], capture_output=True, text=True, check=False).stdout.strip()
                check("Discard changes ends the app, and no process stays", pressed and after is not None and app.process.returncode == 0
                      and "flectar-mail.exe" not in left, after=after, code=app.process.returncode, left=left)
    say("the log", lines=app.log())
    app.close()
    # Without an event nothing is asked.
    app, hwnd = f.start(theme="light", keepRunningOnClose=True, showTrayIcon=True)
    close_button(app, hwnd)
    app.drain(1.8)
    tray_menu(app, "Quit")
    after = ended(app)
    check("without an event Quit ends the app at once", after is not None and app.process.returncode == 0, after=after)
    app.close()


# ---- The look over Mica ----------------------------------------------------------------------------------------------------------------------

class Luid(ctypes.Structure):
    _fields_ = [("low", wintypes.DWORD), ("high", wintypes.LONG)]


class Header(ctypes.Structure):
    _fields_ = [("type", ctypes.c_int32), ("size", ctypes.c_uint32), ("adapter", Luid), ("id", ctypes.c_uint32)]


class ScaleNow(ctypes.Structure):
    _fields_ = [("header", Header), ("least", ctypes.c_int32), ("now", ctypes.c_int32), ("most", ctypes.c_int32)]


class ScaleNew(ctypes.Structure):
    _fields_ = [("header", Header), ("steps", ctypes.c_int32)]


SCALES = (100, 125, 150, 175, 200, 225, 250, 300, 350, 400, 450, 500)


def display_scale(percent):
    """Set the screen's scale as Settings > Display does, through the display configuration it uses."""
    paths, modes = ctypes.c_uint32(), ctypes.c_uint32()
    user32.GetDisplayConfigBufferSizes(2, ctypes.byref(paths), ctypes.byref(modes))
    path, mode = (ctypes.c_byte * (72 * paths.value))(), (ctypes.c_byte * (64 * modes.value))()
    user32.QueryDisplayConfig(2, ctypes.byref(paths), path, ctypes.byref(modes), mode, None)
    if not paths.value:
        return say("no display path")
    adapter = Luid.from_buffer_copy(bytes(path)[:8])
    source = int.from_bytes(bytes(path)[8:12], "little")
    now = ScaleNow(Header(-3, ctypes.sizeof(ScaleNow), adapter, source))
    asked = user32.DisplayConfigGetDeviceInfo(ctypes.byref(now))
    if asked:
        return say("the screen's scale can't be asked", error=asked)
    wanted = ScaleNew(Header(-4, ctypes.sizeof(ScaleNew), adapter, source), SCALES.index(percent) + now.least)
    done = user32.DisplayConfigSetDeviceInfo(ctypes.byref(wanted))
    time.sleep(3)
    return say("the screen's scale", least=now.least, was=now.now, most=now.most, steps=wanted.steps, error=done, dpi=user32.GetDpiForSystem())


def gaps(image, light):
    """The share of a picture that is plain black or plain white, which nothing of the rail, the sidebar or the title bar is."""
    pixels = np.asarray(image.convert("RGB"), dtype=np.int16)
    if not pixels.size:
        return 0.0
    black = (pixels.max(axis=2) <= 2).mean()
    white = (pixels.min(axis=2) >= 254).mean()
    return round(float(max(black, white)) * 100, 2)


def bare(hwnd):
    """The parts of the window where only the material is: the rail between its buttons and Settings, the end of the sidebar, and the title bar
    before the window's buttons."""
    return {"rail": f.grab(hwnd, 4, 300, 44, -150), "sidebar": f.grab(hwnd, 60, -190, 270, -60), "title bar": f.grab(hwnd, -420, 6, -170, 34)}


def seen(hwnd, light):
    return {name: gaps(image, light) for name, image in bare(hwnd).items()}


def apart(one, other):
    if one.size != other.size:
        return 255
    a, b = (np.asarray(p.convert("RGB"), dtype=np.int16) for p in (one, other))
    return int(np.abs(a - b).max())


def first_frames(app, tag, light):
    """The window from the moment it shows: pictures as fast as they come, until a second has passed."""
    began, pictures, hwnd = time.monotonic(), [], None
    while time.monotonic() - began < 60:
        windows = c.app_windows(app.process.pid)
        if windows:
            hwnd = windows[0]
            break
        time.sleep(0.005)
    if not hwnd:
        return None
    shown = time.monotonic()
    while time.monotonic() - shown < 1.2:
        left, top, width, height = c.client_on_screen(hwnd)
        if width > 200:
            pictures.append((time.monotonic() - shown, (left, top, width, height), ImageGrab.grab(bbox=(left, top, left + width, top + height), all_screens=True)))
    for moment, _, picture in pictures[:4] + pictures[len(pictures) // 2:len(pictures) // 2 + 1] + pictures[-1:]:
        picture.save(OUT / f"{tag}-first-{round(moment * 1000):04d}.png")
    scale = user32.GetDpiForWindow(wintypes.HWND(hwnd)) / 96
    found = []
    for moment, (_, _, width, height), picture in pictures:
        rail = picture.crop((round(4 * scale), round(300 * scale), round(44 * scale), max(round(300 * scale) + 1, height - round(150 * scale))))
        found.append((round(moment * 1000), gaps(rail, light), gaps(picture, light)))
    say(f"{tag}: the first frames", at=found[:12], frames=len(found))
    return hwnd, max(rail for _, rail, _ in found) if found else None


def mica():
    """The look with Windows' own material behind it, at two scales of the screen."""
    user32.SystemParametersInfoW(0x1043, 0, ctypes.c_void_p(1), 2)
    for percent in (100, 150):
        display_scale(percent)
        for theme in ("light", "dark"):
            light = theme == "light"
            tag = f"{percent}-{theme}"
            f.seed(theme=theme)
            app = c.App(EXE)
            first = first_frames(app, tag, light)
            if not first:
                check(f"{tag}: the window came", False)
                app.close()
                continue
            hwnd, worst = first
            check(f"{tag}: nothing black or white in the rail from the first frame", worst is not None and worst < 1, share=worst)
            app.wait_for(c.METRIC_PREFIX, c.READY_EVENT, 90)
            # Wide enough for the sidebar at both scales.
            user32.SetWindowPos(wintypes.HWND(hwnd), None, 40, 20, 1700, 980, 0x0004 | 0x0010)
            app.drain(2.5)
            f.front(hwnd)
            click(app, hwnd, 24, -260, 0.8)
            move(hwnd, 700, 500)
            app.drain(1.0)
            say(f"{tag}: the window", dpi=user32.GetDpiForWindow(wintypes.HWND(hwnd)), client=c.client_on_screen(hwnd), dwm=c.window_attributes(hwnd))
            shot(hwnd, f"{tag}-at-rest")
            rest = bare(hwnd)
            check(f"{tag}: at rest", max(seen(hwnd, light).values()) < 1, **seen(hwnd, light))

            # The pointer over the sidebar's rows, back and forth.
            for _ in range(6):
                for y in list(range(140, 420, 14)) + list(range(420, 140, -14)):
                    move(hwnd, 150, y)
                    time.sleep(0.01)
            move(hwnd, 700, 500)
            app.drain(1.2)
            rows = f.grab(hwnd, 52, 130, 290, 430)
            for _ in range(6):
                for y in list(range(140, 420, 14)) + list(range(420, 140, -14)):
                    move(hwnd, 150, y)
                    time.sleep(0.01)
            move(hwnd, 700, 500)
            app.drain(1.2)
            again = f.grab(hwnd, 52, 130, 290, 430)
            check(f"{tag}: rows look the same after the pointer went over them often", apart(rows, again) <= 2, apart=apart(rows, again))
            shot(hwnd, f"{tag}-after-the-pointer")

            # A menu over the sidebar, opened and closed.
            before = f.grab(hwnd, 52, 60, 600, 600)
            for _ in range(4):
                f.right_click(*at(hwnd, 150, 200))
                app.drain(0.7)
                tap(app, "escape", 0.5)
            f.right_click(*at(hwnd, 150, 200))
            app.drain(0.8)
            shot(hwnd, f"{tag}-menu")
            tap(app, "escape", 0.5)
            move(hwnd, 700, 500)
            app.drain(1.2)
            after = f.grab(hwnd, 52, 60, 600, 600)
            check(f"{tag}: a menu leaves nothing behind", apart(before, after) <= 2, apart=apart(before, after))

            # The window's edge dragged in and out.
            left, top, right, bottom = c.frame_on_screen(hwnd)
            user32.SetCursorPos(right, (top + bottom) // 2)
            time.sleep(0.3)
            press(True)
            worst, shots = 0, 0
            for step in list(range(0, 420, 14)) + list(range(420, -120, -14)):
                user32.SetCursorPos(right - step, (top + bottom) // 2)
                time.sleep(0.02)
                now = seen(hwnd, light)
                if max(now.values()) > worst:
                    worst = max(now.values())
                    if worst >= 1 and shots < 4:
                        shot(hwnd, f"{tag}-dragged-{step}")
                        shots += 1
            press(False)
            app.drain(1.0)
            width = c.client_on_screen(hwnd)[2]
            check(f"{tag}: nothing black or white while its edge is dragged", worst < 1 and width != right - left, share=worst, width=width)
            shot(hwnd, f"{tag}-after-the-drag")
            rest = {name: apart(image, bare(hwnd)[name]) for name, image in rest.items() if name == "rail"}
            say(f"{tag}: the rail before and after", **rest)
            app.close()
    display_scale(100)


def main():
    facts = {"before": c.system_facts(), "resolution": c.set_resolution(1920, 1080), "notices": f.close_notices(), "minimized": c.clear_desktop()}
    c.set_transparency(True)
    facts["wallpaper"] = c.set_scenic_wallpaper(OUT)
    time.sleep(2)
    print(json.dumps(facts, default=str), flush=True)
    for path in c.profile_dirs():
        shutil.rmtree(path, ignore_errors=True)
    try:
        {"close": close, "beside": beside, "tray": tray, "mica": mica}[PART]()
    except Exception as error:  # noqa: BLE001 - what was found so far is worth keeping
        check("the steps came to their end", False, error=repr(error))
        raise
    finally:
        ImageGrab.grab(all_screens=True).save(OUT / "screen-at-the-end.png")
        (OUT / "facts.json").write_text(json.dumps(f.FACTS, indent=1, ensure_ascii=False, default=str), encoding="utf-8")


main()
