"""Main sync engine, settings orchestration, and CLI entry point for LOQ Screen RGB."""

from __future__ import annotations

import argparse
import colorsys
import ctypes
from ctypes import wintypes
import os
import sys
import threading
import time
import traceback
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable, Literal, Sequence

from .audio import AudioPeakReader, WindowsAudioMeter
from .capture import (
    CaptureUnavailableError,
    ScreenCapturer,
    WindowsGdiCapturer,
    list_monitors,
)
from .color_math import (
    ALL_MODES,
    ANIMATED_EFFECT_MODES,
    COLOR_PRESETS,
    SCREEN_SAMPLING_MODES,
    SHORTCUT_FLASH_COLORS,
    SMART_COMBOS,
    SamplerConfig,
    SamplingMode,
    apply_white_balance,
    generate_animated_effect,
    generate_battery_gauge,
    generate_circadian_glow,
    generate_click_wave,
    generate_combo_typing,
    generate_cpu_load,
    generate_gaming_mode,
    generate_key_wave,
    generate_lock_status,
    generate_music_reactive,
    generate_typewriter,
    generate_typing_heatmap,
    generate_typing_ripple,
    sample_frame_zones,
    smooth_zones,
)
from .config import (
    AppConfig,
    _default_app_profiles,
    default_config_path,
    is_startup_enabled,
    load_config,
    repair_startup_entry,
    save_config,
    set_startup_enabled,
)
from .hid_device import (
    DryRunTransport,
    KeyboardTransport,
    WindowsHidTransport,
    enumerate_lighting_devices,
)
from .power import PowerMonitor, PowerStatus, WindowsPowerMonitor
from .protocol import (
    DEFAULT_PID,
    DEFAULT_VID,
    ZONE_COUNT,
    Brightness,
    EffectMode,
    RGBColor,
    ZoneColors,
    build_feature_report,
    build_off_report,
    max_zone_delta,
)
from .system_stats import (
    CpuMonitor,
    ForegroundAppReader,
    IdleMonitor,
    KeyActivityReader,
    WindowsCpuMonitor,
    WindowsForegroundAppReader,
    WindowsIdleMonitor,
    WindowsKeyActivityReader,
)

ExitMode = Literal["keep", "off", "color"]

_HARDWARE_EFFECT_MAP: dict[str, EffectMode] = {
    "static": EffectMode.STATIC,
    "hw-wave": EffectMode.WAVE,
    "hw-breath": EffectMode.BREATH,
    "hw-smooth": EffectMode.SMOOTH,
    "off": EffectMode.OFF,
}
_DEFAULT_STATIC_ZONES: ZoneColors = COLOR_PRESETS["cyberpunk"]
_NIGHT_WARM_BALANCE: tuple[float, float, float] = (1.0, 0.90, 0.70)
_SMART_MOVIE_PROCS: frozenset[str] = frozenset(
    {
        "vlc.exe",
        "mpv.exe",
        "mpc-hc64.exe",
        "mpc-hc.exe",
        "potplayermini64.exe",
        "potplayermini.exe",
        "wmplayer.exe",
        "kodi.exe",
        "netflix.exe",
        "primevideo.exe",
    }
)
_SMART_MUSIC_PROCS: frozenset[str] = frozenset(
    {"spotify.exe", "musicbee.exe", "foobar2000.exe", "itunes.exe", "aimp.exe", "winamp.exe"}
)
_SMART_GAMING_PROCS: frozenset[str] = frozenset(
    {
        "valorant.exe",
        "cs2.exe",
        "overwatch.exe",
        "fortniteclient-win64-shipping.exe",
        "gta5.exe",
        "eldenring.exe",
        "cyberpunk2077.exe",
        "minecraft.exe",
        "robloxplayerbeta.exe",
    }
)


@dataclass
class SyncConfig:
    """Runtime settings for the sync loop and hardware effects."""

    fps: float = 15.0
    brightness: Brightness = Brightness.HIGH
    delta_threshold: int = 3
    battery_saver: bool = True
    night_mode: bool = False
    idle_timeout_sec: int = 0
    hotkeys: bool = True
    auto_profiles: bool = False
    smart_switch: bool = False
    app_profiles: dict[str, str] = field(default_factory=_default_app_profiles)
    effect_speed: int = 2
    wave_speed: float = 1.0
    wave_direction: Literal["left", "right"] = "right"
    typing_color_shift: bool = False
    static_zones: ZoneColors = _DEFAULT_STATIC_ZONES
    exit_mode: ExitMode = "keep"
    exit_color: RGBColor = RGBColor(0, 180, 255)

    def __post_init__(self) -> None:
        if self.fps <= 0.0:
            raise ValueError("fps must be > 0")
        if self.delta_threshold < 0:
            raise ValueError("delta_threshold must be >= 0")
        if self.idle_timeout_sec < 0:
            raise ValueError("idle_timeout_sec must be >= 0")
        if not 1 <= self.effect_speed <= 4:
            raise ValueError("effect_speed must be between 1 and 4")
        if not 0.35 <= self.wave_speed <= 3.0:
            raise ValueError("wave_speed must be between 0.35 and 3.0")


@dataclass(frozen=True, slots=True)
class EngineSnapshot:
    """Thread-safe snapshot of current engine settings and live zone colors."""

    mode: SamplingMode
    brightness: Brightness
    effective_brightness: Brightness
    paused: bool
    idle_dimmed: bool
    battery_saver: bool
    night_mode: bool
    idle_timeout_sec: int
    hotkeys: bool
    auto_profiles: bool
    smart_switch: bool
    app_profiles: dict[str, str]
    active_app: str | None
    timer_remaining_sec: int
    timer_label: str
    on_ac: bool
    battery_percent: int | None
    fps: float
    smoothing: float
    saturation: float
    gamma: float
    min_brightness: float
    crop_top: float
    crop_bottom: float
    effect_speed: int
    wave_speed: float
    wave_direction: Literal["left", "right"]
    typing_color_shift: bool
    static_zones: ZoneColors
    current_zones: ZoneColors


