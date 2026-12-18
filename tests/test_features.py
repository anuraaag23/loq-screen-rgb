"""Tests for audio music mode, hardware effects, battery saver, config persistence, and GUI."""

from __future__ import annotations

import struct
import tempfile
import unittest
from pathlib import Path

from loq_screen_rgb.app import ScreenRgbEngine, SyncConfig, main
from loq_screen_rgb.audio import (
    FakeAudioMeter,
    WindowsAudioMeter,
    _detect_pcm_encoding,
    measure_pcm_amplitude,
)
from loq_screen_rgb.capture import CapturedFrame, CaptureUnavailableError
from loq_screen_rgb.color_math import (
    ALL_MODES,
    COLOR_PRESETS,
    SMART_COMBOS,
    SamplerConfig,
    generate_music_reactive,
)
from loq_screen_rgb.config import AppConfig, build_startup_command, load_config, save_config
from loq_screen_rgb.gui import (
    _KEYBOARD_SPECS,
    _MODE_BUTTONS,
    _ROW_Y_OFFSETS,
    ControlPanelWindow,
    _interpolate_gradient,
)
from loq_screen_rgb.hid_device import DryRunTransport
from loq_screen_rgb.power import FakePowerMonitor
from loq_screen_rgb.protocol import Brightness, EffectMode, RGBColor, parse_feature_report
from loq_screen_rgb.system_stats import (
    FakeCpuMonitor,
    FakeForegroundAppReader,
    FakeIdleMonitor,
    FakeKeyActivityReader,
)


class _NoCapture:
    def open(self) -> None:
        pass

    def close(self) -> None:
        pass

    def grab(self) -> CapturedFrame:
        raise CaptureUnavailableError("not used")


