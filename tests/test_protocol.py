"""Unit tests for the ITE 8295 4-zone RGB HID packet encoder/decoder."""

from __future__ import annotations

import unittest

from loq_screen_rgb.protocol import (
    Brightness,
    EffectMode,
    RGBColor,
    build_feature_report,
    build_off_report,
    max_zone_delta,
    parse_feature_report,
)


class TestProtocol(unittest.TestCase):
    def test_build_static_report_exact_bytes(self) -> None:
        zones = (
            RGBColor(255, 10, 20),
            RGBColor(30, 240, 40),
            RGBColor(50, 60, 250),
            RGBColor(200, 150, 100),
        )
        report = build_feature_report(
            zones,
            effect=EffectMode.STATIC,
            brightness=Brightness.HIGH,
            speed=1,
        )
        self.assertEqual(len(report), 33)
        self.assertEqual(report[0], 0xCC)
        self.assertEqual(report[1], 0x16)
        self.assertEqual(report[2], EffectMode.STATIC)
        self.assertEqual(report[3], 1)
        self.assertEqual(report[4], Brightness.HIGH)
        self.assertEqual(
            list(report[5:17]),
            [255, 10, 20, 30, 240, 40, 50, 60, 250, 200, 150, 100],
        )
        self.assertEqual(report[17:], b"\x00" * 16)

    def test_wave_direction_flags(self) -> None:
        z = (RGBColor(1, 2, 3),) * 4
        right_rep = build_feature_report(z, effect=EffectMode.WAVE, wave_direction="right")
        left_rep = build_feature_report(z, effect=EffectMode.WAVE, wave_direction="left")
        self.assertEqual((right_rep[18], right_rep[19]), (1, 0))
        self.assertEqual((left_rep[18], left_rep[19]), (0, 1))

    def test_clamping_and_validation(self) -> None:
        zones = (
            RGBColor(-5, 300, 128),
            RGBColor(0, 0, 0),
            RGBColor(255, 255, 255),
            RGBColor(1, 2, 3),
        )
        report = build_feature_report(zones)
        self.assertEqual((report[5], report[6], report[7]), (0, 255, 128))

        with self.assertRaises(ValueError):
            build_feature_report(zones[:3])
        with self.assertRaises(ValueError):
            build_feature_report(zones, speed=5)

    def test_off_report_and_roundtrip_parse(self) -> None:
        off = build_off_report()
        parsed = parse_feature_report(off)
        self.assertIsNotNone(parsed)
        assert parsed is not None
        self.assertEqual(parsed.effect, EffectMode.OFF)
        self.assertEqual(parsed.zones, (RGBColor(0, 0, 0),) * 4)

        # Device info response (0xCC, 0x04, ...) should not parse as lighting state
        self.assertIsNone(parse_feature_report(bytes([0xCC, 0x04] + [0] * 31)))

    def test_max_zone_delta(self) -> None:
        a = (RGBColor(10, 20, 30),) * 4
        b = (
            RGBColor(10, 20, 30),
            RGBColor(10, 25, 30),
            RGBColor(10, 20, 30),
            RGBColor(10, 20, 30),
        )
        self.assertEqual(max_zone_delta(a, b), 5)


if __name__ == "__main__":
    unittest.main()