class ScreenRgbEngine:
    """Coordinates screen capture, cinema/audio/CPU/ambient generators, and HID updates."""

    def __init__(
        self,
        capturer: ScreenCapturer,
        transport: KeyboardTransport,
        sampler_config: SamplerConfig,
        sync_config: SyncConfig,
        *,
        audio_meter: AudioPeakReader | None = None,
        power_monitor: PowerMonitor | None = None,
        cpu_monitor: CpuMonitor | None = None,
        idle_monitor: IdleMonitor | None = None,
        key_reader: KeyActivityReader | None = None,
        app_reader: ForegroundAppReader | None = None,
        config_path: Path | None = None,
        persist_config: bool = False,
    ) -> None:
        self._capturer = capturer
        self._transport = transport
        self._audio_meter = audio_meter
        self._power_monitor = power_monitor
        self._cpu_monitor = cpu_monitor
        self._idle_monitor = idle_monitor
        self._key_reader = key_reader
        self._app_reader = app_reader
        self._config_path = config_path
        self._persist_config = persist_config

        self.sampler_config = sampler_config
        self.sync_config = sync_config

        self._lock = threading.Lock()
        self._paused = False
        self._force_send = False
        self._is_idle_off = False
        self._smoothed: ZoneColors | None = None
        self._last_sent: ZoneColors | None = None
        self._last_sent_mode: SamplingMode | None = None
        self._music_energy = 0.0
        self._music_agc = 0.25
        self._music_avg = 0.0
        self._typing_levels: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)
        self._gaming_levels: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)
        self._key_waves: list[tuple[int, float]] = []
        self._click_waves: list[tuple[int, float]] = []
        self._last_key_wave_time = -1.0
        self._combo_count = 0
        self._typing_hue_shift = 0.0
        self._typewriter_sweep = 0.0
        self._heatmap_counts: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)
        self._key_flash_color: RGBColor | None = None
        self._key_flash_until = 0.0
        self._key_flash_duration = 0.35
        self._key_flash_zone: int | None = None
        self._base_mode: SamplingMode = sampler_config.mode
        self._profile_override_active = False
        self._smart_override_active = False
        self._active_app: str | None = None
        self._last_smart_check = -10.0
        self._last_typing_time = -100.0
        self._last_audio_time = -100.0
        self._typing_burst_hits = 0
        self._typing_burst_window_start = -100.0
        self._timer_end_mono: float | None = None
        self._timer_label = ""
        self._flash_frames: list[ZoneColors] = []
        self._stop_event = threading.Event()
        self._start_time = time.monotonic()

        self._last_power_check = -10.0
        self._last_idle_check = -10.0
        self._last_app_check = -10.0
        self._power_status = PowerStatus(on_ac=True, battery_percent=None)
        self._last_effective_brightness = sync_config.brightness

        self.frames_processed = 0
        self.packets_sent = 0
        self.capture_unavailable_count = 0
        self._capture_blocked_logged = False

    def _save_locked(self) -> None:
        if not self._persist_config:
            return
        sc = self.sampler_config
        sy = self.sync_config
        cfg = AppConfig(
            mode=sc.mode,
            brightness=int(sy.brightness),
            fps=sy.fps,
            smoothing=sc.smoothing,
            saturation=sc.saturation_boost,
            gamma=sc.gamma,
            min_brightness=sc.min_brightness,
            crop_top=sc.crop_top,
            crop_bottom=sc.crop_bottom,
            delta=sy.delta_threshold,
            battery_saver=sy.battery_saver,
            night_mode=sy.night_mode,
            idle_timeout_sec=sy.idle_timeout_sec,
            hotkeys=sy.hotkeys,
            auto_profiles=sy.auto_profiles,
            smart_switch=sy.smart_switch,
            app_profiles=dict(sy.app_profiles),
            effect_speed=sy.effect_speed,
            wave_speed=sy.wave_speed,
            wave_direction=sy.wave_direction,
            typing_color_shift=sy.typing_color_shift,
            exit_mode=sy.exit_mode,
            exit_color=[sy.exit_color.r, sy.exit_color.g, sy.exit_color.b],
            static_zones=[[z.r, z.g, z.b] for z in sy.static_zones],
        )
        try:
            save_config(cfg, self._config_path)
        except OSError:
            pass

    def _refresh_power_locked(self, now: float) -> None:
        if self._power_monitor is None:
            return
        if now - self._last_power_check < 2.0 and self._last_power_check >= 0.0:
            return
        self._last_power_check = now
        self._power_status = self._power_monitor.read_status()

    def _check_idle_locked(self, now: float, mode: SamplingMode) -> bool:
        timeout = self.sync_config.idle_timeout_sec
        if timeout <= 0 or mode in ("movie", "music"):
            if self._is_idle_off:
                self._is_idle_off = False
                self._force_send = True
            return False
        if now - self._last_idle_check < 1.0 and self._last_idle_check >= 0.0:
            return self._is_idle_off
        self._last_idle_check = now
        if self._idle_monitor is None:
            self._idle_monitor = WindowsIdleMonitor()
        idle = self._idle_monitor.idle_seconds() >= float(timeout)
        if not idle and self._is_idle_off:
            self._is_idle_off = False
            self._force_send = True
        return idle

    def _effective_brightness_locked(self) -> Brightness:
        if self.sync_config.night_mode:
            return Brightness.LOW
        if self.sync_config.battery_saver and not self._power_status.on_ac:
            return Brightness.LOW
        return self.sync_config.brightness

    def _effective_fps_locked(self) -> float:
        mode = self.sampler_config.mode
        if self._flash_frames:
            return 10.0
        if mode in _HARDWARE_EFFECT_MAP or mode in ("battery", "circadian"):
            return 4.0
        if mode in ("key-wave", "click-wave"):
            return max(self.sync_config.fps, 40.0)
        if mode in ("typing", "combo", "typewriter"):
            return max(self.sync_config.fps, 30.0)
        if mode in ANIMATED_EFFECT_MODES and mode != "police":
            return max(self.sync_config.fps, 25.0)
        if mode in ("heatmap", "locks", "gaming"):
            return max(self.sync_config.fps, 20.0)
        if mode == "cpu":
            return min(self.sync_config.fps, 6.0)
        if self.sync_config.battery_saver and not self._power_status.on_ac:
            return min(self.sync_config.fps, 8.0)
        return self.sync_config.fps

    def _apply_mode_locked(self, mode: SamplingMode) -> None:
        self.sampler_config = SamplerConfig(
            mode=mode,
            crop_top=self.sampler_config.crop_top,
            crop_bottom=self.sampler_config.crop_bottom,
            saturation_boost=self.sampler_config.saturation_boost,
            gamma=self.sampler_config.gamma,
            min_brightness=self.sampler_config.min_brightness,
            black_threshold=self.sampler_config.black_threshold,
            smoothing=self.sampler_config.smoothing,
            white_balance=self.sampler_config.white_balance,
        )
        if mode == "music":
            self._music_energy = 0.0
            self._music_agc = 0.25
            self._music_avg = 0.0
        elif mode in ("typing", "key-wave", "click-wave", "combo", "typewriter", "heatmap", "locks", "gaming"):
            self._typing_levels = (0.0, 0.0, 0.0, 0.0)
            self._gaming_levels = (0.0, 0.0, 0.0, 0.0)
            self._key_waves = []
            self._click_waves = []
            self._last_key_wave_time = -1.0
            self._combo_count = 0
            self._typewriter_sweep = 0.0
            self._key_flash_color = None
            self._key_flash_until = 0.0
            if mode == "heatmap":
                self._heatmap_counts = (0.0, 0.0, 0.0, 0.0)
            drain_fn = getattr(self._key_reader, "drain", None)
            if drain_fn is not None:
                drain_fn()
        self._force_send = True

    def _check_app_profile_locked(self, now: float) -> None:
        if not self.sync_config.auto_profiles:
            if self._profile_override_active:
                self._profile_override_active = False
                self._apply_mode_locked(self._base_mode)
            return
        if now - self._last_app_check < 1.5 and self._last_app_check >= 0.0:
            return
        self._last_app_check = now
        if self._app_reader is None:
            self._app_reader = WindowsForegroundAppReader()
        proc = self._app_reader.read_process_name()
        self._active_app = proc
        mapped = self.sync_config.app_profiles.get(proc) if proc else None
        if mapped in ALL_MODES:
            target_mode: SamplingMode = mapped  # type: ignore[assignment]
            if not self._profile_override_active:
                self._base_mode = self.sampler_config.mode
                self._profile_override_active = True
            if self.sampler_config.mode != target_mode:
                self._apply_mode_locked(target_mode)
        elif self._profile_override_active:
            self._profile_override_active = False
            if self.sampler_config.mode != self._base_mode:
                self._apply_mode_locked(self._base_mode)

    def _check_smart_switch_locked(self, now: float) -> None:
        if not self.sync_config.smart_switch:
            if self._smart_override_active:
                self._smart_override_active = False
                if self.sampler_config.mode != self._base_mode:
                    self._apply_mode_locked(self._base_mode)
            return
        if self._base_mode == "off":
            return
        if now - self._last_smart_check < 0.4 and self._last_smart_check >= 0.0:
            return
        self._last_smart_check = now

        if self._app_reader is None:
            self._app_reader = WindowsForegroundAppReader()
        proc = self._app_reader.read_process_name()
        self._active_app = proc

        curr_mode = self.sampler_config.mode
        if curr_mode not in ("typing", "key-wave", "click-wave", "combo", "typewriter", "heatmap"):
            if self._key_reader is None:
                self._key_reader = WindowsKeyActivityReader()
            hits, _ = self._key_reader.poll_key_events()
            if any(hits):
                if now - self._typing_burst_window_start > 2.5:
                    self._typing_burst_hits = 0
                    self._typing_burst_window_start = now
                self._typing_burst_hits += 1
                if proc not in _SMART_MOVIE_PROCS or self._typing_burst_hits >= 2:
                    self._last_typing_time = now

        if curr_mode != "music":
            if self._audio_meter is None:
                self._audio_meter = WindowsAudioMeter()
            try:
                peak = self._audio_meter.read_peak()
            except OSError:
                try:
                    self._audio_meter.close()
                except Exception:
                    pass
                self._audio_meter = None
                peak = 0.0
            if peak >= 0.02:
                self._last_audio_time = now

        typing_active = (now - self._last_typing_time) <= 3.5
        audio_active = (now - self._last_audio_time) <= 4.0

        target_mode: SamplingMode | None
        if proc in _SMART_MOVIE_PROCS and not typing_active:
            target_mode = "movie"
        elif typing_active:
            target_mode = (
                self._base_mode
                if self._base_mode in ("typing", "key-wave", "click-wave", "combo", "typewriter", "heatmap")
                else "typing"
            )
        elif proc in _SMART_GAMING_PROCS:
            target_mode = "gaming"
        elif proc in _SMART_MUSIC_PROCS or audio_active:
            target_mode = "music"
        else:
            target_mode = None

        if target_mode is not None:
            if not self._smart_override_active:
                self._base_mode = self.sampler_config.mode
                self._smart_override_active = True
            if self.sampler_config.mode != target_mode:
                self._apply_mode_locked(target_mode)
        elif self._smart_override_active:
            self._smart_override_active = False
            if self.sampler_config.mode != self._base_mode:
                self._apply_mode_locked(self._base_mode)

    def _check_timer_locked(self, now: float) -> None:
        if self._timer_end_mono is None:
            return
        if now >= self._timer_end_mono:
            color = RGBColor(0, 255, 130) if "break" in self._timer_label.lower() else RGBColor(255, 170, 0)
            self._timer_end_mono = None
            self._timer_label = ""
            self._queue_flash_locked(color, pulses=3)

    def _queue_flash_locked(self, color: RGBColor, pulses: int = 3) -> None:
        c = color.clamped()
        on_z: ZoneColors = (c, c, c, c)
        off_z: ZoneColors = (RGBColor(0, 0, 0),) * 4
        frames: list[ZoneColors] = []
        for _ in range(max(1, pulses)):
            frames.extend((on_z, on_z, off_z, off_z))
        self._flash_frames = frames
        self._force_send = True

    @property
    def is_paused(self) -> bool:
        with self._lock:
            return self._paused

    def toggle_pause(self) -> bool:
        with self._lock:
            self._paused = not self._paused
            if not self._paused:
                self._force_send = True
            return self._paused

    def set_mode(self, mode: SamplingMode) -> None:
        with self._lock:
            self._base_mode = mode
            self._profile_override_active = False
            self._smart_override_active = False
            self._apply_mode_locked(mode)
            self._save_locked()

    def cycle_mode(self) -> SamplingMode:
        with self._lock:
            curr = self.sampler_config.mode
            nxt = ALL_MODES[(ALL_MODES.index(curr) + 1) % len(ALL_MODES)]
        self.set_mode(nxt)
        return nxt

    def set_brightness(self, brightness: Brightness) -> None:
        with self._lock:
            self.sync_config.brightness = brightness
            self._force_send = True
            self._save_locked()

    def set_battery_saver(self, enabled: bool) -> None:
        with self._lock:
            self.sync_config.battery_saver = bool(enabled)
            self._force_send = True
            self._save_locked()

    def set_night_mode(self, enabled: bool) -> None:
        with self._lock:
            self.sync_config.night_mode = bool(enabled)
            self._force_send = True
            self._save_locked()

    def set_idle_timeout(self, seconds: int) -> None:
        with self._lock:
            self.sync_config.idle_timeout_sec = max(0, int(seconds))
            self._last_idle_check = -10.0
            self._force_send = True
            self._save_locked()

    def set_auto_profiles(self, enabled: bool) -> None:
        with self._lock:
            self.sync_config.auto_profiles = bool(enabled)
            self._last_app_check = -10.0
            self._save_locked()

    def set_smart_switch(self, enabled: bool) -> None:
        with self._lock:
            self.sync_config.smart_switch = bool(enabled)
            self._last_smart_check = -10.0
            if not enabled and self._smart_override_active:
                self._smart_override_active = False
                if self.sampler_config.mode != self._base_mode:
                    self._apply_mode_locked(self._base_mode)
            self._save_locked()

    def trigger_key_wave(self, zone_index: int) -> None:
        """Spawn an outward shockwave or smooth click-wave from ``zone_index`` (0..3)."""
        idx = max(0, min(3, int(zone_index)))
        with self._lock:
            self._last_typing_time = time.monotonic()
            if self.sync_config.typing_color_shift:
                self._typing_hue_shift = (self._typing_hue_shift + 0.09) % 1.0
            if self.sampler_config.mode == "click-wave":
                self._click_waves.append((idx, 0.0))
                if len(self._click_waves) > 6:
                    self._click_waves = self._click_waves[-6:]
            else:
                self._key_waves.append((idx, 0.0))
                if len(self._key_waves) > 6:
                    self._key_waves = self._key_waves[-6:]
            self._force_send = True

    def set_app_profile(self, exe_name: str, mode: SamplingMode) -> None:
        cleaned = exe_name.strip().lower()
        if not cleaned:
            return
        with self._lock:
            self.sync_config.app_profiles[cleaned] = mode
            self._last_app_check = -10.0
            self._save_locked()

    def remove_app_profile(self, exe_name: str) -> None:
        cleaned = exe_name.strip().lower()
        with self._lock:
            self.sync_config.app_profiles.pop(cleaned, None)
            self._last_app_check = -10.0
            self._save_locked()

    def start_timer(self, minutes: float, label: str = "Focus", *, now: float | None = None) -> None:
        now_val = time.monotonic() if now is None else now
        with self._lock:
            self._timer_end_mono = now_val + max(0.01, float(minutes)) * 60.0
            self._timer_label = label

    def stop_timer(self) -> None:
        with self._lock:
            self._timer_end_mono = None
            self._timer_label = ""

    def apply_smart_combo(self, combo_name: str) -> None:
        key = combo_name.strip().lower()
        if key not in SMART_COMBOS:
            raise ValueError(f"Unknown smart combo '{combo_name}'")
        spec = SMART_COMBOS[key]
        with self._lock:
            target_mode: SamplingMode = spec["mode"]  # type: ignore[assignment]
            self._base_mode = target_mode
            self._profile_override_active = False
            self._apply_mode_locked(target_mode)
            self.sync_config.night_mode = bool(spec["night_mode"])
            self.sync_config.battery_saver = bool(spec["battery_saver"])
            self.sync_config.idle_timeout_sec = int(spec["idle_timeout_sec"])  # type: ignore[arg-type]
            self._last_idle_check = -10.0
            self._force_send = True
            self._save_locked()

    def trigger_flash(self, color: RGBColor, pulses: int = 3) -> None:
        with self._lock:
            self._queue_flash_locked(color, pulses=pulses)

    def set_effect_speed(self, speed: int) -> None:
        with self._lock:
            self.sync_config.effect_speed = max(1, min(4, int(speed)))
            self._force_send = True
            self._save_locked()

    def set_wave_direction(self, direction: Literal["left", "right"]) -> None:
        with self._lock:
            self.sync_config.wave_direction = direction
            self._force_send = True
            self._save_locked()

    def set_wave_speed(self, speed: float) -> None:
        with self._lock:
            self.sync_config.wave_speed = max(0.35, min(3.0, float(speed)))
            self._save_locked()

    def set_typing_color_shift(self, enabled: bool) -> None:
        with self._lock:
            self.sync_config.typing_color_shift = bool(enabled)
            self._force_send = True
            self._save_locked()

    def _steady_key_hue_locked(self) -> float:
        for z in self.sync_config.static_zones:
            if z.r + z.g + z.b > 30:
                h, s, _ = colorsys.rgb_to_hsv(z.r / 255.0, z.g / 255.0, z.b / 255.0)
                if s > 0.15:
                    return h
        return 0.53

    def set_static_zones(self, zones: ZoneColors) -> None:
        with self._lock:
            self.sync_config.static_zones = zones
            self._force_send = True
            self._save_locked()

    def apply_preset(self, preset_name: str) -> ZoneColors:
        key = preset_name.lower()
        if key not in COLOR_PRESETS:
            raise ValueError(f"Unknown preset '{preset_name}'")
        zones = COLOR_PRESETS[key]
        self.set_static_zones(zones)
        if self.get_snapshot().mode not in _HARDWARE_EFFECT_MAP:
            self.set_mode("static")
        return zones

    def update_tuning(
        self,
        *,
        fps: float | None = None,
        smoothing: float | None = None,
        saturation: float | None = None,
        gamma: float | None = None,
        min_brightness: float | None = None,
        crop_top: float | None = None,
        crop_bottom: float | None = None,
        wave_speed: float | None = None,
    ) -> None:
        with self._lock:
            sc = self.sampler_config
            new_crop_top = sc.crop_top if crop_top is None else crop_top
            new_crop_bottom = sc.crop_bottom if crop_bottom is None else crop_bottom
            if new_crop_top + new_crop_bottom >= 0.90:
                new_crop_top = min(new_crop_top, 0.44)
                new_crop_bottom = min(new_crop_bottom, 0.44)
            self.sampler_config = SamplerConfig(
                mode=sc.mode,
                crop_top=new_crop_top,
                crop_bottom=new_crop_bottom,
                saturation_boost=sc.saturation_boost if saturation is None else saturation,
                gamma=sc.gamma if gamma is None else gamma,
                min_brightness=sc.min_brightness if min_brightness is None else min_brightness,
                black_threshold=sc.black_threshold,
                smoothing=sc.smoothing if smoothing is None else smoothing,
                white_balance=sc.white_balance,
            )
            if fps is not None and fps > 0.0:
                self.sync_config.fps = float(fps)
            if wave_speed is not None:
                self.sync_config.wave_speed = max(0.35, min(3.0, float(wave_speed)))
            self._force_send = True
            self._save_locked()

    def get_snapshot(self) -> EngineSnapshot:
        with self._lock:
            sc = self.sampler_config
            sy = self.sync_config
            zones = self._smoothed or self._last_sent or sy.static_zones
            timer_rem = (
                max(0, round(self._timer_end_mono - time.monotonic()))
                if self._timer_end_mono is not None
                else 0
            )
            return EngineSnapshot(
                mode=sc.mode,
                brightness=sy.brightness,
                effective_brightness=self._effective_brightness_locked(),
                paused=self._paused,
                idle_dimmed=self._is_idle_off,
                battery_saver=sy.battery_saver,
                night_mode=sy.night_mode,
                idle_timeout_sec=sy.idle_timeout_sec,
                hotkeys=sy.hotkeys,
                auto_profiles=sy.auto_profiles,
                smart_switch=sy.smart_switch,
                app_profiles=dict(sy.app_profiles),
                active_app=self._active_app,
                timer_remaining_sec=timer_rem,
                timer_label=self._timer_label,
                on_ac=self._power_status.on_ac,
                battery_percent=self._power_status.battery_percent,
                fps=sy.fps,
                smoothing=sc.smoothing,
                saturation=sc.saturation_boost,
                gamma=sc.gamma,
                min_brightness=sc.min_brightness,
                crop_top=sc.crop_top,
                crop_bottom=sc.crop_bottom,
                effect_speed=sy.effect_speed,
                wave_speed=sy.wave_speed,
                wave_direction=sy.wave_direction,
                typing_color_shift=sy.typing_color_shift,
                static_zones=sy.static_zones,
                current_zones=zones,
            )

    def stop(self) -> None:
        self._stop_event.set()

    def _compute_next_zones(
        self,
        sampler_cfg: SamplerConfig,
        now_val: float,
    ) -> tuple[ZoneColors | None, float]:
        mode = sampler_cfg.mode
        wave_spd = self.sync_config.wave_speed
        color_shift = self.sync_config.typing_color_shift
        if mode in ANIMATED_EFFECT_MODES:
            self._capture_blocked_logged = False
            alpha = min(sampler_cfg.smoothing, 0.25) if mode == "ambient-drift" else 1.0
            return generate_animated_effect(mode, now_val - self._start_time, speed=wave_spd), alpha

        if mode in ("typing", "key-wave", "click-wave", "combo", "typewriter", "heatmap", "locks", "gaming"):
            self._capture_blocked_logged = False
            if self._key_reader is None:
                self._key_reader = WindowsKeyActivityReader()
            elapsed = now_val - self._start_time
            if mode == "locks":
                return generate_lock_status(self._key_reader.read_lock_states(), elapsed), 1.0
            hits, shortcut = self._key_reader.poll_key_events()
            if any(hits):
                self._last_typing_time = now_val
                if color_shift:
                    self._typing_hue_shift = (self._typing_hue_shift + 0.09) % 1.0
            with self._lock:
                fixed_hue = None if color_shift else self._steady_key_hue_locked()
                hue_shift = self._typing_hue_shift
            if mode == "typing":
                zones, self._typing_levels = generate_typing_ripple(
                    hits,
                    self._typing_levels,
                    elapsed,
                    shortcut=shortcut,
                    fixed_hue=fixed_hue,
                    hue_shift=hue_shift,
                )
            elif mode == "key-wave":
                dt = (
                    0.05
                    if self._last_key_wave_time < 0.0
                    else max(0.01, min(0.15, now_val - self._last_key_wave_time))
                )
                self._last_key_wave_time = now_val
                zones, self._key_waves = generate_key_wave(
                    hits,
                    self._key_waves,
                    elapsed,
                    dt=dt,
                    speed=wave_spd,
                    fixed_hue=fixed_hue,
                    hue_shift=hue_shift,
                )
            elif mode == "click-wave":
                dt = (
                    0.05
                    if self._last_key_wave_time < 0.0
                    else max(0.01, min(0.15, now_val - self._last_key_wave_time))
                )
                self._last_key_wave_time = now_val
                zones, self._click_waves = generate_click_wave(
                    hits,
                    self._click_waves,
                    elapsed,
                    dt=dt,
                    speed=wave_spd,
                    fixed_hue=fixed_hue,
                    hue_shift=hue_shift,
                )
            elif mode == "combo":
                zones, self._typing_levels, self._combo_count = generate_combo_typing(
                    hits, self._combo_count, self._typing_levels, elapsed, shortcut=shortcut
                )
            elif mode == "typewriter":
                zones, self._typing_levels, self._typewriter_sweep = generate_typewriter(
                    hits,
                    self._typing_levels,
                    self._typewriter_sweep,
                    shortcut=shortcut,
                    shift_hue=((0.53 + hue_shift) % 1.0) if color_shift else None,
                )
            elif mode == "heatmap":
                zones, self._heatmap_counts, self._typing_levels = generate_typing_heatmap(
                    hits, self._heatmap_counts, self._typing_levels
                )
            else:
                zones, self._gaming_levels = generate_gaming_mode(
                    hits, self._gaming_levels, elapsed
                )
            if shortcut in SHORTCUT_FLASH_COLORS:
                self._key_flash_color = SHORTCUT_FLASH_COLORS[shortcut]
                self._key_flash_zone = None
                self._key_flash_duration = 0.35
                self._key_flash_until = now_val + 0.35
            elif shortcut == "backspace" and mode in ("typing", "combo", "typewriter"):
                self._key_flash_color = RGBColor(255, 25, 25)
                self._key_flash_zone = 3
                self._key_flash_duration = 0.28
                self._key_flash_until = now_val + 0.28

            if self._key_flash_color is not None and now_val < self._key_flash_until:
                fade = max(0.0, min(1.0, (self._key_flash_until - now_val) / self._key_flash_duration))
                fc = RGBColor(
                    round(self._key_flash_color.r * fade),
                    round(self._key_flash_color.g * fade),
                    round(self._key_flash_color.b * fade),
                ).clamped()
                if self._key_flash_zone is None:
                    zones = (fc, fc, fc, fc)
                else:
                    z_list = list(zones)
                    z_list[self._key_flash_zone] = fc
                    zones = (z_list[0], z_list[1], z_list[2], z_list[3])
            else:
                self._key_flash_color = None
            return zones, 1.0

        if mode == "circadian":
            self._capture_blocked_logged = False
            dt = datetime.now()
            return generate_circadian_glow(dt.hour + dt.minute / 60.0), 1.0

        if mode == "battery":
            self._capture_blocked_logged = False
            return (
                generate_battery_gauge(
                    self._power_status.battery_percent,
                    self._power_status.on_ac,
                    now_val - self._start_time,
                ),
                1.0,
            )

        if mode == "music":
            self._capture_blocked_logged = False
            if self._audio_meter is None:
                self._audio_meter = WindowsAudioMeter()
            try:
                peak = self._audio_meter.read_peak()
            except OSError:
                try:
                    self._audio_meter.close()
                except Exception:
                    pass
                self._audio_meter = None
                peak = 0.0
            if peak >= 0.02:
                self._last_audio_time = now_val
            zones, self._music_energy, self._music_agc, self._music_avg = generate_music_reactive(
                peak,
                self._music_energy,
                now_val - self._start_time,
                agc_peak=self._music_agc,
                avg_level=self._music_avg,
            )
            return zones, (0.45 if mode == "click-wave" else 1.0)

        if mode == "cpu":
            self._capture_blocked_logged = False
            if self._cpu_monitor is None:
                self._cpu_monitor = WindowsCpuMonitor()
            cpu_pct = self._cpu_monitor.read_percent()
            return generate_cpu_load(cpu_pct), 0.35

        try:
            frame = self._capturer.grab()
        except CaptureUnavailableError:
            self.capture_unavailable_count += 1
            if not self._capture_blocked_logged:
                self._capture_blocked_logged = True
                print(
                    "\n[loq-screen-rgb] Waiting: desktop capture temporarily unavailable "
                    "(lock screen, UAC prompt, or isolated session).",
                    file=sys.stderr,
                )
            return None, sampler_cfg.smoothing

        self._capture_blocked_logged = False
        target = sample_frame_zones(frame, sampler_cfg)
        if mode == "ambient":
            alpha = min(sampler_cfg.smoothing, 0.14)
        elif mode == "movie":
            if self._smoothed is not None and max_zone_delta(self._smoothed, target) >= 45:
                alpha = min(1.0, max(sampler_cfg.smoothing, 0.45))
            else:
                alpha = min(sampler_cfg.smoothing, 0.16)
        else:
            alpha = sampler_cfg.smoothing
        return target, alpha

    def step(self, *, now: float | None = None) -> ZoneColors | None:
        """Compute one update tick and push to HID if needed."""
        now_val = time.monotonic() if now is None else now
        with self._lock:
            if self._paused:
                return None
            self._refresh_power_locked(now_val)
            self._check_timer_locked(now_val)
            if self._flash_frames:
                flash_zones = self._flash_frames.pop(0)
                eff_b = self._effective_brightness_locked()
                is_off = all(c.r == 0 and c.g == 0 and c.b == 0 for c in flash_zones)
                self._transport.send_report(
                    build_off_report()
                    if is_off
                    else build_feature_report(flash_zones, effect=EffectMode.STATIC, brightness=eff_b)
                )
                self._smoothed = flash_zones
                self._last_sent = flash_zones
                self.packets_sent += 1
                self.frames_processed += 1
                if not self._flash_frames:
                    self._force_send = True
                return flash_zones

            if self.sync_config.smart_switch or self._smart_override_active:
                self._check_smart_switch_locked(now_val)
            else:
                self._check_app_profile_locked(now_val)
            sampler_cfg = self.sampler_config
            if self._check_idle_locked(now_val, sampler_cfg.mode):
                if not self._is_idle_off:
                    self._is_idle_off = True
                    self._transport.send_report(build_off_report())
                    self.packets_sent += 1
                return None

            eff_brightness = self._effective_brightness_locked()
            if eff_brightness != self._last_effective_brightness:
                self._force_send = True
                self._last_effective_brightness = eff_brightness

            night_mode = self.sync_config.night_mode
            delta_threshold = self.sync_config.delta_threshold
            effect_speed = self.sync_config.effect_speed
            wave_direction = self.sync_config.wave_direction
            static_zones = self.sync_config.static_zones
            force = self._force_send or (self._last_sent_mode != sampler_cfg.mode)
            self._force_send = False

        hw_effect = _HARDWARE_EFFECT_MAP.get(sampler_cfg.mode)
        if hw_effect is not None:
            self.frames_processed += 1
            if hw_effect == EffectMode.OFF:
                zones = (RGBColor(0, 0, 0),) * 4
                self._smoothed = zones
                if force:
                    self._transport.send_report(build_off_report())
                    self._last_sent = zones
                    self._last_sent_mode = sampler_cfg.mode
                    self.packets_sent += 1
                return zones
            zones = apply_white_balance(
                static_zones, _NIGHT_WARM_BALANCE if night_mode else (1.0, 1.0, 1.0)
            )
            self._smoothed = zones
            if force:
                report = build_feature_report(
                    zones,
                    effect=hw_effect,
                    brightness=eff_brightness,
                    speed=effect_speed,
                    wave_direction=wave_direction,
                )
                self._transport.send_report(report)
                self._last_sent = zones
                self._last_sent_mode = sampler_cfg.mode
                self.packets_sent += 1
            return zones

        target, alpha = self._compute_next_zones(sampler_cfg, now_val)
        if target is None:
            return None

        if night_mode:
            target = apply_white_balance(target, _NIGHT_WARM_BALANCE)

        smoothed = smooth_zones(self._smoothed, target, alpha)
        self._smoothed = smoothed
        self.frames_processed += 1

        all_off = all(c.r == 0 and c.g == 0 and c.b == 0 for c in smoothed)
        prev_all_off = self._last_sent is not None and all(
            c.r == 0 and c.g == 0 and c.b == 0 for c in self._last_sent
        )
        use_off_report = all_off and sampler_cfg.mode in ("off", "music")
        smooth_fade_mode = sampler_cfg.mode in ANIMATED_EFFECT_MODES or sampler_cfg.mode in (
            "typing",
            "key-wave",
            "click-wave",
            "combo",
            "typewriter",
            "music",
        )
        eff_delta = min(delta_threshold, 1) if smooth_fade_mode else delta_threshold
        should_send = (
            force
            or self._last_sent is None
            or (all_off and not prev_all_off)
            or max_zone_delta(smoothed, self._last_sent) >= eff_delta
        )
        if should_send:
            report = (
                build_off_report()
                if use_off_report
                else build_feature_report(
                    smoothed,
                    effect=EffectMode.STATIC,
                    brightness=eff_brightness,
                    speed=1,
                )
            )
            self._transport.send_report(report)
            self._last_sent = smoothed
            self._last_sent_mode = sampler_cfg.mode
            self.packets_sent += 1

        return smoothed

    def _log_runtime_error(self, exc: Exception) -> None:
        log_path = (self._config_path or default_config_path()).with_name("app.log")
        try:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            with log_path.open("a", encoding="utf-8") as fh:
                fh.write(f"\n[{time.strftime('%Y-%m-%d %H:%M:%S')}] {exc!r}\n")
                fh.write(traceback.format_exc())
        except OSError:
            pass

    def apply_exit_behavior(self) -> None:
        mode = self.sync_config.exit_mode
        if mode == "off":
            self._transport.send_report(build_off_report())
        elif mode == "color":
            c = self.sync_config.exit_color.clamped()
            self._transport.send_report(
                build_feature_report(
                    (c, c, c, c),
                    effect=EffectMode.STATIC,
                    brightness=self.sync_config.brightness,
                    speed=1,
                )
            )

    def run(
        self,
        *,
        max_frames: int | None = None,
        on_frame: Callable[[ZoneColors], None] | None = None,
    ) -> None:
        """Run the sync/effect loop until stopped or ``max_frames`` reached."""
        if self.sampler_config.mode in SCREEN_SAMPLING_MODES:
            self._capturer.open()
        self._transport.open()
        winmm = None
        if os.name == "nt":
            try:
                winmm = ctypes.WinDLL("winmm")
                winmm.timeBeginPeriod(1)
            except OSError:
                winmm = None
        try:
            count = 0
            while not self._stop_event.is_set():
                t0 = time.perf_counter()
                try:
                    zones = self.step()
                except Exception as exc:
                    self._log_runtime_error(exc)
                    if self._stop_event.wait(timeout=0.5):
                        break
                    continue

                if zones is not None:
                    count += 1
                    if on_frame is not None:
                        on_frame(zones)
                    if max_frames is not None and count >= max_frames:
                        break

                with self._lock:
                    fps = self._effective_fps_locked()
                interval = 1.0 / max(1.0, fps)
                elapsed = time.perf_counter() - t0
                sleep_for = max(0.0, interval - elapsed)
                if self._stop_event.wait(timeout=sleep_for):
                    break
        except KeyboardInterrupt:
            pass
        finally:
            if winmm is not None:
                try:
                    winmm.timeEndPeriod(1)
                except OSError:
                    pass
            try:
                self.apply_exit_behavior()
            finally:
                if self._audio_meter is not None:
                    self._audio_meter.close()
                self._capturer.close()
                self._transport.close()


