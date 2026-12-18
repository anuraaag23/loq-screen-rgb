"""Native Win32 system tray controller and global hotkeys (pure ctypes)."""

from __future__ import annotations

import ctypes
import functools
import threading
from ctypes import wintypes
from dataclasses import dataclass
from typing import Callable

from .color_math import SamplingMode
from .protocol import Brightness

_WM_USER = 0x0400
_WM_TRAYICON = _WM_USER + 20
_WM_QUIT_TRAY = _WM_USER + 21
_WM_DESTROY = 0x0002
_WM_COMMAND = 0x0111
_WM_LBUTTONUP = 0x0202
_WM_LBUTTONDBLCLK = 0x0203
_WM_RBUTTONUP = 0x0205
_WM_HOTKEY = 0x0312

_MOD_ALT = 0x0001
_MOD_CONTROL = 0x0002
_MOD_NOREPEAT = 0x4000
_VK_F11 = 0x7A
_VK_F12 = 0x7B
_HK_CYCLE_MODE = 1
_HK_TOGGLE_PAUSE = 2

_NIM_ADD = 0x00000000
_NIM_MODIFY = 0x00000001
_NIM_DELETE = 0x00000002
_NIF_MESSAGE = 0x00000001
_NIF_ICON = 0x00000002
_NIF_TIP = 0x00000004

_MF_STRING = 0x00000000
_MF_POPUP = 0x00000010
_MF_SEPARATOR = 0x00000800
_MF_CHECKED = 0x00000008
_MF_GRAYED = 0x00000001
_TPM_BOTTOMALIGN = 0x0020
_TPM_LEFTALIGN = 0x0000

_ID_OPEN_GUI = 1000
_ID_PAUSE = 1001
_ID_MODE_VIBRANT = 1002
_ID_MODE_DOMINANT = 1003
_ID_MODE_AVERAGE = 1004
_ID_MODE_AMBIENT = 1005
_ID_MODE_MOVIE = 1006
_ID_MODE_MUSIC = 1007
_ID_MODE_TYPING = 1008
_ID_MODE_COMBO = 1009
_ID_MODE_TYPEWRITER = 1010
_ID_MODE_HEATMAP = 1011
_ID_MODE_LOCKS = 1012
_ID_MODE_GAMING = 1013
_ID_MODE_CPU = 1014
_ID_MODE_BATTERY = 1015
_ID_MODE_AMBIENT_DRIFT = 1016
_ID_MODE_RAINBOW = 1017
_ID_MODE_FIRE = 1018
_ID_MODE_MATRIX = 1019
_ID_MODE_POLICE = 1020
_ID_MODE_CIRCADIAN = 1021
_ID_MODE_SCANNER = 1022
_ID_MODE_RADAR = 1023
_ID_MODE_AURORA_WAVE = 1024
_ID_MODE_HEARTBEAT = 1025
_ID_MODE_STORM = 1026
_ID_MODE_ZEN = 1027
_ID_MODE_BREATH_CYCLE = 1028
_ID_MODE_STATIC = 1029
_ID_MODE_HW_WAVE = 1030
_ID_MODE_HW_BREATH = 1031
_ID_MODE_HW_SMOOTH = 1032
_ID_MODE_KEY_WAVE = 1033
_ID_MODE_CLICK_WAVE = 1034
_ID_MODE_OFF = 1035
_ID_BRIGHT_HIGH = 1040
_ID_BRIGHT_LOW = 1041
_ID_BATTERY_SAVER = 1042
_ID_STARTUP = 1043
_ID_NIGHT_MODE = 1044
_ID_SMART_SWITCH = 1045
_ID_TYPING_COLOR_SHIFT = 1046
_ID_EXIT = 1099

