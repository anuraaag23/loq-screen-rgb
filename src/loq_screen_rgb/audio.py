"""Windows WASAPI loopback + CoreAudio peak meter with hot-swap device rebinding."""

from __future__ import annotations

import ctypes
import math
import struct
import time
import uuid
from ctypes import wintypes
from typing import Protocol


class AudioPeakReader(Protocol):
    """Protocol for reading normalized playback audio peak level in ``0.0..1.0``."""

    def open(self) -> None: ...
    def close(self) -> None: ...
    def read_peak(self) -> float: ...


class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]

    @classmethod
    def from_uuid_str(cls, raw: str) -> _GUID:
        u = uuid.UUID(raw)
        g = cls()
        g.Data1 = u.time_low
        g.Data2 = u.time_mid
        g.Data3 = u.time_hi_version
        g.Data4 = (ctypes.c_ubyte * 8)(*u.bytes[8:])
        return g


class _WAVEFORMATEX(ctypes.Structure):
    _pack_ = 1
    _fields_ = [
        ("wFormatTag", wintypes.WORD),
        ("nChannels", wintypes.WORD),
        ("nSamplesPerSec", wintypes.DWORD),
        ("nAvgBytesPerSec", wintypes.DWORD),
        ("nBlockAlign", wintypes.WORD),
        ("wBitsPerSample", wintypes.WORD),
        ("cbSize", wintypes.WORD),
    ]


_CLSID_MMDEVICE_ENUMERATOR = _GUID.from_uuid_str("BCDE0395-E52F-467C-8E3D-C4579291692E")
_IID_IMMDEVICE_ENUMERATOR = _GUID.from_uuid_str("A95664D2-9614-4F35-A746-DE8DB63617E6")
_IID_IAUDIO_METER_INFORMATION = _GUID.from_uuid_str("C02216F6-8C67-4B5B-9D00-D008E73E0064")
_IID_IAUDIO_ENDPOINT_VOLUME = _GUID.from_uuid_str("5CDF2C82-841E-4546-9722-0CF74078229A")
_IID_IAUDIO_CLIENT = _GUID.from_uuid_str("1CB9AD4C-DBFA-4C32-B178-C2F568A703B2")
_IID_IAUDIO_CAPTURE_CLIENT = _GUID.from_uuid_str("C8ADBD64-E71E-48A0-A4DE-185C395CD317")

_SUBTYPE_IEEE_FLOAT = "00000003-0000-0010-8000-00aa00389b71"
_SUBTYPE_PCM = "00000001-0000-0010-8000-00aa00389b71"

_CLSCTX_ALL = 23
_COINIT_MULTITHREADED = 0
_RPC_E_CHANGED_MODE = 0x80010106
_E_RENDER = 0
_E_CONSOLE = 0
_E_MULTIMEDIA = 1
_DEVICE_STATE_ACTIVE = 1

_AUDCLNT_SHAREMODE_SHARED = 0
_AUDCLNT_STREAMFLAGS_LOOPBACK = 0x00020000
_AUDCLNT_BUFFERFLAGS_SILENT = 0x2


def _vtable_fn(com_ptr: ctypes.c_void_p, index: int, restype: object, *argtypes: object) -> object:
    vtable = ctypes.cast(
        ctypes.cast(com_ptr, ctypes.POINTER(ctypes.c_void_p))[0],
        ctypes.POINTER(ctypes.c_void_p),
    )
    proto = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)
    return proto(vtable[index])


def _com_release(com_ptr: ctypes.c_void_p | None) -> None:
    if com_ptr and com_ptr.value:
        release = _vtable_fn(com_ptr, 2, wintypes.ULONG)
        release(com_ptr)  # type: ignore[operator]
        com_ptr.value = None


def _activate_interface(p_dev: ctypes.c_void_p, iid: _GUID) -> ctypes.c_void_p | None:
    activate = _vtable_fn(
        p_dev,
        3,
        ctypes.c_long,
        ctypes.POINTER(_GUID),
        wintypes.DWORD,
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_void_p),
    )
    out = ctypes.c_void_p()
    hr = activate(p_dev, ctypes.byref(iid), _CLSCTX_ALL, None, ctypes.byref(out))  # type: ignore[operator]
    if hr >= 0 and out.value:
        return out
    return None