def parse_color_arg(raw: str) -> RGBColor:
    """Parse ``R,G,B`` or ``#RRGGBB`` into an ``RGBColor``."""
    text = raw.strip()
    if text.startswith("#") and len(text) == 7:
        return RGBColor(int(text[1:3], 16), int(text[3:5], 16), int(text[5:7], 16))
    parts = [p.strip() for p in text.split(",")]
    if len(parts) != 3:
        raise ValueError(f"Expected R,G,B or #RRGGBB color, got '{raw}'")
    return RGBColor(int(parts[0]), int(parts[1]), int(parts[2])).clamped()


def parse_zones_arg(raw: str) -> ZoneColors:
    """Parse 1 color (applied to all zones) or 4 semicolon-separated colors."""
    segments = [seg.strip() for seg in raw.split(";") if seg.strip()]
    if len(segments) == 1:
        c = parse_color_arg(segments[0])
        return (c, c, c, c)
    if len(segments) == ZONE_COUNT:
        cols = [parse_color_arg(seg) for seg in segments]
        return (cols[0], cols[1], cols[2], cols[3])
    raise ValueError(f"Expected 1 or {ZONE_COUNT} colors separated by ';', got {len(segments)}")


def format_ansi_preview(zones: ZoneColors) -> str:
    """Format a compact single-line ANSI truecolor bar for terminal preview."""
    blocks = []
    for i, c in enumerate(zones, start=1):
        blocks.append(f"\x1b[48;2;{c.r};{c.g};{c.b}m  Z{i}  \x1b[0m ({c.r:3d},{c.g:3d},{c.b:3d})")
    return " | ".join(blocks)


