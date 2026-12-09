"""kata.platform.windows on the real Windows: the named mutex and the user's registry values.

These call Windows itself, so they run only there (as CI does). Every mutex test takes a name of
its own, so tests never meet each other's mutexes, or a running Kata's. The test's own handles are
opened and closed here with ctypes, written out from the Win32 documentation rather than taken
from the module.

The registry tests work only in a key of their own under HKEY_CURRENT_USER\\Software\\KataTests,
deleted afterwards, never in the Run key: a test that died there could leave a command Windows
would run at sign-in. They set up and check values with winreg directly, not through the module.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import uuid
from collections.abc import Iterator

import pytest

from kata.autostart import Registry
from kata.platform import windows

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="these are Windows objects")

if sys.platform == "win32":
    import ctypes
    import winreg
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateEventW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
    kernel32.CreateEventW.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL

ERROR_INVALID_HANDLE = 6  # what CreateMutexW gives when another kind of object has the name


def fresh_name() -> str:
    return f"Local\\KataDesktopMate.test.{uuid.uuid4()}"


def close(handle: int) -> None:
    assert kernel32.CloseHandle(handle)


def test_the_first_claim_gets_a_handle_and_a_second_is_refused() -> None:
    name = fresh_name()
    first = windows.claim_mutex(name)
    assert first is not None
    assert windows.claim_mutex(name) is None
    close(first)


def test_once_the_holder_lets_go_the_name_can_be_claimed_again() -> None:
    # A refused claim must not keep the mutex alive either: Windows hands it a handle to the
    # existing mutex, which claim_mutex has to close.
    name = fresh_name()
    first = windows.claim_mutex(name)
    assert first is not None
    assert windows.claim_mutex(name) is None
    close(first)
    again = windows.claim_mutex(name)
    assert again is not None
    close(again)


def test_a_refused_claim_does_not_spoil_the_next_claim_of_another_name() -> None:
    # A refusal leaves ERROR_ALREADY_EXISTS as the last error. A new name claimed next must
    # still count as new.
    taken = fresh_name()
    first = windows.claim_mutex(taken)
    assert first is not None
    assert windows.claim_mutex(taken) is None
    other = windows.claim_mutex(fresh_name())
    assert other is not None
    close(other)
    close(first)


def test_a_name_held_by_another_kind_of_object_raises() -> None:
    name = fresh_name()
    event = kernel32.CreateEventW(None, True, False, name)
    assert event
    with pytest.raises(OSError) as raised:
        windows.claim_mutex(name)
    assert raised.value.winerror == ERROR_INVALID_HANDLE
    close(event)


OFF_WINDOWS = """
import sys
sys.platform = "linux"
from kata.platform import windows
print(hasattr(windows, "claim_mutex"), hasattr(windows, "_kernel32"), hasattr(windows, "UserRegistry"))
"""


def test_off_windows_the_module_imports_without_its_windows_parts() -> None:
    # The guard lets the module import on any system, skipping the Windows setup there. Seen by
    # telling a fresh Python it runs on Linux before the import.
    done = subprocess.run([sys.executable, "-c", OFF_WINDOWS], capture_output=True, text=True, check=True)
    assert done.stdout.split() == ["False", "False", "False"]


HOLDER = """
import os, sys, time
from kata.platform.windows import claim_mutex
handle = claim_mutex(sys.argv[1])
print(os.getpid(), handle is not None, flush=True)
time.sleep(60)
"""


def test_a_killed_holder_leaves_nothing_behind() -> None:
    # What run-kata's --kill and a crash both come to: the process ends without letting go.
    # Windows closes its handles, and the next claim gets the name at once.
    name = fresh_name()
    holder = subprocess.Popen([sys.executable, "-c", HOLDER, name], stdout=subprocess.PIPE, text=True)
    try:
        assert holder.stdout is not None
        pid, held = holder.stdout.readline().split()
        assert held == "True"
        assert windows.claim_mutex(name) is None
        # The interpreter's own pid: from a venv, sys.executable is a launcher that waits for it.
        os.kill(int(pid), signal.SIGTERM)  # TerminateProcess
        holder.wait(timeout=10)
    finally:
        holder.kill()
    after = windows.claim_mutex(name)
    assert after is not None
    close(after)


# --- The user's registry values -------------------------------------------------------------------

SCRATCH = "Software\\KataTests"  # every key these tests write is under this one
COMMAND = '"C:\\Users\\someone\\Kata folder\\.venv\\Scripts\\pythonw.exe" -m kata'
DISABLED_MARK = bytes.fromhex("030000008dc0a1b2c3d4dc01")  # the shape of Task Manager's mark


def user() -> Registry:
    """The module's registry, typed as the Registry kata.autostart asks for, so mypy checks it fits."""
    return windows.UserRegistry()


