"""kata.platform.windows: the named mutex that keeps Kata to one copy, on the real Windows.

These call Windows itself, so they run only there (as CI does). Every test takes a name of its
own, so tests never meet each other's mutexes, or a running Kata's. The test's own handles are
opened and closed here with ctypes, written out from the Win32 documentation rather than taken
from the module.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import uuid

import pytest

from kata.platform import windows

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="a named mutex is a Windows object")

if sys.platform == "win32":
    import ctypes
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
print(hasattr(windows, "claim_mutex"), hasattr(windows, "_kernel32"))
"""


def test_off_windows_the_module_imports_without_its_windows_parts() -> None:
    # The guard lets the module import on any system, skipping the Windows setup there. Seen by
    # telling a fresh Python it runs on Linux before the import.
    done = subprocess.run([sys.executable, "-c", OFF_WINDOWS], capture_output=True, text=True, check=True)
    assert done.stdout.split() == ["False", "False"]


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