def _enable_windows_ansi() -> None:
    if os.name == "nt":
        os.system("")


def _run_test_pattern(transport: KeyboardTransport, brightness: Brightness) -> None:
    patterns: list[tuple[str, ZoneColors]] = [
        (
            "4-Zone Rainbow (Red / Green / Blue / Cyan)",
            (
                RGBColor(255, 0, 0),
                RGBColor(0, 255, 0),
                RGBColor(0, 80, 255),
                RGBColor(0, 255, 220),
            ),
        ),
        (
            "Warm Amber Pulse",
            (
                RGBColor(255, 90, 0),
                RGBColor(255, 160, 0),
                RGBColor(255, 160, 0),
                RGBColor(255, 90, 0),
            ),
        ),
        ("Cool Cyan-Magenta Split", COLOR_PRESETS["cyberpunk"]),
    ]
    transport.open()
    try:
        for label, zones in patterns:
            print(f"Sending test pattern: {label}")
            transport.send_report(
                build_feature_report(zones, effect=EffectMode.STATIC, brightness=brightness)
            )
            time.sleep(1.0)
    finally:
        transport.close()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="loq-screen-rgb",
        description="Screen-sync, Movie Cinema, Music, CPU, and Ambient RGB suite for Lenovo LOQ/Legion.",
    )
    parser.add_argument("--list-devices", action="store_true", help="List detected HID devices & monitors")
    parser.add_argument("--list-presets", action="store_true", help="List built-in color presets")
    parser.add_argument("--test-pattern", action="store_true", help="Run a 3-second RGB zone test pattern")
    parser.add_argument("--set", metavar="COLOR", help="Set static color (R,G,B or 4 ';' separated colors)")
    parser.add_argument("--flash", metavar="COLOR", help="Flash keyboard 3x with COLOR as an alert")
    parser.add_argument("--preset", choices=tuple(COLOR_PRESETS.keys()), default=None, help="Apply a static color preset")
    parser.add_argument("--combo", choices=tuple(SMART_COMBOS.keys()), default=None, help="Apply a multi-setting smart combo")
    parser.add_argument("--off", action="store_true", help="Turn off keyboard backlight and exit")
    parser.add_argument("--dry-run", action="store_true", help="Do not write to keyboard HID hardware")
    parser.add_argument("--preview", action="store_true", help="Show live RGB preview in terminal")
    parser.add_argument("--tray", action="store_true", help="Show Windows system tray control icon")
    parser.add_argument("--gui", action="store_true", help="Open dark-mode Control Panel window")
    parser.add_argument(
        "--startup",
        choices=("on", "off", "status"),
        default=None,
        help="Configure or inspect Windows startup auto-launch",
    )

    parser.add_argument("--fps", type=float, default=None, help="Target updates per second")
    parser.add_argument("--brightness", type=int, choices=(1, 2), default=None, help="1=Low, 2=High")
    parser.add_argument("--mode", choices=ALL_MODES, default=None, help="Active lighting mode")
    parser.add_argument("--saturation", type=float, default=None, help="Saturation multiplier")
    parser.add_argument("--gamma", type=float, default=None, help="Brightness gamma curve")
    parser.add_argument("--min-brightness", type=float, default=None, help="Floor brightness 0..1")
    parser.add_argument("--smoothing", type=float, default=None, help="Temporal smoothing 0..1")
    parser.add_argument("--crop-top", type=float, default=None, help="Ignore top screen fraction")
    parser.add_argument("--crop-bottom", type=float, default=None, help="Ignore bottom fraction")
    parser.add_argument("--delta", type=int, default=None, help="Minimum channel change to send HID report")
    parser.add_argument("--speed", type=int, choices=(1, 2, 3, 4), default=None, help="Hardware effect speed")
    parser.add_argument("--wave-speed", type=float, default=None, help="Wave/ripple animation speed multiplier (0.35..3.0)")
    parser.add_argument("--wave-dir", choices=("left", "right"), default=None, help="Hardware wave direction")
    parser.add_argument(
        "--typing-color-shift",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Cycle colors automatically on continuous typing",
    )
    parser.add_argument(
        "--battery-saver",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Auto-dim & throttle FPS when running on battery",
    )
    parser.add_argument(
        "--night-mode",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Warm eye-comfort tint + Low brightness",
    )
    parser.add_argument(
        "--idle-off",
        type=int,
        default=None,
        help="Turn off keyboard after N seconds of inactivity (0=disabled)",
    )
    parser.add_argument(
        "--hotkeys",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Enable Ctrl+Alt+F11 (Next Mode) and Ctrl+Alt+F12 (Pause) in tray mode",
    )
    parser.add_argument(
        "--auto-profiles",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Automatically switch mode based on active foreground app",
    )
    parser.add_argument(
        "--smart-switch",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Auto-detect movies, music/background audio, gaming, and typing",
    )
    parser.add_argument("--timer", type=float, default=None, help="Start Focus timer for N minutes")
    parser.add_argument("--monitor", type=int, default=None, help="Monitor index (0=primary, -1=all monitors)")
    parser.add_argument("--vid", type=lambda s: int(s, 0), default=DEFAULT_VID, help="USB VID (default: 0x048D)")
    parser.add_argument("--pid", type=lambda s: int(s, 0), default=DEFAULT_PID, help="USB PID (default: 0xC993)")
    parser.add_argument("--exit-mode", choices=("keep", "off", "color"), default=None, help="Action on exit")
    parser.add_argument("--exit-color", default=None, help="Color for --exit-mode color")
    parser.add_argument("--config", type=Path, default=None, help="Custom config JSON path")
    parser.add_argument("--no-config", action="store_true", help="Do not load or save persistent config")
    parser.add_argument("--frames", type=int, default=None, help="Stop after N frames (optional)")
    return parser


