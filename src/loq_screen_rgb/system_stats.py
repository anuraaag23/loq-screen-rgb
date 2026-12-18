"""Windows CPU, idle, keypress-zone, and foreground-app monitors (pure ctypes)."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from pathlib import Path
from typing import Protocol


class CpuMonitor(Protocol):
    """Protocol for reading system CPU utilization percentage in ``0.0..100.0``."""

    def read_percent(self) -> float: ...


class IdleMonitor(Protocol):
    """Protocol for reading seconds elapsed since last user keyboard/mouse input."""

    def idle_seconds(self) -> float: ...


class KeyActivityReader(Protocol):
    """Protocol returning whether keys were pressed in each of the 4 keyboard zones."""

    def poll_zone_hits(self) -> tuple[bool, bool, bool, bool]: ...
    def poll_key_events(self) -> tuple[tuple[bool, bool, bool, bool], str | None]: ...
    def read_lock_states(self) -> tuple[bool, bool, bool, bool]: ...


class ForegroundAppReader(Protocol):
    """Protocol returning lowercase executable name (e.g. ``'vlc.exe'``) of active window."""

    def read_process_name(self) -> str | None: ...


class _FILETIME(ctypes.Structure):
    _fields_ = [("dwLowDateTime", wintypes.DWORD), ("dwHighDateTime", wintypes.DWORD)]


class _LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


def _ft_to_int(ft: _FILETIME) -> int:
    return (int(ft.dwHighDateTime) << 32) | int(ft.dwLowDateTime)


# Virtual-key groupings mapped left-to-right across the 4 physical keyboard zones
_ZONE_VK_MAP: tuple[tuple[int, ...], ...] = (
    # Zone 0 (Left): Esc, ~, 1-3, Tab/Q/W/E, Caps/A/S/D, LShift/Z/X/C, LCtrl/Win/LAlt
    (
        0x1B, 0xC0, 0x31, 0x32, 0x33, 0x09, 0x51, 0x57, 0x45, 0x14,
        0x41, 0x53, 0x44, 0xA0, 0x5A, 0x58, 0x43, 0xA2, 0x5B, 0xA4,
        0x70, 0x71, 0x72,
    ),
    # Zone 1 (Center-Left): 4-6, R/T/Y, F/G/H, V/B/N, Space, F4-F6
    (
        0x34, 0x35, 0x36, 0x52, 0x54, 0x59, 0x46, 0x47, 0x48,
        0x56, 0x42, 0x4E, 0x20, 0x73, 0x74, 0x75,
    ),
    # Zone 2 (Center-Right): 7-0, -, U/I/O/P, J/K/L/;, M/,/./, RWin, Apps, RAlt, F7-F10
    (
        0x37, 0x38, 0x39, 0x30, 0xBD, 0x55, 0x49, 0x4F, 0x50,
        0x4A, 0x4B, 0x4C, 0xBA, 0x4D, 0xBC, 0xBE, 0xBF, 0x5C, 0x5D, 0xA5,
        0x76, 0x77, 0x78, 0x79,
    ),
    # Zone 3 (Right + Arrows + Numpad): =, Backspace, []\, ' , Enter, RShift, RCtrl, Nav, Arrows, Numpad
    (
        0xBB, 0x08, 0xDB, 0xDD, 0xDC, 0xDE, 0x0D, 0xA1, 0xA3,
        0x25, 0x26, 0x27, 0x28, 0x2C, 0x13, 0x90, 0x91, 0x2D, 0x2E, 0x24, 0x23, 0x21, 0x22,
        0x60, 0x61, 0x62, 0x63, 0x64, 0x65, 0x66, 0x67, 0x68, 0x69,
        0x6A, 0x6B, 0x6D, 0x6E, 0x6F, 0x7A, 0x7B,
    ),
)


class WindowsCpuMonitor:
    """Computes total Windows CPU utilization via ``kernel32.GetSystemTimes``."""

    def __init__(self) -> None:
        self._k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self._k32.GetSystemTimes.restype = wintypes.BOOL
        self._k32.GetSystemTimes.argtypes = [
            ctypes.POINTER(_FILETIME),
            ctypes.POINTER(_FILETIME),
            ctypes.POINTER(_FILETIME),
        ]
        self._prev: tuple[int, int, int] | None = None

    def read_percent(self) -> float:
        idle_ft, kern_ft, user_ft = _FILETIME(), _FILETIME(), _FILETIME()
        if not self._k32.GetSystemTimes(
            ctypes.byref(idle_ft), ctypes.byref(kern_ft), ctypes.byref(user_ft)
        ):
            return 0.0
        curr = (_ft_to_int(idle_ft), _ft_to_int(kern_ft), _ft_to_int(user_ft))
        if self._prev is None:
            self._prev = curr
            return 0.0

        d_idle = curr[0] - self._prev[0]
        d_total = (curr[1] - self._prev[1]) + (curr[2] - self._prev[2])
        self._prev = curr
        if d_total <= 0:
            return 0.0
        busy = (1.0 - (d_idle / d_total)) * 100.0
        return max(0.0, min(100.0, busy))


class WindowsIdleMonitor:
    """Reads user input inactivity duration via ``user32.GetLastInputInfo``."""

    def __init__(self) -> None:
        self._u32 = ctypes.WinDLL("user32", use_last_error=True)
        self._k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self._u32.GetLastInputInfo.restype = wintypes.BOOL
        self._u32.GetLastInputInfo.argtypes = [ctypes.POINTER(_LASTINPUTINFO)]
        self._k32.GetTickCount64.restype = ctypes.c_uint64
        self._k32.GetTickCount64.argtypes = []

    def idle_seconds(self) -> float:
        lii = _LASTINPUTINFO()
        lii.cbSize = ctypes.sizeof(_LASTINPUTINFO)
        if not self._u32.GetLastInputInfo(ctypes.byref(lii)):
            return 0.0
        tick_ms = int(self._k32.GetTickCount64()) & 0xFFFFFFFF
        elapsed_ms = (tick_ms - int(lii.dwTime)) & 0xFFFFFFFF
        return max(0.0, elapsed_ms / 1000.0)


class WindowsKeyActivityReader:
    """Polls physical key presses per keyboard zone and Ctrl shortcuts via ``GetAsyncKeyState``."""

    _VK_CONTROL = 0x11
    _VK_SHIFT = 0x10
    _VK_MENU = 0x12
    _VK_CAPITAL = 0x14
    _VK_NUMLOCK = 0x90
    _VK_SCROLL = 0x91
    _CTRL_SHORTCUTS: dict[int, str] = {
        0x41: "select-all",
        0x43: "copy",
        0x46: "find",
        0x56: "paste",
        0x53: "save",
        0x58: "cut",
        0x59: "redo",
        0x5A: "undo",
    }

    def __init__(self) -> None:
        self._u32 = ctypes.WinDLL("user32", use_last_error=True)
        self._u32.GetAsyncKeyState.restype = ctypes.c_short
        self._u32.GetAsyncKeyState.argtypes = [ctypes.c_int]
        self._u32.GetKeyState.restype = ctypes.c_short
        self._u32.GetKeyState.argtypes = [ctypes.c_int]
        self._prev_down: set[int] = set()
        self.drain()

    def drain(self) -> None:
        """Clear latched historical key bits so mode switches don't trigger stale hits."""
        self._prev_down.clear()
        for vk_list in _ZONE_VK_MAP:
            for vk in vk_list:
                state = int(self._u32.GetAsyncKeyState(vk))
                if state & 0x8000:
                    self._prev_down.add(vk)

    def poll_key_events(self) -> tuple[tuple[bool, bool, bool, bool], str | None]:
        ctrl_held = any(
            bool(int(self._u32.GetAsyncKeyState(k)) & 0x8000)
            for k in (self._VK_CONTROL, 0xA2, 0xA3)
        )
        hits = [False, False, False, False]
        shortcut: str | None = None
        for z_idx, vk_list in enumerate(_ZONE_VK_MAP):
            for vk in vk_list:
                state = int(self._u32.GetAsyncKeyState(vk))
                is_down = bool(state & 0x8000)
                pressed_since_last = bool(state & 0x0001)
                fresh_press = pressed_since_last or (is_down and vk not in self._prev_down)
                if fresh_press:
                    # Skip tagging modifier keys alone so typing zone matches the letter/key pressed
                    if vk not in (0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5, 0x5B):
                        hits[z_idx] = True
                    if ctrl_held and vk in self._CTRL_SHORTCUTS:
                        shortcut = self._CTRL_SHORTCUTS[vk]
                    elif shortcut is None and vk == 0x0D:
                        shortcut = "enter"
                    elif shortcut is None and vk == 0x08:
                        shortcut = "backspace"
                if is_down:
                    self._prev_down.add(vk)
                else:
                    self._prev_down.discard(vk)
        return (hits[0], hits[1], hits[2], hits[3]), shortcut

    def read_lock_states(self) -> tuple[bool, bool, bool, bool]:
        caps = bool(int(self._u32.GetKeyState(self._VK_CAPITAL)) & 0x0001)
        mod_held = any(
            bool(int(self._u32.GetAsyncKeyState(vk)) & 0x8000)
            for vk in (self._VK_CONTROL, self._VK_SHIFT, self._VK_MENU)
        )
        num_lock = bool(int(self._u32.GetKeyState(self._VK_NUMLOCK)) & 0x0001)
        scroll_lock = bool(int(self._u32.GetKeyState(self._VK_SCROLL)) & 0x0001)
        return (caps, mod_held, num_lock, scroll_lock)

    def poll_zone_hits(self) -> tuple[bool, bool, bool, bool]:
        return self.poll_key_events()[0]