def _read_device_id(p_dev: ctypes.c_void_p, ole32: ctypes.WinDLL) -> str | None:
    get_id = _vtable_fn(p_dev, 5, ctypes.c_long, ctypes.POINTER(ctypes.c_void_p))
    ptr = ctypes.c_void_p()
    if get_id(p_dev, ctypes.byref(ptr)) < 0 or not ptr.value:  # type: ignore[operator]
        return None
    try:
        return ctypes.wstring_at(ptr.value)
    finally:
        ole32.CoTaskMemFree(ptr)


def _detect_pcm_encoding(raw_wfx: bytes) -> tuple[str, int, int] | None:
    """Return ``(encoding, channels, bits_per_sample)`` for float32 or int16 PCM."""
    if len(raw_wfx) < ctypes.sizeof(_WAVEFORMATEX):
        return None
    wfx = _WAVEFORMATEX.from_buffer_copy(raw_wfx[: ctypes.sizeof(_WAVEFORMATEX)])
    channels = max(1, int(wfx.nChannels))
    bits = int(wfx.wBitsPerSample)
    tag = int(wfx.wFormatTag)

    if tag == 3 and bits == 32:
        return ("f32", channels, bits)
    if tag == 1 and bits == 16:
        return ("i16", channels, bits)
    if tag == 0xFFFE and len(raw_wfx) >= 40:
        sub = str(uuid.UUID(bytes_le=raw_wfx[24:40]))
        if sub == _SUBTYPE_IEEE_FLOAT and bits == 32:
            return ("f32", channels, bits)
        if sub == _SUBTYPE_PCM and bits == 16:
            return ("i16", channels, bits)
    return None