def _terminate_previous_tray_instances() -> None:
    """Close any older background LOQ Keyboard RGB tray/GUI process so HID writes never collide."""
    if os.name != "nt":
        return
    try:
        u32 = ctypes.WinDLL("user32", use_last_error=True)
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        u32.FindWindowExW.restype = wintypes.HWND
        u32.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
        u32.GetWindowThreadProcessId.restype = wintypes.DWORD
        u32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        u32.PostMessageW.restype = wintypes.BOOL
        u32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        k32.OpenProcess.restype = wintypes.HANDLE
        k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k32.WaitForSingleObject.restype = wintypes.DWORD
        k32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        k32.TerminateProcess.restype = wintypes.BOOL
        k32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
        k32.CloseHandle.restype = wintypes.BOOL
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
    except (OSError, AttributeError):
        return

    my_pid = os.getpid()
    pids: set[int] = set()
    hwnd = None
    for _ in range(16):
        hwnd = u32.FindWindowExW(None, hwnd, "LoqScreenRgbTrayWindow", None)
        if not hwnd:
            break
        pid = wintypes.DWORD(0)
        u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value and pid.value != my_pid:
            pids.add(int(pid.value))
            u32.PostMessageW(hwnd, 0x0111, 1099, 0)  # _WM_COMMAND _ID_EXIT

    for pid_val in pids:
        # SYNCHRONIZE (0x00100000) | PROCESS_TERMINATE (0x0001)
        hproc = k32.OpenProcess(0x00100001, False, pid_val)
        if not hproc:
            continue
        try:
            if k32.WaitForSingleObject(hproc, 400) != 0:
                k32.TerminateProcess(hproc, 0)
        finally:
            k32.CloseHandle(hproc)


