"""Fast DPI-aware Windows GDI screen capture downsampled to a tiny RGB grid."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class CapturedFrame:
    """Top-down RGB24 downsampled screen buffer."""

    width: int
    height: int
    rgb: bytes


@dataclass(frozen=True, slots=True)
class MonitorRect:
    """Physical pixel bounds for a display monitor."""

    index: int
    left: int
    top: int
    right: int
    bottom: int

    @property
    def width(self) -> int:
        return max(1, self.right - self.left)

    @property
    def height(self) -> int:
        return max(1, self.bottom - self.top)


class CaptureUnavailableError(RuntimeError):
    """Raised when the desktop surface cannot be captured (e.g., lock screen, UAC, or sandbox)."""


class ScreenCapturer(Protocol):
    """Protocol for capturing downsampled screen frames."""

    def open(self) -> None: ...
    def close(self) -> None: ...
    def grab(self) -> CapturedFrame: ...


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


class _BITMAPINFO(ctypes.Structure):
    _fields_ = [
        ("bmiHeader", _BITMAPINFOHEADER),
        ("bmiColors", wintypes.DWORD * 3),
    ]


_SRCCOPY = 0x00CC0020
_HALFTONE = 4
_BI_RGB = 0
_DIB_RGB_COLORS = 0
_SM_XVIRTUALSCREEN = 76
_SM_YVIRTUALSCREEN = 77
_SM_CXVIRTUALSCREEN = 78
_SM_CYVIRTUALSCREEN = 79


def enable_dpi_awareness() -> None:
    """Ensure physical pixel coordinates are used even under Windows display scaling."""
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 == -4
    if hasattr(user32, "SetProcessDpiAwarenessContext"):
        user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        user32.SetProcessDpiAwarenessContext.restype = wintypes.BOOL
        if user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
            return
    try:
        shcore = ctypes.WinDLL("shcore")
        shcore.SetProcessDpiAwareness(2)
        return
    except OSError:
        pass
    user32.SetProcessDPIAware()


def list_monitors() -> list[MonitorRect]:
    """Return physical pixel rectangles for all active monitors (primary first)."""
    enable_dpi_awareness()
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    rects: list[tuple[bool, MonitorRect]] = []

    monitor_enum_proc = ctypes.WINFUNCTYPE(
        wintypes.BOOL,
        wintypes.HMONITOR,
        wintypes.HDC,
        ctypes.POINTER(wintypes.RECT),
        wintypes.LPARAM,
    )

    class _MONITORINFO(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("rcMonitor", wintypes.RECT),
            ("rcWork", wintypes.RECT),
            ("dwFlags", wintypes.DWORD),
        ]

    user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(_MONITORINFO)]
    user32.GetMonitorInfoW.restype = wintypes.BOOL

    def _callback(
        hmon: wintypes.HMONITOR,
        _hdc: wintypes.HDC,
        rect_ptr: ctypes.POINTER(wintypes.RECT),
        _lparam: wintypes.LPARAM,
    ) -> bool:
        info = _MONITORINFO()
        info.cbSize = ctypes.sizeof(_MONITORINFO)
        is_primary = False
        if user32.GetMonitorInfoW(hmon, ctypes.byref(info)):
            r = info.rcMonitor
            is_primary = bool(info.dwFlags & 1)
        else:
            r = rect_ptr.contents
        rects.append(
            (
                is_primary,
                MonitorRect(
                    index=len(rects),
                    left=int(r.left),
                    top=int(r.top),
                    right=int(r.right),
                    bottom=int(r.bottom),
                ),
            )
        )
        return True

    cb = monitor_enum_proc(_callback)
    user32.EnumDisplayMonitors(None, None, cb, 0)
    rects.sort(key=lambda item: (not item[0], item[1].index))
    return [
        MonitorRect(index=i, left=m.left, top=m.top, right=m.right, bottom=m.bottom)
        for i, (_, m) in enumerate(rects)
    ]


class WindowsGdiCapturer:
    """Captures and hardware/GDI-downscales the screen into a small top-down RGB buffer."""

    def __init__(
        self,
        *,
        sample_width: int = 48,
        sample_height: int = 24,
        monitor: int = 0,
    ) -> None:
        if sample_width < 4 or sample_height < 1:
            raise ValueError("sample_width must be >= 4 and sample_height >= 1")
        self.sample_width = sample_width
        self.sample_height = sample_height
        self.monitor = monitor

        self._user32 = ctypes.WinDLL("user32", use_last_error=True)
        self._gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
        self._configure_win32_types()

        self._desktop_dc: int | None = None
        self._mem_dc: int | None = None
        self._hbmp: int | None = None
        self._old_obj: int | None = None
        self._bits_ptr = ctypes.c_void_p()
        self._src_rect = MonitorRect(0, 0, 0, 1920, 1080)

    def _configure_win32_types(self) -> None:
        self._user32.GetDC.restype = wintypes.HDC
        self._user32.GetDC.argtypes = [wintypes.HWND]
        self._user32.ReleaseDC.restype = ctypes.c_int
        self._user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
        self._user32.GetSystemMetrics.restype = ctypes.c_int
        self._user32.GetSystemMetrics.argtypes = [ctypes.c_int]

        self._gdi32.CreateCompatibleDC.restype = wintypes.HDC
        self._gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
        self._gdi32.DeleteDC.restype = wintypes.BOOL
        self._gdi32.DeleteDC.argtypes = [wintypes.HDC]
        self._gdi32.SelectObject.restype = wintypes.HGDIOBJ
        self._gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
        self._gdi32.DeleteObject.restype = wintypes.BOOL
        self._gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
        self._gdi32.SetStretchBltMode.restype = ctypes.c_int
        self._gdi32.SetStretchBltMode.argtypes = [wintypes.HDC, ctypes.c_int]
        self._gdi32.SetBrushOrgEx.restype = wintypes.BOOL
        self._gdi32.SetBrushOrgEx.argtypes = [
            wintypes.HDC,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_void_p,
        ]
        self._gdi32.CreateDIBSection.restype = wintypes.HBITMAP
        self._gdi32.CreateDIBSection.argtypes = [
            wintypes.HDC,
            ctypes.POINTER(_BITMAPINFO),
            wintypes.UINT,
            ctypes.POINTER(ctypes.c_void_p),
            wintypes.HANDLE,
            wintypes.DWORD,
        ]
        self._gdi32.StretchBlt.restype = wintypes.BOOL
        self._gdi32.StretchBlt.argtypes = [
            wintypes.HDC,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            wintypes.HDC,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            wintypes.DWORD,
        ]

    def _resolve_target_rect(self) -> MonitorRect:
        if self.monitor < 0:
            left = self._user32.GetSystemMetrics(_SM_XVIRTUALSCREEN)
            top = self._user32.GetSystemMetrics(_SM_YVIRTUALSCREEN)
            w = self._user32.GetSystemMetrics(_SM_CXVIRTUALSCREEN)
            h = self._user32.GetSystemMetrics(_SM_CYVIRTUALSCREEN)
            return MonitorRect(-1, left, top, left + max(1, w), top + max(1, h))

        monitors = list_monitors()
        if not monitors:
            raise RuntimeError("No active display monitors found")
        if self.monitor >= len(monitors):
            raise ValueError(f"Monitor index {self.monitor} out of range (found {len(monitors)})")
        return monitors[self.monitor]

    def open(self) -> None:
        if self._mem_dc is not None:
            return
        enable_dpi_awareness()
        self._src_rect = self._resolve_target_rect()

        desktop_dc = self._user32.GetDC(None)
        if not desktop_dc:
            raise RuntimeError(f"GetDC(None) failed (err={ctypes.get_last_error()})")

        mem_dc = self._gdi32.CreateCompatibleDC(desktop_dc)
        if not mem_dc:
            self._user32.ReleaseDC(None, desktop_dc)
            raise RuntimeError("CreateCompatibleDC failed")

        bmi = _BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(_BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = self.sample_width
        bmi.bmiHeader.biHeight = -self.sample_height  # top-down DIB
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = _BI_RGB

        bits = ctypes.c_void_p()
        hbmp = self._gdi32.CreateDIBSection(
            mem_dc, ctypes.byref(bmi), _DIB_RGB_COLORS, ctypes.byref(bits), None, 0
        )
        if not hbmp or not bits.value:
            self._gdi32.DeleteDC(mem_dc)
            self._user32.ReleaseDC(None, desktop_dc)
            raise RuntimeError("CreateDIBSection failed")

        old_obj = self._gdi32.SelectObject(mem_dc, hbmp)
        self._gdi32.SetStretchBltMode(mem_dc, _HALFTONE)
        self._gdi32.SetBrushOrgEx(mem_dc, 0, 0, None)

        self._desktop_dc = desktop_dc
        self._mem_dc = mem_dc
        self._hbmp = hbmp
        self._old_obj = old_obj
        self._bits_ptr = bits

    def close(self) -> None:
        if self._mem_dc is not None and self._old_obj is not None:
            self._gdi32.SelectObject(self._mem_dc, self._old_obj)
        if self._hbmp is not None:
            self._gdi32.DeleteObject(self._hbmp)
        if self._mem_dc is not None:
            self._gdi32.DeleteDC(self._mem_dc)
        if self._desktop_dc is not None:
            self._user32.ReleaseDC(None, self._desktop_dc)
        self._desktop_dc = None
        self._mem_dc = None
        self._hbmp = None
        self._old_obj = None
        self._bits_ptr = ctypes.c_void_p()

    def __enter__(self) -> WindowsGdiCapturer:
        self.open()
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def grab(self) -> CapturedFrame:
        if self._mem_dc is None or self._desktop_dc is None or not self._bits_ptr.value:
            self.open()
        assert self._mem_dc is not None and self._desktop_dc is not None and self._bits_ptr.value

        ok = self._gdi32.StretchBlt(
            self._mem_dc,
            0,
            0,
            self.sample_width,
            self.sample_height,
            self._desktop_dc,
            self._src_rect.left,
            self._src_rect.top,
            self._src_rect.width,
            self._src_rect.height,
            _SRCCOPY,
        )
        if not ok:
            err = ctypes.get_last_error()
            if err in (0, 5, 6):
                raise CaptureUnavailableError(
                    f"Screen capture unavailable on current desktop (winerr={err})"
                )
            raise RuntimeError(f"StretchBlt failed (err={err})")

        pixel_count = self.sample_width * self.sample_height
        bgra = ctypes.string_at(self._bits_ptr.value, pixel_count * 4)
        rgb = bytearray(pixel_count * 3)
        rgb[0::3] = bgra[2::4]
        rgb[1::3] = bgra[1::4]
        rgb[2::3] = bgra[0::4]
        return CapturedFrame(width=self.sample_width, height=self.sample_height, rgb=bytes(rgb))