_MODE_CATEGORIES: tuple[tuple[str, tuple[tuple[int, str, SamplingMode], ...]], ...] = (
    (
        "Screen Sync",
        (
            (_ID_MODE_VIBRANT, "Vibrant", "vibrant"),
            (_ID_MODE_DOMINANT, "Dominant", "dominant"),
            (_ID_MODE_AVERAGE, "Average", "average"),
            (_ID_MODE_AMBIENT, "Ambient Halo", "ambient"),
            (_ID_MODE_MOVIE, "Movie Cinema", "movie"),
        ),
    ),
    (
        "Reactive Modes",
        (
            (_ID_MODE_MUSIC, "Music Pulse", "music"),
            (_ID_MODE_TYPING, "Typing Ripple", "typing"),
            (_ID_MODE_KEY_WAVE, "Key Shockwave", "key-wave"),
            (_ID_MODE_CLICK_WAVE, "Wave on Click", "click-wave"),
            (_ID_MODE_COMBO, "Typing Combo", "combo"),
            (_ID_MODE_TYPEWRITER, "Typewriter", "typewriter"),
            (_ID_MODE_HEATMAP, "Typing Heatmap", "heatmap"),
            (_ID_MODE_LOCKS, "Lock Keys LED", "locks"),
            (_ID_MODE_GAMING, "FPS Gaming", "gaming"),
            (_ID_MODE_CPU, "CPU Load", "cpu"),
            (_ID_MODE_BATTERY, "Battery Gauge", "battery"),
        ),
    ),
    (
        "Animations",
        (
            (_ID_MODE_AMBIENT_DRIFT, "Ambient Drift", "ambient-drift"),
            (_ID_MODE_RAINBOW, "Rainbow Wave", "rainbow"),
            (_ID_MODE_FIRE, "Fireplace", "fire"),
            (_ID_MODE_MATRIX, "Matrix Rain", "matrix"),
            (_ID_MODE_POLICE, "Police Strobe", "police"),
            (_ID_MODE_CIRCADIAN, "Circadian Clock", "circadian"),
            (_ID_MODE_SCANNER, "KITT Scanner", "scanner"),
            (_ID_MODE_RADAR, "Sonar Radar", "radar"),
            (_ID_MODE_AURORA_WAVE, "Aurora Wave", "aurora-wave"),
            (_ID_MODE_HEARTBEAT, "Heartbeat", "heartbeat"),
            (_ID_MODE_STORM, "Lightning Storm", "storm"),
            (_ID_MODE_ZEN, "Zen Breath", "zen"),
            (_ID_MODE_BREATH_CYCLE, "Hue Breath", "breath-cycle"),
        ),
    ),
    (
        "Hardware Effects",
        (
            (_ID_MODE_STATIC, "Static Colors", "static"),
            (_ID_MODE_HW_WAVE, "Rainbow Wave", "hw-wave"),
            (_ID_MODE_HW_BREATH, "Breathing", "hw-breath"),
            (_ID_MODE_HW_SMOOTH, "Smooth Spectrum", "hw-smooth"),
            (_ID_MODE_OFF, "Turn Lights Off", "off"),
        ),
    ),
)

_MODE_MENU_ITEMS: tuple[tuple[int, str, SamplingMode], ...] = tuple(
    item for _cat, items in _MODE_CATEGORIES for item in items
)
_MODE_BY_ID: dict[int, SamplingMode] = {
    item_id: target_mode for item_id, _, target_mode in _MODE_MENU_ITEMS
}

_IDI_APPLICATION = 32512
_LRESULT = ctypes.c_ssize_t


class _WNDCLASSEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT),
        ("style", wintypes.UINT),
        ("lpfnWndProc", ctypes.c_void_p),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HANDLE),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
        ("hIconSm", wintypes.HICON),
    ]


class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]


class _NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("hWnd", wintypes.HWND),
        ("uID", wintypes.UINT),
        ("uFlags", wintypes.UINT),
        ("uCallbackMessage", wintypes.UINT),
        ("hIcon", wintypes.HICON),
        ("szTip", wintypes.WCHAR * 128),
        ("dwState", wintypes.DWORD),
        ("dwStateMask", wintypes.DWORD),
        ("szInfo", wintypes.WCHAR * 256),
        ("uTimeoutOrVersion", wintypes.UINT),
        ("szInfoTitle", wintypes.WCHAR * 64),
        ("dwInfoFlags", wintypes.DWORD),
        ("guidItem", _GUID),
        ("hBalloonIcon", wintypes.HICON),
    ]


