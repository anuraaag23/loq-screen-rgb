"""Smoke tests for Win32 tray ctypes structures, icon creation, and lifecycle."""

from __future__ import annotations

import ctypes
import unittest

from loq_screen_rgb.color_math import ALL_MODES
from loq_screen_rgb.protocol import Brightness
from loq_screen_rgb.tray import (
    _MODE_BY_ID,
    _MODE_CATEGORIES,
    _NOTIFYICONDATAW,
    TrayCallbacks,
    WindowsTrayIcon,
    _configure_win32_apis,
    _create_rgb_tray_icon,
)


class TestWin32Tray(unittest.TestCase):
    def test_tray_exposes_all_lighting_modes(self) -> None:
        self.assertEqual(set(_MODE_BY_ID.values()), set(ALL_MODES))
        self.assertEqual(len(_MODE_CATEGORIES), 4)
        for _cat, items in _MODE_CATEGORIES:
            self.assertGreater(len(items), 0)

    def test_notify_icon_struct_size_on_win64(self) -> None:
        if ctypes.sizeof(ctypes.c_void_p) == 8:
            self.assertEqual(ctypes.sizeof(_NOTIFYICONDATAW), 976)

    def test_create_icon_and_tray_lifecycle(self) -> None:
        user32, _, _, gdi32 = _configure_win32_apis()
        hicon = _create_rgb_tray_icon(gdi32, user32)
        self.assertNotEqual(hicon, 0)
        user32.DestroyIcon(hicon)

        tray = WindowsTrayIcon(
            TrayCallbacks(
                is_paused=lambda: False,
                toggle_pause=lambda: True,
                get_mode=lambda: "vibrant",
                set_mode=lambda _m: None,
                cycle_mode=lambda: "dominant",
                get_brightness=lambda: Brightness.HIGH,
                set_brightness=lambda _b: None,
                get_night_mode=lambda: False,
                set_night_mode=lambda _n: None,
                enable_hotkeys=True,
                on_exit=lambda: None,
            )
        )
        tray.start()
        self.assertTrue(tray._ready.is_set())
        tray.stop()
        self.assertIsNone(tray._thread)


if __name__ == "__main__":
    unittest.main()
