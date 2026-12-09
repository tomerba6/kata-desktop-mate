"""Windows-only calls, through ctypes: what Qt doesn't offer.

claim_mutex() keeps Kata to one copy. It asks Windows for a named mutex: the first process to ask
creates it, and Windows tells any later one that it already exists. A process's handles close
however it ends, killed or crashed included, and the mutex goes with the last of them, so nothing
is ever left behind that could stop the next Kata. A lock file can be: after a kill it stays on
disk naming a process id that Windows may give to another program (M5 plan, step 5).

UserRegistry reads, writes and deletes values under HKEY_CURRENT_USER, through winreg. It is the
real Registry that kata.autostart asks for: what Start with Windows means lives there, and this
only does the reading and writing. A key or a value that isn't there reads as None and deletes
without complaint; any other refusal raises OSError.

The Windows setup is guarded by sys.platform == "win32", so the module imports anywhere, but its
functions and UserRegistry exist only on Windows. No Qt.
"""

from __future__ import annotations

import sys

from kata.autostart import Value

if sys.platform == "win32":  # pragma: no branch (Kata runs on Windows only, and so does CI)
    import ctypes
    import winreg
    from ctypes import wintypes

    ERROR_ALREADY_EXISTS = 183  # WinError.h

    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    # Handles are pointer-sized; without these declarations ctypes would cut them to 32 bits.
    _kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
    _kernel32.CreateMutexW.restype = wintypes.HANDLE
    _kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    _kernel32.CloseHandle.restype = wintypes.BOOL

    def claim_mutex(name: str) -> int | None:
        """Create the mutex `name` and return its handle, or None if some process already has it.

        Keep the handle, and don't close it, for as long as the claim should last: for Kata, until
        the process ends, when Windows closes it. Raises OSError if Windows refuses the name, as
        it does when another kind of object already has it.
        """
        # Windows sets 0 itself when it creates a new mutex (seen on Windows 11), but its documentation
        # promises only ERROR_ALREADY_EXISTS, so don't let an earlier claim's value stand.
        ctypes.set_last_error(0)
        handle: int | None = _kernel32.CreateMutexW(None, False, name)
        error = ctypes.get_last_error()
        if not handle:
            raise ctypes.WinError(error)
        if error == ERROR_ALREADY_EXISTS:
            _kernel32.CloseHandle(handle)  # a handle to the other one's mutex: holding it would keep it alive
            return None
        return handle

    class UserRegistry:
        """Values under HKEY_CURRENT_USER, by key path and value name: kata.autostart's Registry."""

        def read(self, key: str, name: str) -> Value | None:
            """The value as winreg gives it back, or None when the key or the value isn't there.

            An empty binary value comes back as None too: that is winreg's way (M6 plan, step 2).
            """
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as opened:
                    value: Value | None = winreg.QueryValueEx(opened, name)[0]
            except FileNotFoundError:  # no such key, or no such value
                return None
            return value

        def write(self, key: str, name: str, text: str) -> None:
            """Store `text` as a string value (REG_SZ), making the key if need be."""
            with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, key, access=winreg.KEY_SET_VALUE) as opened:
                winreg.SetValueEx(opened, name, 0, winreg.REG_SZ, text)

        def delete(self, key: str, name: str) -> None:
            """Remove the value. A key or a value that isn't there is no error."""
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key, access=winreg.KEY_SET_VALUE) as opened:
                    winreg.DeleteValue(opened, name)
            except FileNotFoundError:  # no such key, or no such value: either way it's gone
                pass