def _send_one_shot_static(
    transport: KeyboardTransport,
    zones: ZoneColors,
    brightness: Brightness,
    night_mode: bool,
) -> None:
    eff_brightness = Brightness.LOW if night_mode else brightness
    eff_zones = apply_white_balance(zones, _NIGHT_WARM_BALANCE) if night_mode else zones
    transport.open()
    try:
        transport.send_report(
            build_feature_report(eff_zones, effect=EffectMode.STATIC, brightness=eff_brightness)
        )
    finally:
        transport.close()


def main(
    argv: Sequence[str] | None = None,
    *,
    capturer: ScreenCapturer | None = None,
    transport: KeyboardTransport | None = None,
    audio_meter: AudioPeakReader | None = None,
    power_monitor: PowerMonitor | None = None,
    cpu_monitor: CpuMonitor | None = None,
    idle_monitor: IdleMonitor | None = None,
    key_reader: KeyActivityReader | None = None,
    app_reader: ForegroundAppReader | None = None,
) -> int:
    args = build_parser().parse_args(argv)

    if args.list_presets:
        for name, zones in COLOR_PRESETS.items():
            hexs = " ".join(f"#{z.r:02X}{z.g:02X}{z.b:02X}" for z in zones)
            print(f"  {name:<11} {hexs}")
        return 0

    if args.startup is not None:
        if args.startup == "on":
            print(f"Windows startup enabled: {set_startup_enabled(True)}")
        elif args.startup == "off":
            print(f"Windows startup enabled: {set_startup_enabled(False)}")
        else:
            print(f"Windows startup enabled: {is_startup_enabled()}")
        return 0

    saved = AppConfig() if args.no_config else load_config(args.config)
    mode: SamplingMode = (
        args.mode
        if args.mode in ALL_MODES
        else (saved.mode if saved.mode in ALL_MODES else "vibrant")  # type: ignore[assignment]
    )
    brightness = Brightness(args.brightness if args.brightness is not None else saved.brightness)

    if args.list_devices:
        devices = enumerate_lighting_devices(vid=args.vid, pids=None)
        print(f"Found {len(devices)} matching ITE 4-zone RGB HID device(s):")
        for dev in devices:
            print(
                f"  VID=0x{dev.vid:04X} PID=0x{dev.pid:04X} UP=0x{dev.usage_page:04X} "
                f"U=0x{dev.usage:04X} FeatLen={dev.feature_report_length}\n  Path: {dev.path}"
            )
        monitors = list_monitors()
        print(f"Found {len(monitors)} active monitor(s):")
        for m in monitors:
            print(f"  [{m.index}] {m.width}x{m.height} @ ({m.left}, {m.top})")
        return 0

    if transport is None:
        if (args.gui or args.tray) and not args.dry_run:
            _terminate_previous_tray_instances()
            repair_startup_entry()
        transport = (
            DryRunTransport()
            if args.dry_run
            else WindowsHidTransport(vid=args.vid, pid=None if args.pid == DEFAULT_PID else args.pid)
        )

    if args.off:
        transport.open()
        try:
            transport.send_report(build_off_report())
        finally:
            transport.close()
        return 0

    night_mode = saved.night_mode if args.night_mode is None else args.night_mode

    if args.set:
        _send_one_shot_static(transport, parse_zones_arg(args.set), brightness, night_mode)
        return 0

    if args.flash:
        flash_c = parse_color_arg(args.flash)
        eff_b = Brightness.LOW if night_mode else brightness
        transport.open()
        try:
            for _ in range(3):
                transport.send_report(
                    build_feature_report((flash_c,) * 4, effect=EffectMode.STATIC, brightness=eff_b)
                )
                time.sleep(0.18)
                transport.send_report(build_off_report())
                time.sleep(0.14)
        finally:
            transport.close()
        return 0

    if args.preset and not args.gui and not args.tray:
        _send_one_shot_static(transport, COLOR_PRESETS[args.preset], brightness, night_mode)
        return 0

    if args.test_pattern:
        _run_test_pattern(transport, brightness)
        return 0

    static_zones = COLOR_PRESETS[args.preset] if args.preset else saved.get_static_zones()
    if args.preset and args.mode is None:
        mode = "static"

    sampler_cfg = SamplerConfig(
        mode=mode,
        crop_top=saved.crop_top if args.crop_top is None else args.crop_top,
        crop_bottom=saved.crop_bottom if args.crop_bottom is None else args.crop_bottom,
        saturation_boost=saved.saturation if args.saturation is None else args.saturation,
        gamma=saved.gamma if args.gamma is None else args.gamma,
        min_brightness=saved.min_brightness if args.min_brightness is None else args.min_brightness,
        smoothing=saved.smoothing if args.smoothing is None else args.smoothing,
    )
    sync_cfg = SyncConfig(
        fps=saved.fps if args.fps is None else args.fps,
        brightness=brightness,
        delta_threshold=saved.delta if args.delta is None else args.delta,
        battery_saver=saved.battery_saver if args.battery_saver is None else args.battery_saver,
        night_mode=night_mode,
        idle_timeout_sec=(
            saved.idle_timeout_sec if args.idle_off is None else max(0, int(args.idle_off))
        ),
        hotkeys=saved.hotkeys if args.hotkeys is None else args.hotkeys,
        auto_profiles=(
            saved.auto_profiles if args.auto_profiles is None else args.auto_profiles
        ),
        smart_switch=(
            saved.smart_switch if args.smart_switch is None else args.smart_switch
        ),
        app_profiles=dict(saved.app_profiles),
        effect_speed=saved.effect_speed if args.speed is None else args.speed,
        wave_speed=max(0.35, min(3.0, saved.wave_speed if args.wave_speed is None else args.wave_speed)),
        wave_direction=(args.wave_dir or saved.wave_direction),  # type: ignore[arg-type]
        typing_color_shift=(
            saved.typing_color_shift
            if args.typing_color_shift is None
            else args.typing_color_shift
        ),
        static_zones=static_zones,
        exit_mode=(args.exit_mode or saved.exit_mode),  # type: ignore[arg-type]
        exit_color=parse_color_arg(args.exit_color) if args.exit_color else saved.get_exit_color(),
    )

    monitor_idx = saved.monitor if args.monitor is None else args.monitor
    if capturer is None:
        capturer = WindowsGdiCapturer(monitor=monitor_idx)
    if power_monitor is None:
        power_monitor = WindowsPowerMonitor()

    engine = ScreenRgbEngine(
        capturer,
        transport,
        sampler_cfg,
        sync_cfg,
        audio_meter=audio_meter,
        power_monitor=power_monitor,
        cpu_monitor=cpu_monitor,
        idle_monitor=idle_monitor,
        key_reader=key_reader,
        app_reader=app_reader,
        config_path=args.config,
        persist_config=not args.no_config,
    )
    if args.timer is not None and args.timer > 0:
        engine.start_timer(args.timer, "Focus")
    if args.combo:
        engine.apply_smart_combo(args.combo)

    gui_controller = None

    def _exit_all() -> None:
        engine.stop()
        if gui_controller is not None:
            gui_controller.close()

    def _open_gui() -> None:
        nonlocal gui_controller
        from .gui import launch_control_panel_async

        if gui_controller is None:
            gui_controller = launch_control_panel_async(
                engine,
                on_window_close=(lambda: None) if args.tray else engine.stop,
            )
        else:
            gui_controller.show()

    tray_icon = None
    if args.tray:
        from .tray import TrayCallbacks, WindowsTrayIcon

        tray_icon = WindowsTrayIcon(
            TrayCallbacks(
                is_paused=lambda: engine.is_paused,
                toggle_pause=engine.toggle_pause,
                get_mode=lambda: engine.get_snapshot().mode,
                set_mode=engine.set_mode,
                cycle_mode=engine.cycle_mode,
                get_brightness=lambda: engine.get_snapshot().brightness,
                set_brightness=engine.set_brightness,
                get_battery_saver=lambda: engine.get_snapshot().battery_saver,
                set_battery_saver=engine.set_battery_saver,
                get_night_mode=lambda: engine.get_snapshot().night_mode,
                set_night_mode=engine.set_night_mode,
                get_smart_switch=lambda: engine.get_snapshot().smart_switch,
                set_smart_switch=engine.set_smart_switch,
                get_typing_color_shift=lambda: engine.get_snapshot().typing_color_shift,
                set_typing_color_shift=engine.set_typing_color_shift,
                enable_hotkeys=sync_cfg.hotkeys,
                open_gui=_open_gui,
                is_startup_enabled=is_startup_enabled,
                set_startup_enabled=set_startup_enabled,
                on_exit=_exit_all,
            )
        )
        tray_icon.start()

    if args.preview:
        _enable_windows_ansi()
        print("Syncing keyboard lighting... Press Ctrl+C to stop.")

    def _on_frame(zones: ZoneColors) -> None:
        if args.preview:
            sys.stdout.write("\r" + format_ansi_preview(zones) + "   ")
            sys.stdout.flush()

    if args.gui:
        from .gui import ControlPanelWindow

        worker = threading.Thread(
            target=lambda: engine.run(
                max_frames=args.frames, on_frame=_on_frame if args.preview else None
            ),
            name="loq-rgb-engine",
            daemon=True,
        )
        worker.start()
        try:
            panel = ControlPanelWindow(engine, hide_on_close=args.tray)
            gui_controller = panel
            panel.mainloop()
        finally:
            engine.stop()
            worker.join(timeout=2.0)
            if tray_icon is not None:
                tray_icon.stop()
            if args.preview:
                print()
        return 0

    try:
        engine.run(max_frames=args.frames, on_frame=_on_frame if args.preview else None)
    finally:
        if gui_controller is not None:
            gui_controller.close()
        if tray_icon is not None:
            tray_icon.stop()
        if args.preview:
            print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
