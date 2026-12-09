"""kata.autostart: the command Windows runs at sign-in, and the switch that stores it, without Qt.

The registry here is a dict (FakeRegistry) from (key, value name) to what winreg gives back for a
value: a str for a string, bytes for a binary value, an int for a number. Nothing here touches the
real registry; tests/test_platform_windows.py tries the real one, in a scratch key.

The command is checked twice: against its exact text, and, on Windows, by having Windows itself
split it back into words (CommandLineToArgvW) for any folder names Windows allows.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import PureWindowsPath

import pytest
from hypothesis import given
from hypothesis import strategies as st

from kata.autostart import NAME, RUN, STARTUP_APPROVED, Autostart, Value, command

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="Windows splits command lines its own way")

if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    shell32.CommandLineToArgvW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_int)]
    shell32.CommandLineToArgvW.restype = ctypes.POINTER(wintypes.LPWSTR)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.LocalFree.argtypes = [wintypes.HLOCAL]
    kernel32.LocalFree.restype = wintypes.HLOCAL

SOURCE = PureWindowsPath(r"C:\Kata\.venv\Scripts\python.exe")  # sys.executable from the venv
FROM_SOURCE = r'"C:\Kata\.venv\Scripts\pythonw.exe" -m kata'
PACKAGED = PureWindowsPath(r"C:\Program Files\Kata\Kata.exe")  # sys.executable in the built exe

RUN_VALUE = (RUN, NAME)
MARK = (STARTUP_APPROVED, NAME)  # Task Manager's mark for the same entry
ENABLED_MARK = bytes.fromhex("020000000000000000000000")  # 2: enabled, as Task Manager writes it
DISABLED_MARK = bytes.fromhex("030000008dc0a1b2c3d4dc01")  # 3, then the time it was disabled


class FakeRegistry:
    """The registry as a dict. A write stores a string, as a REG_SZ value would hold."""

    def __init__(self, values: dict[tuple[str, str], Value] | None = None) -> None:
        self.values = dict(values or {})

    def read(self, key: str, name: str) -> Value | None:
        return self.values.get((key, name))

    def write(self, key: str, name: str, text: str) -> None:
        self.values[(key, name)] = text

    def delete(self, key: str, name: str) -> None:
        self.values.pop((key, name), None)


class RefusingRegistry:
    """A registry Windows won't let Kata touch: every call raises, as winreg does."""

    def read(self, key: str, name: str) -> Value | None:
        raise PermissionError(13, "Access is denied")

    def write(self, key: str, name: str, text: str) -> None:
        raise PermissionError(13, "Access is denied")

    def delete(self, key: str, name: str) -> None:
        raise PermissionError(13, "Access is denied")


def switch(values: dict[tuple[str, str], Value] | None = None) -> tuple[Autostart, FakeRegistry]:
    """The switch for the source command, over a registry holding `values`."""
    registry = FakeRegistry(values)
    return Autostart(registry, FROM_SOURCE), registry


def split(line: str) -> list[str]:
    """The words Windows makes of a command line."""
    count = ctypes.c_int()
    argv = shell32.CommandLineToArgvW(line, ctypes.byref(count))
    assert argv, ctypes.get_last_error()
    try:
        return [argv[i] for i in range(count.value)]
    finally:
        kernel32.LocalFree(ctypes.cast(argv, wintypes.HLOCAL))


# --- The command ----------------------------------------------------------------------------------


def test_from_source_it_runs_the_venvs_pythonw_on_the_package() -> None:
    # pythonw.exe has no console window, so none opens at sign-in.
    assert command(SOURCE, frozen=False) == FROM_SOURCE


def test_from_source_under_pythonw_the_command_is_the_same() -> None:
    assert command(SOURCE.with_name("pythonw.exe"), frozen=False) == FROM_SOURCE


def test_packaged_it_runs_the_exe_itself() -> None:
    assert command(PACKAGED, frozen=True) == r'"C:\Program Files\Kata\Kata.exe"'


# A folder name Windows allows: none of <>:"/\|?* or control characters, and not ending in a space
# or a dot. Spaces and letters from any script are fine.
FOLDER = st.text(
    st.characters(exclude_characters='<>:"/\\|?*', exclude_categories=("Cc", "Cs")), min_size=1, max_size=12
).filter(lambda name: name[-1] not in " .")


@windows_only
@given(folders=st.lists(FOLDER, min_size=1, max_size=4), frozen=st.booleans())
def test_windows_splits_the_command_back_into_the_program_and_its_arguments(
    folders: list[str], frozen: bool
) -> None:
    executable = PureWindowsPath("C:\\", *folders, "Kata.exe" if frozen else "python.exe")
    if frozen:
        expected = [str(executable)]
    else:
        expected = [str(executable.with_name("pythonw.exe")), "-m", "kata"]
    assert split(command(executable, frozen=frozen)) == expected


