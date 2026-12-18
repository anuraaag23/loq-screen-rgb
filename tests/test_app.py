"""Unit and integration tests for the sync engine, CLI, and monitor enumeration."""

from __future__ import annotations

import io
import unittest
from contextlib import redirect_stderr

from loq_screen_rgb.app import (
    ScreenRgbEngine,
    SyncConfig,
    main,
    parse_color_arg,
    parse_zones_arg,
)
from loq_screen_rgb.capture import CapturedFrame, CaptureUnavailableError, list_monitors
from loq_screen_rgb.color_math import SamplerConfig
from loq_screen_rgb.hid_device import DryRunTransport, enumerate_lighting_devices
from loq_screen_rgb.protocol import Brightness, EffectMode, RGBColor, parse_feature_report


class _FakeCapturer:
    def __init__(self, frames: list[CapturedFrame | Exception]) -> None:
        self._frames = frames
        self._idx = 0
        self.opened = False
        self.closed = False

    def open(self) -> None:
        self.opened = True

    def close(self) -> None:
        self.closed = True

    def grab(self) -> CapturedFrame:
        item = self._frames[min(self._idx, len(self._frames) - 1)]
        self._idx += 1
        if isinstance(item, Exception):
            raise item
        return item


def _solid_frame(r: int, g: int, b: int, width: int = 8, height: int = 4) -> CapturedFrame:
    return CapturedFrame(width=width, height=height, rgb=bytes([r, g, b] * (width * height)))


