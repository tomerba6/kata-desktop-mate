"""Start Kata: the QApplication, the sprites, the body, the window, and where it stands.

main() first names the app "Kata", which also names its folder: Qt's AppConfigLocation, which is
%LOCALAPPDATA%\\Kata on Windows. It installs the crash hook (kata.crashlog): an uncaught exception
is appended to crash.log in that folder and printed, and then the app ends with exit code 1. Then
it claims the named mutex ONE_COPY (kata.platform.windows), so that only one Kata runs for each
signed-in user. A copy that finds it taken logs `already-running` and ends with code 0, before it
makes any window. Windows lets go of the mutex however Kata ends, so a killed Kata never stops the
next one.

Next it loads the settings from settings.json in the same folder (kata.settings), with defaults
for whatever the file can't give, and logs what it got and what fell back. Then main() reads the
sprite facts, loads the frames at the settings' size, and stands Kata's body in the middle of the
primary screen's floor. The floor is the first row below the area Qt says windows may use: the top
of the taskbar, or the screen's bottom edge when the taskbar auto-hides, since Qt then counts the
whole screen as usable. The window is handed the body, a brain (the default behaviour, the sheet's
walking speed at that size, paused if the settings say so, and a random.Random seeded by the OS),
the clock, Qt's desktop and a log function, and is set on top or not before it is shown.

The menu (kata.menu) goes on the window, for a right-click on Kata, and on a tray icon showing
Kata's head. It saves each change to the settings. Its Start with Windows is a kata.autostart
switch over the user's registry (kata.platform.windows), for the command that starts this Kata
the way it runs now: from source, or as the packaged exe. Closing the menu, or any window, never
ends the app: only Quit does.

With KATA_LOG=1 in the environment, the log prints the settings, whether Windows will start Kata
at sign-in, where Kata was placed and, from then on, each grab, release, landing, click, menu
pick and change of state.
"""

from __future__ import annotations

import os
import random
import sys
import time
from datetime import datetime
from pathlib import Path, PureWindowsPath

from PySide6.QtCore import QStandardPaths
from PySide6.QtWidgets import QApplication

from kata.autostart import Autostart, command
from kata.body import Body, PhysicsConfig
from kata.brain import BehaviourConfig, Brain
from kata.crashlog import make_hook
from kata.geometry import start_feet
from kata.menu import KataMenu, make_tray
from kata.platform.windows import UserRegistry, claim_mutex
from kata.settings import load
from kata.sheet import read_sheet_info, walk_speed
from kata.sprites import load_frames, tray_icon
from kata.switches import is_on, log_line
from kata.window import Log, PetWindow, qt_desktop, to_rect

NAME = "Kata"  # the app's name, and so its folder's
CRASH_LOG = "crash.log"
SETTINGS = "settings.json"
ONE_COPY = "Local\\KataDesktopMate"  # the mutex's name; Local: one for each signed-in user


def main() -> None:
    started = time.perf_counter()
    QApplication.setApplicationName(NAME)  # before anything asks Qt for the folder
    folder = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppConfigLocation))
    sys.excepthook = make_hook(folder / CRASH_LOG, clock=local_now, previous=sys.excepthook, then=crashed)
    log = printing_log(started) if is_on("KATA_LOG", os.environ) else silent_log
    if claim_mutex(ONE_COPY) is None:  # held until the process ends, when Windows lets it go
        log("already-running")
        return
    path = folder / SETTINGS
    loaded = load(path)
    settings = loaded.settings
    fallbacks = loaded.fallbacks or "none"
    log("settings", scale=settings.scale, paused=settings.paused, on_top=settings.on_top, fallbacks=fallbacks)

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)  # closing the menu must never end Kata
    sheet = read_sheet_info()

    screen = app.primaryScreen()
    area = to_rect(screen.availableGeometry())
    feet = start_feet(area)
    body = Body(*feet, PhysicsConfig())
    brain = Brain(BehaviourConfig(), walk_speed(sheet, settings.scale), random.Random())
    brain.pause(settings.paused)
    window = PetWindow(
        load_frames(sheet, settings.scale),
        sheet,
        settings.scale,
        body,
        brain,
        clock=time.perf_counter,
        desktop=qt_desktop,
        log=log,
    )
    window.set_on_top(settings.on_top)
    frozen = getattr(sys, "frozen", False)  # True in the packaged exe
    autostart = Autostart(UserRegistry(), command(PureWindowsPath(sys.executable), frozen))
    menu = KataMenu(window, settings, path, log=log, on_quit=QApplication.quit, autostart=autostart)
    log("autostart", on=menu.autostart_item.isChecked())
    window.menu = menu
    tray = make_tray(menu, tray_icon(sheet))
    tray.show()
    window.show()

    placed = window.geometry()
    log(
        "placed",
        screen=screen.name(),
        dpr=screen.devicePixelRatio(),
        area=(area.x, area.y, area.w, area.h),
        feet=feet,
        window=(placed.x(), placed.y(), placed.width(), placed.height()),
    )

    code = app.exec()
    tray.hide()  # out of the tray now, not whenever Python lets go of it on the way out
    sys.exit(code)


def local_now() -> datetime:
    """The local time with its UTC offset, for the crash log's header."""
    return datetime.now().astimezone()


def crashed() -> None:
    """After an uncaught exception is logged: end the event loop, and so the app, with code 1."""
    QApplication.exit(1)


def printing_log(started: float) -> Log:
    """A log that prints each event as a KATA_LOG line, timed from `started` (perf_counter)."""

    def log(event: str, **fields: object) -> None:
        print(log_line(time.perf_counter() - started, event, **fields), flush=True)

    return log


def silent_log(event: str, **fields: object) -> None:
    """KATA_LOG is off: log nothing."""
