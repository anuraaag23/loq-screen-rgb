"""Unit tests for 4-zone screen color extraction, enhancement, and smoothing."""

from __future__ import annotations

import unittest

from loq_screen_rgb.capture import CapturedFrame
from loq_screen_rgb.color_math import (
    SamplerConfig,
    generate_ambient_drift,
    generate_animated_effect,
    generate_battery_gauge,
    generate_circadian_glow,
    generate_click_wave,
    generate_combo_typing,
    generate_cpu_load,
    generate_gaming_mode,
    generate_key_wave,
    generate_lock_status,
    generate_typewriter,
    generate_typing_heatmap,
    generate_typing_ripple,
    sample_frame_zones,
    smooth_zones,
)
from loq_screen_rgb.protocol import RGBColor, max_zone_delta


def _make_striped_frame(
    width: int,
    height: int,
    band_colors: tuple[tuple[int, int, int], ...],
) -> CapturedFrame:
    rgb = bytearray(width * height * 3)
    for y in range(height):
        for x in range(width):
            band = min(len(band_colors) - 1, (x * len(band_colors)) // width)
            r, g, b = band_colors[band]
            idx = (y * width + x) * 3
            rgb[idx] = r
            rgb[idx + 1] = g
            rgb[idx + 2] = b
    return CapturedFrame(width=width, height=height, rgb=bytes(rgb))


class TestColorMath(unittest.TestCase):
    def test_four_vertical_bands_map_to_four_zones(self) -> None:
        frame = _make_striped_frame(
            16,
            10,
            ((255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 0)),
        )
        cfg = SamplerConfig(
            mode="average",
            crop_top=0.0,
            crop_bottom=0.0,
            saturation_boost=1.0,
            gamma=1.0,
            smoothing=1.0,
        )
        zones = sample_frame_zones(frame, cfg)
        self.assertEqual(
            zones,
            (
                RGBColor(255, 0, 0),
                RGBColor(0, 255, 0),
                RGBColor(0, 0, 255),
                RGBColor(255, 255, 0),
            ),
        )

    def test_crop_excludes_letterbox_bars(self) -> None:
        width, height = 16, 10
        rgb = bytearray(width * height * 3)
        # Rows 0 and 9 are bright red letterbox/taskbar; middle rows are pure cyan
        for y in range(height):
            color = (255, 0, 0) if y in (0, 9) else (0, 220, 255)
            for x in range(width):
                idx = (y * width + x) * 3
                rgb[idx], rgb[idx + 1], rgb[idx + 2] = color

        frame = CapturedFrame(width=width, height=height, rgb=bytes(rgb))
        cfg = SamplerConfig(
            mode="average",
            crop_top=0.1,
            crop_bottom=0.1,
            saturation_boost=1.0,
            gamma=1.0,
        )
        zones = sample_frame_zones(frame, cfg)
        for zone in zones:
            self.assertEqual(zone, RGBColor(0, 220, 255))

    def test_vibrant_mode_prioritizes_saturated_accent_over_dark_grey(self) -> None:
        width, height = 16, 8
        rgb = bytearray(width * height * 3)
        for y in range(height):
            for x in range(width):
                # 75% dark grey UI, 25% bright neon magenta accent
                color = (255, 0, 180) if y < 2 else (30, 32, 36)
                idx = (y * width + x) * 3
                rgb[idx], rgb[idx + 1], rgb[idx + 2] = color

        frame = CapturedFrame(width=width, height=height, rgb=bytes(rgb))
        cfg = SamplerConfig(
            mode="vibrant",
            crop_top=0.0,
            crop_bottom=0.0,
            saturation_boost=1.2,
            gamma=1.0,
        )
        zones = sample_frame_zones(frame, cfg)
        self.assertGreater(zones[0].r, 150)
        self.assertGreater(zones[0].b, 100)
        self.assertLess(zones[0].g, 40)

    def test_dominant_mode_picks_winning_hue_bucket(self) -> None:
        width, height = 16, 10
        rgb = bytearray(width * height * 3)
        for y in range(height):
            for x in range(width):
                # 7 rows green, 3 rows orange
                color = (0, 220, 40) if y < 7 else (255, 100, 0)
                idx = (y * width + x) * 3
                rgb[idx], rgb[idx + 1], rgb[idx + 2] = color
        frame = CapturedFrame(width=width, height=height, rgb=bytes(rgb))
        cfg = SamplerConfig(
            mode="dominant",
            crop_top=0.0,
            crop_bottom=0.0,
            saturation_boost=1.0,
            gamma=1.0,
        )
        zones = sample_frame_zones(frame, cfg)
        self.assertGreater(zones[0].g, 180)
        self.assertLess(zones[0].r, 30)

    def test_smooth_zones_interpolates(self) -> None:
        prev = (RGBColor(0, 0, 0),) * 4
        target = (RGBColor(100, 200, 50),) * 4
        blended = smooth_zones(prev, target, alpha=0.5)
        self.assertEqual(blended[0], RGBColor(50, 100, 25))

    def test_ambient_mode_blends_neighbors_and_damps_white_glare(self) -> None:
        width, height = 16, 10
        rgb = bytearray(width * height * 3)
        for y in range(height):
            for x in range(width):
                band = (x * 4) // width
                if band == 0:
                    # 70% bright white glare + 30% warm amber accent
                    color = (255, 130, 20) if y < 3 else (250, 250, 250)
                elif band == 1:
                    color = (0, 200, 220)
                else:
                    color = (30, 90, 230)
                idx = (y * width + x) * 3
                rgb[idx], rgb[idx + 1], rgb[idx + 2] = color

        frame = CapturedFrame(width=width, height=height, rgb=bytes(rgb))
        avg_zones = sample_frame_zones(
            frame,
            SamplerConfig(mode="average", crop_top=0.0, crop_bottom=0.0, saturation_boost=1.0, gamma=1.0),
        )
        amb_zones = sample_frame_zones(
            frame,
            SamplerConfig(mode="ambient", crop_top=0.0, crop_bottom=0.0, saturation_boost=1.0, gamma=1.0),
        )
        # Ambient mode tones down white glare in zone 0 and bleeds softly into neighbor zone 1
        self.assertLess(amb_zones[0].b, avg_zones[0].b)
        self.assertGreater(amb_zones[0].g, 110)

    def test_generate_ambient_drift_is_smooth_and_clamped(self) -> None:
        z0 = generate_ambient_drift(0.0)
        z_near = generate_ambient_drift(0.25)
        z_later = generate_ambient_drift(9.0)
        self.assertEqual(len(z0), 4)
        for c in z0:
            self.assertTrue(0 <= c.r <= 255 and 0 <= c.g <= 255 and 0 <= c.b <= 255)
        self.assertLess(max_zone_delta(z0, z_near), 15)
        self.assertGreater(max_zone_delta(z0, z_later), 30)

    def test_movie_mode_auto_crops_black_bars_and_ignores_subtitles(self) -> None:
        width, height = 24, 16
        rgb = bytearray(width * height * 3)
        for y in range(height):
            for x in range(width):
                # 25% letterbox bars top/bottom, 16% pillarbox bars left/right
                if y < 4 or y >= 12 or x < 4 or x >= 20:
                    color = (0, 0, 0)
                elif y >= 10 and 8 <= x <= 15:
                    # Bright white subtitles in bottom-center of active cinema box
                    color = (255, 255, 255)
                else:
                    # Rich cinematic cyan-blue frame
                    color = (0, 175, 255)
                idx = (y * width + x) * 3
                rgb[idx], rgb[idx + 1], rgb[idx + 2] = color

        frame = CapturedFrame(width=width, height=height, rgb=bytes(rgb))
        zones = sample_frame_zones(
            frame,
            SamplerConfig(mode="movie", crop_top=0.0, crop_bottom=0.0, gamma=1.0),
        )
        for zone in zones:
            self.assertGreater(zone.b, 180)
            self.assertLess(zone.r, 50)

    def test_generate_cpu_load_color_progression(self) -> None:
        idle = generate_cpu_load(5.0)
        busy = generate_cpu_load(95.0)
        self.assertGreater(idle[0].g, idle[0].r)
        self.assertLess(idle[3].g, 60)
        self.assertGreater(busy[3].r, 180)
        self.assertLess(busy[3].g, 60)

    def test_typing_ripple_flashes_typed_zone_and_fades_to_off(self) -> None:
        z_hit, lvls = generate_typing_ripple((True, False, False, False), (0.0, 0.0, 0.0, 0.0), 1.0)
        self.assertGreater(max(z_hit[0].r, z_hit[0].g, z_hit[0].b), 180)
        self.assertEqual(z_hit[1], RGBColor(0, 0, 0))
        self.assertEqual(z_hit[2], RGBColor(0, 0, 0))
        self.assertEqual(z_hit[3], RGBColor(0, 0, 0))

        z_sc, _ = generate_typing_ripple(
            (False, True, False, False), (0.0, 0.0, 0.0, 0.0), 1.0, shortcut="copy"
        )
        self.assertEqual(z_sc[0], RGBColor(0, 0, 0))
        self.assertGreater(z_sc[1].b, 150)

        for i in range(10):
            z_hit, lvls = generate_typing_ripple((False, False, False, False), lvls, 1.1 + i * 0.05)
        self.assertEqual(z_hit, (RGBColor(0, 0, 0),) * 4)

    def test_combo_gaming_and_circadian_generators(self) -> None:
        z_low, _, streak = generate_combo_typing(
            (True, False, False, False), 0, (0.0, 0.0, 0.0, 0.0), 1.0
        )
        self.assertEqual(streak, 1)
        self.assertEqual(z_low[1], RGBColor(0, 0, 0))
        z_high, _, streak_hi = generate_combo_typing(
            (False, False, False, True), 25, (0.0, 0.0, 0.0, 0.0), 1.1
        )
        self.assertEqual(streak_hi, 26)
        self.assertGreater(z_high[3].r, z_high[3].b)

        g_idle, _ = generate_gaming_mode((False, False, False, False), (0.0, 0.0, 0.0, 0.0), 0.5)
        self.assertGreater(g_idle[0].b, g_idle[0].r)
        self.assertGreater(g_idle[3].r, g_idle[3].g)
        self.assertLess(g_idle[1].r + g_idle[1].g + g_idle[1].b, g_idle[0].b)

        morning = generate_circadian_glow(9.0)
        night = generate_circadian_glow(23.0)
        self.assertGreater(morning[0].b, night[0].b)
        self.assertGreater(night[0].r, night[0].b)

        tw_hit, _, sweep = generate_typewriter((True, False, False, False), (0.0, 0.0, 0.0, 0.0), 0.0)
        self.assertEqual(sweep, 0.0)
        self.assertGreater(tw_hit[0].r, 200)
        self.assertEqual(tw_hit[1], RGBColor(0, 0, 0))
        tw_enter, _, sweep_on = generate_typewriter(
            (False, False, False, True), (0.0, 0.0, 0.0, 0.0), 0.0, shortcut="enter"
        )
        self.assertEqual(sweep_on, 1.0)
        self.assertGreater(tw_enter[3].b, 150)

        hm_zones, hm_counts, _ = generate_typing_heatmap(
            (False, True, False, False), (0.0, 0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 0.0)
        )
        self.assertGreater(hm_counts[1], 0.5)
        self.assertGreater(hm_zones[1].r + hm_zones[1].g + hm_zones[1].b, 150)

        lock_zones = generate_lock_status((True, True, True, False), 0.5)
        self.assertGreater(lock_zones[0].r, 150)  # Caps Lock ON
        self.assertGreater(lock_zones[1].b, 150)  # Modifier held
        self.assertGreater(lock_zones[2].g, 150)  # Num Lock ON
        self.assertLess(lock_zones[3].r, 50)      # Scroll Lock OFF

        # Key Shockwave: crisp impact on pressed zone that shoots outward across all zones
        kw0, waves = generate_key_wave((True, False, False, False), [], 1.0, dt=0.033)
        self.assertGreater(kw0[0].r + kw0[0].g + kw0[0].b, 200)
        self.assertEqual(kw0[3], RGBColor(0, 0, 0))
        for _ in range(15):
            kw_mid, waves = generate_key_wave((False, False, False, False), waves, 1.4, dt=0.033)
        self.assertGreater(kw_mid[3].r + kw_mid[3].g + kw_mid[3].b, 60)

        # Wave on Click: OFF at rest, velvet raised-cosine rise (no shock), smooth ripple across all 4 zones
        cw_idle, _ = generate_click_wave((False, False, False, False), [], 1.0, dt=0.025)
        self.assertEqual(cw_idle, (RGBColor(0, 0, 0),) * 4)
        cw0, cwaves = generate_click_wave((True, False, False, False), [], 1.0, dt=0.025)
        self.assertEqual(cw0, (RGBColor(0, 0, 0),) * 4)
        cw_early, cwaves = generate_click_wave((False, False, False, False), cwaves, 1.025, dt=0.025)
        self.assertLess(max(cw_early[0].r, cw_early[0].g, cw_early[0].b), 40)  # gentle rise, zero shock
        for _ in range(5):
            cw_peak, cwaves = generate_click_wave((False, False, False, False), cwaves, 1.15, dt=0.025)
        self.assertGreater(cw_peak[0].r + cw_peak[0].g + cw_peak[0].b, 150)
        self.assertGreater(cw_peak[1].r + cw_peak[1].g + cw_peak[1].b, 60)
        for _ in range(28):
            cw_far, cwaves = generate_click_wave((False, False, False, False), cwaves, 1.85, dt=0.025)
        self.assertGreater(cw_far[3].r + cw_far[3].g + cw_far[3].b, 60)

    def test_battery_gauge_and_animated_effects(self) -> None:
        low_bat = generate_battery_gauge(15, False, 0.4)
        full_bat = generate_battery_gauge(95, True, 0.4)
        self.assertGreater(low_bat[0].r, low_bat[0].g)
        self.assertGreater(full_bat[3].g, full_bat[3].r)

        for name in (
            "ambient-drift",
            "rainbow",
            "fire",
            "matrix",
            "police",
            "scanner",
            "radar",
            "aurora-wave",
            "heartbeat",
            "storm",
            "zen",
            "breath-cycle",
        ):
            zones = generate_animated_effect(name, 1.25)
            self.assertEqual(len(zones), 4)
            self.assertTrue(any(c.r + c.g + c.b > 0 for c in zones))

    def test_wave_speed_scaling_and_steady_vs_shifting_hue(self) -> None:
        # Higher speed advances click-wave age and animated effect phase proportionally
        _, waves_1x = generate_click_wave((True, False, False, False), [], 1.0, dt=0.025, speed=1.0)
        _, waves_2x = generate_click_wave((True, False, False, False), [], 1.0, dt=0.025, speed=2.0)
        for _ in range(12):
            cw_1x, waves_1x = generate_click_wave((False, False, False, False), waves_1x, 1.1, dt=0.025, speed=1.0)
            cw_2x, waves_2x = generate_click_wave((False, False, False, False), waves_2x, 1.1, dt=0.025, speed=2.0)
        self.assertAlmostEqual(waves_2x[0][1], waves_1x[0][1] * 2.0, places=5)
        self.assertGreater(cw_2x[3].r + cw_2x[3].g + cw_2x[3].b, cw_1x[3].r + cw_1x[3].g + cw_1x[3].b)

        # Animated effects scale time linearly with speed
        self.assertEqual(
            generate_animated_effect("rainbow", 1.0, speed=2.0),
            generate_animated_effect("rainbow", 2.0, speed=1.0),
        )

        # Steady hue locks typing ripple color across elapsed times; shifting hue changes it
        steady_a, _ = generate_typing_ripple((True, False, False, False), (0.0,) * 4, 1.0, fixed_hue=0.0)
        steady_b, _ = generate_typing_ripple((True, False, False, False), (0.0,) * 4, 12.0, fixed_hue=0.0)
        self.assertEqual(steady_a[0], steady_b[0])
        self.assertGreater(steady_a[0].r, steady_a[0].b)

        shifted, _ = generate_typing_ripple(
            (True, False, False, False), (0.0,) * 4, 1.0, fixed_hue=None, hue_shift=0.35
        )
        self.assertNotEqual(shifted[0], steady_a[0])

        # Typewriter shifts off neutral ivory only when shift_hue is enabled
        ivory, _, _ = generate_typewriter((True, False, False, False), (0.0,) * 4, 0.0)
        tinted, _, _ = generate_typewriter((True, False, False, False), (0.0,) * 4, 0.0, shift_hue=0.0)
        self.assertEqual(ivory[0], RGBColor(255, 220, 175))
        self.assertLess(tinted[0].b, 60)


if __name__ == "__main__":
    unittest.main()