def remove_key(path: str) -> None:
    """Delete `path` and everything under it: Windows only deletes a key that has no subkeys."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
            children = [winreg.EnumKey(key, index) for index in range(winreg.QueryInfoKey(key)[0])]
    except FileNotFoundError:
        return
    for child in children:
        remove_key(f"{path}\\{child}")
    winreg.DeleteKey(winreg.HKEY_CURRENT_USER, path)


@pytest.fixture
def scratch() -> Iterator[str]:
    """A key of the test's own under SCRATCH, not made yet. Deleted afterwards, and SCRATCH if empty."""
    path = f"{SCRATCH}\\{uuid.uuid4()}"
    yield path
    remove_key(path)
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, SCRATCH)
    except OSError:  # another test's key is still in it
        pass


def put(path: str, name: str, value: str | bytes) -> None:
    """Store a string as REG_SZ or bytes as REG_BINARY, as Windows or Task Manager would."""
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, path, access=winreg.KEY_SET_VALUE) as key:
        if isinstance(value, str):
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)
        else:
            winreg.SetValueEx(key, name, 0, winreg.REG_BINARY, value)


def stored(path: str, name: str) -> tuple[object, int]:
    """The value and its registry type, read without the module."""
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
        value, kind = winreg.QueryValueEx(key, name)
    return value, kind


def gone(path: str, name: str) -> bool:
    """Whether the value is missing, asked without the module."""
    try:
        stored(path, name)
    except FileNotFoundError:
        return True
    return False


def test_a_written_string_reads_back_the_same_and_is_stored_as_a_string(scratch: str) -> None:
    put(scratch, "Other", "stays")
    user().write(scratch, "Kata", COMMAND)
    assert user().read(scratch, "Kata") == COMMAND
    assert stored(scratch, "Kata") == (COMMAND, winreg.REG_SZ)
    assert stored(scratch, "Other") == ("stays", winreg.REG_SZ)


def test_writing_makes_a_missing_key_and_writing_again_overwrites(scratch: str) -> None:
    deeper = f"{scratch}\\Run"  # neither the scratch key nor this one exists yet
    user().write(deeper, "Kata", "first")
    user().write(deeper, "Kata", COMMAND)
    assert stored(deeper, "Kata") == (COMMAND, winreg.REG_SZ)
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, deeper) as key:
        assert winreg.QueryInfoKey(key)[1] == 1  # one value, not two


def test_a_binary_value_reads_back_as_its_bytes(scratch: str) -> None:
    put(scratch, "Kata", DISABLED_MARK)
    assert user().read(scratch, "Kata") == DISABLED_MARK


def test_an_empty_string_reads_as_empty_and_an_empty_binary_value_as_none(scratch: str) -> None:
    # winreg's own way, seen in M6 step 2: an empty binary value comes back as None, as if missing.
    put(scratch, "string", "")
    put(scratch, "binary", b"")
    assert user().read(scratch, "string") == ""
    assert user().read(scratch, "binary") is None


def test_a_missing_value_and_a_missing_key_read_as_none(scratch: str) -> None:
    put(scratch, "Other", "here")
    assert user().read(scratch, "Kata") is None
    assert user().read(f"{scratch}\\nowhere", "Kata") is None


def test_delete_removes_the_value_and_leaves_the_others(scratch: str) -> None:
    put(scratch, "Kata", COMMAND)
    put(scratch, "Other", "stays")
    user().delete(scratch, "Kata")
    assert gone(scratch, "Kata")
    assert stored(scratch, "Other") == ("stays", winreg.REG_SZ)


def test_deleting_a_missing_value_or_key_raises_nothing(scratch: str) -> None:
    put(scratch, "Other", "stays")
    user().delete(scratch, "Kata")
    user().delete(f"{scratch}\\nowhere", "Kata")
    assert stored(scratch, "Other") == ("stays", winreg.REG_SZ)
