"""Windows HID transport for the ITE 8295 4-zone RGB keyboard controller."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from dataclasses import dataclass
from typing import Protocol, Sequence

from .protocol import (
    DEFAULT_VID,
    HID_USAGE_ID,
    HID_USAGE_PAGE,
    KNOWN_4ZONE_PIDS,
    REPORT_ID,
    REPORT_LENGTH,
)


class HidTransportError(RuntimeError):
    """Raised when opening or writing to the keyboard HID device fails."""


class KeyboardTransport(Protocol):
    """Transport abstraction for sending 33-byte lighting feature reports."""

    def open(self) -> None: ...
    def close(self) -> None: ...
    def send_report(self, report: bytes) -> None: ...
    def read_feature(self, report_id: int = REPORT_ID) -> bytes | None: ...


@dataclass(frozen=True, slots=True)
class HidDeviceInfo:
    """Metadata for a discovered Windows HID interface."""

    path: str
    vid: int
    pid: int
    usage_page: int
    usage: int
    feature_report_length: int


class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]


class _SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("InterfaceClassGuid", _GUID),
        ("Flags", wintypes.DWORD),
        ("Reserved", ctypes.POINTER(ctypes.c_ulong)),
    ]


class _HIDD_ATTRIBUTES(ctypes.Structure):
    _fields_ = [
        ("Size", wintypes.ULONG),
        ("VendorID", wintypes.USHORT),
        ("ProductID", wintypes.USHORT),
        ("VersionNumber", wintypes.USHORT),
    ]


class _HIDP_CAPS(ctypes.Structure):
    _fields_ = [
        ("Usage", wintypes.USHORT),
        ("UsagePage", wintypes.USHORT),
        ("InputReportByteLength", wintypes.USHORT),
        ("OutputReportByteLength", wintypes.USHORT),
        ("FeatureReportByteLength", wintypes.USHORT),
        ("Reserved", wintypes.USHORT * 17),
        ("NumberLinkCollectionNodes", wintypes.USHORT),
        ("NumberInputButtonCaps", wintypes.USHORT),
        ("NumberInputValueCaps", wintypes.USHORT),
        ("NumberInputDataIndices", wintypes.USHORT),
        ("NumberOutputButtonCaps", wintypes.USHORT),
        ("NumberOutputValueCaps", wintypes.USHORT),
        ("NumberOutputDataIndices", wintypes.USHORT),
        ("NumberFeatureButtonCaps", wintypes.USHORT),
        ("NumberFeatureValueCaps", wintypes.USHORT),
        ("NumberFeatureDataIndices", wintypes.USHORT),
    ]


_DIGCF_PRESENT = 0x02
_DIGCF_DEVICEINTERFACE = 0x10
_GENERIC_READ = 0x80000000
_GENERIC_WRITE = 0x40000000
_FILE_SHARE_READ = 0x01
_FILE_SHARE_WRITE = 0x02
_OPEN_EXISTING = 3
_INVALID_HANDLE = wintypes.HANDLE(-1).value


def _load_win32_hid() -> tuple[ctypes.WinDLL, ctypes.WinDLL, ctypes.WinDLL]:
    setupapi = ctypes.WinDLL("setupapi", use_last_error=True)
    hid = ctypes.WinDLL("hid", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    setupapi.SetupDiGetClassDevsW.restype = ctypes.c_void_p
    setupapi.SetupDiGetClassDevsW.argtypes = [
        ctypes.POINTER(_GUID),
        wintypes.LPCWSTR,
        wintypes.HWND,
        wintypes.DWORD,
    ]
    setupapi.SetupDiEnumDeviceInterfaces.restype = wintypes.BOOL
    setupapi.SetupDiEnumDeviceInterfaces.argtypes = [
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.POINTER(_GUID),
        wintypes.DWORD,
        ctypes.POINTER(_SP_DEVICE_INTERFACE_DATA),
    ]
    setupapi.SetupDiGetDeviceInterfaceDetailW.restype = wintypes.BOOL
    setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(_SP_DEVICE_INTERFACE_DATA),
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
        ctypes.c_void_p,
    ]
    setupapi.SetupDiDestroyDeviceInfoList.restype = wintypes.BOOL
    setupapi.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]

    kernel32.CreateFileW.restype = wintypes.HANDLE
    kernel32.CreateFileW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.c_void_p,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.HANDLE,
    ]
    kernel32.CloseHandle.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

    hid.HidD_GetHidGuid.argtypes = [ctypes.POINTER(_GUID)]
    hid.HidD_GetAttributes.restype = wintypes.BOOLEAN
    hid.HidD_GetAttributes.argtypes = [wintypes.HANDLE, ctypes.POINTER(_HIDD_ATTRIBUTES)]
    hid.HidD_GetPreparsedData.restype = wintypes.BOOLEAN
    hid.HidD_GetPreparsedData.argtypes = [wintypes.HANDLE, ctypes.POINTER(ctypes.c_void_p)]
    hid.HidD_FreePreparsedData.restype = wintypes.BOOLEAN
    hid.HidD_FreePreparsedData.argtypes = [ctypes.c_void_p]
    hid.HidP_GetCaps.restype = wintypes.LONG
    hid.HidP_GetCaps.argtypes = [ctypes.c_void_p, ctypes.POINTER(_HIDP_CAPS)]
    hid.HidD_SetFeature.restype = wintypes.BOOLEAN
    hid.HidD_SetFeature.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.ULONG]
    hid.HidD_GetFeature.restype = wintypes.BOOLEAN
    hid.HidD_GetFeature.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.ULONG]

    return setupapi, hid, kernel32


def enumerate_lighting_devices(
    *,
    vid: int = DEFAULT_VID,
    pids: Sequence[int] | None = None,
    usage_page: int = HID_USAGE_PAGE,
    usage: int = HID_USAGE_ID,
) -> list[HidDeviceInfo]:
    """Enumerate matching Lenovo ITE 4-zone HID lighting interfaces on Windows."""
    setupapi, hid, kernel32 = _load_win32_hid()
    target_pids = set(pids) if pids is not None else set(KNOWN_4ZONE_PIDS)
    hid_guid = _GUID()
    hid.HidD_GetHidGuid(ctypes.byref(hid_guid))

    dev_info_set = setupapi.SetupDiGetClassDevsW(
        ctypes.byref(hid_guid), None, None, _DIGCF_PRESENT | _DIGCF_DEVICEINTERFACE
    )
    if not dev_info_set or dev_info_set == _INVALID_HANDLE:
        raise HidTransportError(f"SetupDiGetClassDevsW failed (err={ctypes.get_last_error()})")

    results: list[HidDeviceInfo] = []
    detail_cb_size = 8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6
    if_data = _SP_DEVICE_INTERFACE_DATA()
    if_data.cbSize = ctypes.sizeof(_SP_DEVICE_INTERFACE_DATA)

    try:
        idx = 0
        while setupapi.SetupDiEnumDeviceInterfaces(
            dev_info_set, None, ctypes.byref(hid_guid), idx, ctypes.byref(if_data)
        ):
            idx += 1
            required = wintypes.DWORD(0)
            setupapi.SetupDiGetDeviceInterfaceDetailW(
                dev_info_set, ctypes.byref(if_data), None, 0, ctypes.byref(required), None
            )
            if required.value <= 4:
                continue

            buf = ctypes.create_string_buffer(required.value)
            ctypes.cast(buf, ctypes.POINTER(wintypes.DWORD))[0] = detail_cb_size
            if not setupapi.SetupDiGetDeviceInterfaceDetailW(
                dev_info_set, ctypes.byref(if_data), buf, required.value, None, None
            ):
                continue

            path = ctypes.wstring_at(ctypes.addressof(buf) + 4)
            handle = kernel32.CreateFileW(
                path, 0, _FILE_SHARE_READ | _FILE_SHARE_WRITE, None, _OPEN_EXISTING, 0, None
            )
            if handle == _INVALID_HANDLE:
                continue

            try:
                attrs = _HIDD_ATTRIBUTES()
                attrs.Size = ctypes.sizeof(_HIDD_ATTRIBUTES)
                if not hid.HidD_GetAttributes(handle, ctypes.byref(attrs)):
                    continue
                if attrs.VendorID != vid or (target_pids and attrs.ProductID not in target_pids):
                    continue

                ppd = ctypes.c_void_p()
                if not hid.HidD_GetPreparsedData(handle, ctypes.byref(ppd)):
                    continue
                try:
                    caps = _HIDP_CAPS()
                    if hid.HidP_GetCaps(ppd, ctypes.byref(caps)) < 0:
                        continue
                finally:
                    hid.HidD_FreePreparsedData(ppd)

                if (
                    caps.UsagePage == usage_page
                    and caps.Usage == usage
                    and caps.FeatureReportByteLength >= REPORT_LENGTH
                ):
                    results.append(
                        HidDeviceInfo(
                            path=path,
                            vid=int(attrs.VendorID),
                            pid=int(attrs.ProductID),
                            usage_page=int(caps.UsagePage),
                            usage=int(caps.Usage),
                            feature_report_length=int(caps.FeatureReportByteLength),
                        )
                    )
            finally:
                kernel32.CloseHandle(handle)
    finally:
        setupapi.SetupDiDestroyDeviceInfoList(dev_info_set)

    return results


class WindowsHidTransport:
    """Direct Win32 ``HidD_SetFeature`` transport for ITE 4-zone RGB keyboards."""

    def __init__(self, *, vid: int = DEFAULT_VID, pid: int | None = None) -> None:
        self.vid = vid
        self.pid = pid
        self._hid: ctypes.WinDLL | None = None
        self._kernel32: ctypes.WinDLL | None = None
        self._handle: int | None = None
        self.device_info: HidDeviceInfo | None = None

    def open(self) -> None:
        pids = (self.pid,) if self.pid is not None else None
        devices = enumerate_lighting_devices(vid=self.vid, pids=pids)
        if not devices:
            pid_desc = f"0x{self.pid:04X}" if self.pid is not None else "any known 4-zone PID"
            raise HidTransportError(
                f"No ITE 4-zone RGB HID device found (VID=0x{self.vid:04X}, PID={pid_desc}, "
                f"UsagePage=0x{HID_USAGE_PAGE:04X}, Usage=0x{HID_USAGE_ID:04X})."
            )

        _, hid, kernel32 = _load_win32_hid()
        target = devices[0]
        handle = kernel32.CreateFileW(
            target.path,
            _GENERIC_READ | _GENERIC_WRITE,
            _FILE_SHARE_READ | _FILE_SHARE_WRITE,
            None,
            _OPEN_EXISTING,
            0,
            None,
        )
        if handle == _INVALID_HANDLE:
            err = ctypes.get_last_error()
            raise HidTransportError(f"Failed to open HID device {target.path} (winerr={err})")

        self._hid = hid
        self._kernel32 = kernel32
        self._handle = handle
        self.device_info = target

    def close(self) -> None:
        if self._kernel32 is not None and self._handle is not None:
            self._kernel32.CloseHandle(self._handle)
        self._handle = None

    def __enter__(self) -> WindowsHidTransport:
        self.open()
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def send_report(self, report: bytes) -> None:
        if len(report) != REPORT_LENGTH:
            raise ValueError(f"Expected {REPORT_LENGTH}-byte report, got {len(report)}")
        if self._handle is None or self._hid is None:
            self.open()

        for attempt in range(2):
            assert self._hid is not None and self._handle is not None
            raw = (ctypes.c_ubyte * REPORT_LENGTH).from_buffer_copy(report)
            ok = self._hid.HidD_SetFeature(self._handle, ctypes.byref(raw), REPORT_LENGTH)
            if ok:
                return
            err = ctypes.get_last_error()
            if attempt == 0:
                self.close()
                self.open()
            else:
                raise HidTransportError(f"HidD_SetFeature failed (winerr={err})")

    def read_feature(self, report_id: int = REPORT_ID) -> bytes | None:
        if self._handle is None or self._hid is None:
            self.open()
        assert self._hid is not None and self._handle is not None
        buf = (ctypes.c_ubyte * REPORT_LENGTH)()
        buf[0] = report_id & 0xFF
        if not self._hid.HidD_GetFeature(self._handle, ctypes.byref(buf), REPORT_LENGTH):
            return None
        return bytes(buf)


class DryRunTransport:
    """In-memory transport for dry runs and automated tests."""

    def __init__(self, initial_feature: bytes | None = None) -> None:
        self.opened = False
        self.closed = False
        self.sent_reports: list[bytes] = []
        self._initial_feature = initial_feature

    def open(self) -> None:
        self.opened = True

    def close(self) -> None:
        self.closed = True

    def send_report(self, report: bytes) -> None:
        if len(report) != REPORT_LENGTH:
            raise ValueError(f"Expected {REPORT_LENGTH}-byte report, got {len(report)}")
        self.sent_reports.append(bytes(report))

    def read_feature(self, report_id: int = REPORT_ID) -> bytes | None:
        return self._initial_feature