# --- Where it is kept -----------------------------------------------------------------------------


def test_the_keys_and_the_name_are_the_ones_windows_reads() -> None:
    # Under HKEY_CURRENT_USER: the Run key, whose every value Windows runs at sign-in, and the key
    # where Task Manager's Startup apps marks an entry of the Run key enabled or disabled.
    assert RUN == "Software\\Microsoft\\Windows\\CurrentVersion\\Run"
    assert STARTUP_APPROVED == "Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\StartupApproved\\Run"
    assert NAME == "Kata"


# --- On and off -----------------------------------------------------------------------------------


def test_off_when_nothing_is_there() -> None:
    kata, _ = switch()
    assert not kata.enabled()


def test_turned_on_the_run_value_is_the_command_and_there_is_no_mark() -> None:
    kata, registry = switch()
    kata.turn(True)
    assert registry.values == {RUN_VALUE: FROM_SOURCE}
    assert kata.enabled()


def test_a_command_read_back_as_a_new_string_still_counts_as_on() -> None:
    # winreg builds a new string on every read: equal text is what counts, not the same object.
    copy = "".join(FROM_SOURCE)
    assert copy == FROM_SOURCE and copy is not FROM_SOURCE
    kata, _ = switch({RUN_VALUE: copy})
    assert kata.enabled()


def test_turned_off_neither_the_run_value_nor_the_mark_is_left() -> None:
    kata, registry = switch({RUN_VALUE: FROM_SOURCE, MARK: ENABLED_MARK})
    kata.turn(False)
    assert registry.values == {}
    assert not kata.enabled()


def test_turning_off_with_nothing_there_raises_nothing() -> None:
    kata, registry = switch()
    kata.turn(False)
    assert registry.values == {}


def test_another_command_under_the_name_counts_as_off_and_turning_on_replaces_it() -> None:
    # An old folder, or another copy of Kata: Windows would start that one, not this.
    old = r'"D:\old\Kata\.venv\Scripts\pythonw.exe" -m kata'
    kata, registry = switch({RUN_VALUE: old})
    assert not kata.enabled()
    kata.turn(True)
    assert registry.values == {RUN_VALUE: FROM_SOURCE}


def test_disabled_in_task_manager_counts_as_off_and_turning_on_clears_the_mark() -> None:
    kata, registry = switch({RUN_VALUE: FROM_SOURCE, MARK: DISABLED_MARK})
    assert not kata.enabled()
    kata.turn(True)
    assert registry.values == {RUN_VALUE: FROM_SOURCE}
    assert kata.enabled()


@pytest.mark.parametrize(
    "mark",
    [ENABLED_MARK, "", b"", "\x03", 3],
    ids=["enabled", "empty-string", "empty-binary", "string-starting-3", "number-3"],
)
def test_any_mark_but_a_binary_one_starting_with_3_counts_as_on(mark: Value) -> None:
    # Only a binary value whose first byte is 3 disables; GalaxyClient's mark is an empty string.
    kata, _ = switch({RUN_VALUE: FROM_SOURCE, MARK: mark})
    assert kata.enabled()


@pytest.mark.parametrize(
    "call",
    [lambda kata: kata.enabled(), lambda kata: kata.turn(True), lambda kata: kata.turn(False)],
    ids=["read", "turn-on", "turn-off"],
)
def test_a_refusal_from_the_registry_reaches_the_caller(call: Callable[[Autostart], object]) -> None:
    # The menu logs it and carries on; the switch doesn't hide it.
    with pytest.raises(PermissionError):
        call(Autostart(RefusingRegistry(), FROM_SOURCE))


VALUES = st.one_of(st.text(), st.binary(), st.integers(0, 2**32 - 1), st.lists(st.text()))
ELSEWHERE = st.tuples(
    st.sampled_from([RUN, STARTUP_APPROVED, "Software\\Kata"]), st.sampled_from(["Discord", "Steam", NAME])
).filter(lambda place: place not in (RUN_VALUE, MARK))


@given(
    run=st.none() | st.just(FROM_SOURCE) | VALUES,
    mark=st.none() | st.sampled_from([ENABLED_MARK, DISABLED_MARK]) | VALUES,
    others=st.dictionaries(ELSEWHERE, VALUES, max_size=4),
    on=st.booleans(),
)
def test_from_any_start_it_reads_back_as_turned_and_changes_nothing_else(
    run: Value | None, mark: Value | None, others: dict[tuple[str, str], Value], on: bool
) -> None:
    values = dict(others)
    if run is not None:
        values[RUN_VALUE] = run
    if mark is not None:
        values[MARK] = mark
    kata, registry = switch(values)
    kata.turn(on)
    assert kata.enabled() is on
    assert registry.values == ({**others, RUN_VALUE: FROM_SOURCE} if on else others)
