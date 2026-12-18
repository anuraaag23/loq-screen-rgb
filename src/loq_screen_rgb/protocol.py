"""ITE 8295 4-zone RGB keyboard HID protocol encoding and decoding."""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum
from typing import Literal, Sequence

DEFAULT_VID = 0x048D
DEFAULT_PID = 0xC993
KNOWN_4ZONE_PIDS: tuple[int, ...] = (
    0xC993,  # Lenovo LOQ 15IRX9 / 15ARP9 / 16IRX9 (2024)
    0xC994,  # Lenovo LOQ 15IAX9 / 15AHP9 (2024)
    0xC995,  # Lenovo LOQ / Legion 4-zone (2024-2025)
    0xC985,  # Lenovo LOQ 15IRH8 / 15APH8 / 16IRH8 / Legion Slim 5 (2023)
    0xC984,  # Lenovo LOQ / Legion 5 Gen 8 variants (2023)
    0xC975,  # Lenovo Legion 5 / IdeaPad Gaming 3 (2022-2023)
    0xC965,  # Lenovo Legion 5 / IdeaPad Gaming 3 (2021-2022)
    0xC955,  # Lenovo Legion 5 / IdeaPad Gaming 3 (2020-2021)
)

HID_USAGE_PAGE = 0xFF89
HID_USAGE_ID = 0x00CC
REPORT_LENGTH = 33
REPORT_ID = 0xCC
CMD_SET_LIGHTING = 0x16
ZONE_COUNT = 4


class EffectMode(IntEnum):
    """Hardware lighting effect codes supported by the ITE 4-zone controller."""

    OFF = 0x00
    STATIC = 0x01
    BREATH = 0x03
    WAVE = 0x04
    SMOOTH = 0x06


class Brightness(IntEnum):
    """Hardware brightness steps supported by Lenovo 4-zone RGB keyboards."""

    LOW = 1
    HIGH = 2


@dataclass(frozen=True, slots=True)
class RGBColor:
    """8-bit RGB color triplet."""

    r: int
    g: int
    b: int

    def clamped(self) -> RGBColor:
        """Return a copy with each channel clamped to 0..255."""
        return RGBColor(
            r=max(0, min(255, int(self.r))),
            g=max(0, min(255, int(self.g))),
            b=max(0, min(255, int(self.b))),
        )

    def max_channel_diff(self, other: RGBColor) -> int:
        """Return the largest per-channel absolute difference against ``other``."""
        return max(
            abs(self.r - other.r),
            abs(self.g - other.g),
            abs(self.b - other.b),
        )

    def as_tuple(self) -> tuple[int, int, int]:
        """Return ``(r, g, b)`` tuple."""
        return (self.r, self.g, self.b)


ZoneColors = tuple[RGBColor, RGBColor, RGBColor, RGBColor]


@dataclass(frozen=True, slots=True)
class LightingPacket:
    """Decoded representation of a 33-byte Lenovo ITE 4-zone feature report."""

    effect: EffectMode
    speed: int
    brightness: Brightness
    zones: ZoneColors
    wave_direction: Literal["left", "right"] = "right"


def normalize_zones(zones: Sequence[RGBColor]) -> ZoneColors:
    """Validate and clamp a 4-element zone color sequence."""
    if len(zones) != ZONE_COUNT:
        raise ValueError(f"Expected {ZONE_COUNT} zone colors, got {len(zones)}")
    return (
        zones[0].clamped(),
        zones[1].clamped(),
        zones[2].clamped(),
        zones[3].clamped(),
    )


def max_zone_delta(left: ZoneColors, right: ZoneColors) -> int:
    """Return the maximum RGB channel delta across all 4 zones."""
    return max(a.max_channel_diff(b) for a, b in zip(left, right, strict=True))


def build_feature_report(
    zones: Sequence[RGBColor],
    *,
    effect: EffectMode = EffectMode.STATIC,
    brightness: Brightness = Brightness.HIGH,
    speed: int = 1,
    wave_direction: Literal["left", "right"] = "right",
) -> bytes:
    """Build a 33-byte HID feature report for the ITE 4-zone RGB controller."""
    if not 1 <= speed <= 4:
        raise ValueError(f"speed must be between 1 and 4, got {speed}")
    if brightness not in (Brightness.LOW, Brightness.HIGH):
        raise ValueError(f"brightness must be Brightness.LOW (1) or HIGH (2), got {brightness}")

    clamped = normalize_zones(zones)
    buf = bytearray(REPORT_LENGTH)
    buf[0] = REPORT_ID
    buf[1] = CMD_SET_LIGHTING
    buf[2] = int(effect)
    buf[3] = speed
    buf[4] = int(brightness)

    offset = 5
    for zone in clamped:
        buf[offset] = zone.r
        buf[offset + 1] = zone.g
        buf[offset + 2] = zone.b
        offset += 3

    if effect == EffectMode.WAVE:
        if wave_direction == "right":
            buf[18] = 1
        elif wave_direction == "left":
            buf[19] = 1
        else:
            raise ValueError(f"Unsupported wave_direction: {wave_direction}")

    return bytes(buf)


def build_off_report() -> bytes:
    """Build the 33-byte HID feature report that turns off keyboard lighting."""
    black = RGBColor(0, 0, 0)
    return build_feature_report(
        (black, black, black, black),
        effect=EffectMode.OFF,
        brightness=Brightness.LOW,
        speed=1,
    )


def parse_feature_report(raw: bytes | bytearray) -> LightingPacket | None:
    """Decode a 33-byte lighting state report; returns None if not a lighting report."""
    if len(raw) < REPORT_LENGTH or raw[0] != REPORT_ID or raw[1] != CMD_SET_LIGHTING:
        return None
    try:
        effect = EffectMode(raw[2])
    except ValueError:
        return None
    brightness = Brightness.LOW if raw[4] <= 1 else Brightness.HIGH
    speed = max(1, min(4, int(raw[3]) or 1))
    zones: ZoneColors = (
        RGBColor(raw[5], raw[6], raw[7]),
        RGBColor(raw[8], raw[9], raw[10]),
        RGBColor(raw[11], raw[12], raw[13]),
        RGBColor(raw[14], raw[15], raw[16]),
    )
    direction: Literal["left", "right"] = "left" if raw[19] else "right"
    return LightingPacket(
        effect=effect,
        speed=speed,
        brightness=brightness,
        zones=zones,
        wave_direction=direction,
    )