class WindowsForegroundAppReader:
    """Reads the lowercase executable name of the active foreground window."""

    _PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

    def __init__(self) -> None:
        self._u32 = ctypes.WinDLL("user32", use_last_error=True)
        self._k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self._u32.GetForegroundWindow.restype = wintypes.HWND
        self._u32.GetForegroundWindow.argtypes = []
        self._u32.GetWindowThreadProcessId.restype = wintypes.DWORD
        self._u32.GetWindowThreadProcessId.argtypes = [
            wintypes.HWND,
            ctypes.POINTER(wintypes.DWORD),
        ]
        self._k32.OpenProcess.restype = wintypes.HANDLE
        self._k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        self._k32.CloseHandle.restype = wintypes.BOOL
        self._k32.CloseHandle.argtypes = [wintypes.HANDLE]
        self._k32.QueryFullProcessImageNameW.restype = wintypes.BOOL
        self._k32.QueryFullProcessImageNameW.argtypes = [
            wintypes.HANDLE,
            wintypes.DWORD,
            wintypes.LPWSTR,
            ctypes.POINTER(wintypes.DWORD),
        ]

    def read_process_name(self) -> str | None:
        hwnd = self._u32.GetForegroundWindow()
        if not hwnd:
            return None
        pid = wintypes.DWORD(0)
        self._u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if not pid.value:
            return None
        hproc = self._k32.OpenProcess(self._PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
        if not hproc:
            return None
        try:
            buf = ctypes.create_unicode_buffer(512)
            size = wintypes.DWORD(512)
            if not self._k32.QueryFullProcessImageNameW(hproc, 0, buf, ctypes.byref(size)):
                return None
            return Path(buf.value).name.lower()
        finally:
            self._k32.CloseHandle(hproc)


class FakeCpuMonitor:
    """Deterministic CPU percentage provider for tests."""

    def __init__(self, samples: list[float]) -> None:
        self._samples = samples or [0.0]
        self._idx = 0

    def read_percent(self) -> float:
        val = self._samples[min(self._idx, len(self._samples) - 1)]
        self._idx += 1
        return max(0.0, min(100.0, val))


class FakeIdleMonitor:
    """Deterministic idle-seconds provider for tests."""

    def __init__(self, seconds: float = 0.0) -> None:
        self.seconds = seconds

    def idle_seconds(self) -> float:
        return max(0.0, float(self.seconds))


class FakeKeyActivityReader:
    """Deterministic keypress-zone sequence for tests."""

    def __init__(
        self,
        hits: list[tuple[bool, bool, bool, bool]],
        shortcuts: list[str | None] | None = None,
        lock_states: tuple[bool, bool, bool, bool] = (False, False, True, False),
    ) -> None:
        self._hits = hits or [(False, False, False, False)]
        self._shortcuts = shortcuts or []
        self.lock_states = lock_states
        self._idx = 0

    def poll_key_events(self) -> tuple[tuple[bool, bool, bool, bool], str | None]:
        idx = min(self._idx, len(self._hits) - 1)
        val = self._hits[idx]
        sc = self._shortcuts[idx] if idx < len(self._shortcuts) else None
        self._idx += 1
        return val, sc

    def read_lock_states(self) -> tuple[bool, bool, bool, bool]:
        return self.lock_states

    def poll_zone_hits(self) -> tuple[bool, bool, bool, bool]:
        return self.poll_key_events()[0]


class FakeForegroundAppReader:
    """Deterministic foreground executable provider for tests."""

    def __init__(self, process_name: str | None = None) -> None:
        self.process_name = process_name

    def read_process_name(self) -> str | None:
        return self.process_name