class _ICONINFO(ctypes.Structure):
    _fields_ = [
        ("fIcon", wintypes.BOOL),
        ("xHotspot", wintypes.DWORD),
        ("yHotspot", wintypes.DWORD),
        ("hbmMask", wintypes.HBITMAP),
        ("hbmColor", wintypes.HBITMAP),
    ]


class _BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


@dataclass
class TrayCallbacks:
    """State queries and callbacks invoked by the tray popup menu and global hotkeys."""

    is_paused: Callable[[], bool]
    toggle_pause: Callable[[], bool]
    get_mode: Callable[[], SamplingMode]
    set_mode: Callable[[SamplingMode], None]
    get_brightness: Callable[[], Brightness]
    set_brightness: Callable[[Brightness], None]
    on_exit: Callable[[], None]
    cycle_mode: Callable[[], SamplingMode] | None = None
    get_battery_saver: Callable[[], bool] | None = None
    set_battery_saver: Callable[[bool], None] | None = None
    get_night_mode: Callable[[], bool] | None = None
    set_night_mode: Callable[[bool], None] | None = None
    get_smart_switch: Callable[[], bool] | None = None
    set_smart_switch: Callable[[bool], None] | None = None
    get_typing_color_shift: Callable[[], bool] | None = None
    set_typing_color_shift: Callable[[bool], None] | None = None
    enable_hotkeys: bool = True
    open_gui: Callable[[], None] | None = None
    is_startup_enabled: Callable[[], bool] | None = None
    set_startup_enabled: Callable[[bool], bool] | None = None


