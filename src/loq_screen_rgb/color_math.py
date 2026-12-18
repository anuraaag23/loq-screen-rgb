"""Color extraction, movie cinema auto-crop, ambient/music/CPU modes, and smoothing."""

from __future__ import annotations

import colorsys
import math
from dataclasses import dataclass
from typing import Literal

from .capture import CapturedFrame
from .protocol import ZONE_COUNT, RGBColor, ZoneColors

SamplingMode = Literal[
    "vibrant",
    "average",
    "dominant",
    "ambient",
    "movie",
    "music",
    "typing",
    "key-wave",
    "click-wave",
    "combo",
    "typewriter",
    "heatmap",
    "locks",
    "gaming",
    "cpu",
    "battery",
    "circadian",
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
    "static",
    "hw-wave",
    "hw-breath",
    "hw-smooth",
    "off",
]
SCREEN_SAMPLING_MODES: tuple[SamplingMode, ...] = (
    "vibrant",
    "dominant",
    "average",
    "ambient",
    "movie",
)
ANIMATED_EFFECT_MODES: tuple[SamplingMode, ...] = (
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
)
HARDWARE_EFFECT_MODES: tuple[SamplingMode, ...] = (
    "static",
    "hw-wave",
    "hw-breath",
    "hw-smooth",
    "off",
)
ALL_MODES: tuple[SamplingMode, ...] = (
    "vibrant",
    "dominant",
    "average",
    "ambient",
    "movie",
    "music",
    "typing",
    "key-wave",
    "click-wave",
    "combo",
    "typewriter",
    "heatmap",
    "locks",
    "gaming",
    "cpu",
    "battery",
    "circadian",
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
    "static",
    "hw-wave",
    "hw-breath",
    "hw-smooth",
    "off",
)

SMART_COMBOS: dict[str, dict[str, object]] = {
    "movie-night": {
        "label": "Movie Night",
        "mode": "movie",
        "night_mode": True,
        "battery_saver": True,
        "idle_timeout_sec": 0,
    },
    "focus-coding": {
        "label": "Focus Coding",
        "mode": "typing",
        "night_mode": False,
        "battery_saver": True,
        "idle_timeout_sec": 300,
    },
    "speed-typing": {
        "label": "Speed Typing",
        "mode": "combo",
        "night_mode": False,
        "battery_saver": False,
        "idle_timeout_sec": 0,
    },
    "fps-gaming": {
        "label": "FPS Gaming",
        "mode": "gaming",
        "night_mode": False,
        "battery_saver": False,
        "idle_timeout_sec": 0,
    },
    "party-audio": {
        "label": "Party Audio",
        "mode": "music",
        "night_mode": False,
        "battery_saver": False,
        "idle_timeout_sec": 0,
    },
    "late-night": {
        "label": "Late Night",
        "mode": "circadian",
        "night_mode": True,
        "battery_saver": True,
        "idle_timeout_sec": 120,
    },
    "zen-break": {
        "label": "Zen Break",
        "mode": "zen",
        "night_mode": True,
        "battery_saver": True,
        "idle_timeout_sec": 600,
    },
    "cyber-show": {
        "label": "Cyber Show",
        "mode": "aurora-wave",
        "night_mode": False,
        "battery_saver": False,
        "idle_timeout_sec": 0,
    },
}

SHORTCUT_FLASH_COLORS: dict[str, RGBColor] = {
    "copy": RGBColor(0, 225, 255),
    "paste": RGBColor(0, 255, 130),
    "save": RGBColor(30, 140, 255),
    "undo": RGBColor(255, 175, 0),
    "redo": RGBColor(160, 255, 40),
    "cut": RGBColor(255, 40, 190),
    "select-all": RGBColor(180, 90, 255),
    "find": RGBColor(255, 220, 40),
}

COLOR_PRESETS: dict[str, ZoneColors] = {
    "cyberpunk": (
        RGBColor(0, 220, 255),
        RGBColor(40, 120, 255),
        RGBColor(180, 50, 255),
        RGBColor(255, 0, 175),
    ),
    "sunset": (
        RGBColor(255, 65, 20),
        RGBColor(255, 130, 15),
        RGBColor(255, 70, 95),
        RGBColor(190, 25, 145),
    ),
    "ocean": (
        RGBColor(0, 235, 195),
        RGBColor(0, 175, 240),
        RGBColor(20, 95, 235),
        RGBColor(60, 45, 205),
    ),
    "emerald": (
        RGBColor(0, 255, 120),
        RGBColor(15, 220, 95),
        RGBColor(0, 180, 130),
        RGBColor(0, 130, 165),
    ),
    "crimson": (
        RGBColor(255, 15, 25),
        RGBColor(235, 35, 10),
        RGBColor(255, 85, 0),
        RGBColor(200, 10, 45),
    ),
    "ice": (
        RGBColor(205, 235, 255),
        RGBColor(165, 215, 255),
        RGBColor(165, 215, 255),
        RGBColor(205, 235, 255),
    ),
    "aurora": (
        RGBColor(0, 255, 170),
        RGBColor(0, 210, 255),
        RGBColor(125, 95, 255),
        RGBColor(210, 75, 255),
    ),
    "synthwave": (
        RGBColor(255, 20, 147),
        RGBColor(255, 110, 65),
        RGBColor(175, 40, 255),
        RGBColor(0, 225, 255),
    ),
    "forest": (
        RGBColor(34, 197, 94),
        RGBColor(16, 185, 129),
        RGBColor(132, 204, 22),
        RGBColor(20, 140, 80),
    ),
    "gold": (
        RGBColor(255, 195, 0),
        RGBColor(255, 155, 10),
        RGBColor(255, 155, 10),
        RGBColor(255, 195, 0),
    ),
    "lavender": (
        RGBColor(180, 130, 255),
        RGBColor(145, 105, 255),
        RGBColor(215, 120, 245),
        RGBColor(165, 150, 255),
    ),
    "neon-lime": (
        RGBColor(170, 255, 0),
        RGBColor(60, 255, 70),
        RGBColor(0, 240, 140),
        RGBColor(0, 200, 255),
    ),
}


