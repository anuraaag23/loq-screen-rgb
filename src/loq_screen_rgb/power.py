"""Windows AC / battery power status monitor."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class PowerStatus:
    """Current laptop power state."""

    on_ac: bool
    battery_percent: int | None


class PowerMonitor(Protocol):
    """Protocol for querying AC vs battery state."""

    def read_status(self) -> PowerStatus: ...


class _SYSTEM_POWER_STATUS(ctypes.Structure):
    _fields_ = [
        ("ACLineStatus", ctypes.c_ubyte),
        ("BatteryFlag", ctypes.c_ubyte),
        ("BatteryLifePercent", ctypes.c_ubyte),
        ("SystemStatusFlag", ctypes.c_ubyte),
        ("BatteryLifeTime", wintypes.DWORD),
        ("BatteryFullLifeTime", wintypes.DWORD),
    ]


class WindowsPowerMonitor:
    """Queries ``kernel32.GetSystemPowerStatus``."""

    def __init__(self) -> None:
        self._kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self._kernel32.GetSystemPowerStatus.restype = wintypes.BOOL
        self._kernel32.GetSystemPowerStatus.argtypes = [ctypes.POINTER(_SYSTEM_POWER_STATUS)]

    def read_status(self) -> PowerStatus:
        sps = _SYSTEM_POWER_STATUS()
        if not self._kernel32.GetSystemPowerStatus(ctypes.byref(sps)):
            return PowerStatus(on_ac=True, battery_percent=None)
        # ACLineStatus: 0 = Offline (battery), 1 = Online (AC), 255 = Unknown
        on_ac = sps.ACLineStatus != 0
        pct = None if sps.BatteryLifePercent == 255 else min(100, int(sps.BatteryLifePercent))
        return PowerStatus(on_ac=on_ac, battery_percent=pct)


class FakePowerMonitor:
    """Deterministic power monitor for tests."""

    def __init__(self, on_ac: bool = True, battery_percent: int | None = 80) -> None:
        self.status = PowerStatus(on_ac=on_ac, battery_percent=battery_percent)

    def read_status(self) -> PowerStatus:
        return self.status