def measure_pcm_amplitude(raw: bytes, encoding: str) -> float:
    """Measure blended peak/RMS amplitude in ``0.0..1.0`` from raw PCM bytes."""
    if not raw:
        return 0.0
    if encoding == "f32":
        count = len(raw) // 4
        if count <= 0:
            return 0.0
        samples = struct.unpack(f"<{count}f", raw[: count * 4])
        scale = 1.0
    elif encoding == "i16":
        count = len(raw) // 2
        if count <= 0:
            return 0.0
        samples = struct.unpack(f"<{count}h", raw[: count * 2])
        scale = 1.0 / 32768.0
    else:
        return 0.0

    stride = max(1, count // 256)
    peak = 0.0
    sq_sum = 0.0
    n = 0
    for val in samples[::stride]:
        a = abs(val * scale)
        if a > peak:
            peak = a
        sq_sum += a * a
        n += 1
    if n == 0:
        return 0.0
    rms = math.sqrt(sq_sum / n)
    blended = 0.55 * peak + 0.45 * min(1.0, rms * 1.9)
    return max(0.0, min(1.0, blended))


def _read_endpoint_normalized_peak(
    p_meter: ctypes.c_void_p,
    p_vol: ctypes.c_void_p | None,
) -> tuple[bool, float]:
    get_peak = _vtable_fn(p_meter, 3, ctypes.c_long, ctypes.POINTER(ctypes.c_float))
    peak = ctypes.c_float(0.0)
    hr = get_peak(p_meter, ctypes.byref(peak))  # type: ignore[operator]
    if hr < 0:
        return False, 0.0

    raw = max(0.0, float(peak.value))
    if p_vol and p_vol.value:
        muted = wintypes.BOOL(0)
        get_mute = _vtable_fn(p_vol, 15, ctypes.c_long, ctypes.POINTER(wintypes.BOOL))
        if get_mute(p_vol, ctypes.byref(muted)) >= 0 and muted.value:  # type: ignore[operator]
            return True, 0.0

        vol = ctypes.c_float(1.0)
        get_vol = _vtable_fn(p_vol, 9, ctypes.c_long, ctypes.POINTER(ctypes.c_float))
        if get_vol(p_vol, ctypes.byref(vol)) >= 0:  # type: ignore[operator]
            scalar = float(vol.value)
            if scalar <= 0.005:
                return True, 0.0
            raw = raw / max(0.05, scalar)

    return True, max(0.0, min(1.0, raw))


class WindowsAudioMeter:
    """Captures real-time playback amplitude via WASAPI loopback + CoreAudio fallback.

    Automatically follows default output changes (speakers -> 3.5mm earphones -> Bluetooth).
    """

    def __init__(self) -> None:
        self._ole32: ctypes.WinDLL | None = None
        self._coinit_done = False
        self._p_enum: ctypes.c_void_p | None = None
        self._p_dev: ctypes.c_void_p | None = None
        self._p_ac: ctypes.c_void_p | None = None
        self._p_cap: ctypes.c_void_p | None = None
        self._p_meter: ctypes.c_void_p | None = None
        self._p_vol: ctypes.c_void_p | None = None

        self._bound_device_id: str | None = None
        self._pcm_encoding: str | None = None
        self._pcm_frame_bytes = 0
        self._loopback_started = False
        self._last_device_check = 0.0
        self._last_scan_time = 0.0
        self._secondary_active = False

    def open(self) -> None:
        if self._p_enum and self._p_enum.value:
            return

        ole32 = ctypes.WinDLL("ole32", use_last_error=True)
        ole32.CoInitializeEx.restype = ctypes.c_long
        ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, wintypes.DWORD]
        ole32.CoUninitialize.restype = None
        ole32.CoTaskMemFree.restype = None
        ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
        ole32.CoCreateInstance.restype = ctypes.c_long
        ole32.CoCreateInstance.argtypes = [
            ctypes.POINTER(_GUID),
            ctypes.c_void_p,
            wintypes.DWORD,
            ctypes.POINTER(_GUID),
            ctypes.POINTER(ctypes.c_void_p),
        ]
        self._ole32 = ole32

        hr = ole32.CoInitializeEx(None, _COINIT_MULTITHREADED)
        if hr >= 0:
            self._coinit_done = True
        elif (hr & 0xFFFFFFFF) != _RPC_E_CHANGED_MODE:
            raise OSError(f"CoInitializeEx failed (hr=0x{hr & 0xFFFFFFFF:08X})")

        p_enum = ctypes.c_void_p()
        hr = ole32.CoCreateInstance(
            ctypes.byref(_CLSID_MMDEVICE_ENUMERATOR),
            None,
            _CLSCTX_ALL,
            ctypes.byref(_IID_IMMDEVICE_ENUMERATOR),
            ctypes.byref(p_enum),
        )
        if hr < 0 or not p_enum.value:
            raise OSError(f"CoCreateInstance(MMDeviceEnumerator) failed (hr=0x{hr & 0xFFFFFFFF:08X})")
        self._p_enum = p_enum
        self._bind_default_endpoint()

    def _release_endpoint(self) -> None:
        if self._loopback_started and self._p_ac and self._p_ac.value:
            try:
                _vtable_fn(self._p_ac, 11, ctypes.c_long)(self._p_ac)  # type: ignore[operator]
            except Exception:
                pass
        self._loopback_started = False
        _com_release(self._p_cap)
        _com_release(self._p_ac)
        _com_release(self._p_vol)
        _com_release(self._p_meter)
        _com_release(self._p_dev)
        self._p_cap = None
        self._p_ac = None
        self._p_vol = None
        self._p_meter = None
        self._p_dev = None
        self._bound_device_id = None
        self._pcm_encoding = None
        self._pcm_frame_bytes = 0

    def _get_default_render_device(self) -> ctypes.c_void_p | None:
        if not self._p_enum or not self._p_enum.value:
            return None
        get_default = _vtable_fn(
            self._p_enum,
            4,
            ctypes.c_long,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.POINTER(ctypes.c_void_p),
        )
        for role in (_E_MULTIMEDIA, _E_CONSOLE):
            p_dev = ctypes.c_void_p()
            hr = get_default(self._p_enum, _E_RENDER, role, ctypes.byref(p_dev))  # type: ignore[operator]
            if hr >= 0 and p_dev.value:
                return p_dev
        return None

    def _init_loopback(self, p_dev: ctypes.c_void_p) -> bool:
        if self._ole32 is None:
            return False
        p_ac = _activate_interface(p_dev, _IID_IAUDIO_CLIENT)
        if not p_ac:
            return False

        pwfx = ctypes.c_void_p()
        get_fmt = _vtable_fn(p_ac, 8, ctypes.c_long, ctypes.POINTER(ctypes.c_void_p))
        if get_fmt(p_ac, ctypes.byref(pwfx)) < 0 or not pwfx.value:  # type: ignore[operator]
            _com_release(p_ac)
            return False

        try:
            raw_wfx = ctypes.string_at(pwfx.value, 40)
            fmt_info = _detect_pcm_encoding(raw_wfx)
            if fmt_info is None:
                _com_release(p_ac)
                return False

            init_fn = _vtable_fn(
                p_ac,
                3,
                ctypes.c_long,
                ctypes.c_int,
                wintypes.DWORD,
                ctypes.c_longlong,
                ctypes.c_longlong,
                ctypes.c_void_p,
                ctypes.c_void_p,
            )
            hr = init_fn(  # type: ignore[operator]
                p_ac,
                _AUDCLNT_SHAREMODE_SHARED,
                _AUDCLNT_STREAMFLAGS_LOOPBACK,
                1_000_000,
                0,
                pwfx,
                None,
            )
            if hr < 0:
                _com_release(p_ac)
                return False
        finally:
            self._ole32.CoTaskMemFree(pwfx)

        get_svc = _vtable_fn(
            p_ac,
            14,
            ctypes.c_long,
            ctypes.POINTER(_GUID),
            ctypes.POINTER(ctypes.c_void_p),
        )
        p_cap = ctypes.c_void_p()
        if get_svc(p_ac, ctypes.byref(_IID_IAUDIO_CAPTURE_CLIENT), ctypes.byref(p_cap)) < 0 or not p_cap.value:  # type: ignore[operator]
            _com_release(p_ac)
            return False

        start_fn = _vtable_fn(p_ac, 10, ctypes.c_long)
        if start_fn(p_ac) < 0:  # type: ignore[operator]
            _com_release(p_cap)
            _com_release(p_ac)
            return False

        encoding, channels, bits = fmt_info
        self._p_ac = p_ac
        self._p_cap = p_cap
        self._pcm_encoding = encoding
        self._pcm_frame_bytes = channels * (bits // 8)
        self._loopback_started = True
        return True

    def _bind_default_endpoint(self) -> None:
        self._release_endpoint()
        if self._ole32 is None:
            return
        p_dev = self._get_default_render_device()
        if p_dev is None:
            return
        self._p_dev = p_dev
        self._bound_device_id = _read_device_id(p_dev, self._ole32)
        self._p_meter = _activate_interface(p_dev, _IID_IAUDIO_METER_INFORMATION)
        self._p_vol = _activate_interface(p_dev, _IID_IAUDIO_ENDPOINT_VOLUME)
        self._init_loopback(p_dev)

    def _refresh_default_device_if_changed(self, now: float) -> None:
        if now - self._last_device_check < 0.5 or self._ole32 is None:
            return
        self._last_device_check = now
        p_dev = self._get_default_render_device()
        if p_dev is None:
            return
        try:
            new_id = _read_device_id(p_dev, self._ole32)
        finally:
            _com_release(p_dev)
        if new_id is not None and new_id != self._bound_device_id:
            self._bind_default_endpoint()

    def _read_loopback_peak(self) -> tuple[bool, float]:
        if not self._p_cap or not self._p_cap.value or not self._pcm_encoding:
            return False, 0.0

        next_pkt = _vtable_fn(self._p_cap, 5, ctypes.c_long, ctypes.POINTER(ctypes.c_uint32))
        get_buf = _vtable_fn(
            self._p_cap,
            3,
            ctypes.c_long,
            ctypes.POINTER(ctypes.POINTER(ctypes.c_ubyte)),
            ctypes.POINTER(ctypes.c_uint32),
            ctypes.POINTER(wintypes.DWORD),
            ctypes.c_void_p,
            ctypes.c_void_p,
        )
        rel_buf = _vtable_fn(self._p_cap, 4, ctypes.c_long, ctypes.c_uint32)

        best = 0.0
        saw_packet = False
        for _ in range(64):
            pkt_len = ctypes.c_uint32(0)
            if next_pkt(self._p_cap, ctypes.byref(pkt_len)) < 0:  # type: ignore[operator]
                return False, 0.0
            if pkt_len.value == 0:
                break

            p_data = ctypes.POINTER(ctypes.c_ubyte)()
            num_frames = ctypes.c_uint32(0)
            flags = wintypes.DWORD(0)
            hr = get_buf(  # type: ignore[operator]
                self._p_cap,
                ctypes.byref(p_data),
                ctypes.byref(num_frames),
                ctypes.byref(flags),
                None,
                None,
            )
            if hr < 0:
                return False, 0.0
            saw_packet = True
            try:
                if (
                    num_frames.value > 0
                    and p_data
                    and not (flags.value & _AUDCLNT_BUFFERFLAGS_SILENT)
                ):
                    byte_len = num_frames.value * self._pcm_frame_bytes
                    raw = ctypes.string_at(p_data, byte_len)
                    amp = measure_pcm_amplitude(raw, self._pcm_encoding)
                    if amp > best:
                        best = amp
            finally:
                rel_buf(self._p_cap, num_frames.value)  # type: ignore[operator]

        return True, best if saw_packet else 0.0

    def _scan_active_endpoints_peak(self) -> float:
        """Fallback scan across all active render devices (e.g., secondary headset/HDMI)."""
        if not self._p_enum or not self._p_enum.value:
            return 0.0
        enum_eps = _vtable_fn(
            self._p_enum,
            3,
            ctypes.c_long,
            ctypes.c_int,
            wintypes.DWORD,
            ctypes.POINTER(ctypes.c_void_p),
        )
        p_col = ctypes.c_void_p()
        if enum_eps(self._p_enum, _E_RENDER, _DEVICE_STATE_ACTIVE, ctypes.byref(p_col)) < 0 or not p_col.value:  # type: ignore[operator]
            return 0.0

        best = 0.0
        try:
            count = wintypes.UINT(0)
            get_count = _vtable_fn(p_col, 3, ctypes.c_long, ctypes.POINTER(wintypes.UINT))
            if get_count(p_col, ctypes.byref(count)) < 0:  # type: ignore[operator]
                return 0.0
            item_fn = _vtable_fn(p_col, 4, ctypes.c_long, wintypes.UINT, ctypes.POINTER(ctypes.c_void_p))
            for i in range(count.value):
                dev = ctypes.c_void_p()
                if item_fn(p_col, i, ctypes.byref(dev)) < 0 or not dev.value:  # type: ignore[operator]
                    continue
                meter = _activate_interface(dev, _IID_IAUDIO_METER_INFORMATION)
                vol = _activate_interface(dev, _IID_IAUDIO_ENDPOINT_VOLUME)
                try:
                    if meter is not None:
                        ok, val = _read_endpoint_normalized_peak(meter, vol)
                        if ok and val > best:
                            best = val
                finally:
                    _com_release(vol)
                    _com_release(meter)
                    _com_release(dev)
        finally:
            _com_release(p_col)
        return best

    def close(self) -> None:
        self._release_endpoint()
        _com_release(self._p_enum)
        self._p_enum = None
        if self._coinit_done and self._ole32 is not None:
            self._ole32.CoUninitialize()
            self._coinit_done = False

    def read_peak(self) -> float:
        if not self._p_enum or not self._p_enum.value:
            self.open()
        now = time.monotonic()
        self._refresh_default_device_if_changed(now)

        if self._loopback_started:
            ok_lb, lb_peak = self._read_loopback_peak()
            if not ok_lb:
                self._bind_default_endpoint()
            elif lb_peak >= 0.002:
                self._secondary_active = False
                return lb_peak

        if self._p_meter and self._p_meter.value:
            ok, peak = _read_endpoint_normalized_peak(self._p_meter, self._p_vol)
            if not ok:
                self._bind_default_endpoint()
                if self._p_meter and self._p_meter.value:
                    ok, peak = _read_endpoint_normalized_peak(self._p_meter, self._p_vol)
            if ok and peak >= 0.002:
                self._secondary_active = False
                return peak

        if self._secondary_active or (now - self._last_scan_time >= 0.5):
            self._last_scan_time = now
            alt = self._scan_active_endpoints_peak()
            self._secondary_active = alt >= 0.002
            if self._secondary_active:
                return alt
        return 0.0


class FakeAudioMeter:
    """Deterministic audio peak source for automated tests."""

    def __init__(self, peaks: list[float]) -> None:
        self._peaks = peaks or [0.0]
        self._idx = 0
        self.opened = False
        self.closed = False

    def open(self) -> None:
        self.opened = True

    def close(self) -> None:
        self.closed = True

    def read_peak(self) -> float:
        val = self._peaks[min(self._idx, len(self._peaks) - 1)]
        self._idx += 1
        return max(0.0, min(1.0, val))
