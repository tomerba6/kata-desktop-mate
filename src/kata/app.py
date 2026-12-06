"""Start Kata: the QApplication, the sprites, the body, the window, and where it stands.

main() first names the app "Kata", which also names its folder: Qt's AppConfigLocation, which is
%LOCALAPPDATA%\\Kata on Windows. It installs the crash hook (kata.crashlog): an uncaught exception
is appended to crash.log in that folder and printed, and then the app ends with exit code 1. Then
it claims the named mutex ONE_COPY (kata.platform.windows), so that only one Kata runs for each
signed-in user. A copy that finds it taken logs `already-running` and ends with code 0, before it
makes any window. Windows lets go of the mutex however Kata ends, so a killed Kata never stops the
next one.

Then main() reads the sprite facts, loads the frames at SCALE, and stands Kata's body in the middle of
the primary screen's floor. The floor is the first row below the area Qt says windows may use: the
top of the taskbar, or the screen's bottom edge when the taskbar auto-hides, since Qt then counts
the whole screen as usable. The window is handed the body, a brain (the default behaviour, the
sheet's walking speed at SCALE, and a random.Random seeded by the OS), the clock, Qt's desktop and
a log function, and then a menu for a right-click on Kata that holds Quit. With KATA_LOG=1 in the
environment, the log prints where Kata was placed and, from then on, each grab, release, landing,
click and change of state.
"""

from __future__ import annotations

import os
import random
import sys
import time
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QStandardPaths
from PySide6.QtWidgets import QApplication, QMenu

from kata.body import Body, PhysicsConfig
from kata.brain import BehaviourConfig, Brain
from kata.crashlog import make_hook
from kata.geometry import start_feet
from kata.platform.windows import claim_mutex
from kata.sheet import read_sheet_info, walk_speed
from kata.sprites import load_frames
from kata.switches import is_on, log_line
from kata.window import Log, PetWindow, qt_desktop, to_rect

SCALE = 3  # each sprite pixel becomes a SCALE x SCALE block; milestone 5 makes it a setting
NAME = "Kata"  # the app's name, and so its folder's
CRASH_LOG = "crash.log"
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

    app = QApplication(sys.argv)
    sheet = read_sheet_info()

    screen = app.primaryScreen()
    area = to_rect(screen.availableGeometry())
    feet = start_feet(area)
    body = Body(*feet, PhysicsConfig())
    brain = Brain(BehaviourConfig(), walk_speed(sheet, SCALE), random.Random())
    window = PetWindow(
        load_frames(sheet, SCALE),
        sheet,
        SCALE,
        body,
        brain,
        clock=time.perf_counter,
        desktop=qt_desktop,
        log=log,
    )
    window.menu = QMenu()  # a right-click on Kata: Quit, until the tray menu arrives
    window.menu.addAction("Quit").triggered.connect(QApplication.quit)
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

    sys.exit(app.exec())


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
