"""Start with Windows: the command Windows runs at sign-in, and the switch that stores it.

At each sign-in, Windows runs every value under the user's Run key (RUN, under HKEY_CURRENT_USER).
Kata's is the value NAME, holding command(). From source that is the virtual environment's
pythonw.exe running the package (`-m kata`), with no console window. When packaged, it is the exe
itself. The program's path is always quoted, so a folder with spaces in its name works.

Task Manager's Startup apps disables an entry without removing it: it keeps a mark of the same name
under STARTUP_APPROVED. Microsoft doesn't document the mark. The ones seen on Windows 11 are binary
values whose first byte is 2 for an enabled entry and 3 for a disabled one (M6 plan). So a binary
mark starting with DISABLED counts as disabled, and anything else, or no mark at all, as enabled.

Autostart.enabled() is True only when Kata will start: the Run value is exactly this Kata's
command, and no mark disables it. Another command under the name, from an old folder or another
copy of Kata, counts as off. turn(True) writes the command and then removes any mark, so turning
it on in Kata re-enables it in Task Manager too. turn(False) removes both. Kata never writes a mark.

The registry is reached through Registry, a Protocol, so the tests use a dict; the real one is in
kata.platform.windows. An OSError from the registry passes through, for the caller to handle. No Qt.
"""

from __future__ import annotations

from pathlib import PureWindowsPath
from typing import Protocol

RUN = "Software\\Microsoft\\Windows\\CurrentVersion\\Run"
STARTUP_APPROVED = "Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\StartupApproved\\Run"
NAME = "Kata"  # the value's name under both keys
DISABLED = 3  # the first byte of a mark that disables the entry

type Value = str | bytes | int | list[str]  # what a registry value holds, as winreg gives it back


class Registry(Protocol):
    """Values under HKEY_CURRENT_USER, by key path and value name."""

    def read(self, key: str, name: str) -> Value | None:
        """The value, or None when the key or the value isn't there."""
        ...

    def write(self, key: str, name: str, text: str) -> None:
        """Store `text` as a string value, making the key if need be."""
        ...

    def delete(self, key: str, name: str) -> None:
        """Remove the value; one that isn't there is no error."""
        ...


def command(executable: PureWindowsPath, frozen: bool) -> str:
    """What the Run value holds for Kata running as `executable` (sys.executable).

    `frozen` is True in the packaged exe. From source, the pythonw.exe beside `executable` runs
    the package, so the command is the same whether Kata was started by python.exe or pythonw.exe.
    """
    if frozen:
        return f'"{executable}"'
    return f'"{executable.with_name("pythonw.exe")}" -m kata'


class Autostart:
    """Whether Windows starts this Kata at sign-in, and the switch that changes it."""

    def __init__(self, registry: Registry, command: str) -> None:
        self.registry = registry
        self.command = command  # this Kata's command, from command()

    def enabled(self) -> bool:
        """True when Windows will start this Kata at the next sign-in."""
        ours = self.registry.read(RUN, NAME) == self.command
        return ours and not _disables(self.registry.read(STARTUP_APPROVED, NAME))

    def turn(self, on: bool) -> None:
        """Start this Kata at sign-in, or don't. Either way Task Manager's mark goes."""
        if on:
            self.registry.write(RUN, NAME, self.command)  # first: if Windows refuses it, nothing changed
        else:
            self.registry.delete(RUN, NAME)
        self.registry.delete(STARTUP_APPROVED, NAME)


def _disables(mark: Value | None) -> bool:
    """Whether Task Manager's mark disables the entry: binary, with DISABLED as its first byte."""
    return isinstance(mark, bytes) and mark.startswith(bytes([DISABLED]))