@functools.lru_cache(maxsize=1)
def _configure_win32_apis() -> tuple[ctypes.WinDLL, ctypes.WinDLL, ctypes.WinDLL, ctypes.WinDLL]:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)

    kernel32.GetModuleHandleW.restype = wintypes.HMODULE
    kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]

    user32.DefWindowProcW.restype = _LRESULT
    user32.DefWindowProcW.argtypes = [
        wintypes.HWND,
        wintypes.UINT,
        wintypes.WPARAM,
        wintypes.LPARAM,
    ]
    user32.RegisterClassExW.restype = wintypes.ATOM
    user32.RegisterClassExW.argtypes = [ctypes.POINTER(_WNDCLASSEXW)]
    user32.UnregisterClassW.restype = wintypes.BOOL
    user32.UnregisterClassW.argtypes = [wintypes.LPCWSTR, wintypes.HINSTANCE]
    user32.CreateWindowExW.restype = wintypes.HWND
    user32.CreateWindowExW.argtypes = [
        wintypes.DWORD,
        wintypes.LPCWSTR,
        wintypes.LPCWSTR,
        wintypes.DWORD,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.HWND,
        wintypes.HMENU,
        wintypes.HINSTANCE,
        ctypes.c_void_p,
    ]
    user32.DestroyWindow.restype = wintypes.BOOL
    user32.DestroyWindow.argtypes = [wintypes.HWND]
    user32.PostMessageW.restype = wintypes.BOOL
    user32.PostMessageW.argtypes = [
        wintypes.HWND,
        wintypes.UINT,
        wintypes.WPARAM,
        wintypes.LPARAM,
    ]
    user32.PostQuitMessage.restype = None
    user32.PostQuitMessage.argtypes = [ctypes.c_int]
    user32.GetMessageW.restype = wintypes.BOOL
    user32.GetMessageW.argtypes = [
        ctypes.POINTER(wintypes.MSG),
        wintypes.HWND,
        wintypes.UINT,
        wintypes.UINT,
    ]
    user32.TranslateMessage.restype = wintypes.BOOL
    user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
    user32.DispatchMessageW.restype = _LRESULT
    user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]

    user32.CreatePopupMenu.restype = wintypes.HMENU
    user32.CreatePopupMenu.argtypes = []
    user32.AppendMenuW.restype = wintypes.BOOL
    user32.AppendMenuW.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_size_t, wintypes.LPCWSTR]
    user32.TrackPopupMenu.restype = wintypes.BOOL
    user32.TrackPopupMenu.argtypes = [
        wintypes.HMENU,
        wintypes.UINT,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.HWND,
        ctypes.c_void_p,
    ]
    user32.DestroyMenu.restype = wintypes.BOOL
    user32.DestroyMenu.argtypes = [wintypes.HMENU]
    user32.GetCursorPos.restype = wintypes.BOOL
    user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
    user32.SetForegroundWindow.restype = wintypes.BOOL
    user32.SetForegroundWindow.argtypes = [wintypes.HWND]

    user32.RegisterHotKey.restype = wintypes.BOOL
    user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
    user32.UnregisterHotKey.restype = wintypes.BOOL
    user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]

    user32.LoadIconW.restype = wintypes.HICON
    user32.LoadIconW.argtypes = [wintypes.HINSTANCE, ctypes.c_void_p]
    user32.CreateIconIndirect.restype = wintypes.HICON
    user32.CreateIconIndirect.argtypes = [ctypes.POINTER(_ICONINFO)]
    user32.DestroyIcon.restype = wintypes.BOOL
    user32.DestroyIcon.argtypes = [wintypes.HICON]

    gdi32.CreateDIBSection.restype = wintypes.HBITMAP
    gdi32.CreateDIBSection.argtypes = [
        wintypes.HDC,
        ctypes.c_void_p,
        wintypes.UINT,
        ctypes.POINTER(ctypes.c_void_p),
        wintypes.HANDLE,
        wintypes.DWORD,
    ]
    gdi32.CreateBitmap.restype = wintypes.HBITMAP
    gdi32.CreateBitmap.argtypes = [
        ctypes.c_int,
        ctypes.c_int,
        wintypes.UINT,
        wintypes.UINT,
        ctypes.c_void_p,
    ]
    gdi32.DeleteObject.restype = wintypes.BOOL
    gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]

    shell32.Shell_NotifyIconW.restype = wintypes.BOOL
    shell32.Shell_NotifyIconW.argtypes = [wintypes.DWORD, ctypes.POINTER(_NOTIFYICONDATAW)]

    return user32, shell32, kernel32, gdi32