@dataclass(frozen=True, slots=True)
class SamplerConfig:
    """Tuning parameters for mapping screen frames onto 4 keyboard RGB zones."""

    mode: SamplingMode = "vibrant"
    crop_top: float = 0.08
    crop_bottom: float = 0.08
    saturation_boost: float = 1.35
    gamma: float = 0.85
    min_brightness: float = 0.0
    black_threshold: int = 12
    smoothing: float = 0.35
    white_balance: tuple[float, float, float] = (1.0, 1.0, 1.0)

    def __post_init__(self) -> None:
        if not 0.0 <= self.crop_top < 0.5:
            raise ValueError("crop_top must be in [0.0, 0.5)")
        if not 0.0 <= self.crop_bottom < 0.5:
            raise ValueError("crop_bottom must be in [0.0, 0.5)")
        if self.crop_top + self.crop_bottom >= 0.95:
            raise ValueError("crop_top + crop_bottom must be < 0.95")
        if not 0.0 < self.smoothing <= 1.0:
            raise ValueError("smoothing must be in (0.0, 1.0]")
        if self.gamma <= 0.0:
            raise ValueError("gamma must be > 0")


def _detect_active_cinema_bounds(
    frame: CapturedFrame,
    black_threshold: int,
) -> tuple[int, int, int, int]:
    """Auto-detect active video box inside 21:9 letterbox / 4:3 pillarbox black bars."""
    w, h = frame.width, frame.height
    rgb = frame.rgb
    stride = w * 3
    bar_thresh = max(black_threshold, 16)
    max_y_trim = int(h * 0.35)
    max_x_trim = int(w * 0.30)

    def _row_has_content(y: int) -> bool:
        row_off = y * stride
        for x in range(w):
            i = row_off + x * 3
            if max(rgb[i], rgb[i + 1], rgb[i + 2]) >= bar_thresh:
                return True
        return False

    def _col_has_content(x: int, y0: int, y1: int) -> bool:
        for y in range(y0, y1):
            i = y * stride + x * 3
            if max(rgb[i], rgb[i + 1], rgb[i + 2]) >= bar_thresh:
                return True
        return False

    y0 = 0
    while y0 < max_y_trim and not _row_has_content(y0):
        y0 += 1

    y1 = h
    while y1 > h - max_y_trim and y1 > y0 + 2 and not _row_has_content(y1 - 1):
        y1 -= 1

    x0 = 0
    while x0 < max_x_trim and not _col_has_content(x0, y0, y1):
        x0 += 1

    x1 = w
    while x1 > w - max_x_trim and x1 > x0 + 4 and not _col_has_content(x1 - 1, y0, y1):
        x1 -= 1

    return x0, x1, y0, y1