class TestNewFeatures(unittest.TestCase):
    def test_music_reactive_scales_from_quiet_to_loud_across_all_zones(self) -> None:
        quiet_zones, e1, agc1, avg1 = generate_music_reactive(0.0, 0.0, 1.0)
        self.assertEqual(quiet_zones, (RGBColor(0, 0, 0),) * 4)

        loud_zones, e2, agc2, avg2 = generate_music_reactive(
            0.18, e1, 1.2, agc_peak=agc1, avg_level=avg1
        )
        self.assertGreater(e2, e1)
        self.assertGreater(agc2, 0.08)
        # Every zone across the full keyboard flashes brightly on a beat
        for z in loud_zones:
            self.assertGreater(max(z.r, z.g, z.b), 120)

        # Decays all the way back to fully OFF (0,0,0) when silent
        z_decay, e_d, agc_d, avg_d = loud_zones, e2, agc2, avg2
        for step_idx in range(10):
            z_decay, e_d, agc_d, avg_d = generate_music_reactive(
                0.0, e_d, 1.3 + step_idx * 0.07, agc_peak=agc_d, avg_level=avg_d
            )
        self.assertEqual(z_decay, (RGBColor(0, 0, 0),) * 4)
        self.assertEqual(e_d, 0.0)

    def test_music_mode_sends_off_report_in_silence_and_on_beat(self) -> None:
        audio = FakeAudioMeter([0.0, 0.75, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0])
        tx = DryRunTransport()
        engine = ScreenRgbEngine(
            _NoCapture(),
            tx,
            SamplerConfig(mode="music"),
            SyncConfig(fps=1000.0, delta_threshold=3),
            audio_meter=audio,
        )
        z_silent = engine.step(now=engine._start_time + 0.05)
        self.assertEqual(z_silent, (RGBColor(0, 0, 0),) * 4)
        p_off = parse_feature_report(tx.sent_reports[-1])
        assert p_off is not None
        self.assertEqual(p_off.effect, EffectMode.OFF)

        z_beat = engine.step(now=engine._start_time + 0.12)
        assert z_beat is not None
        self.assertGreater(max(z_beat[0].r, z_beat[0].g, z_beat[0].b), 120)
        p_on = parse_feature_report(tx.sent_reports[-1])
        assert p_on is not None
        self.assertEqual(p_on.effect, EffectMode.STATIC)

        # After silence frames, transitions cleanly back to EffectMode.OFF
        for idx in range(6):
            engine.step(now=engine._start_time + 0.2 + idx * 0.07)
        p_end = parse_feature_report(tx.sent_reports[-1])
        assert p_end is not None
        self.assertEqual(p_end.effect, EffectMode.OFF)

    def test_music_mode_engine_uses_audio_meter_without_screen_capture(self) -> None:
        audio = FakeAudioMeter([0.05, 0.85])
        tx = DryRunTransport()
        engine = ScreenRgbEngine(
            _NoCapture(),
            tx,
            SamplerConfig(mode="music"),
            SyncConfig(fps=1000.0, delta_threshold=1),
            audio_meter=audio,
        )
        z_low = engine.step(now=engine._start_time + 0.1)
        z_high = engine.step(now=engine._start_time + 0.2)
        self.assertIsNotNone(z_low)
        self.assertIsNotNone(z_high)
        self.assertEqual(engine.packets_sent, 2)
        self.assertEqual(engine.capture_unavailable_count, 0)

    def test_hardware_effects_send_once_until_settings_change(self) -> None:
        tx = DryRunTransport()
        engine = ScreenRgbEngine(
            _NoCapture(),
            tx,
            SamplerConfig(mode="hw-wave"),
            SyncConfig(
                fps=1000.0,
                brightness=Brightness.HIGH,
                effect_speed=3,
                wave_direction="left",
            ),
        )
        engine.step()
        engine.step()
        self.assertEqual(len(tx.sent_reports), 1)
        pkt = parse_feature_report(tx.sent_reports[0])
        assert pkt is not None
        self.assertEqual(pkt.effect, EffectMode.WAVE)
        self.assertEqual(pkt.speed, 3)
        self.assertEqual(pkt.wave_direction, "left")

        engine.set_mode("hw-breath")
        engine.step()
        self.assertEqual(len(tx.sent_reports), 2)
        pkt2 = parse_feature_report(tx.sent_reports[1])
        assert pkt2 is not None
        self.assertEqual(pkt2.effect, EffectMode.BREATH)

    def test_battery_saver_auto_dims_on_battery_and_restores_on_ac(self) -> None:
        pwr = FakePowerMonitor(on_ac=True, battery_percent=80)
        tx = DryRunTransport()
        engine = ScreenRgbEngine(
            _NoCapture(),
            tx,
            SamplerConfig(mode="static"),
            SyncConfig(fps=20.0, brightness=Brightness.HIGH, battery_saver=True),
            power_monitor=pwr,
        )
        t0 = engine._start_time
        engine.step(now=t0)
        p1 = parse_feature_report(tx.sent_reports[-1])
        assert p1 is not None
        self.assertEqual(p1.brightness, Brightness.HIGH)

        # Unplug to battery after 2s power refresh interval
        pwr.status = type(pwr.status)(on_ac=False, battery_percent=78)
        engine.step(now=t0 + 3.0)
        p2 = parse_feature_report(tx.sent_reports[-1])
        assert p2 is not None
        self.assertEqual(p2.brightness, Brightness.LOW)
        self.assertEqual(engine.get_snapshot().effective_brightness, Brightness.LOW)

        # Plug AC back in
        pwr.status = type(pwr.status)(on_ac=True, battery_percent=79)
        engine.step(now=t0 + 6.0)
        p3 = parse_feature_report(tx.sent_reports[-1])
        assert p3 is not None
        self.assertEqual(p3.brightness, Brightness.HIGH)

    def test_config_roundtrip_and_corrupt_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "config.json"
            cfg = AppConfig(mode="music", brightness=1, fps=24.0, battery_saver=False)
            cfg.set_static_zones((RGBColor(1, 2, 3),) * 4)
            save_config(cfg, cfg_path)

            loaded = load_config(cfg_path)
            self.assertEqual(loaded.mode, "music")
            self.assertEqual(loaded.brightness, 1)
            self.assertFalse(loaded.battery_saver)
            self.assertEqual(loaded.get_static_zones()[0], RGBColor(1, 2, 3))

            cfg_path.write_text("{bad json", encoding="utf-8")
            fallback = load_config(cfg_path)
            self.assertEqual(fallback.mode, "vibrant")

        self.assertIn("launch_tray.pyw", build_startup_command())

    def test_gui_modes_parity_and_control_panel_smoke(self) -> None:
        self.assertEqual({m for _, m in _MODE_BUTTONS}, set(ALL_MODES))

        tx = DryRunTransport()
        engine = ScreenRgbEngine(
            _NoCapture(),
            tx,
            SamplerConfig(mode="static"),
            SyncConfig(fps=10.0, battery_saver=False),
        )
        panel = ControlPanelWindow(engine, hide_on_close=False)
        try:
            panel.root.withdraw()
            panel.root.update()
            panel._select_mode("hw-smooth")
            self.assertEqual(engine.get_snapshot().mode, "hw-smooth")
        finally:
            panel.root.destroy()

    def test_cli_hardware_wave_and_music_dry_run(self) -> None:
        tx = DryRunTransport()
        rc = main(
            ["--dry-run", "--no-config", "--mode", "hw-wave", "--speed", "4", "--wave-dir", "left", "--frames", "1"],
            capturer=_NoCapture(),
            transport=tx,
        )
        self.assertEqual(rc, 0)
        pkt = parse_feature_report(tx.sent_reports[0])
        assert pkt is not None
        self.assertEqual((pkt.effect, pkt.speed, pkt.wave_direction), (EffectMode.WAVE, 4, "left"))

        tx2 = DryRunTransport()
        rc2 = main(
            ["--dry-run", "--no-config", "--mode", "music", "--frames", "2", "--fps", "1000"],
            capturer=_NoCapture(),
            transport=tx2,
            audio_meter=FakeAudioMeter([0.2, 0.9]),
        )
        self.assertEqual(rc2, 0)
        self.assertGreaterEqual(len(tx2.sent_reports), 1)

    def test_movie_mode_scene_cut_adapts_smoothing(self) -> None:
        def _solid(r: int, g: int, b: int) -> CapturedFrame:
            return CapturedFrame(width=8, height=4, rgb=bytes([r, g, b] * 32))

        class _SeqCap:
            def __init__(self, frames: list[CapturedFrame]) -> None:
                self.frames = frames
                self.i = 0

            def open(self) -> None:
                pass

            def close(self) -> None:
                pass

            def grab(self) -> CapturedFrame:
                f = self.frames[min(self.i, len(self.frames) - 1)]
                self.i += 1
                return f

        cap = _SeqCap([_solid(10, 10, 20), _solid(255, 20, 10)])
        tx = DryRunTransport()
        engine = ScreenRgbEngine(
            cap,
            tx,
            SamplerConfig(mode="movie", crop_top=0.0, crop_bottom=0.0, saturation_boost=1.0, gamma=1.0, smoothing=0.35),
            SyncConfig(fps=1000.0, delta_threshold=1),
        )
        z1 = engine.step()
        z2 = engine.step()
        assert z1 and z2
        # Scene cut delta >= 45 triggers alpha >= 0.45 (~110+ red jump instead of <= 40)
        self.assertGreater(z2[0].r, 100)

    def test_cpu_load_mode_engine_without_screen_capture(self) -> None:
        cpu = FakeCpuMonitor([12.0, 92.0])
        tx = DryRunTransport()
        engine = ScreenRgbEngine(
            _NoCapture(),
            tx,
            SamplerConfig(mode="cpu"),
            SyncConfig(fps=1000.0, delta_threshold=1),
            cpu_monitor=cpu,
        )
        z_low = engine.step()
        z_high = engine.step()
        assert z_low and z_high
        self.assertGreater(z_high[3].r, z_low[3].r)
        self.assertEqual(engine.packets_sent, 2)

    def test_night_mode_forces_low_brightness_and_warm_tint(self) -> None:
        tx = DryRunTransport()
        engine = ScreenRgbEngine(
            _NoCapture(),
            tx,
            SamplerConfig(mode="static"),
            SyncConfig(
                fps=10.0,
                brightness=Brightness.HIGH,
                night_mode=True,
                static_zones=(RGBColor(200, 200, 200),) * 4,
            ),
        )
        zones = engine.step()
        assert zones is not None
        self.assertEqual(engine.get_snapshot().effective_brightness, Brightness.LOW)
        self.assertGreater(zones[0].r, zones[0].b)
        pkt = parse_feature_report(tx.sent_reports[-1])
        assert pkt is not None
        self.assertEqual(pkt.brightness, Brightness.LOW)

    def test_idle_auto_off_sleeps_and_wakes_and_skips_movie_mode(self) -> None:
        idle = FakeIdleMonitor(seconds=10.0)
        tx = DryRunTransport()
        engine = ScreenRgbEngine(
            _NoCapture(),
            tx,
            SamplerConfig(mode="static"),
            SyncConfig(fps=10.0, idle_timeout_sec=120),
            idle_monitor=idle,
        )
        t0 = engine._start_time
        self.assertIsNotNone(engine.step(now=t0))
        self.assertFalse(engine.get_snapshot().idle_dimmed)

        idle.seconds = 130.0
        self.assertIsNone(engine.step(now=t0 + 2.0))
        self.assertTrue(engine.get_snapshot().idle_dimmed)
        off_pkt = parse_feature_report(tx.sent_reports[-1])
        assert off_pkt is not None
        self.assertEqual(off_pkt.effect, EffectMode.OFF)

        # Wake up on user activity
        idle.seconds = 0.0
        self.assertIsNotNone(engine.step(now=t0 + 4.0))
        self.assertFalse(engine.get_snapshot().idle_dimmed)

        # Movie mode never sleeps from idle timeout
        engine.set_mode("movie")
        idle.seconds = 600.0
        engine._last_idle_check = -10.0
        with engine._lock:
            is_idle = engine._check_idle_locked(t0 + 6.0, "movie")
        self.assertFalse(is_idle)

    def test_presets_cycle_mode_and_cli_flags(self) -> None:
        tx = DryRunTransport()
        engine = ScreenRgbEngine(
            _NoCapture(),
            tx,
            SamplerConfig(mode="vibrant"),
            SyncConfig(fps=10.0),
        )
        sunset = engine.apply_preset("sunset")
        self.assertEqual(sunset, COLOR_PRESETS["sunset"])
        self.assertEqual(engine.get_snapshot().mode, "static")

        nxt = engine.cycle_mode()
        self.assertEqual(nxt, "hw-wave")

        tx_cli = DryRunTransport()
        rc = main(
            ["--dry-run", "--no-config", "--preset", "ocean", "--night-mode", "--idle-off", "180", "--frames", "1"],
            capturer=_NoCapture(),
            transport=tx_cli,
        )
        self.assertEqual(rc, 0)
        pkt = parse_feature_report(tx_cli.sent_reports[0])
        assert pkt is not None
        self.assertEqual(pkt.brightness, Brightness.LOW)
        self.assertLess(pkt.zones[0].b, COLOR_PRESETS["ocean"][0].b)

    def test_pcm_amplitude_and_wasapi_loopback_smoke(self) -> None:
        raw_f32 = struct.pack("<4f", 0.0, 0.5, -0.5, 0.25)
        raw_i16 = struct.pack("<4h", 0, 16384, -16384, 8192)
        self.assertGreater(measure_pcm_amplitude(raw_f32, "f32"), 0.4)
        self.assertGreater(measure_pcm_amplitude(raw_i16, "i16"), 0.4)
        self.assertEqual(measure_pcm_amplitude(b"", "f32"), 0.0)

        wfx_f32 = struct.pack("<HHIIHHH", 3, 2, 48000, 384000, 8, 32, 0)
        self.assertEqual(_detect_pcm_encoding(wfx_f32), ("f32", 2, 32))

        meter = WindowsAudioMeter()
        meter.open()
        try:
            val = meter.read_peak()
            self.assertTrue(0.0 <= val <= 1.0)
        finally:
            meter.close()

    def test_typing_and_battery_modes_in_engine(self) -> None:
        keys = FakeKeyActivityReader([(False, False, True, False), (False, False, False, False)])
        pwr = FakePowerMonitor(on_ac=False, battery_percent=50)
        tx = DryRunTransport()
        engine = ScreenRgbEngine(
            _NoCapture(),
            tx,
            SamplerConfig(mode="typing"),
            SyncConfig(fps=1000.0, delta_threshold=1),
            power_monitor=pwr,
            key_reader=keys,
        )
        z_type = engine.step()
        assert z_type is not None
        self.assertGreater(max(z_type[2].r, z_type[2].g, z_type[2].b), 180)

        engine.set_mode("battery")
        z_bat = engine.step()
        assert z_bat is not None
        self.assertGreater(z_bat[0].r + z_bat[0].g, 150)

    def test_auto_app_profiles_switch_and_restore_base_mode(self) -> None:
        apps = FakeForegroundAppReader("explorer.exe")
        tx = DryRunTransport()
        engine = ScreenRgbEngine(
            _NoCapture(),
            tx,
            SamplerConfig(mode="static"),
            SyncConfig(fps=10.0, auto_profiles=True),
            app_reader=apps,
        )
        t0 = engine._start_time
        engine.step(now=t0)
        self.assertEqual(engine.get_snapshot().mode, "static")

        # Launch Spotify -> auto-switches to music
        apps.process_name = "spotify.exe"
        engine.step(now=t0 + 2.0)
        self.assertEqual(engine.get_snapshot().mode, "music")
        self.assertEqual(engine.get_snapshot().active_app, "spotify.exe")

        # Return to desktop -> restores static
        apps.process_name = "explorer.exe"
        engine.step(now=t0 + 4.0)
        self.assertEqual(engine.get_snapshot().mode, "static")

    def test_pomodoro_timer_triggers_flash_alert_and_resumes(self) -> None:
        tx = DryRunTransport()
        engine = ScreenRgbEngine(
            _NoCapture(),
            tx,
            SamplerConfig(mode="static"),
            SyncConfig(fps=10.0),
        )
        t0 = engine._start_time
        engine.start_timer(0.1, "Focus", now=t0)  # 6 seconds
        engine.step(now=t0 + 1.0)
        self.assertEqual(len(engine._flash_frames), 0)

        # Cross timer end -> queues flash sequence and executes first flash frame
        z_flash = engine.step(now=t0 + 7.0)
        assert z_flash is not None
        self.assertEqual(z_flash[0], RGBColor(255, 170, 0))
        self.assertGreater(len(engine._flash_frames), 0)

    def test_cli_list_presets_flash_and_rainbow(self) -> None:
        self.assertEqual(len(COLOR_PRESETS), 12)
        self.assertEqual(main(["--list-presets"]), 0)

        tx = DryRunTransport()
        rc = main(
            ["--dry-run", "--no-config", "--mode", "rainbow", "--frames", "2", "--fps", "1000"],
            capturer=_NoCapture(),
            transport=tx,
        )
        self.assertEqual(rc, 0)
        self.assertGreaterEqual(len(tx.sent_reports), 1)

    def test_smart_combos_and_new_reactive_modes(self) -> None:
        self.assertGreaterEqual(len(SMART_COMBOS), 8)
        keys = FakeKeyActivityReader(
            [
                (True, False, False, False),
                (False, False, True, False),
                (False, False, False, True),
                (False, True, False, False),
            ],
            shortcuts=[None, None, "enter", None],
            lock_states=(True, False, True, False),
        )
        tx = DryRunTransport()
        engine = ScreenRgbEngine(
            _NoCapture(),
            tx,
            SamplerConfig(mode="static"),
            SyncConfig(fps=10.0),
            key_reader=keys,
        )
        engine.apply_smart_combo("fps-gaming")
        snap = engine.get_snapshot()
        self.assertEqual(snap.mode, "gaming")
        self.assertFalse(snap.night_mode)
        self.assertFalse(snap.battery_saver)

        z_game = engine.step()
        assert z_game is not None
        self.assertEqual(z_game[0], RGBColor(255, 190, 40))

        engine.set_mode("combo")
        z_combo = engine.step()
        assert z_combo is not None
        self.assertGreater(z_combo[2].g + z_combo[2].b, 180)
        self.assertEqual(z_combo[0], RGBColor(0, 0, 0))

        engine.set_mode("typewriter")
        z_tw = engine.step()
        assert z_tw is not None
        self.assertGreater(z_tw[3].b, 150)

        engine.set_mode("heatmap")
        z_hm = engine.step()
        assert z_hm is not None
        self.assertGreater(z_hm[1].r + z_hm[1].g + z_hm[1].b, 150)

        engine.set_mode("locks")
        z_locks = engine.step()
        assert z_locks is not None
        self.assertGreater(z_locks[0].r, 150)
        self.assertGreater(z_locks[2].g, 150)

        engine.apply_smart_combo("late-night")
        snap_night = engine.get_snapshot()
        self.assertEqual(snap_night.mode, "circadian")
        self.assertTrue(snap_night.night_mode)
        self.assertTrue(snap_night.battery_saver)

        engine.apply_smart_combo("movie-night")
        snap2 = engine.get_snapshot()
        self.assertEqual(snap2.mode, "movie")
        self.assertTrue(snap2.night_mode)
        self.assertTrue(snap2.battery_saver)

        tx_cli = DryRunTransport()
        rc = main(
            ["--dry-run", "--no-config", "--combo", "focus-coding", "--frames", "1", "--fps", "1000"],
            capturer=_NoCapture(),
            transport=tx_cli,
        )
        self.assertEqual(rc, 0)
        self.assertGreaterEqual(len(tx_cli.sent_reports), 1)

    def test_latched_shortcut_and_backspace_flashes(self) -> None:
        keys = FakeKeyActivityReader(
            [
                (True, False, False, False),
                (False, False, False, False),
                (False, False, False, True),
                (False, False, False, False),
            ],
            shortcuts=["select-all", None, "backspace", None],
        )
        tx = DryRunTransport()
        engine = ScreenRgbEngine(
            _NoCapture(),
            tx,
            SamplerConfig(mode="typing"),
            SyncConfig(fps=20.0),
            key_reader=keys,
        )
        t0 = engine._start_time
        # Frame 0: Ctrl+A (purple) lights all 4 zones
        z_a = engine.step(now=t0)
        assert z_a is not None
        self.assertTrue(all(c.b > 200 and c.r > 150 for c in z_a))

        # Frame 1 (150ms later, no new key): latched purple fade is still clearly visible across all 4 zones
        z_a_hold = engine.step(now=t0 + 0.15)
        assert z_a_hold is not None
        self.assertTrue(all(c.b > 100 and c.r > 75 for c in z_a_hold))

        # Frame 2 (400ms later): Backspace triggers red flash in Zone 4 only
        engine._typing_levels = (0.0, 0.0, 0.0, 0.0)
        z_bs = engine.step(now=t0 + 0.40)
        assert z_bs is not None
        self.assertGreater(z_bs[3].r, 200)
        self.assertLess(z_bs[3].g, 40)
        self.assertEqual(z_bs[0], RGBColor(0, 0, 0))

        # Frame 3 (120ms later): Backspace red flash in Zone 4 stays visible
        z_bs_hold = engine.step(now=t0 + 0.52)
        assert z_bs_hold is not None
        self.assertGreater(z_bs_hold[3].r, 100)
        self.assertLess(z_bs_hold[3].g, 30)

    def test_smart_switch_detects_movie_music_typing_and_restores_base(self) -> None:
        apps = FakeForegroundAppReader("explorer.exe")
        audio = FakeAudioMeter([0.0, 0.35, 0.35, 0.35, 0.0])
        keys = FakeKeyActivityReader(
            [
                (False, False, False, False),  # explorer idle
                (False, False, False, False),  # background music starts
                (True, False, False, False),   # typing starts over background music
                (False, False, False, False),  # typing stops, music still playing
                (False, False, False, False),  # silence -> restores base mode
            ]
        )
        tx = DryRunTransport()
        engine = ScreenRgbEngine(
            _NoCapture(),
            tx,
            SamplerConfig(mode="static"),
            SyncConfig(fps=10.0, smart_switch=True),
            audio_meter=audio,
            key_reader=keys,
            app_reader=apps,
        )
        t0 = engine._start_time

        # 1. Idle desktop & silence -> stays on static base mode
        engine.step(now=t0)
        self.assertEqual(engine.get_snapshot().mode, "static")

        # 2. Background audio starts (browser / minimized player) -> switches to music
        engine.step(now=t0 + 0.6)
        self.assertEqual(engine.get_snapshot().mode, "music")

        # 3. User starts typing while music plays -> switches to typing
        engine.step(now=t0 + 1.2)
        self.assertEqual(engine.get_snapshot().mode, "typing")

        # 4. 4s after typing stops while background music is still active -> returns to music
        engine.step(now=t0 + 5.5)
        self.assertEqual(engine.get_snapshot().mode, "music")

        # 5. Audio goes silent for >4s -> returns to base static mode
        audio._samples = [0.0]
        audio._idx = 0
        engine.step(now=t0 + 10.5)
        self.assertEqual(engine.get_snapshot().mode, "static")

        # 6. Open VLC -> switches to movie; disable smart_switch -> restores static
        apps.process_name = "vlc.exe"
        engine.step(now=t0 + 11.2)
        self.assertEqual(engine.get_snapshot().mode, "movie")

        engine.set_smart_switch(False)
        self.assertEqual(engine.get_snapshot().mode, "static")

        # 7. CLI --smart-switch smoke test
        tx_cli = DryRunTransport()
        rc = main(
            ["--dry-run", "--no-config", "--mode", "static", "--smart-switch", "--frames", "1", "--fps", "1000"],
            capturer=_NoCapture(),
            transport=tx_cli,
            audio_meter=FakeAudioMeter([0.0]),
            key_reader=FakeKeyActivityReader([(False, False, False, False)]),
            app_reader=FakeForegroundAppReader("explorer.exe"),
        )
        self.assertEqual(rc, 0)

    def test_key_wave_engine_and_gui_trigger(self) -> None:
        keys = FakeKeyActivityReader([(False, False, False, False)])
        tx = DryRunTransport()
        engine = ScreenRgbEngine(
            _NoCapture(),
            tx,
            SamplerConfig(mode="key-wave"),
            SyncConfig(fps=20.0),
            key_reader=keys,
        )
        t0 = engine._start_time
        engine.trigger_key_wave(1)
        z0 = engine.step(now=t0)
        assert z0 is not None
        self.assertGreater(z0[1].r + z0[1].g + z0[1].b, 150)

        engine.set_mode("click-wave")
        engine.trigger_key_wave(0)
        engine.step(now=t0 + 0.03)
        zcw = engine.step(now=t0 + 0.08)
        assert zcw is not None
        self.assertGreater(zcw[0].r + zcw[0].g + zcw[0].b, 60)
        self.assertEqual(parse_feature_report(tx.sent_reports[-1]).effect, EffectMode.STATIC)
        # Resting gap stays on STATIC(0,0,0) instead of switching hardware to OFF between waves
        engine.step(now=t0 + 2.5)
        self.assertEqual(parse_feature_report(tx.sent_reports[-1]).effect, EffectMode.STATIC)

        engine.set_mode("off")
        z_off = engine.step(now=t0 + 0.20)
        self.assertEqual(z_off, (RGBColor(0, 0, 0),) * 4)
        self.assertEqual(parse_feature_report(tx.sent_reports[-1]).effect, EffectMode.OFF)

        # Smart Switch must respect explicit Turn Lights Off even if audio plays
        audio = FakeAudioMeter([0.5, 0.5])
        engine_ss = ScreenRgbEngine(
            _NoCapture(),
            DryRunTransport(),
            SamplerConfig(mode="off"),
            SyncConfig(fps=10.0, smart_switch=True),
            audio_meter=audio,
            key_reader=FakeKeyActivityReader([(False, False, False, False)]),
            app_reader=FakeForegroundAppReader("explorer.exe"),
        )
        engine_ss.step(now=engine_ss._start_time + 1.0)
        self.assertEqual(engine_ss.get_snapshot().mode, "off")

    def test_wave_speed_and_typing_color_shift_engine_and_cli(self) -> None:
        # Repeat zone-0 hits while typing: color-shift OFF holds static zone hue; ON rotates hue
        keys = FakeKeyActivityReader(
            [
                (True, False, False, False),
                (False, False, False, False),
                (True, False, False, False),
                (False, False, False, False),
                (True, False, False, False),
            ]
        )
        red = RGBColor(255, 0, 0)
        engine = ScreenRgbEngine(
            _NoCapture(),
            DryRunTransport(),
            SamplerConfig(mode="typing"),
            SyncConfig(
                fps=20.0,
                wave_speed=2.2,
                typing_color_shift=False,
                static_zones=(red, red, red, red),
            ),
            key_reader=keys,
        )
        t0 = engine._start_time
        z_steady_1 = engine.step(now=t0)
        engine.step(now=t0 + 0.1)
        z_steady_2 = engine.step(now=t0 + 0.2)
        assert z_steady_1 is not None and z_steady_2 is not None
        self.assertEqual(z_steady_1[0], z_steady_2[0])
        self.assertGreater(z_steady_1[0].r, z_steady_1[0].b)

        engine.set_typing_color_shift(True)
        engine.set_wave_speed(1.6)
        snap = engine.get_snapshot()
        self.assertTrue(snap.typing_color_shift)
        self.assertAlmostEqual(snap.wave_speed, 1.6, places=2)

        engine.step(now=t0 + 0.3)
        z_shifted = engine.step(now=t0 + 0.4)
        assert z_shifted is not None
        self.assertNotEqual(z_shifted[0], z_steady_1[0])

        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "config.json"
            save_config(AppConfig(wave_speed=1.75, typing_color_shift=True), cfg_path)
            loaded = load_config(cfg_path)
            self.assertAlmostEqual(loaded.wave_speed, 1.75, places=2)
            self.assertTrue(loaded.typing_color_shift)

        rc = main(
            [
                "--dry-run",
                "--no-config",
                "--mode",
                "click-wave",
                "--wave-speed",
                "1.5",
                "--typing-color-shift",
                "--frames",
                "2",
                "--fps",
                "1000",
            ],
            capturer=_NoCapture(),
            transport=DryRunTransport(),
            audio_meter=FakeAudioMeter([0.0]),
            key_reader=FakeKeyActivityReader([(True, False, False, False), (False, False, False, False)]),
            app_reader=FakeForegroundAppReader("explorer.exe"),
        )
        self.assertEqual(rc, 0)

    def test_keyboard_studio_layout_painting_eyedropper_gradient_and_ripples(self) -> None:
        # 1. Verify full LOQ layout integrity: >= 95 keys, all 4 zones, zero overlaps, no fake Z1..Z4 keys
        self.assertEqual({k.zone for k in _KEYBOARD_SPECS}, {0, 1, 2, 3})
        self.assertGreaterEqual(len(_KEYBOARD_SPECS), 95)
        self.assertNotIn("Z1", {k.label for k in _KEYBOARD_SPECS})
        rects = [
            (k.x, _ROW_Y_OFFSETS[k.row], k.x + k.w, _ROW_Y_OFFSETS[k.row] + k.h, k.label)
            for k in _KEYBOARD_SPECS
        ]
        for i, a in enumerate(rects):
            for b in rects[i + 1 :]:
                separated = a[2] <= b[0] + 1e-6 or b[2] <= a[0] + 1e-6 or a[3] <= b[1] + 1e-6 or b[3] <= a[1] + 1e-6
                self.assertTrue(separated, f"Keycaps overlap: {a} vs {b}")

        # 2. Gradient interpolation math across 4 zones
        grad = _interpolate_gradient(RGBColor(255, 0, 0), RGBColor(0, 0, 255))
        self.assertEqual(grad[0], RGBColor(255, 0, 0))
        self.assertEqual(grad[3], RGBColor(0, 0, 255))
        self.assertGreater(grad[1].r, grad[2].r)

        # 3. Interactive Studio workflow in real ControlPanelWindow
        engine = ScreenRgbEngine(
            _NoCapture(),
            DryRunTransport(),
            SamplerConfig(mode="click-wave"),
            SyncConfig(fps=20.0),
            key_reader=FakeKeyActivityReader([(False, False, False, False)]),
        )
        panel = ControlPanelWindow(engine, hide_on_close=False)
        try:
            panel.root.withdraw()
            panel.root.update()
            panel._layout_keyboard_canvas(1000, 360)

            # Switch to Paint Brush, verify refresh doesn't hijack it back to click-wave
            panel._set_kbd_action("paint")
            self.assertEqual(engine.get_snapshot().mode, "static")
            panel._schedule_refresh()
            self.assertEqual(panel._kbd_action_var.get(), "paint")

            # Click Key in Zone 0 & drag onto Zone 1
            paint_color = RGBColor(255, 60, 120)
            panel._set_brush_color(paint_color)
            k0 = next(n for n in panel._kbd_nodes if n.spec.zone == 0)
            k1 = next(n for n in panel._kbd_nodes if n.spec.zone == 1)
            panel._on_kbd_canvas_click((k0.x0 + k0.x1) / 2.0, (k0.y0 + k0.y1) / 2.0)
            panel._on_kbd_canvas_drag((k1.x0 + k1.x1) / 2.0, (k1.y0 + k1.y1) / 2.0)
            panel._on_kbd_canvas_release()
            zones = engine.get_snapshot().static_zones
            self.assertEqual(zones[0], paint_color)
            self.assertEqual(zones[1], paint_color)

            # Right-click key in Zone 0 turns it Off; right-click again restores Brush color
            panel._on_kbd_canvas_right_click((k0.x0 + k0.x1) / 2.0, (k0.y0 + k0.y1) / 2.0)
            self.assertEqual(engine.get_snapshot().static_zones[0], RGBColor(0, 0, 0))
            panel._on_kbd_canvas_right_click((k0.x0 + k0.x1) / 2.0, (k0.y0 + k0.y1) / 2.0)
            self.assertEqual(engine.get_snapshot().static_zones[0], paint_color)

            # Apply gradient and Flip Z1..Z4
            panel._grad_start = RGBColor(0, 255, 100)
            panel._grad_end = RGBColor(200, 40, 255)
            panel._apply_gradient()
            g_zones = engine.get_snapshot().static_zones
            self.assertEqual(g_zones[0], RGBColor(0, 255, 100))
            self.assertEqual(g_zones[3], RGBColor(200, 40, 255))
            panel._reverse_static_zones()
            self.assertEqual(engine.get_snapshot().static_zones, (g_zones[3], g_zones[2], g_zones[1], g_zones[0]))

            # Eyedropper samples zone color into Brush and switches back to paint
            panel._set_kbd_action("eyedropper")
            self.assertEqual(panel._kbd_action_var.get(), "eyedropper")
            panel._on_kbd_canvas_click((k0.x0 + k0.x1) / 2.0, (k0.y0 + k0.y1) / 2.0)
            self.assertEqual(panel._brush_color, g_zones[3])
            self.assertEqual(panel._kbd_action_var.get(), "paint")

            # Random Neon + Preset studio selection
            panel._randomize_studio_zones()
            self.assertEqual(engine.get_snapshot().mode, "static")
            panel._apply_preset("aurora")
            self.assertEqual(engine.get_snapshot().static_zones, COLOR_PRESETS["aurora"])

            # Test Wave button triggers ripple and steps animation cleanly
            before_ripples = len(panel._kbd_ripples)
            panel._test_studio_wave()
            self.assertEqual(engine.get_snapshot().mode, "click-wave")
            self.assertEqual(len(panel._kbd_ripples), before_ripples + 1)
            panel._step_studio_ripples(1.5)
            self.assertLessEqual(len(panel._kbd_ripples), before_ripples + 1)
        finally:
            panel.root.destroy()


if __name__ == "__main__":
    unittest.main()