def _create_rgb_tray_icon(gdi32: ctypes.WinDLL, user32: ctypes.WinDLL) -> int:
    """Create a 16x16 4-band RGB tray icon handle, falling back to system icon."""
    size = 16
    bmi = _BITMAPINFOHEADER()
    bmi.biSize = ctypes.sizeof(_BITMAPINFOHEADER)
    bmi.biWidth = size
    bmi.biHeight = -size
    bmi.biPlanes = 1
    bmi.biBitCount = 32
    bmi.biCompression = 0

    bits = ctypes.c_void_p()
    hcolor = gdi32.CreateDIBSection(None, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
    if not hcolor or not bits.value:
        return int(user32.LoadIconW(None, ctypes.c_void_p(_IDI_APPLICATION)))

    bands = [
        (255, 80, 30, 255),
        (180, 255, 40, 255),
        (60, 220, 255, 255),
        (240, 70, 220, 255),
    ]
    buf = (ctypes.c_ubyte * (size * size * 4)).from_address(bits.value)
    for y in range(size):
        for x in range(size):
            idx = (y * size + x) * 4
            border = x in (0, size - 1) or y in (2, size - 3)
            if y < 2 or y >= size - 2:
                b, g, r, a = 0, 0, 0, 0
            elif border:
                b, g, r, a = 32, 32, 36, 255
            else:
                b, g, r, a = bands[min(3, (x * 4) // size)]
            buf[idx] = b
            buf[idx + 1] = g
            buf[idx + 2] = r
            buf[idx + 3] = a

    hmask = gdi32.CreateBitmap(size, size, 1, 1, None)
    info = _ICONINFO(fIcon=True, xHotspot=0, yHotspot=0, hbmMask=hmask, hbmColor=hcolor)
    hicon = user32.CreateIconIndirect(ctypes.byref(info))
    gdi32.DeleteObject(hcolor)
    if hmask:
        gdi32.DeleteObject(hmask)
    return int(hicon) if hicon else int(user32.LoadIconW(None, ctypes.c_void_p(_IDI_APPLICATION)))


class WindowsTrayIcon:
    """Runs a Windows notification area icon and optional global hotkeys in a background thread."""

    def __init__(self, callbacks: TrayCallbacks) -> None:
        self._cb = callbacks
        self._hwnd: int | None = None
        self._thread: threading.Thread | None = None
        self._ready = threading.Event()
        self._wndproc_ref: object | None = None
        self._hicon: int | None = None

    def start(self) -> None:
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self._run_loop, name="loq-rgb-tray", daemon=True)
        self._thread.start()
        self._ready.wait(timeout=3.0)

    def stop(self) -> None:
        hwnd = self._hwnd
        if hwnd is not None:
            user32, _, _, _ = _configure_win32_apis()
            user32.PostMessageW(hwnd, _WM_QUIT_TRAY, 0, 0)
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None

    def _run_loop(self) -> None:
        user32, shell32, kernel32, gdi32 = _configure_win32_apis()

        wndproc_type = ctypes.WINFUNCTYPE(
            _LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
        )
        hinst = kernel32.GetModuleHandleW(None)
        class_name = "LoqScreenRgbTrayWindow"

        def _show_menu(hwnd: int) -> None:
            menu = user32.CreatePopupMenu()
            paused = self._cb.is_paused()
            mode = self._cb.get_mode()
            brightness = self._cb.get_brightness()

            status_label = "LOQ Keyboard RGB (Paused)" if paused else f"LOQ Keyboard RGB ({mode})"
            user32.AppendMenuW(menu, _MF_STRING | _MF_GRAYED, 0, status_label)
            if self._cb.open_gui is not None:
                user32.AppendMenuW(menu, _MF_STRING, _ID_OPEN_GUI, "Open Control Panel...")
            pause_label = "Resume (Ctrl+Alt+F12)" if paused else "Pause (Ctrl+Alt+F12)"
            user32.AppendMenuW(menu, _MF_STRING, _ID_PAUSE, pause_label)
            user32.AppendMenuW(
                menu,
                _MF_STRING | (_MF_CHECKED if mode == "off" else 0),
                _ID_MODE_OFF,
                "Turn Lights Off",
            )
            user32.AppendMenuW(menu, _MF_SEPARATOR, 0, None)

            for cat_name, cat_items in _MODE_CATEGORIES:
                sub = user32.CreatePopupMenu()
                has_active = any(m == mode for _, _, m in cat_items)
                for item_id, label, target_mode in cat_items:
                    flags = _MF_STRING | (_MF_CHECKED if mode == target_mode else 0)
                    user32.AppendMenuW(sub, flags, item_id, label)
                cat_title = f"{cat_name} (Active)" if has_active else cat_name
                user32.AppendMenuW(menu, _MF_POPUP, int(sub), cat_title)

            user32.AppendMenuW(menu, _MF_SEPARATOR, 0, None)
            settings_sub = user32.CreatePopupMenu()
            user32.AppendMenuW(
                settings_sub,
                _MF_STRING | (_MF_CHECKED if brightness == Brightness.HIGH else 0),
                _ID_BRIGHT_HIGH,
                "Brightness: High",
            )
            user32.AppendMenuW(
                settings_sub,
                _MF_STRING | (_MF_CHECKED if brightness == Brightness.LOW else 0),
                _ID_BRIGHT_LOW,
                "Brightness: Low",
            )
            if self._cb.get_night_mode is not None:
                nm_on = self._cb.get_night_mode()
                user32.AppendMenuW(
                    settings_sub,
                    _MF_STRING | (_MF_CHECKED if nm_on else 0),
                    _ID_NIGHT_MODE,
                    "Night Comfort Mode (Warm & Low)",
                )
            if self._cb.get_smart_switch is not None:
                sw_on = self._cb.get_smart_switch()
                user32.AppendMenuW(
                    settings_sub,
                    _MF_STRING | (_MF_CHECKED if sw_on else 0),
                    _ID_SMART_SWITCH,
                    "Smart Switch (Auto Movie/Music/Typing)",
                )
            if self._cb.get_typing_color_shift is not None:
                tc_on = self._cb.get_typing_color_shift()
                user32.AppendMenuW(
                    settings_sub,
                    _MF_STRING | (_MF_CHECKED if tc_on else 0),
                    _ID_TYPING_COLOR_SHIFT,
                    "Shift Color on Typing",
                )
            if self._cb.get_battery_saver is not None:
                bs_on = self._cb.get_battery_saver()
                user32.AppendMenuW(
                    settings_sub,
                    _MF_STRING | (_MF_CHECKED if bs_on else 0),
                    _ID_BATTERY_SAVER,
                    "Battery Saver (Auto on Unplug)",
                )
            if self._cb.is_startup_enabled is not None:
                st_on = self._cb.is_startup_enabled()
                user32.AppendMenuW(
                    settings_sub,
                    _MF_STRING | (_MF_CHECKED if st_on else 0),
                    _ID_STARTUP,
                    "Start with Windows",
                )
            user32.AppendMenuW(menu, _MF_POPUP, int(settings_sub), "Settings & Toggles")
            user32.AppendMenuW(menu, _MF_SEPARATOR, 0, None)
            user32.AppendMenuW(menu, _MF_STRING, _ID_EXIT, "Exit")

            pt = wintypes.POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            user32.SetForegroundWindow(hwnd)
            user32.TrackPopupMenu(menu, _TPM_LEFTALIGN | _TPM_BOTTOMALIGN, pt.x, pt.y, 0, hwnd, None)
            user32.PostMessageW(hwnd, 0, 0, 0)
            user32.DestroyMenu(menu)

        def _update_tooltip(hwnd: int) -> None:
            nid = _NOTIFYICONDATAW()
            nid.cbSize = ctypes.sizeof(_NOTIFYICONDATAW)
            nid.hWnd = hwnd
            nid.uID = 1
            nid.uFlags = _NIF_TIP
            state = "Paused" if self._cb.is_paused() else f"Active ({self._cb.get_mode()})"
            nid.szTip = f"LOQ Keyboard RGB - {state}"[:127]
            shell32.Shell_NotifyIconW(_NIM_MODIFY, ctypes.byref(nid))

        def _wndproc(hwnd: int, msg: int, wparam: int, lparam: int) -> int:
            if msg == _WM_TRAYICON:
                if lparam == _WM_LBUTTONUP:
                    self._cb.toggle_pause()
                    _update_tooltip(hwnd)
                elif lparam == _WM_LBUTTONDBLCLK and self._cb.open_gui is not None:
                    self._cb.open_gui()
                elif lparam == _WM_RBUTTONUP:
                    _show_menu(hwnd)
                return 0
            if msg == _WM_HOTKEY:
                if wparam == _HK_CYCLE_MODE and self._cb.cycle_mode is not None:
                    self._cb.cycle_mode()
                    _update_tooltip(hwnd)
                elif wparam == _HK_TOGGLE_PAUSE:
                    self._cb.toggle_pause()
                    _update_tooltip(hwnd)
                return 0
            if msg == _WM_COMMAND:
                cmd = wparam & 0xFFFF
                if cmd == _ID_OPEN_GUI and self._cb.open_gui is not None:
                    self._cb.open_gui()
                elif cmd == _ID_PAUSE:
                    self._cb.toggle_pause()
                elif cmd in _MODE_BY_ID:
                    self._cb.set_mode(_MODE_BY_ID[cmd])
                elif cmd == _ID_BRIGHT_HIGH:
                    self._cb.set_brightness(Brightness.HIGH)
                elif cmd == _ID_BRIGHT_LOW:
                    self._cb.set_brightness(Brightness.LOW)
                elif cmd == _ID_NIGHT_MODE and self._cb.get_night_mode and self._cb.set_night_mode:
                    self._cb.set_night_mode(not self._cb.get_night_mode())
                elif cmd == _ID_SMART_SWITCH and self._cb.get_smart_switch and self._cb.set_smart_switch:
                    self._cb.set_smart_switch(not self._cb.get_smart_switch())
                elif (
                    cmd == _ID_TYPING_COLOR_SHIFT
                    and self._cb.get_typing_color_shift
                    and self._cb.set_typing_color_shift
                ):
                    self._cb.set_typing_color_shift(not self._cb.get_typing_color_shift())
                elif cmd == _ID_BATTERY_SAVER and self._cb.get_battery_saver and self._cb.set_battery_saver:
                    self._cb.set_battery_saver(not self._cb.get_battery_saver())
                elif cmd == _ID_STARTUP and self._cb.is_startup_enabled and self._cb.set_startup_enabled:
                    self._cb.set_startup_enabled(not self._cb.is_startup_enabled())
                elif cmd == _ID_EXIT:
                    self._cb.on_exit()
                    user32.DestroyWindow(hwnd)
                    return 0
                _update_tooltip(hwnd)
                return 0
            if msg == _WM_QUIT_TRAY:
                user32.DestroyWindow(hwnd)
                return 0
            if msg == _WM_DESTROY:
                self._hwnd = None
                user32.PostQuitMessage(0)
                return 0
            return int(user32.DefWindowProcW(hwnd, msg, wparam, lparam))

        wndproc = wndproc_type(_wndproc)
        self._wndproc_ref = wndproc

        wc = _WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(_WNDCLASSEXW)
        wc.lpfnWndProc = ctypes.cast(wndproc, ctypes.c_void_p).value
        wc.hInstance = hinst
        wc.lpszClassName = class_name
        user32.RegisterClassExW(ctypes.byref(wc))

        hwnd = user32.CreateWindowExW(
            0, class_name, class_name, 0, 0, 0, 0, 0, None, None, hinst, None
        )
        self._hwnd = hwnd
        self._hicon = _create_rgb_tray_icon(gdi32, user32)

        if self._cb.enable_hotkeys:
            mods = _MOD_ALT | _MOD_CONTROL | _MOD_NOREPEAT
            user32.RegisterHotKey(hwnd, _HK_CYCLE_MODE, mods, _VK_F11)
            user32.RegisterHotKey(hwnd, _HK_TOGGLE_PAUSE, mods, _VK_F12)

        nid = _NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(_NOTIFYICONDATAW)
        nid.hWnd = hwnd
        nid.uID = 1
        nid.uFlags = _NIF_MESSAGE | _NIF_ICON | _NIF_TIP
        nid.uCallbackMessage = _WM_TRAYICON
        nid.hIcon = self._hicon
        nid.szTip = "LOQ Keyboard RGB - Active"
        shell32.Shell_NotifyIconW(_NIM_ADD, ctypes.byref(nid))
        self._ready.set()

        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

        if self._cb.enable_hotkeys:
            user32.UnregisterHotKey(hwnd, _HK_CYCLE_MODE)
            user32.UnregisterHotKey(hwnd, _HK_TOGGLE_PAUSE)
        shell32.Shell_NotifyIconW(_NIM_DELETE, ctypes.byref(nid))
        if self._hicon:
            user32.DestroyIcon(self._hicon)
            self._hicon = None
        user32.UnregisterClassW(class_name, hinst)
        self._hwnd = None