class TestAppEngine(unittest.TestCase):
    def test_delta_threshold_skips_redundant_hid_writes(self) -> None:
        frames: list[CapturedFrame | Exception] = [
            _solid_frame(0, 120, 255),
            _solid_frame(0, 121, 255),
            _solid_frame(0, 121, 255),
            _solid_frame(255, 40, 0),
        ]
        cap = _FakeCapturer(frames)
        tx = DryRunTransport()
        sampler = SamplerConfig(
            mode="average",
            crop_top=0.0,
            crop_bottom=0.0,
            saturation_boost=1.0,
            gamma=1.0,
            smoothing=1.0,
        )
        sync = SyncConfig(fps=1000.0, delta_threshold=5, exit_mode="off")
        engine = ScreenRgbEngine(cap, tx, sampler, sync)
        engine.run(max_frames=4)

        self.assertTrue(cap.opened and cap.closed)
        self.assertTrue(tx.opened and tx.closed)
        self.assertEqual(engine.frames_processed, 4)
        self.assertEqual(len(tx.sent_reports), 3)
        first = parse_feature_report(tx.sent_reports[0])
        second = parse_feature_report(tx.sent_reports[1])
        final = parse_feature_report(tx.sent_reports[2])
        assert first and second and final
        self.assertEqual(first.zones[0], RGBColor(0, 120, 255))
        self.assertEqual(second.zones[0], RGBColor(255, 40, 0))
        self.assertEqual(final.effect, EffectMode.OFF)

    def test_pause_and_mode_change_forces_update(self) -> None:
        cap = _FakeCapturer([_solid_frame(10, 200, 100)])
        tx = DryRunTransport()
        engine = ScreenRgbEngine(
            cap,
            tx,
            SamplerConfig(smoothing=1.0),
            SyncConfig(fps=1000.0, delta_threshold=10, brightness=Brightness.LOW),
        )
        self.assertIsNotNone(engine.step())
        self.assertEqual(len(tx.sent_reports), 1)

        self.assertIsNotNone(engine.step())
        self.assertEqual(len(tx.sent_reports), 1)

        self.assertTrue(engine.toggle_pause())
        self.assertIsNone(engine.step())

        self.assertFalse(engine.toggle_pause())
        self.assertIsNotNone(engine.step())
        self.assertEqual(len(tx.sent_reports), 2)

    def test_capture_unavailable_recovers_without_crashing(self) -> None:
        cap = _FakeCapturer(
            [
                CaptureUnavailableError("locked"),
                CaptureUnavailableError("locked"),
                _solid_frame(20, 200, 255),
            ]
        )
        tx = DryRunTransport()
        engine = ScreenRgbEngine(
            cap,
            tx,
            SamplerConfig(
                mode="average",
                crop_top=0.0,
                crop_bottom=0.0,
                saturation_boost=1.0,
                gamma=1.0,
                smoothing=1.0,
            ),
            SyncConfig(fps=1000.0),
        )
        with redirect_stderr(io.StringIO()):
            self.assertIsNone(engine.step())
            self.assertIsNone(engine.step())
            zones = engine.step()
        self.assertEqual(engine.capture_unavailable_count, 2)
        self.assertEqual(engine.frames_processed, 1)
        self.assertEqual(len(tx.sent_reports), 1)
        assert zones is not None
        self.assertEqual(zones[0], RGBColor(20, 200, 255))

    def test_parse_color_and_cli_dry_run_injected(self) -> None:
        self.assertEqual(parse_color_arg("#ff8000"), RGBColor(255, 128, 0))
        zones = parse_zones_arg("10,20,30;40,50,60;70,80,90;100,110,120")
        self.assertEqual(zones[3], RGBColor(100, 110, 120))

        cap = _FakeCapturer([_solid_frame(255, 100, 0), _solid_frame(0, 100, 255)])
        tx = DryRunTransport()
        rc = main(
            ["--dry-run", "--no-config", "--frames", "2", "--fps", "1000", "--mode", "average"],
            capturer=cap,
            transport=tx,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(len(tx.sent_reports), 2)

    def test_windows_monitor_and_hid_enumeration(self) -> None:
        monitors = list_monitors()
        self.assertGreaterEqual(len(monitors), 1)
        self.assertGreater(monitors[0].width, 0)
        self.assertGreater(monitors[0].height, 0)
        devices = enumerate_lighting_devices()
        self.assertGreaterEqual(len(devices), 1)
        self.assertEqual(devices[0].vid, 0x048D)
        self.assertEqual(devices[0].usage_page, 0xFF89)
        self.assertEqual(devices[0].usage, 0x00CC)

    def test_ambient_mode_uses_gentle_temporal_damping(self) -> None:
        cap = _FakeCapturer([_solid_frame(0, 0, 0), _solid_frame(200, 200, 200)])
        tx = DryRunTransport()
        engine = ScreenRgbEngine(
            cap,
            tx,
            SamplerConfig(
                mode="ambient",
                crop_top=0.0,
                crop_bottom=0.0,
                saturation_boost=1.0,
                gamma=1.0,
                smoothing=0.9,
            ),
            SyncConfig(fps=1000.0, delta_threshold=1),
        )
        first = engine.step()
        second = engine.step()
        assert first is not None and second is not None
        self.assertEqual(first[0], RGBColor(0, 0, 0))
        # Effective smoothing in ambient mode is capped at 0.14 (200 * 0.14 = 28)
        self.assertLessEqual(second[0].r, 32)

    def test_ambient_drift_skips_capture_and_cli_runs(self) -> None:
        cap = _FakeCapturer([CaptureUnavailableError("capture should not be called")])
        tx = DryRunTransport()
        engine = ScreenRgbEngine(
            cap,
            tx,
            SamplerConfig(mode="ambient-drift", smoothing=1.0),
            SyncConfig(fps=1000.0, delta_threshold=1),
        )
        z1 = engine.step(now=engine._start_time + 0.0)
        z2 = engine.step(now=engine._start_time + 5.0)
        self.assertIsNotNone(z1)
        self.assertIsNotNone(z2)
        self.assertFalse(cap.opened)
        self.assertEqual(engine.capture_unavailable_count, 0)
        self.assertEqual(engine.packets_sent, 2)

        rc = main(
            ["--dry-run", "--mode", "ambient-drift", "--frames", "2", "--fps", "1000"],
            capturer=cap,
            transport=DryRunTransport(),
        )
        self.assertEqual(rc, 0)


if __name__ == "__main__":
    unittest.main()