def _extract_zone_pixels(
    frame: CapturedFrame,
    zone_index: int,
    *,
    crop_top: float,
    crop_bottom: float,
    bounds: tuple[int, int, int, int] | None = None,
    mask_subtitles: bool = False,
) -> list[tuple[int, int, int]]:
    if bounds is not None:
        bx0, bx1, y_start, y_end = bounds
    else:
        bx0, bx1 = 0, frame.width
        y_start = int(frame.height * crop_top)
        y_end = max(y_start + 1, int(frame.height * (1.0 - crop_bottom)))

    active_w = max(4, bx1 - bx0)
    active_h = max(1, y_end - y_start)
    x_start = bx0 + (zone_index * active_w) // ZONE_COUNT
    x_end = max(x_start + 1, bx0 + ((zone_index + 1) * active_w) // ZONE_COUNT)

    sub_y = y_start + int(active_h * 0.76)
    sub_x0 = bx0 + int(active_w * 0.25)
    sub_x1 = bx0 + int(active_w * 0.75)

    rgb = frame.rgb
    stride = frame.width * 3
    pixels: list[tuple[int, int, int]] = []
    fallback_pixels: list[tuple[int, int, int]] = []
    for y in range(y_start, y_end):
        row_offset = y * stride
        for x in range(x_start, x_end):
            idx = row_offset + x * 3
            px = (rgb[idx], rgb[idx + 1], rgb[idx + 2])
            fallback_pixels.append(px)
            if mask_subtitles and y >= sub_y and sub_x0 <= x <= sub_x1:
                continue
            pixels.append(px)
    return pixels if pixels else fallback_pixels


def _weighted_mean(
    pixels: list[tuple[int, int, int]],
    weights: list[float],
) -> RGBColor:
    total_w = sum(weights)
    if total_w <= 0.0:
        n = max(1, len(pixels))
        return RGBColor(
            r=round(sum(p[0] for p in pixels) / n),
            g=round(sum(p[1] for p in pixels) / n),
            b=round(sum(p[2] for p in pixels) / n),
        )
    r = sum(p[0] * w for p, w in zip(pixels, weights, strict=True)) / total_w
    g = sum(p[1] * w for p, w in zip(pixels, weights, strict=True)) / total_w
    b = sum(p[2] * w for p, w in zip(pixels, weights, strict=True)) / total_w
    return RGBColor(round(r), round(g), round(b)).clamped()


def _sample_zone_raw(
    pixels: list[tuple[int, int, int]],
    mode: SamplingMode,
    black_threshold: int,
) -> RGBColor:
    if not pixels:
        return RGBColor(0, 0, 0)

    if mode == "average":
        n = len(pixels)
        return RGBColor(
            r=round(sum(p[0] for p in pixels) / n),
            g=round(sum(p[1] for p in pixels) / n),
            b=round(sum(p[2] for p in pixels) / n),
        ).clamped()

    non_black = [p for p in pixels if max(p) >= black_threshold]
    active = non_black if non_black else pixels

    if mode == "vibrant":
        weights: list[float] = []
        for r, g, b in active:
            _, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
            weights.append((0.15 + (s**1.5) * 3.0) * (0.25 + v))
        return _weighted_mean(active, weights)

    if mode in ("ambient", "movie"):
        weights = []
        for r, g, b in active:
            _, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
            glare_damp = 0.25 if (s < 0.10 and v > 0.80) else 1.0
            sat_exp = 1.4 if mode == "movie" else 1.1
            weights.append((0.22 + (s**sat_exp) * 2.6) * (0.30 + 0.70 * v) * glare_damp)
        return _weighted_mean(active, weights)

    # mode == "dominant": score 12 hue buckets + 1 neutral bucket
    buckets: dict[int, list[tuple[int, int, int, float]]] = {}
    for r, g, b in active:
        h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
        bucket_id = -1 if s < 0.18 else int(h * 12.0) % 12
        weight = 0.2 + s * (0.4 + v)
        buckets.setdefault(bucket_id, []).append((r, g, b, weight))

    best_items = max(buckets.values(), key=lambda items: sum(item[3] for item in items))
    return _weighted_mean(
        [(item[0], item[1], item[2]) for item in best_items],
        [item[3] for item in best_items],
    )


def enhance_color(color: RGBColor, config: SamplerConfig) -> RGBColor:
    """Apply saturation boost, gamma lift, brightness floor, and white balance."""
    h, s, v = colorsys.rgb_to_hsv(color.r / 255.0, color.g / 255.0, color.b / 255.0)
    if config.mode == "ambient":
        sat_mult = min(1.15, config.saturation_boost * 0.85)
        gamma = max(1.0, config.gamma)
    elif config.mode == "movie":
        sat_mult = max(config.saturation_boost, 1.25)
        gamma = min(config.gamma, 0.90)
    else:
        sat_mult = config.saturation_boost
        gamma = config.gamma

    s = min(1.0, s * sat_mult)
    if v > 0.0:
        v = min(1.0, max(config.min_brightness, v**gamma))
    else:
        v = config.min_brightness

    rf, gf, bf = colorsys.hsv_to_rgb(h, s, v)
    wr, wg, wb = config.white_balance
    return RGBColor(
        r=round(rf * 255.0 * wr),
        g=round(gf * 255.0 * wg),
        b=round(bf * 255.0 * wb),
    ).clamped()


def _blend_spatial_neighbors(zones: ZoneColors, self_weight: float = 0.65) -> ZoneColors:
    """Softly bleed neighboring zones together so ambient lighting forms a continuous halo."""
    neighbor_weight = 1.0 - self_weight
    out: list[RGBColor] = []
    for idx, curr in enumerate(zones):
        neighbors = [zones[j] for j in (idx - 1, idx + 1) if 0 <= j < ZONE_COUNT]
        nr = sum(n.r for n in neighbors) / len(neighbors)
        ng = sum(n.g for n in neighbors) / len(neighbors)
        nb = sum(n.b for n in neighbors) / len(neighbors)
        out.append(
            RGBColor(
                r=round(curr.r * self_weight + nr * neighbor_weight),
                g=round(curr.g * self_weight + ng * neighbor_weight),
                b=round(curr.b * self_weight + nb * neighbor_weight),
            ).clamped()
        )
    return (out[0], out[1], out[2], out[3])


def apply_white_balance(zones: ZoneColors, balance: tuple[float, float, float]) -> ZoneColors:
    """Apply RGB channel multipliers (used for Night Comfort warm tint)."""
    wr, wg, wb = balance
    if (wr, wg, wb) == (1.0, 1.0, 1.0):
        return zones
    out = tuple(
        RGBColor(round(c.r * wr), round(c.g * wg), round(c.b * wb)).clamped() for c in zones
    )
    return (out[0], out[1], out[2], out[3])


def sample_frame_zones(frame: CapturedFrame, config: SamplerConfig) -> ZoneColors:
    """Extract and enhance 4 horizontal zone colors from a captured frame."""
    expected_len = frame.width * frame.height * 3
    if len(frame.rgb) < expected_len:
        raise ValueError(f"Frame buffer too small: expected {expected_len}, got {len(frame.rgb)}")

    bounds = (
        _detect_active_cinema_bounds(frame, config.black_threshold)
        if config.mode == "movie"
        else None
    )

    sampled: list[RGBColor] = []
    for zone_idx in range(ZONE_COUNT):
        pixels = _extract_zone_pixels(
            frame,
            zone_idx,
            crop_top=config.crop_top,
            crop_bottom=config.crop_bottom,
            bounds=bounds,
            mask_subtitles=(config.mode == "movie"),
        )
        raw = _sample_zone_raw(pixels, config.mode, config.black_threshold)
        sampled.append(enhance_color(raw, config))

    result: ZoneColors = (sampled[0], sampled[1], sampled[2], sampled[3])
    if config.mode == "ambient":
        return _blend_spatial_neighbors(result, self_weight=0.65)
    if config.mode == "movie":
        return _blend_spatial_neighbors(result, self_weight=0.80)
    return result


def generate_ambient_drift(elapsed_seconds: float) -> ZoneColors:
    """Generate a calm, continuously flowing 4-zone aurora gradient without screen capture."""
    t = max(0.0, float(elapsed_seconds))
    phase = t * (2.0 * math.pi / 24.0)
    zones: list[RGBColor] = []
    for z in range(ZONE_COUNT):
        hue = (t / 28.0 + z * 0.11) % 1.0
        sat = 0.78 + 0.12 * math.sin(phase + z * 0.8)
        val = 0.70 + 0.24 * math.sin(phase * 1.3 + z * 0.7)
        rf, gf, bf = colorsys.hsv_to_rgb(hue, max(0.0, min(1.0, sat)), max(0.0, min(1.0, val)))
        zones.append(RGBColor(round(rf * 255.0), round(gf * 255.0), round(bf * 255.0)).clamped())
    return (zones[0], zones[1], zones[2], zones[3])


def _led_gamma(val: float, gamma: float = 1.9) -> float:
    """Map linear 0..1 brightness to perceptually smooth LED PWM intensity."""
    v = max(0.0, min(1.0, float(val)))
    return v**gamma


def generate_typing_ripple(
    hits: tuple[bool, bool, bool, bool],
    previous_levels: tuple[float, float, float, float],
    elapsed_seconds: float,
    *,
    shortcut: str | None = None,
    fixed_hue: float | None = None,
    hue_shift: float = 0.0,
) -> tuple[ZoneColors, tuple[float, float, float, float]]:
    """Flash strictly the pressed key's zone (no neighbor flood) and fade cleanly to off."""
    levels = [lvl * 0.56 for lvl in previous_levels]
    for z in range(ZONE_COUNT):
        if hits[z]:
            levels[z] = 1.0

    levels = [0.0 if lvl < 0.06 else min(1.0, lvl) for lvl in levels]
    shortcut_color = SHORTCUT_FLASH_COLORS.get(shortcut) if shortcut else None
    base_hue = ((elapsed_seconds / 22.0) + hue_shift) % 1.0 if fixed_hue is None else fixed_hue % 1.0
    zones: list[RGBColor] = []
    for z in range(ZONE_COUNT):
        lvl = levels[z]
        if lvl <= 0.0:
            zones.append(RGBColor(0, 0, 0))
            continue
        if shortcut_color is not None and hits[z]:
            zones.append(shortcut_color)
            continue
        hue = (base_hue + (0.55 - 0.12 * z if fixed_hue is None else 0.0)) % 1.0
        rf, gf, bf = colorsys.hsv_to_rgb(hue, 0.88, _led_gamma(lvl, 1.7))
        zones.append(RGBColor(round(rf * 255.0), round(gf * 255.0), round(bf * 255.0)).clamped())
    return (zones[0], zones[1], zones[2], zones[3]), (levels[0], levels[1], levels[2], levels[3])


def generate_key_wave(
    hits: tuple[bool, bool, bool, bool],
    waves: list[tuple[int, float]],
    elapsed_seconds: float,
    *,
    dt: float = 0.033,
    speed: float = 1.0,
    fixed_hue: float | None = None,
    hue_shift: float = 0.0,
) -> tuple[ZoneColors, list[tuple[int, float]]]:
    """Kinetic shockwave: sharp neon impact on pressed zone shooting outward across all zones."""
    spd = max(0.35, min(3.0, float(speed)))
    step_dt = max(0.005, min(0.12, float(dt))) * spd
    duration = 0.78
    next_waves: list[tuple[int, float]] = [
        (origin, age + step_dt) for origin, age in waves if age + step_dt <= duration
    ]
    for z in range(ZONE_COUNT):
        if hits[z]:
            next_waves.append((z, 0.0))
    if len(next_waves) > 6:
        next_waves = next_waves[-6:]

    if not next_waves:
        off = RGBColor(0, 0, 0)
        return (off, off, off, off), next_waves

    base_hue = ((elapsed_seconds / 18.0) + hue_shift) % 1.0 if fixed_hue is None else fixed_hue % 1.0
    zones: list[RGBColor] = []
    for z in range(ZONE_COUNT):
        best_val = 0.0
        best_hue = base_hue
        for origin, age in next_waves:
            front = age * 6.0
            dist = abs(z - origin)
            fade = max(0.0, 1.0 - (age / duration) ** 1.4)
            val = math.exp(-((dist - front) ** 2) / 0.48) * fade
            if val > best_val:
                best_val = val
                best_hue = (
                    (base_hue + 0.52 + dist * 0.14) % 1.0
                    if fixed_hue is None
                    else (base_hue + dist * 0.03) % 1.0
                )
        pwm = _led_gamma(best_val, 1.75)
        if pwm < 0.015:
            zones.append(RGBColor(0, 0, 0))
        else:
            sat = max(0.30, 0.94 - best_val * 0.28)
            rf, gf, bf = colorsys.hsv_to_rgb(best_hue, sat, pwm)
            zones.append(RGBColor(round(rf * 255.0), round(gf * 255.0), round(bf * 255.0)).clamped())
    return (zones[0], zones[1], zones[2], zones[3]), next_waves


def generate_click_wave(
    hits: tuple[bool, bool, bool, bool],
    waves: list[tuple[int, float]],
    elapsed_seconds: float,
    *,
    dt: float = 0.025,
    speed: float = 1.0,
    fixed_hue: float | None = None,
    hue_shift: float = 0.0,
) -> tuple[ZoneColors, list[tuple[int, float]]]:
    """Velvet-smooth Chroma Ripple: raised-cosine soft attack + wide liquid wave across all 4 zones."""
    spd = max(0.35, min(3.0, float(speed)))
    step_dt = max(0.005, min(0.10, float(dt))) * spd
    duration = 1.45
    next_waves: list[tuple[int, float]] = [
        (origin, age + step_dt) for origin, age in waves if age + step_dt <= duration
    ]
    for z in range(ZONE_COUNT):
        if hits[z]:
            next_waves.append((z, 0.0))
    if len(next_waves) > 6:
        next_waves = next_waves[-6:]

    if not next_waves:
        off = RGBColor(0, 0, 0)
        return (off, off, off, off), next_waves

    base_hue = ((elapsed_seconds / 14.0) + hue_shift) % 1.0 if fixed_hue is None else fixed_hue % 1.0
    zones: list[RGBColor] = []
    for z in range(ZONE_COUNT):
        total_energy = 0.0
        weighted_hue = 0.0
        for origin, age in next_waves:
            # 150ms raised-cosine rise -> zero harsh shock on press/click
            u = min(1.0, age / 0.15)
            attack = 0.5 * (1.0 - math.cos(math.pi * u))
            if age <= 0.78:
                fade = 1.0
            else:
                tail = min(1.0, (age - 0.78) / (duration - 0.78))
                fade = 0.5 * (1.0 + math.cos(math.pi * tail))
            front = age * 3.1
            dist = abs(z - origin)
            # Wide liquid envelope so all neighboring zones flow together seamlessly
            sigma = 1.25 + age * 0.55
            energy = math.exp(-((dist - front) ** 2) / sigma) * attack * fade
            if energy > 0.004:
                hue_i = (
                    (base_hue + 0.50 + dist * 0.15 - age * 0.16) % 1.0
                    if fixed_hue is None
                    else (base_hue + dist * 0.03) % 1.0
                )
                weighted_hue += hue_i * energy
                total_energy += energy

        val = min(1.0, total_energy)
        pwm = _led_gamma(val, 1.55)
        if pwm < 0.01:
            zones.append(RGBColor(0, 0, 0))
        else:
            hue = (weighted_hue / max(1e-6, total_energy)) % 1.0
            rf, gf, bf = colorsys.hsv_to_rgb(hue, 0.88, pwm)
            zones.append(RGBColor(round(rf * 255.0), round(gf * 255.0), round(bf * 255.0)).clamped())
    return (zones[0], zones[1], zones[2], zones[3]), next_waves


def generate_combo_typing(
    hits: tuple[bool, bool, bool, bool],
    combo_count: int,
    previous_levels: tuple[float, float, float, float],
    elapsed_seconds: float,
    *,
    shortcut: str | None = None,
) -> tuple[ZoneColors, tuple[float, float, float, float], int]:
    """Typing streak / WPM heat mode: shifts cyan -> violet -> gold -> crimson as combos build."""
    any_hit = any(hits)
    new_combo = combo_count + sum(1 for h in hits if h) if any_hit else combo_count
    levels = [lvl * 0.62 for lvl in previous_levels]
    for z in range(ZONE_COUNT):
        if hits[z]:
            levels[z] = 1.0
    levels = [0.0 if lvl < 0.06 else min(1.0, lvl) for lvl in levels]

    if not any(lvl > 0.0 for lvl in levels):
        new_combo = 0

    # Heat ramps 0.0 -> 1.0 over 25 consecutive keystrokes (cyan 0.52 -> crimson 0.0)
    heat = min(1.0, new_combo / 25.0)
    hue = max(0.0, 0.52 * (1.0 - heat))
    shortcut_color = SHORTCUT_FLASH_COLORS.get(shortcut) if shortcut else None
    zones: list[RGBColor] = []
    for z in range(ZONE_COUNT):
        lvl = levels[z]
        if lvl <= 0.0:
            zones.append(RGBColor(0, 0, 0))
            continue
        if shortcut_color is not None and hits[z]:
            zones.append(shortcut_color)
            continue
        z_hue = (hue + 0.04 * z) % 1.0
        rf, gf, bf = colorsys.hsv_to_rgb(z_hue, 0.94, lvl)
        zones.append(RGBColor(round(rf * 255.0), round(gf * 255.0), round(bf * 255.0)).clamped())
    return (zones[0], zones[1], zones[2], zones[3]), (levels[0], levels[1], levels[2], levels[3]), new_combo


def generate_gaming_mode(
    hits: tuple[bool, bool, bool, bool],
    previous_levels: tuple[float, float, float, float],
    elapsed_seconds: float,
) -> tuple[ZoneColors, tuple[float, float, float, float]]:
    """Tactical FPS/Gaming layout: bright WASD (Z1) & Arrows (Z4), center dimmed, action flash."""
    levels = [lvl * 0.65 for lvl in previous_levels]
    for z in range(ZONE_COUNT):
        if hits[z]:
            levels[z] = 1.0
    levels = [0.0 if lvl < 0.05 else min(1.0, lvl) for lvl in levels]

    pulse = 0.85 + 0.15 * math.sin(elapsed_seconds * 2.5)
    base = (
        RGBColor(round(0), round(210 * pulse), round(255 * pulse)),  # Z1 WASD cyan
        RGBColor(12, 20, 34),  # Z2 stealth
        RGBColor(12, 20, 34),  # Z3 stealth
        RGBColor(round(255 * pulse), round(45 * pulse), round(110 * pulse)),  # Z4 Arrows/Numpad
    )
    zones: list[RGBColor] = []
    for z in range(ZONE_COUNT):
        hit_boost = levels[z]
        if hit_boost > 0.0:
            r = round(base[z].r * (1.0 - hit_boost) + 255 * hit_boost)
            g = round(base[z].g * (1.0 - hit_boost) + 190 * hit_boost)
            b = round(base[z].b * (1.0 - hit_boost) + 40 * hit_boost)
            zones.append(RGBColor(r, g, b).clamped())
        else:
            zones.append(base[z])
    return (zones[0], zones[1], zones[2], zones[3]), (levels[0], levels[1], levels[2], levels[3])


def generate_typewriter(
    hits: tuple[bool, bool, bool, bool],
    previous_levels: tuple[float, float, float, float],
    carriage_sweep: float,
    *,
    shortcut: str | None = None,
    shift_hue: float | None = None,
) -> tuple[ZoneColors, tuple[float, float, float, float], float]:
    """Mechanical typewriter: crisp ivory (or shifting rainbow) flash, Enter sweep, Backspace red."""
    levels = [lvl * 0.48 for lvl in previous_levels]
    for z in range(ZONE_COUNT):
        if hits[z]:
            levels[z] = 1.0
    levels = [0.0 if lvl < 0.08 else min(1.0, lvl) for lvl in levels]

    new_sweep = 1.0 if shortcut == "enter" else max(0.0, carriage_sweep - 0.22)
    zones: list[RGBColor] = []
    for z in range(ZONE_COUNT):
        if new_sweep > 0.0:
            # Carriage sweep travels right-to-left (Z3 -> Z0)
            wave_pos = new_sweep * 3.5
            dist = abs(z - wave_pos)
            sweep_lvl = max(0.0, 1.0 - dist * 0.65) * min(1.0, new_sweep * 1.4)
        else:
            sweep_lvl = 0.0

        lvl = levels[z]
        if sweep_lvl > 0.15:
            zones.append(
                RGBColor(
                    round(0 * sweep_lvl + 255 * lvl * 0.2),
                    round(225 * sweep_lvl),
                    round(255 * sweep_lvl),
                ).clamped()
            )
        elif shortcut == "backspace" and hits[z]:
            zones.append(RGBColor(255, 35, 35))
        elif lvl > 0.0:
            if shift_hue is not None:
                rf, gf, bf = colorsys.hsv_to_rgb((shift_hue + 0.06 * z) % 1.0, 0.85, _led_gamma(lvl, 1.6))
                zones.append(RGBColor(round(rf * 255.0), round(gf * 255.0), round(bf * 255.0)).clamped())
            else:
                zones.append(RGBColor(round(255 * lvl), round(220 * lvl), round(175 * lvl)).clamped())
        else:
            zones.append(RGBColor(0, 0, 0))
    return (zones[0], zones[1], zones[2], zones[3]), (levels[0], levels[1], levels[2], levels[3]), new_sweep


def generate_typing_heatmap(
    hits: tuple[bool, bool, bool, bool],
    counts: tuple[float, float, float, float],
    previous_levels: tuple[float, float, float, float],
) -> tuple[ZoneColors, tuple[float, float, float, float], tuple[float, float, float, float]]:
    """4-zone typing heatmap: cool blue -> emerald -> gold -> hot crimson on busiest zones."""
    new_counts = [
        c * 0.995 + (1.0 if hits[z] else 0.0) for z, c in enumerate(counts)
    ]
    peak = max(1.0, max(new_counts))
    levels = [lvl * 0.55 for lvl in previous_levels]
    for z in range(ZONE_COUNT):
        if hits[z]:
            levels[z] = 1.0
    levels = [0.0 if lvl < 0.08 else min(1.0, lvl) for lvl in levels]

    zones: list[RGBColor] = []
    for z in range(ZONE_COUNT):
        heat = min(1.0, new_counts[z] / peak) if new_counts[z] > 0.05 else 0.0
        if heat <= 0.0 and levels[z] <= 0.0:
            zones.append(RGBColor(4, 8, 22))
            continue
        hue = max(0.0, 0.62 * (1.0 - heat))
        val = max(0.18 + 0.72 * heat, levels[z])
        rf, gf, bf = colorsys.hsv_to_rgb(hue, 0.92 - 0.35 * levels[z], min(1.0, val))
        zones.append(RGBColor(round(rf * 255.0), round(gf * 255.0), round(bf * 255.0)).clamped())
    return (
        (zones[0], zones[1], zones[2], zones[3]),
        (new_counts[0], new_counts[1], new_counts[2], new_counts[3]),
        (levels[0], levels[1], levels[2], levels[3]),
    )


def generate_lock_status(
    lock_states: tuple[bool, bool, bool, bool],
    elapsed_seconds: float,
) -> ZoneColors:
    """Hardware-style LED indicators: Z1=Caps, Z2=Ctrl/Shift/Alt, Z3=NumLock, Z4=ScrollLock."""
    caps, mod_held, num_lock, scroll_lock = lock_states
    pulse = 0.8 + 0.2 * math.sin(elapsed_seconds * 4.0)
    z1 = RGBColor(round(255 * pulse), round(65 * pulse), 0) if caps else RGBColor(14, 20, 32)
    z2 = RGBColor(0, 225, 255) if mod_held else RGBColor(14, 20, 32)
    z3 = RGBColor(0, 230, 120) if num_lock else RGBColor(14, 20, 32)
    z4 = RGBColor(210, 60, 255) if scroll_lock else RGBColor(14, 20, 32)
    return (z1, z2, z3, z4)


def generate_circadian_glow(hour_float: float) -> ZoneColors:
    """Shift keyboard warmth & brightness smoothly by local time of day (0.0..24.0)."""
    h = float(hour_float) % 24.0
    if 6.0 <= h < 11.0:
        # Morning crisp sky
        base = (RGBColor(90, 210, 255), RGBColor(120, 225, 255), RGBColor(140, 230, 255), RGBColor(100, 215, 255))
    elif 11.0 <= h < 17.0:
        # Daylight clean ice-cyan
        base = (RGBColor(180, 230, 255), RGBColor(200, 240, 255), RGBColor(200, 240, 255), RGBColor(180, 230, 255))
    elif 17.0 <= h < 21.0:
        # Sunset warm amber
        base = (RGBColor(255, 115, 35), RGBColor(255, 145, 50), RGBColor(255, 130, 45), RGBColor(240, 95, 30))
    else:
        # Night cozy candle/ember
        base = (RGBColor(160, 55, 10), RGBColor(175, 65, 12), RGBColor(175, 65, 12), RGBColor(160, 55, 10))
    return base


def generate_battery_gauge(
    battery_percent: int | None,
    on_ac: bool,
    elapsed_seconds: float,
) -> ZoneColors:
    """Render a 4-zone battery level meter (with gentle charging pulse on AC)."""
    pct = 100 if battery_percent is None else max(0, min(100, int(battery_percent)))
    if pct <= 20:
        base_hue = 0.0  # Red warning
    elif pct <= 50:
        base_hue = 0.09  # Amber
    else:
        base_hue = 0.36  # Emerald green

    pulse = 0.5 + 0.5 * math.sin(elapsed_seconds * 4.0)
    zones: list[RGBColor] = []
    for z in range(ZONE_COUNT):
        fill = max(0.0, min(1.0, (pct / 100.0) * ZONE_COUNT - z))
        if pct < 15 and not on_ac and z == 0:
            val = 0.20 + 0.80 * pulse
        elif on_ac and pct < 99 and 0.0 < fill < 1.0:
            val = 0.35 + 0.65 * pulse
        elif on_ac and pct >= 99:
            val = 0.85
        else:
            val = 0.08 + 0.92 * fill
        hue = (base_hue + 0.05 * z) % 1.0 if base_hue > 0.2 else base_hue
        rf, gf, bf = colorsys.hsv_to_rgb(hue, 0.92, min(1.0, val))
        zones.append(RGBColor(round(rf * 255.0), round(gf * 255.0), round(bf * 255.0)).clamped())
    return (zones[0], zones[1], zones[2], zones[3])


def generate_animated_effect(
    effect_name: str, elapsed_seconds: float, *, speed: float = 1.0
) -> ZoneColors:
    """Generate software 4-zone animations scaled by ``speed`` (0.35x..3.0x)."""
    t = max(0.0, float(elapsed_seconds)) * max(0.35, min(3.0, float(speed)))
    if effect_name == "ambient-drift":
        return generate_ambient_drift(t)

    zones: list[RGBColor] = []
    if effect_name == "rainbow":
        for z in range(ZONE_COUNT):
            hue = (t / 4.5 + z * 0.22) % 1.0
            rf, gf, bf = colorsys.hsv_to_rgb(hue, 0.95, 1.0)
            zones.append(RGBColor(round(rf * 255.0), round(gf * 255.0), round(bf * 255.0)).clamped())
        return (zones[0], zones[1], zones[2], zones[3])

    if effect_name == "fire":
        for z in range(ZONE_COUNT):
            f1 = math.sin(t * 7.3 + z * 2.4)
            f2 = math.cos(t * 11.1 - z * 1.7)
            flicker = max(0.0, min(1.0, 0.5 + 0.30 * f1 + 0.20 * f2))
            hue = 0.015 + 0.065 * flicker
            val = _led_gamma(0.38 + 0.62 * flicker, 1.65)
            rf, gf, bf = colorsys.hsv_to_rgb(hue, 0.98, val)
            zones.append(RGBColor(round(rf * 255.0), round(gf * 255.0), round(bf * 255.0)).clamped())
        return (zones[0], zones[1], zones[2], zones[3])

    if effect_name == "matrix":
        for z in range(ZONE_COUNT):
            drop = 0.5 + 0.5 * math.sin(t * 3.8 - z * 1.35)
            val = _led_gamma(0.10 + 0.90 * (drop**2.2), 1.65)
            sat = max(0.45, 0.96 - 0.38 * (drop**4))
            rf, gf, bf = colorsys.hsv_to_rgb(0.37, sat, val)
            zones.append(RGBColor(round(rf * 255.0), round(gf * 255.0), round(bf * 255.0)).clamped())
        return (zones[0], zones[1], zones[2], zones[3])

    if effect_name == "police":
        phase = int(t * 6.0) % 4
        red = RGBColor(255, 10, 10)
        blue = RGBColor(10, 60, 255)
        dim = RGBColor(10, 10, 20)
        if phase in (0, 1):
            return (red, red, dim, blue) if phase == 0 else (red, dim, blue, blue)
        return (blue, dim, red, red) if phase == 2 else (dim, blue, red, dim)

    if effect_name == "scanner":
        # Knight Rider / KITT smooth Gaussian sweeping bar bouncing 0 -> 3 -> 0
        pos = 1.5 + 1.5 * math.sin(t * 3.2)
        for z in range(ZONE_COUNT):
            dist = abs(z - pos)
            val = _led_gamma(0.06 + 0.94 * math.exp(-(dist * dist) / 0.55), 1.8)
            zones.append(RGBColor(round(255 * val), round(18 * val), round(22 * val)).clamped())
        return (zones[0], zones[1], zones[2], zones[3])

    if effect_name == "radar":
        # Sonar sweep left -> right with exponential emerald/cyan phosphor afterglow
        pos = (t * 2.2) % 4.6
        for z in range(ZONE_COUNT):
            delta = pos - z
            raw = math.exp(-delta * 1.15) if 0.0 <= delta < 2.6 else 0.0
            val = _led_gamma(0.05 + 0.95 * raw, 1.75)
            zones.append(RGBColor(round(10 * val), round(255 * val), round(175 * val)).clamped())
        return (zones[0], zones[1], zones[2], zones[3])

    if effect_name == "aurora-wave":
        # Flowing Northern Lights: emerald, teal, and violet ribbons
        for z in range(ZONE_COUNT):
            wave = 0.5 + 0.5 * math.sin(t * 1.4 + z * 0.9)
            hue = 0.38 + 0.32 * wave
            val = _led_gamma(0.45 + 0.55 * (0.5 + 0.5 * math.cos(t * 0.9 - z * 0.7)), 1.65)
            rf, gf, bf = colorsys.hsv_to_rgb(hue, 0.88, val)
            zones.append(RGBColor(round(rf * 255.0), round(gf * 255.0), round(bf * 255.0)).clamped())
        return (zones[0], zones[1], zones[2], zones[3])

    if effect_name == "heartbeat":
        # Realistic double-thump lub-dub cardiac pulse every 1.4s
        phase = t % 1.4
        lub = math.exp(-((phase - 0.14) ** 2) / 0.004)
        dub = 0.72 * math.exp(-((phase - 0.34) ** 2) / 0.005)
        val = _led_gamma(max(0.06, min(1.0, lub + dub)), 1.75)
        return tuple(
            RGBColor(round(255 * val), round(16 * val), round(48 * val)).clamped()
            for _ in range(ZONE_COUNT)
        )  # type: ignore[return-value]

    if effect_name == "storm":
        # Dark midnight sky with periodic lightning bolts
        cycle = t % 3.7
        sky = RGBColor(8, 18, 48)
        if 0.0 <= cycle < 0.14 or 0.24 <= cycle < 0.34:
            bolt_z = int(t * 7.0) % ZONE_COUNT
            return tuple(
                RGBColor(235, 245, 255) if z == bolt_z else RGBColor(65, 95, 155)
                for z in range(ZONE_COUNT)
            )  # type: ignore[return-value]
        return (sky, sky, sky, sky)

    if effect_name == "zen":
        # 12-second smoothstep guided breathing cycle: 4s inhale, 4s hold, 4s exhale
        phase = t % 12.0
        if phase < 4.0:
            u = phase / 4.0
            lvl = u * u * (3.0 - 2.0 * u)
        elif phase < 8.0:
            lvl = 1.0
        else:
            u = max(0.0, 1.0 - (phase - 8.0) / 4.0)
            lvl = u * u * (3.0 - 2.0 * u)
        val = _led_gamma(0.08 + 0.92 * lvl, 1.85)
        for z in range(ZONE_COUNT):
            rf, gf, bf = colorsys.hsv_to_rgb(0.46 + 0.03 * z, 0.74, val)
            zones.append(RGBColor(round(rf * 255.0), round(gf * 255.0), round(bf * 255.0)).clamped())
        return (zones[0], zones[1], zones[2], zones[3])

    if effect_name == "breath-cycle":
        # Smooth 6s breathing cycle that shifts to a new hue on every breath
        cycle_idx = int(t / 6.0)
        lvl = 0.5 - 0.5 * math.cos((t % 6.0) * (2.0 * math.pi / 6.0))
        hue = (cycle_idx * 0.17) % 1.0
        val = _led_gamma(0.05 + 0.95 * lvl, 1.85)
        for z in range(ZONE_COUNT):
            rf, gf, bf = colorsys.hsv_to_rgb((hue + 0.04 * z) % 1.0, 0.90, val)
            zones.append(RGBColor(round(rf * 255.0), round(gf * 255.0), round(bf * 255.0)).clamped())
        return (zones[0], zones[1], zones[2], zones[3])

    return generate_ambient_drift(t)


def generate_music_reactive(
    peak: float,
    previous_energy: float,
    elapsed_seconds: float,
    *,
    agc_peak: float = 0.25,
    avg_level: float = 0.0,
) -> tuple[ZoneColors, float, float, float]:
    """Beat-reactive 4-zone pulse: fully OFF in silence/between beats, full keyboard ON on beats."""
    clamped_peak = max(0.0, min(1.0, float(peak)))
    if clamped_peak < 0.005:
        new_agc = max(0.08, agc_peak * 0.995)
        norm = 0.0
        new_avg = avg_level * 0.80
    else:
        new_agc = max(0.08, clamped_peak if clamped_peak >= agc_peak else agc_peak * 0.994)
        norm = min(1.0, (clamped_peak / new_agc) ** 0.75)
        new_avg = avg_level * 0.84 + norm * 0.16

    if norm > 0.0:
        beat_excess = max(0.0, norm - new_avg * 0.90)
        loud_hit = max(0.0, (norm - 0.72) * 1.4)
        hit = min(1.0, beat_excess * 3.0 + loud_hit)
    else:
        hit = 0.0

    if hit >= previous_energy:
        energy = previous_energy * 0.15 + hit * 0.85
    else:
        energy = max(hit, previous_energy * 0.56)

    if energy < 0.06:
        black = RGBColor(0, 0, 0)
        return (black, black, black, black), 0.0, new_agc, new_avg

    base_hue = (elapsed_seconds / 18.0) % 1.0
    zones: list[RGBColor] = []
    for z in range(ZONE_COUNT):
        center_bias = 1.0 - 0.14 * abs(z - 1.5)
        wave = 0.5 + 0.5 * math.sin(elapsed_seconds * 4.5 + z * 1.15)
        val = _led_gamma(min(1.0, energy * (0.78 * center_bias + 0.22 * wave)), 1.15)
        hue = (base_hue + 0.54 - 0.34 * energy - 0.09 * z) % 1.0
        sat = 0.82 + 0.18 * energy
        rf, gf, bf = colorsys.hsv_to_rgb(hue, min(1.0, sat), val)
        zones.append(RGBColor(round(rf * 255.0), round(gf * 255.0), round(bf * 255.0)).clamped())
    return (zones[0], zones[1], zones[2], zones[3]), energy, new_agc, new_avg


def generate_cpu_load(cpu_percent: float) -> ZoneColors:
    """Map CPU load ``0..100%`` onto a 4-zone emerald -> gold -> crimson performance bar."""
    load = max(0.0, min(100.0, float(cpu_percent))) / 100.0
    # Global color shifts smoothly from emerald (hue ~0.40) -> gold (0.14) -> red (0.0)
    hue = max(0.0, 0.40 * (1.0 - load))
    zones: list[RGBColor] = []
    for z in range(ZONE_COUNT):
        fill = max(0.0, min(1.0, load * ZONE_COUNT - z))
        zone_hue = max(0.0, hue - 0.04 * z * fill)
        val = 0.14 + 0.86 * fill
        rf, gf, bf = colorsys.hsv_to_rgb(zone_hue, 0.92, val)
        zones.append(RGBColor(round(rf * 255.0), round(gf * 255.0), round(bf * 255.0)).clamped())
    return (zones[0], zones[1], zones[2], zones[3])


def smooth_zones(
    previous: ZoneColors | None,
    target: ZoneColors,
    alpha: float,
) -> ZoneColors:
    """Exponentially blend ``previous`` toward ``target`` using factor ``alpha``."""
    if previous is None or alpha >= 1.0:
        return target
    inv = 1.0 - alpha
    blended = tuple(
        RGBColor(
            r=round(prev.r * inv + curr.r * alpha),
            g=round(prev.g * inv + curr.g * alpha),
            b=round(prev.b * inv + curr.b * alpha),
        ).clamped()
        for prev, curr in zip(previous, target, strict=True)
    )
    return (blended[0], blended[1], blended[2], blended[3])
