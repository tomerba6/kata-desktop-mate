"""Kata's crash log: a sys.excepthook that appends each uncaught exception to a file.

From M6, Kata runs under pythonw.exe with no console, so an uncaught exception would leave no
trace. make_hook() builds a hook that appends an entry to the file it is given: a blank line, a
header with the clock's time to the second and its UTC offset, and the whole traceback, chained
causes included, in UTF-8. It makes the folder if need be.

The hook never raises itself. Anything that goes wrong while it writes (a full disk, a locked
file, a broken clock) is swallowed, since a crash log that crashes helps no one. Whatever
happened to the entry, it then hands the crash on to the previous hook, which prints it, and calls
`then`. `then` runs even if the previous hook raises, and that error is left to propagate.

PySide6 sends an exception raised in a slot, a timer or an event handler to sys.excepthook and
carries on, so the app passes a `then` that quits: a bug in Kata's 60 Hz tick would otherwise
write an entry every tick.

This module is plain Python with no Qt. The path and the clock are passed in; the app passes a
clock that reads the local time with its offset, datetime.now().astimezone().
"""

from __future__ import annotations

import traceback
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from types import TracebackType

type ExceptHook = Callable[[type[BaseException], BaseException, TracebackType | None], object]


def make_hook(
    path: Path, clock: Callable[[], datetime], previous: ExceptHook, then: Callable[[], None]
) -> ExceptHook:
    """A sys.excepthook that appends to `path`, then calls `previous`, then `then`."""

    def hook(kind: type[BaseException], error: BaseException, tb: TracebackType | None) -> None:
        try:
            when = clock().isoformat(sep=" ", timespec="seconds")
            trace = "".join(traceback.format_exception(kind, error, tb))
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as log:
                log.write(f"\n=== Kata crashed at {when} ===\n{trace}")
        except Exception:
            pass  # the log must never be the next crash
        try:
            previous(kind, error, tb)
        finally:
            then()

    return hook
