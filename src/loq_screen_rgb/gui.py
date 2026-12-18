"""Dark-mode 3-tab Tkinter Control Panel Studio for LOQ Screen RGB."""

from __future__ import annotations

import colorsys
import random
import threading
import time
import tkinter as tk
from dataclasses import dataclass
from tkinter import colorchooser, ttk
from typing import Callable, Literal

from .app import ScreenRgbEngine
from .color_math import ALL_MODES, COLOR_PRESETS, SMART_COMBOS, SamplingMode
from .config import is_startup_enabled, set_startup_enabled
from .protocol import Brightness, RGBColor, ZoneColors

_BG = "#0b0f17"
_CARD = "#131924"
_CARD_BORDER = "#243044"
_BTN_BG = "#1d2636"
_ACCENT = "#38bdf8"
_ACCENT_TEXT = "#081018"
_TEXT = "#f1f5f9"
_MUTED = "#94a3b8"

_LIVE_MODES: tuple[tuple[str, SamplingMode], ...] = (
    ("Vibrant", "vibrant"),
    ("Dominant", "dominant"),
    ("Average", "average"),
    ("Ambient Halo", "ambient"),
    ("Movie Cinema", "movie"),
    ("Music Pulse", "music"),
    ("Typing Ripple", "typing"),
    ("Key Shockwave", "key-wave"),
    ("Wave on Click", "click-wave"),
    ("Typing Combo", "combo"),
    ("Typewriter", "typewriter"),
    ("Heatmap", "heatmap"),
    ("Lock Keys", "locks"),
    ("FPS Gaming", "gaming"),
    ("CPU Load", "cpu"),
    ("Battery Gauge", "battery"),
)
_ANIM_MODES: tuple[tuple[str, SamplingMode], ...] = (
    ("Ambient Drift", "ambient-drift"),
    ("Rainbow Wave", "rainbow"),
    ("Fireplace", "fire"),
    ("Matrix Rain", "matrix"),
    ("Police Strobe", "police"),
    ("Circadian", "circadian"),
    ("KITT Scanner", "scanner"),
    ("Sonar Radar", "radar"),
    ("Aurora Wave", "aurora-wave"),
    ("Heartbeat", "heartbeat"),
    ("Storm", "storm"),
    ("Zen Breath", "zen"),
    ("Hue Breath", "breath-cycle"),
    ("Static", "static"),
    ("HW Wave", "hw-wave"),
    ("HW Breath", "hw-breath"),
    ("HW Smooth", "hw-smooth"),
    ("Lights Off", "off"),
)
_MODE_BUTTONS: tuple[tuple[str, SamplingMode], ...] = _LIVE_MODES + _ANIM_MODES
_IDLE_OPTIONS: tuple[int, ...] = (0, 120, 300, 600)
_SWATCH_COLORS: tuple[tuple[str, RGBColor], ...] = (
    ("Cyan", RGBColor(0, 220, 255)),
    ("Blue", RGBColor(30, 110, 255)),
    ("Purple", RGBColor(165, 55, 255)),
    ("Magenta", RGBColor(255, 20, 175)),
    ("Red", RGBColor(255, 30, 45)),
    ("Orange", RGBColor(255, 115, 20)),
    ("Gold", RGBColor(255, 195, 0)),
    ("Lime", RGBColor(135, 255, 30)),
    ("Emerald", RGBColor(0, 235, 125)),
    ("Ice", RGBColor(210, 240, 255)),
    ("Warm", RGBColor(255, 190, 120)),
    ("Off", RGBColor(0, 0, 0)),
)
# Full Lenovo LOQ 15/16 QWERTY + Inverted-T Arrows + 2u-Tall Numpad layout
@dataclass(frozen=True, slots=True)
class _KeySpec:
    label: str
    x: float
    row: int
    w: float
    h: float
    zone: int


_ROW_Y_OFFSETS: tuple[float, ...] = (0.0, 0.96, 1.96, 2.96, 3.96, 4.96)
_KEYBOARD_TOTAL_W = 19.95
_KEYBOARD_TOTAL_H = 5.96
_ZONE_STRIP_BOUNDS: tuple[tuple[int, float, float], ...] = (
    (0, 0.0, 4.75),
    (1, 4.75, 9.25),
    (2, 9.25, 13.65),
    (3, 13.65, _KEYBOARD_TOTAL_W),
)


def _build_loq_keyboard_layout() -> tuple[_KeySpec, ...]:
    specs: list[_KeySpec] = []

    def add_row(row_idx: int, items: tuple[tuple[str, float, int], ...], *, x0: float = 0.0, h: float = 1.0) -> None:
        x = x0
        for label, w, z_idx in items:
            specs.append(_KeySpec(label=label, x=x, row=row_idx, w=w, h=h, zone=z_idx))
            x += w

    np_x = 15.95
    add_row(
        0,
        (
            ("Esc", 1.0, 0), ("F1", 1.0, 0), ("F2", 1.0, 0), ("F3", 1.0, 0),
            ("F4", 1.0, 1), ("F5", 1.0, 1), ("F6", 1.0, 1), ("F7", 1.0, 1),
            ("F8", 1.0, 2), ("F9", 1.0, 2), ("F10", 1.0, 2), ("F11", 1.0, 2),
            ("F12", 1.0, 3), ("PrtSc", 1.0, 3), ("Del", 1.0, 3),
        ),
        h=0.80,
    )
    add_row(0, (("Home", 1.0, 3), ("End", 1.0, 3), ("PgUp", 1.0, 3), ("PgDn", 1.0, 3)), x0=np_x, h=0.80)

    add_row(
        1,
        (
            ("`", 1.0, 0), ("1", 1.0, 0), ("2", 1.0, 0), ("3", 1.0, 0),
            ("4", 1.0, 1), ("5", 1.0, 1), ("6", 1.0, 1), ("7", 1.0, 1), ("8", 1.0, 1),
            ("9", 1.0, 2), ("0", 1.0, 2), ("-", 1.0, 2), ("=", 1.0, 2), ("Bksp", 2.0, 3),
        ),
    )
    add_row(1, (("Num", 1.0, 3), ("/", 1.0, 3), ("*", 1.0, 3), ("-", 1.0, 3)), x0=np_x)

    add_row(
        2,
        (
            ("Tab", 1.5, 0), ("Q", 1.0, 0), ("W", 1.0, 0), ("E", 1.0, 0),
            ("R", 1.0, 1), ("T", 1.0, 1), ("Y", 1.0, 1), ("U", 1.0, 1),
            ("I", 1.0, 2), ("O", 1.0, 2), ("P", 1.0, 2), ("[", 1.0, 2), ("]", 1.0, 2), ("\\", 1.5, 3),
        ),
    )
    add_row(2, (("7", 1.0, 3), ("8", 1.0, 3), ("9", 1.0, 3)), x0=np_x)
    specs.append(_KeySpec(label="+", x=np_x + 3.0, row=2, w=1.0, h=2.0, zone=3))

    add_row(
        3,
        (
            ("Caps", 1.75, 0), ("A", 1.0, 0), ("S", 1.0, 0), ("D", 1.0, 0),
            ("F", 1.0, 1), ("G", 1.0, 1), ("H", 1.0, 1), ("J", 1.0, 1),
            ("K", 1.0, 2), ("L", 1.0, 2), (";", 1.0, 2), ("'", 1.0, 2), ("Enter", 2.25, 3),
        ),
    )
    add_row(3, (("4", 1.0, 3), ("5", 1.0, 3), ("6", 1.0, 3)), x0=np_x)

    add_row(
        4,
        (
            ("Shift", 2.25, 0), ("Z", 1.0, 0), ("X", 1.0, 0), ("C", 1.0, 0),
            ("V", 1.0, 1), ("B", 1.0, 1), ("N", 1.0, 1), ("M", 1.0, 1),
            (",", 1.0, 2), (".", 1.0, 2), ("/", 1.0, 2), ("Shift", 1.30, 2),
        ),
    )
    specs.append(_KeySpec(label="^", x=13.70, row=4, w=0.90, h=1.0, zone=3))
    add_row(4, (("1", 1.0, 3), ("2", 1.0, 3), ("3", 1.0, 3)), x0=np_x)
    specs.append(_KeySpec(label="Ent", x=np_x + 3.0, row=4, w=1.0, h=2.0, zone=3))

    add_row(
        5,
        (
            ("Ctrl", 1.25, 0), ("Fn", 1.0, 0), ("Win", 1.0, 0), ("Alt", 1.0, 0),
            ("Space", 5.75, 1), ("Alt", 1.25, 2), ("Ctrl", 1.25, 2),
        ),
    )
    specs.append(_KeySpec(label="<", x=12.75, row=5, w=0.90, h=1.0, zone=3))
    specs.append(_KeySpec(label="v", x=13.70, row=5, w=0.90, h=1.0, zone=3))
    specs.append(_KeySpec(label=">", x=14.65, row=5, w=0.90, h=1.0, zone=3))
    add_row(5, (("0", 2.0, 3), (".", 1.0, 3)), x0=np_x)
    return tuple(specs)


_KEYBOARD_SPECS: tuple[_KeySpec, ...] = _build_loq_keyboard_layout()


def _rgb_hex(c: RGBColor) -> str:
    return f"#{c.r:02x}{c.g:02x}{c.b:02x}"


def _blend_color(a: RGBColor, b: RGBColor, t: float) -> RGBColor:
    f = max(0.0, min(1.0, float(t)))
    return RGBColor(
        round(a.r + (b.r - a.r) * f),
        round(a.g + (b.g - a.g) * f),
        round(a.b + (b.b - a.b) * f),
    ).clamped()


def _contrast_fg(c: RGBColor) -> str:
    luma = 0.299 * c.r + 0.587 * c.g + 0.114 * c.b
    return "#081018" if luma > 135 else "#f1f5f9"


def _interpolate_gradient(start: RGBColor, end: RGBColor) -> ZoneColors:
    return (
        _blend_color(start, end, 0.0),
        _blend_color(start, end, 1.0 / 3.0),
        _blend_color(start, end, 2.0 / 3.0),
        _blend_color(start, end, 1.0),
    )


def _format_idle(sec: int) -> str:
    return "Idle Off: Never" if sec <= 0 else f"Idle Off: {sec // 60}m"


@dataclass(slots=True)
class _KbdKeyNode:
    spec: _KeySpec
    glow_id: int
    cap_id: int
    txt_id: int
    x0: float = 0.0
    y0: float = 0.0
    x1: float = 0.0
    y1: float = 0.0


@dataclass(slots=True)
class _ZoneStripNode:
    zone: int
    rect_id: int
    bar_id: int
    txt_id: int
    x0: float = 0.0
    y0: float = 0.0
    x1: float = 0.0
    y1: float = 0.0


class ControlPanelWindow:
    """Interactive 3-tab dark-mode settings and live preview window."""

    def __init__(
        self,
        engine: ScreenRgbEngine,
        *,
        hide_on_close: bool = True,
        on_window_close: Callable[[], None] | None = None,
    ) -> None:
        self._engine = engine
        self._hide_on_close = hide_on_close
        self._on_window_close = on_window_close
        self._closed = False
        self._syncing_ui = True

        self.root = tk.Tk()
        self.root.title("LOQ Keyboard RGB")
        self.root.configure(bg=_BG)
        self.root.resizable(True, True)
        self.root.minsize(920, 680)
        self.root.geometry("1180x780")
        try:
            self.root.state("zoomed")
        except tk.TclError:
            pass
        self._is_fullscreen = False
        self.root.bind("<F11>", lambda _e: self._toggle_fullscreen())
        self.root.bind("<Escape>", lambda _e: self._exit_fullscreen())
        self.root.protocol("WM_DELETE_WINDOW", self._handle_close)

        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure("TNotebook", background=_BG, borderwidth=0)
        style.configure(
            "TNotebook.Tab",
            background=_BTN_BG,
            foreground=_MUTED,
            padding=[12, 6],
            borderwidth=0,
            font=("Segoe UI", 9, "bold"),
        )
        style.map(
            "TNotebook.Tab",
            background=[("selected", _CARD)],
            foreground=[("selected", _ACCENT)],
        )

        self._mode_buttons: dict[SamplingMode, tk.Button] = {}
        self._zone_rects: list[int] = []
        self._zone_labels: list[int] = []
        self._static_buttons: list[tk.Button] = []
        self._kbd_nodes: list[_KbdKeyNode] = []
        self._zone_strips: list[_ZoneStripNode] = []
        self._kbd_ripples: list[tuple[int, float, float, float, str]] = []
        self._kbd_hover_idx: int | None = None
        self._kbd_last_drag_zone: int | None = None
        self._kbd_unit_px = 42.0
        self._last_ui_sig: object = None
        self._last_synced_mode: SamplingMode | None = None
        self._last_rendered_kbd: tuple[ZoneColors, int | None] | None = None
        self._brush_color = RGBColor(0, 220, 255)
        self._grad_start = RGBColor(0, 220, 255)
        self._grad_end = RGBColor(255, 20, 175)
        self._recent_colors: list[RGBColor] = [
            RGBColor(0, 220, 255),
            RGBColor(255, 20, 175),
            RGBColor(0, 235, 125),
            RGBColor(255, 195, 0),
            RGBColor(165, 55, 255),
        ]
        self._studio_action_buttons: dict[str, tk.Button] = {}
        self._studio_preset_buttons: dict[str, tk.Button] = {}
        self._swatch_buttons: list[tuple[RGBColor, tk.Button]] = []
        self._recent_buttons: list[tk.Button] = []
        self._shockwave_on_click_var = tk.BooleanVar(value=True)
        self._kbd_action_var = tk.StringVar(value="click-wave")
        self._studio_hint_var = tk.StringVar(
            value="Click any key to ripple waves across all zones  |  Right-click key: Zone Off"
        )
        self._wave_speed_label_var = tk.StringVar(value="1.0x")

        self._status_var = tk.StringVar(value="Active")
        self._timer_var = tk.StringVar(value="Timer: Off")
        self._active_app_var = tk.StringVar(value="Active App: (checking...)")
        self._pause_var = tk.BooleanVar(value=False)
        self._battery_var = tk.BooleanVar(value=True)
        self._night_var = tk.BooleanVar(value=False)
        self._auto_prof_var = tk.BooleanVar(value=False)
        self._smart_switch_var = tk.BooleanVar(value=False)
        self._typing_color_shift_var = tk.BooleanVar(value=False)
        self._startup_var = tk.BooleanVar(value=is_startup_enabled())

        self._build_ui()
        self._pull_snapshot_to_controls()
        self._syncing_ui = False
        self._schedule_refresh()

    def _make_card(self, parent: tk.Misc, *, expand: bool = False) -> tk.Frame:
        frame = tk.Frame(
            parent, bg=_CARD, highlightbackground=_CARD_BORDER, highlightthickness=1
        )
        frame.pack(fill="both" if expand else "x", expand=expand, padx=14, pady=6)
        return frame

    def _toggle_fullscreen(self) -> None:
        self._is_fullscreen = not self._is_fullscreen
        self.root.attributes("-fullscreen", self._is_fullscreen)
        self._fs_btn.configure(
            text="Exit Fullscreen (F11)" if self._is_fullscreen else "Fullscreen (F11)"
        )

    def _exit_fullscreen(self) -> None:
        if self._is_fullscreen:
            self._toggle_fullscreen()

    def _layout_preview_canvas(self, width: int) -> None:
        w = max(460, int(width))
        gap = 10
        cell_w = max(80.0, (w - gap * 5) / 4.0)
        for i in range(4):
            x0 = gap + i * (cell_w + gap)
            self._preview_canvas.coords(self._zone_rects[i], x0, 6, x0 + cell_w, 42)
            self._preview_canvas.coords(self._zone_labels[i], x0 + cell_w / 2.0, 52)

    def _layout_keyboard_canvas(self, width: int, height: int) -> None:
        w = max(560, int(width))
        h = max(240, int(height))
        strip_h = 24.0
        strip_gap = 10.0
        unit_px = max(
            24.0,
            min(
                74.0,
                (w - 48.0) / _KEYBOARD_TOTAL_W,
                (h - strip_h - strip_gap - 34.0) / _KEYBOARD_TOTAL_H,
            ),
        )
        self._kbd_unit_px = unit_px
        total_w = _KEYBOARD_TOTAL_W * unit_px
        total_h = _KEYBOARD_TOTAL_H * unit_px
        x_start = max(20.0, (w - total_w) / 2.0)
        strip_y0 = max(8.0, (h - (strip_h + strip_gap + total_h)) / 2.0)
        deck_y0 = strip_y0 + strip_h + strip_gap

        self._kbd_canvas.coords(
            self._kbd_deck_id,
            x_start - 12.0,
            deck_y0 - 9.0,
            x_start + total_w + 12.0,
            deck_y0 + total_h + 9.0,
        )
        div_x = x_start + 15.72 * unit_px
        self._kbd_canvas.coords(
            self._kbd_div_id, div_x, deck_y0 - 2.0, div_x, deck_y0 + total_h + 2.0
        )

        for strip, (_z, ux0, ux1) in zip(self._zone_strips, _ZONE_STRIP_BOUNDS, strict=True):
            sx0 = x_start + ux0 * unit_px + 2.0
            sx1 = x_start + ux1 * unit_px - 2.0
            sy0 = strip_y0
            sy1 = strip_y0 + strip_h
            strip.x0, strip.y0, strip.x1, strip.y1 = sx0, sy0, sx1, sy1
            self._kbd_canvas.coords(strip.rect_id, sx0, sy0, sx1, sy1)
            self._kbd_canvas.coords(strip.bar_id, sx0, sy1 - 4.0, sx1, sy1)
            self._kbd_canvas.coords(strip.txt_id, (sx0 + sx1) / 2.0, (sy0 + sy1 - 4.0) / 2.0)

        gap = max(3.0, unit_px * 0.085)
        glow_pad = max(1.5, unit_px * 0.04)
        base_font = max(7, min(11, int(unit_px * 0.22)))
        for node in self._kbd_nodes:
            spec = node.spec
            kx0 = x_start + spec.x * unit_px
            ky0 = deck_y0 + _ROW_Y_OFFSETS[spec.row] * unit_px
            kx1 = kx0 + spec.w * unit_px - gap
            ky1 = ky0 + spec.h * unit_px - gap
            node.x0, node.y0, node.x1, node.y1 = kx0, ky0, kx1, ky1
            self._kbd_canvas.coords(
                node.glow_id, kx0 - glow_pad, ky0 - glow_pad, kx1 + glow_pad, ky1 + glow_pad
            )
            self._kbd_canvas.coords(node.cap_id, kx0, ky0, kx1, ky1)
            self._kbd_canvas.coords(node.txt_id, (kx0 + kx1) / 2.0, (ky0 + ky1) / 2.0)
            sz = base_font - 1 if len(spec.label) >= 4 and spec.w <= 1.2 else base_font
            self._kbd_canvas.itemconfigure(node.txt_id, font=("Segoe UI", max(6, sz), "bold"))

    def _build_ui(self) -> None:
        # Top Live 4-Zone Preview Bar (always visible above tabs)
        top_card = self._make_card(self.root)
        hdr = tk.Frame(top_card, bg=_CARD)
        hdr.pack(fill="x", padx=14, pady=(10, 4))
        tk.Label(
            hdr, text="LOQ Keyboard RGB", bg=_CARD, fg=_TEXT, font=("Segoe UI", 13, "bold")
        ).pack(side="left")
        self._fs_btn = tk.Button(
            hdr,
            text="Fullscreen (F11)",
            relief="flat",
            bg=_BTN_BG,
            fg=_TEXT,
            cursor="hand2",
            font=("Segoe UI", 8, "bold"),
            padx=10,
            pady=3,
            command=self._toggle_fullscreen,
        )
        self._fs_btn.pack(side="right", padx=(8, 0))
        tk.Button(
            hdr,
            text="Turn Lights Off",
            relief="flat",
            bg="#7f1d1d",
            fg="#fef2f2",
            cursor="hand2",
            font=("Segoe UI", 8, "bold"),
            padx=10,
            pady=3,
            command=lambda: self._select_mode("off"),
        ).pack(side="right", padx=(10, 0))
        tk.Label(
            hdr, textvariable=self._status_var, bg=_CARD, fg=_ACCENT, font=("Segoe UI", 10, "bold")
        ).pack(side="right")

        self._preview_canvas = tk.Canvas(
            top_card, width=880, height=62, bg=_BG, highlightthickness=0
        )
        self._preview_canvas.pack(fill="x", padx=14, pady=(0, 10))
        for i in range(4):
            rect = self._preview_canvas.create_rectangle(
                0, 6, 100, 42, fill="#1f2937", outline="#334155", width=1
            )
            lbl = self._preview_canvas.create_text(
                50, 52, text=f"Zone {i + 1}", fill=_MUTED, font=("Segoe UI", 8, "bold")
            )
            self._zone_rects.append(rect)
            self._zone_labels.append(lbl)
        self._layout_preview_canvas(880)
        self._preview_canvas.bind(
            "<Configure>", lambda e: self._layout_preview_canvas(e.width)
        )

        # 4-Tab Notebook
        nb = ttk.Notebook(self.root)
        nb.pack(fill="both", expand=True, padx=12, pady=(0, 10))
        tab_live = tk.Frame(nb, bg=_BG)
        tab_anim = tk.Frame(nb, bg=_BG)
        tab_kbd = tk.Frame(nb, bg=_BG)
        tab_auto = tk.Frame(nb, bg=_BG)
        nb.add(tab_live, text="Live & Sync")
        nb.add(tab_anim, text="Animations & Presets")
        nb.add(tab_kbd, text="Keyboard Studio")
        nb.add(tab_auto, text="Automation & Timer")

        # --- TAB 1: Live & Sync ---
        live_modes = self._make_card(tab_live)
        tk.Label(
            live_modes,
            text="Screen Sync & Live Reactive Modes",
            bg=_CARD,
            fg=_TEXT,
            font=("Segoe UI", 9, "bold"),
        ).pack(anchor="w", padx=12, pady=(8, 4))
        lgrid = tk.Frame(live_modes, bg=_CARD)
        lgrid.pack(fill="x", padx=10, pady=(0, 8))
        for col in range(4):
            lgrid.columnconfigure(col, weight=1)
        for idx, (label, mode_id) in enumerate(_LIVE_MODES):
            btn = tk.Button(
                lgrid,
                text=label,
                width=12,
                relief="flat",
                cursor="hand2",
                font=("Segoe UI", 9),
                command=lambda m=mode_id: self._select_mode(m),
            )
            btn.grid(row=idx // 4, column=idx % 4, padx=4, pady=4, sticky="ew")
            self._mode_buttons[mode_id] = btn

        tk.Label(
            live_modes,
            text="Smart Combos (One-Click Profiles)",
            bg=_CARD,
            fg=_MUTED,
            font=("Segoe UI", 8, "bold"),
        ).pack(anchor="w", padx=12, pady=(2, 2))
        crow = tk.Frame(live_modes, bg=_CARD)
        crow.pack(fill="x", padx=10, pady=(0, 8))
        for col in range(4):
            crow.columnconfigure(col, weight=1)
        for idx, (combo_key, spec) in enumerate(SMART_COMBOS.items()):
            tk.Button(
                crow,
                text=str(spec["label"]),
                width=12,
                relief="flat",
                bg=_BTN_BG,
                fg=_TEXT,
                cursor="hand2",
                font=("Segoe UI", 8),
                pady=3,
                command=lambda ck=combo_key: self._apply_combo(ck),
            ).grid(row=idx // 4, column=idx % 4, padx=4, pady=3, sticky="ew")

        sliders_card = self._make_card(tab_live)
        tk.Label(
            sliders_card,
            text="Screen & Cinema Tuning",
            bg=_CARD,
            fg=_TEXT,
            font=("Segoe UI", 9, "bold"),
        ).pack(anchor="w", padx=12, pady=(8, 4))

        self._fps_var = tk.DoubleVar(value=15.0)
        self._smooth_var = tk.DoubleVar(value=0.35)
        self._sat_var = tk.DoubleVar(value=1.35)
        self._gamma_var = tk.DoubleVar(value=0.85)
        self._min_b_var = tk.DoubleVar(value=0.0)
        self._crop_var = tk.DoubleVar(value=0.08)
        self._wave_speed_var = tk.DoubleVar(value=1.0)

        slider_specs: tuple[tuple[str, tk.DoubleVar, float, float, float], ...] = (
            ("FPS", self._fps_var, 4.0, 40.0, 1.0),
            ("Smoothing", self._smooth_var, 0.05, 1.0, 0.05),
            ("Saturation", self._sat_var, 0.5, 2.5, 0.05),
            ("Gamma", self._gamma_var, 0.4, 1.8, 0.05),
            ("Min Glow", self._min_b_var, 0.0, 0.5, 0.02),
            ("Crop Bars", self._crop_var, 0.0, 0.25, 0.01),
            ("Wave Speed", self._wave_speed_var, 0.4, 2.5, 0.1),
        )
        sgrid = tk.Frame(sliders_card, bg=_CARD)
        sgrid.pack(fill="x", padx=12, pady=(0, 8))
        for idx, (label, var, lo, hi, res) in enumerate(slider_specs):
            r, c = idx // 2, (idx % 2) * 2
            tk.Label(
                sgrid, text=label, bg=_CARD, fg=_MUTED, font=("Segoe UI", 9), width=10, anchor="w"
            ).grid(row=r, column=c, sticky="w", pady=2)
            tk.Scale(
                sgrid,
                variable=var,
                from_=lo,
                to=hi,
                resolution=res,
                orient="horizontal",
                length=145,
                bg=_CARD,
                fg=_TEXT,
                troughcolor=_BG,
                highlightthickness=0,
                font=("Segoe UI", 8),
                command=lambda _v: self._on_slider_change(),
            ).grid(row=r, column=c + 1, padx=(0, 10), pady=2)

        quick_card = self._make_card(tab_live)
        qrow = tk.Frame(quick_card, bg=_CARD)
        qrow.pack(fill="x", padx=12, pady=8)
        tk.Label(qrow, text="Brightness:", bg=_CARD, fg=_MUTED, font=("Segoe UI", 9)).pack(
            side="left"
        )
        self._bright_low_btn = tk.Button(
            qrow,
            text="Low",
            width=6,
            relief="flat",
            cursor="hand2",
            command=lambda: self._set_brightness(Brightness.LOW),
        )
        self._bright_low_btn.pack(side="left", padx=(6, 4))
        self._bright_high_btn = tk.Button(
            qrow,
            text="High",
            width=6,
            relief="flat",
            cursor="hand2",
            command=lambda: self._set_brightness(Brightness.HIGH),
        )
        self._bright_high_btn.pack(side="left", padx=(0, 10))
        for text, var, cmd in (
            ("Pause", self._pause_var, self._on_pause_toggle),
            ("Night Mode", self._night_var, self._on_night_toggle),
            ("Battery Saver", self._battery_var, self._on_battery_toggle),
            ("Wave on Click", self._shockwave_on_click_var, self._on_wave_on_click_toggle),
            ("Shift Color on Typing", self._typing_color_shift_var, self._on_typing_color_shift_toggle),
        ):
            tk.Checkbutton(
                qrow,
                text=text,
                variable=var,
                bg=_CARD,
                fg=_TEXT,
                selectcolor=_BG,
                activebackground=_CARD,
                activeforeground=_TEXT,
                font=("Segoe UI", 9),
                command=cmd,
            ).pack(side="left", padx=4)

        srow = tk.Frame(quick_card, bg=_CARD)
        srow.pack(fill="x", padx=12, pady=(0, 8))
        tk.Checkbutton(
            srow,
            text="Smart Switch (Auto-detect Movie, Music/Background Audio, Gaming & Typing)",
            variable=self._smart_switch_var,
            bg=_CARD,
            fg=_ACCENT,
            selectcolor=_BG,
            activebackground=_CARD,
            activeforeground=_ACCENT,
            font=("Segoe UI", 9, "bold"),
            command=self._on_smart_switch_toggle,
        ).pack(side="left")

        # --- TAB 2: Animations & Presets ---
        anim_card = self._make_card(tab_anim)
        tk.Label(
            anim_card,
            text="Software Animations & Zero-CPU Hardware Effects",
            bg=_CARD,
            fg=_TEXT,
            font=("Segoe UI", 9, "bold"),
        ).pack(anchor="w", padx=12, pady=(8, 4))
        agrid = tk.Frame(anim_card, bg=_CARD)
        agrid.pack(fill="x", padx=10, pady=(0, 8))
        for col in range(4):
            agrid.columnconfigure(col, weight=1)
        for idx, (label, mode_id) in enumerate(_ANIM_MODES):
            btn = tk.Button(
                agrid,
                text=label,
                width=12,
                relief="flat",
                cursor="hand2",
                font=("Segoe UI", 9),
                command=lambda m=mode_id: self._select_mode(m),
            )
            btn.grid(row=idx // 4, column=idx % 4, padx=4, pady=4, sticky="ew")
            self._mode_buttons[mode_id] = btn

        hw_row = tk.Frame(anim_card, bg=_CARD)
        hw_row.pack(fill="x", padx=12, pady=(2, 8))
        tk.Label(hw_row, text="HW Speed:", bg=_CARD, fg=_MUTED, font=("Segoe UI", 9)).pack(
            side="left"
        )
        self._speed_var = tk.IntVar(value=2)
        for sp in (1, 2, 3, 4):
            tk.Radiobutton(
                hw_row,
                text=str(sp),
                variable=self._speed_var,
                value=sp,
                bg=_CARD,
                fg=_TEXT,
                selectcolor=_BG,
                activebackground=_CARD,
                command=self._on_hw_speed,
            ).pack(side="left")
        self._wave_btn = tk.Button(
            hw_row,
            text="Wave: Right",
            width=12,
            relief="flat",
            bg=_BTN_BG,
            fg=_TEXT,
            cursor="hand2",
            command=self._toggle_wave_dir,
        )
        self._wave_btn.pack(side="right")

        preset_card = self._make_card(tab_anim)
        tk.Label(
            preset_card,
            text="12 Quick Color Presets & Custom Zone Colors",
            bg=_CARD,
            fg=_TEXT,
            font=("Segoe UI", 9, "bold"),
        ).pack(anchor="w", padx=12, pady=(8, 4))
        pgrid = tk.Frame(preset_card, bg=_CARD)
        pgrid.pack(fill="x", padx=10, pady=(0, 8))
        for col in range(4):
            pgrid.columnconfigure(col, weight=1)
        for idx, name in enumerate(COLOR_PRESETS):
            tk.Button(
                pgrid,
                text=name.title(),
                width=11,
                relief="flat",
                bg=_BTN_BG,
                fg=_TEXT,
                cursor="hand2",
                font=("Segoe UI", 8),
                pady=3,
                command=lambda n=name: self._apply_preset(n),
            ).grid(row=idx // 4, column=idx % 4, padx=4, pady=3, sticky="ew")

        zrow = tk.Frame(preset_card, bg=_CARD)
        zrow.pack(fill="x", padx=12, pady=(2, 10))
        tk.Label(zrow, text="Pick Zone Color:", bg=_CARD, fg=_MUTED, font=("Segoe UI", 9)).pack(
            side="left", padx=(0, 8)
        )
        for idx in range(4):
            btn = tk.Button(
                zrow,
                text=f"Z{idx + 1}",
                width=7,
                relief="flat",
                cursor="hand2",
                command=lambda z=idx: self._pick_zone_color(z),
            )
            btn.pack(side="left", padx=4)
            self._static_buttons.append(btn)

        # --- TAB 3: Keyboard Studio ---
        self._build_keyboard_studio_tab(tab_kbd)

        # --- TAB 4: Automation & Timer ---
        timer_card = self._make_card(tab_auto)
        tk.Label(
            timer_card,
            text="Pomodoro Focus Timer (Flashes Keyboard When Done)",
            bg=_CARD,
            fg=_TEXT,
            font=("Segoe UI", 9, "bold"),
        ).pack(anchor="w", padx=12, pady=(8, 4))
        trow = tk.Frame(timer_card, bg=_CARD)
        trow.pack(fill="x", padx=12, pady=(0, 10))
        for label, mins, tname in (
            ("25m Focus", 25.0, "Focus"),
            ("5m Break", 5.0, "Break"),
            ("15s Test", 0.25, "Focus"),
        ):
            tk.Button(
                trow,
                text=label,
                relief="flat",
                bg=_BTN_BG,
                fg=_TEXT,
                cursor="hand2",
                padx=10,
                pady=3,
                command=lambda m=mins, tn=tname: self._engine.start_timer(m, tn),
            ).pack(side="left", padx=3)
        tk.Button(
            trow,
            text="Stop",
            relief="flat",
            bg=_BTN_BG,
            fg=_MUTED,
            cursor="hand2",
            padx=10,
            pady=3,
            command=self._engine.stop_timer,
        ).pack(side="left", padx=3)
        tk.Label(
            trow, textvariable=self._timer_var, bg=_CARD, fg=_ACCENT, font=("Segoe UI", 9, "bold")
        ).pack(side="right")

        app_card = self._make_card(tab_auto)
        ahdr = tk.Frame(app_card, bg=_CARD)
        ahdr.pack(fill="x", padx=12, pady=(8, 4))
        tk.Checkbutton(
            ahdr,
            text="Auto App Profiles",
            variable=self._auto_prof_var,
            bg=_CARD,
            fg=_TEXT,
            selectcolor=_BG,
            activebackground=_CARD,
            activeforeground=_TEXT,
            font=("Segoe UI", 9, "bold"),
            command=self._on_auto_prof_toggle,
        ).pack(side="left")
        tk.Label(
            ahdr, textvariable=self._active_app_var, bg=_CARD, fg=_MUTED, font=("Segoe UI", 8)
        ).pack(side="right")

        arow = tk.Frame(app_card, bg=_CARD)
        arow.pack(fill="x", padx=12, pady=(0, 6))
        self._app_entry = tk.Entry(arow, width=18, bg=_BG, fg=_TEXT, insertbackground=_TEXT, relief="flat")
        self._app_entry.insert(0, "vlc.exe")
        self._app_entry.pack(side="left", padx=(0, 6))
        self._app_mode_var = tk.StringVar(value="movie")
        om = tk.OptionMenu(arow, self._app_mode_var, *ALL_MODES)
        om.configure(bg=_BTN_BG, fg=_TEXT, highlightthickness=0, relief="flat", font=("Segoe UI", 8))
        om["menu"].configure(bg=_CARD, fg=_TEXT)
        om.pack(side="left", padx=(0, 6))
        tk.Button(
            arow, text="Bind", relief="flat", bg=_ACCENT, fg=_ACCENT_TEXT, padx=8, command=self._bind_app
        ).pack(side="left", padx=2)
        tk.Button(
            arow, text="Remove", relief="flat", bg=_BTN_BG, fg=_TEXT, padx=8, command=self._unbind_app
        ).pack(side="left", padx=2)

        self._profiles_label = tk.Label(
            app_card, text="", bg=_CARD, fg=_MUTED, font=("Segoe UI", 8), justify="left", anchor="w"
        )
        self._profiles_label.pack(fill="x", padx=12, pady=(0, 8))

        sys_card = self._make_card(tab_auto)
        srow = tk.Frame(sys_card, bg=_CARD)
        srow.pack(fill="x", padx=12, pady=8)
        self._idle_btn = tk.Button(
            srow,
            text="Idle Off: Never",
            width=15,
            relief="flat",
            bg=_BTN_BG,
            fg=_TEXT,
            cursor="hand2",
            font=("Segoe UI", 9),
            command=self._cycle_idle_timeout,
        )
        self._idle_btn.pack(side="left")
        tk.Checkbutton(
            srow,
            text="Start with Windows",
            variable=self._startup_var,
            bg=_CARD,
            fg=_TEXT,
            selectcolor=_BG,
            activebackground=_CARD,
            activeforeground=_TEXT,
            font=("Segoe UI", 9),
            command=self._on_startup_toggle,
        ).pack(side="left", padx=12)
        tk.Button(
            srow,
            text="Flash Alert",
            relief="flat",
            bg=_BTN_BG,
            fg=_TEXT,
            cursor="hand2",
            font=("Segoe UI", 8),
            padx=8,
            command=lambda: self._engine.trigger_flash(RGBColor(0, 220, 255), pulses=2),
        ).pack(side="right")

    def _build_keyboard_studio_tab(self, tab_kbd: tk.Frame) -> None:
        kbd_card = self._make_card(tab_kbd, expand=True)
        khdr = tk.Frame(kbd_card, bg=_CARD)
        khdr.pack(fill="x", padx=14, pady=(8, 4))

        title_col = tk.Frame(khdr, bg=_CARD)
        title_col.pack(side="left")
        tk.Label(
            title_col,
            text="Keyboard Studio",
            bg=_CARD,
            fg=_TEXT,
            font=("Segoe UI", 11, "bold"),
        ).pack(anchor="w")
        tk.Label(
            title_col,
            textvariable=self._studio_hint_var,
            bg=_CARD,
            fg=_MUTED,
            font=("Segoe UI", 8),
        ).pack(anchor="w")

        tool_bar = tk.Frame(khdr, bg=_CARD)
        tool_bar.pack(side="right", pady=2)
        tk.Button(
            tool_bar,
            text="Test ▶",
            relief="flat",
            bg="#0e7490",
            fg="#f8fafc",
            cursor="hand2",
            font=("Segoe UI", 8, "bold"),
            padx=7,
            pady=4,
            command=self._test_studio_wave,
        ).pack(side="right", padx=(6, 0))

        for act_label, act_val in (
            ("Eyedropper", "eyedropper"),
            ("Paint Brush", "paint"),
            ("Key Shockwave", "key-wave"),
            ("Wave on Click", "click-wave"),
        ):
            btn = tk.Button(
                tool_bar,
                text=act_label,
                relief="flat",
                bg=_BTN_BG,
                fg=_TEXT,
                cursor="hand2",
                font=("Segoe UI", 8, "bold"),
                padx=7,
                pady=4,
                command=lambda v=act_val: self._set_kbd_action(v),
            )
            btn.pack(side="right", padx=2)
            self._studio_action_buttons[act_val] = btn

        self._kbd_canvas = tk.Canvas(
            kbd_card, width=900, height=320, bg="#070a10", highlightthickness=0
        )
        self._kbd_canvas.pack(fill="both", expand=True, padx=14, pady=(2, 10))
        self._kbd_deck_id = self._kbd_canvas.create_rectangle(
            0, 0, 100, 100, fill="#0d121c", outline="#1e293b", width=2
        )
        self._kbd_div_id = self._kbd_canvas.create_line(
            0, 0, 0, 100, fill="#1e293b", width=1
        )
        for z_idx, _ux0, _ux1 in _ZONE_STRIP_BOUNDS:
            srect = self._kbd_canvas.create_rectangle(
                0, 0, 40, 20, fill="#111620", outline="#283548", width=1
            )
            sbar = self._kbd_canvas.create_rectangle(
                0, 16, 40, 20, fill="#38bdf8", outline="", width=0
            )
            stxt = self._kbd_canvas.create_text(
                20, 9, text=f"Z{z_idx + 1}", fill=_TEXT, font=("Segoe UI", 8, "bold")
            )
            self._zone_strips.append(
                _ZoneStripNode(zone=z_idx, rect_id=srect, bar_id=sbar, txt_id=stxt)
            )

        for spec in _KEYBOARD_SPECS:
            glow = self._kbd_canvas.create_rectangle(0, 0, 20, 20, fill="#0a0e16", outline="")
            cap = self._kbd_canvas.create_rectangle(
                0, 0, 20, 20, fill="#161c26", outline="#283344", width=1
            )
            txt = self._kbd_canvas.create_text(
                10, 10, text=spec.label, fill="#94a3b8", font=("Segoe UI", 8, "bold")
            )
            self._kbd_nodes.append(
                _KbdKeyNode(spec=spec, glow_id=glow, cap_id=cap, txt_id=txt)
            )

        self._layout_keyboard_canvas(900, 320)
        self._kbd_canvas.bind(
            "<Configure>", lambda e: self._layout_keyboard_canvas(e.width, e.height)
        )
        self._kbd_canvas.bind("<Motion>", lambda e: self._on_kbd_canvas_motion(e.x, e.y))
        self._kbd_canvas.bind("<Leave>", lambda _e: self._on_kbd_canvas_leave())
        self._kbd_canvas.bind("<Button-1>", lambda e: self._on_kbd_canvas_click(e.x, e.y))
        self._kbd_canvas.bind("<B1-Motion>", lambda e: self._on_kbd_canvas_drag(e.x, e.y))
        self._kbd_canvas.bind("<ButtonRelease-1>", lambda _e: self._on_kbd_canvas_release())
        self._kbd_canvas.bind("<Button-3>", lambda e: self._on_kbd_canvas_right_click(e.x, e.y))

        # Bottom 2-Column Studio Dock
        dock = tk.Frame(tab_kbd, bg=_BG)
        dock.pack(fill="x", padx=14, pady=(0, 6))
        dock.columnconfigure(0, weight=5, uniform="dock")
        dock.columnconfigure(1, weight=5, uniform="dock")

        paint_card = tk.Frame(
            dock, bg=_CARD, highlightbackground=_CARD_BORDER, highlightthickness=1
        )
        paint_card.grid(row=0, column=0, sticky="nsew", padx=(0, 6))

        b_hdr = tk.Frame(paint_card, bg=_CARD)
        b_hdr.pack(fill="x", padx=10, pady=(8, 4))
        tk.Label(b_hdr, text="Brush:", bg=_CARD, fg=_TEXT, font=("Segoe UI", 8, "bold")).pack(
            side="left"
        )
        self._brush_preview = tk.Label(
            b_hdr,
            text=f" {_rgb_hex(self._brush_color).upper()} ",
            bg=_rgb_hex(self._brush_color),
            fg=_contrast_fg(self._brush_color),
            font=("Segoe UI", 8, "bold"),
            padx=3,
            pady=1,
        )
        self._brush_preview.pack(side="left", padx=(4, 4))
        tk.Button(
            b_hdr,
            text="Custom...",
            relief="flat",
            bg=_ACCENT,
            fg=_ACCENT_TEXT,
            cursor="hand2",
            font=("Segoe UI", 8, "bold"),
            padx=5,
            pady=2,
            command=self._pick_brush_color,
        ).pack(side="left", padx=(0, 4))

        for r_idx, col in enumerate(self._recent_colors):
            rb = tk.Button(
                b_hdr,
                text="",
                width=2,
                relief="flat",
                bg=_rgb_hex(col),
                cursor="hand2",
                padx=2,
                command=lambda idx=r_idx: self._set_brush_color(self._recent_colors[idx]),
            )
            rb.pack(side="left", padx=1)
            self._recent_buttons.append(rb)

        tk.Button(
            b_hdr,
            text="Flip",
            relief="flat",
            bg=_BTN_BG,
            fg=_TEXT,
            cursor="hand2",
            font=("Segoe UI", 8),
            padx=6,
            pady=2,
            command=self._reverse_static_zones,
        ).pack(side="right", padx=(3, 0))
        tk.Button(
            b_hdr,
            text="Fill All",
            relief="flat",
            bg=_BTN_BG,
            fg=_TEXT,
            cursor="hand2",
            font=("Segoe UI", 8),
            padx=6,
            pady=2,
            command=self._paint_all_zones,
        ).pack(side="right")

        sw_grid = tk.Frame(paint_card, bg=_CARD)
        sw_grid.pack(fill="x", padx=10, pady=(2, 6))
        for col_idx in range(6):
            sw_grid.columnconfigure(col_idx, weight=1)
        for idx, (cname, col) in enumerate(_SWATCH_COLORS):
            btn = tk.Button(
                sw_grid,
                text=cname,
                width=6,
                relief="flat",
                bg=_rgb_hex(col),
                fg=_contrast_fg(col),
                cursor="hand2",
                font=("Segoe UI", 8, "bold"),
                pady=2,
                command=lambda c=col: self._set_brush_color(c),
            )
            btn.grid(row=idx // 6, column=idx % 6, padx=2, pady=2, sticky="ew")
            self._swatch_buttons.append((col, btn))

        g_row = tk.Frame(paint_card, bg=_CARD)
        g_row.pack(fill="x", padx=10, pady=(2, 8))
        tk.Label(
            g_row, text="Gradient Z1→Z4:", bg=_CARD, fg=_MUTED, font=("Segoe UI", 8, "bold")
        ).pack(side="left")
        self._grad_start_btn = tk.Button(
            g_row,
            text="Start",
            width=5,
            relief="flat",
            bg=_rgb_hex(self._grad_start),
            fg=_contrast_fg(self._grad_start),
            cursor="hand2",
            font=("Segoe UI", 8, "bold"),
            command=lambda: self._pick_gradient_stop(is_start=True),
        )
        self._grad_start_btn.pack(side="left", padx=(4, 2))
        tk.Label(g_row, text="→", bg=_CARD, fg=_MUTED, font=("Segoe UI", 9, "bold")).pack(
            side="left"
        )
        self._grad_end_btn = tk.Button(
            g_row,
            text="End",
            width=5,
            relief="flat",
            bg=_rgb_hex(self._grad_end),
            fg=_contrast_fg(self._grad_end),
            cursor="hand2",
            font=("Segoe UI", 8, "bold"),
            command=lambda: self._pick_gradient_stop(is_start=False),
        )
        self._grad_end_btn.pack(side="left", padx=(2, 5))
        tk.Button(
            g_row,
            text="Apply",
            relief="flat",
            bg=_ACCENT,
            fg=_ACCENT_TEXT,
            cursor="hand2",
            font=("Segoe UI", 8, "bold"),
            padx=7,
            pady=2,
            command=self._apply_gradient,
        ).pack(side="left", padx=(0, 4))
        tk.Button(
            g_row,
            text="Random Neon",
            relief="flat",
            bg=_BTN_BG,
            fg=_TEXT,
            cursor="hand2",
            font=("Segoe UI", 8),
            padx=6,
            pady=2,
            command=self._randomize_studio_zones,
        ).pack(side="right")

        preset_card = tk.Frame(
            dock, bg=_CARD, highlightbackground=_CARD_BORDER, highlightthickness=1
        )
        preset_card.grid(row=0, column=1, sticky="nsew", padx=(6, 0))

        p_hdr = tk.Frame(preset_card, bg=_CARD)
        p_hdr.pack(fill="x", padx=10, pady=(8, 4))
        tk.Label(
            p_hdr, text="Studio Presets (1-Click)", bg=_CARD, fg=_TEXT, font=("Segoe UI", 9, "bold")
        ).pack(side="left")
        tk.Label(
            p_hdr,
            text="Right-click Strip: Pick Zone Color",
            bg=_CARD,
            fg=_MUTED,
            font=("Segoe UI", 7),
        ).pack(side="right")

        p_grid = tk.Frame(preset_card, bg=_CARD)
        p_grid.pack(fill="x", padx=10, pady=(0, 6))
        for col_idx in range(4):
            p_grid.columnconfigure(col_idx, weight=1, uniform="pcol")
        for idx, (pname, pzones) in enumerate(COLOR_PRESETS.items()):
            cell = tk.Frame(p_grid, bg=_BTN_BG)
            cell.grid(row=idx // 4, column=idx % 4, padx=2, pady=2, sticky="ew")
            pbtn = tk.Button(
                cell,
                text=pname.title(),
                relief="flat",
                bg=_BTN_BG,
                fg=_TEXT,
                cursor="hand2",
                font=("Segoe UI", 8, "bold"),
                pady=1,
                command=lambda n=pname: self._apply_preset(n),
            )
            pbtn.pack(fill="x")
            bar = tk.Frame(cell, bg=_BG, height=4)
            bar.pack(fill="x")
            for zc in pzones:
                seg = tk.Frame(bar, bg=_rgb_hex(zc), height=4)
                seg.pack(side="left", fill="both", expand=True)
                seg.bind("<Button-1>", lambda _e, n=pname: self._apply_preset(n))
            self._studio_preset_buttons[pname] = pbtn

        wrow = tk.Frame(preset_card, bg=_CARD)
        wrow.pack(fill="x", padx=10, pady=(0, 8))
        tk.Label(
            wrow, text="Wave Speed:", bg=_CARD, fg=_MUTED, font=("Segoe UI", 8, "bold")
        ).pack(side="left")
        tk.Scale(
            wrow,
            variable=self._wave_speed_var,
            from_=0.4,
            to=2.5,
            resolution=0.1,
            orient="horizontal",
            length=135,
            showvalue=False,
            bg=_CARD,
            fg=_TEXT,
            troughcolor=_BG,
            highlightthickness=0,
            command=lambda _v: self._on_slider_change(),
        ).pack(side="left", padx=(6, 4))
        tk.Label(
            wrow,
            textvariable=self._wave_speed_label_var,
            bg=_CARD,
            fg=_ACCENT,
            font=("Segoe UI", 8, "bold"),
            width=4,
            anchor="w",
        ).pack(side="left", padx=(0, 10))
        tk.Checkbutton(
            wrow,
            text="Shift Color on Typing",
            variable=self._typing_color_shift_var,
            bg=_CARD,
            fg=_TEXT,
            selectcolor=_BG,
            activebackground=_CARD,
            activeforeground=_TEXT,
            font=("Segoe UI", 8, "bold"),
            command=self._on_typing_color_shift_toggle,
        ).pack(side="right")

        self._sync_studio_action_styles()

    def _sync_studio_action_styles(self) -> None:
        act = self._kbd_action_var.get()
        hints = {
            "click-wave": "Click key/zone to ripple wave • Right-click: Off",
            "key-wave": "Click key/zone for shockwave • Right-click: Off",
            "paint": "Click or drag keys to paint • Right-click: Toggle Off",
            "eyedropper": "Click any key or zone strip to copy its color",
        }
        self._studio_hint_var.set(hints.get(act, hints["click-wave"]))
        for act_val, btn in self._studio_action_buttons.items():
            active = act == act_val
            btn.configure(
                bg=_ACCENT if active else _BTN_BG,
                fg=_ACCENT_TEXT if active else _TEXT,
            )
        if hasattr(self, "_kbd_canvas"):
            self._kbd_canvas.configure(cursor="crosshair" if act == "eyedropper" else "arrow")

    def _set_kbd_action(self, action: str) -> None:
        self._kbd_action_var.set(action)
        self._on_kbd_action_change()

    def _test_studio_wave(self) -> None:
        curr_mode = self._engine.get_snapshot().mode
        target: SamplingMode = "key-wave" if self._kbd_action_var.get() == "key-wave" else "click-wave"
        if curr_mode != target:
            self._engine.set_mode(target)
        self._kbd_action_var.set(target)
        self._shockwave_on_click_var.set(target == "click-wave")
        self._last_synced_mode = target
        self._engine.trigger_key_wave(0)
        if self._kbd_nodes:
            anchor = next((n for n in self._kbd_nodes if n.spec.label == "A"), self._kbd_nodes[0])
            self._spawn_studio_ripple(
                (anchor.x0 + anchor.x1) / 2.0,
                (anchor.y0 + anchor.y1) / 2.0,
                "#38bdf8",
            )
        self._refresh_button_styles()

    def _reverse_static_zones(self) -> None:
        z = self._engine.get_snapshot().static_zones
        self._engine.set_static_zones((z[3], z[2], z[1], z[0]))
        self._engine.set_mode("static")
        self._kbd_action_var.set("paint")
        self._shockwave_on_click_var.set(False)
        self._last_synced_mode = "static"
        self._refresh_button_styles()

    def _pick_gradient_stop(self, *, is_start: bool) -> None:
        current = self._grad_start if is_start else self._grad_end
        picked, _ = colorchooser.askcolor(
            color=_rgb_hex(current),
            title="Pick Gradient Start (Z1)" if is_start else "Pick Gradient End (Z4)",
            parent=self.root,
        )
        if picked is None:
            return
        col = RGBColor(int(picked[0]), int(picked[1]), int(picked[2])).clamped()
        if is_start:
            self._grad_start = col
            self._grad_start_btn.configure(bg=_rgb_hex(col), fg=_contrast_fg(col))
        else:
            self._grad_end = col
            self._grad_end_btn.configure(bg=_rgb_hex(col), fg=_contrast_fg(col))

    def _apply_gradient(self) -> None:
        zones = _interpolate_gradient(self._grad_start, self._grad_end)
        self._engine.set_static_zones(zones)
        self._engine.set_mode("static")
        self._kbd_action_var.set("paint")
        self._shockwave_on_click_var.set(False)
        self._last_synced_mode = "static"
        self._refresh_button_styles()

    def _randomize_studio_zones(self) -> None:
        h1 = random.random()
        h2 = (h1 + random.uniform(0.22, 0.48)) % 1.0
        r1, g1, b1 = colorsys.hsv_to_rgb(h1, 0.94, 1.0)
        r2, g2, b2 = colorsys.hsv_to_rgb(h2, 0.94, 1.0)
        self._grad_start = RGBColor(round(r1 * 255), round(g1 * 255), round(b1 * 255)).clamped()
        self._grad_end = RGBColor(round(r2 * 255), round(g2 * 255), round(b2 * 255)).clamped()
        self._grad_start_btn.configure(
            bg=_rgb_hex(self._grad_start), fg=_contrast_fg(self._grad_start)
        )
        self._grad_end_btn.configure(bg=_rgb_hex(self._grad_end), fg=_contrast_fg(self._grad_end))
        self._apply_gradient()

    def _hit_test_keyboard(self, x: float, y: float) -> tuple[str, int, int, float, float] | None:
        for idx, node in enumerate(self._kbd_nodes):
            if node.x0 <= x <= node.x1 and node.y0 <= y <= node.y1:
                return ("key", idx, node.spec.zone, (node.x0 + node.x1) / 2.0, (node.y0 + node.y1) / 2.0)
        for strip in self._zone_strips:
            if strip.x0 <= x <= strip.x1 and strip.y0 <= y <= strip.y1:
                return ("strip", strip.zone, strip.zone, (strip.x0 + strip.x1) / 2.0, (strip.y0 + strip.y1) / 2.0)
        return None

    def _spawn_studio_ripple(self, cx: float, cy: float, color_hex: str) -> None:
        if not hasattr(self, "_kbd_canvas"):
            return
        oval_id = self._kbd_canvas.create_oval(
            cx - 6.0, cy - 6.0, cx + 6.0, cy + 6.0, outline=color_hex, width=2.5
        )
        self._kbd_ripples.append((oval_id, cx, cy, time.monotonic(), color_hex))
        if len(self._kbd_ripples) > 8:
            old_id, *_ = self._kbd_ripples.pop(0)
            self._kbd_canvas.delete(old_id)

    def _step_studio_ripples(self, wave_speed: float) -> None:
        if not self._kbd_ripples:
            return
        now_t = time.monotonic()
        duration = max(0.16, 0.42 / max(0.4, wave_speed))
        max_r = max(72.0, self._kbd_unit_px * 3.6)
        deck_rgb = RGBColor(13, 18, 28)
        alive: list[tuple[int, float, float, float, str]] = []
        for oval_id, cx, cy, t0, color_hex in self._kbd_ripples:
            age = now_t - t0
            if age >= duration:
                self._kbd_canvas.delete(oval_id)
                continue
            p = age / duration
            rad = 8.0 + (max_r - 8.0) * (1.0 - (1.0 - p) ** 2)
            base_c = RGBColor(
                int(color_hex[1:3], 16),
                int(color_hex[3:5], 16),
                int(color_hex[5:7], 16),
            )
            faded = _blend_color(base_c, deck_rgb, min(0.95, p**1.2))
            self._kbd_canvas.coords(oval_id, cx - rad, cy - rad, cx + rad, cy + rad)
            self._kbd_canvas.itemconfigure(
                oval_id, outline=_rgb_hex(faded), width=max(1.0, 2.6 * (1.0 - p))
            )
            alive.append((oval_id, cx, cy, t0, color_hex))
        self._kbd_ripples = alive

    def _on_kbd_canvas_motion(self, x: float, y: float) -> None:
        hit = self._hit_test_keyboard(x, y)
        new_hover = hit[1] if hit is not None and hit[0] == "key" else None
        if new_hover != self._kbd_hover_idx:
            self._kbd_hover_idx = new_hover
        act = self._kbd_action_var.get()
        if hit is None:
            self._kbd_canvas.configure(cursor="crosshair" if act == "eyedropper" else "arrow")
        else:
            self._kbd_canvas.configure(cursor="crosshair" if act == "eyedropper" else "hand2")

    def _on_kbd_canvas_leave(self) -> None:
        self._kbd_hover_idx = None
        act = self._kbd_action_var.get()
        self._kbd_canvas.configure(cursor="crosshair" if act == "eyedropper" else "arrow")

    def _on_kbd_canvas_click(self, x: float, y: float) -> None:
        hit = self._hit_test_keyboard(x, y)
        if hit is None:
            return
        _kind, _idx, z_idx, cx, cy = hit
        self._handle_studio_zone_action(z_idx, cx=cx, cy=cy, is_drag=False)

    def _on_kbd_canvas_drag(self, x: float, y: float) -> None:
        if self._kbd_action_var.get() != "paint":
            return
        hit = self._hit_test_keyboard(x, y)
        if hit is None:
            return
        _kind, _idx, z_idx, cx, cy = hit
        if z_idx != self._kbd_last_drag_zone:
            self._handle_studio_zone_action(z_idx, cx=cx, cy=cy, is_drag=True)

    def _on_kbd_canvas_release(self) -> None:
        self._kbd_last_drag_zone = None

    def _on_kbd_canvas_right_click(self, x: float, y: float) -> None:
        hit = self._hit_test_keyboard(x, y)
        if hit is None:
            return
        kind, _idx, z_idx, _cx, _cy = hit
        if kind == "strip":
            self._pick_zone_color(z_idx)
            return
        zones = list(self._engine.get_snapshot().static_zones)
        curr = zones[z_idx]
        zones[z_idx] = RGBColor(0, 0, 0) if (curr.r + curr.g + curr.b) > 0 else self._brush_color
        self._engine.set_static_zones((zones[0], zones[1], zones[2], zones[3]))
        self._engine.set_mode("static")
        self._kbd_action_var.set("paint")
        self._shockwave_on_click_var.set(False)
        self._last_synced_mode = "static"
        self._refresh_button_styles()

    def _handle_studio_zone_action(
        self,
        zone_index: int,
        *,
        cx: float,
        cy: float,
        is_drag: bool,
    ) -> None:
        act = self._kbd_action_var.get()
        snap = self._engine.get_snapshot()
        if act == "eyedropper":
            live_c = snap.current_zones[zone_index]
            sampled = live_c if (live_c.r + live_c.g + live_c.b) > 0 else snap.static_zones[zone_index]
            self._set_brush_color(sampled)
            self._spawn_studio_ripple(cx, cy, _rgb_hex(sampled))
            return
        if act in ("click-wave", "key-wave"):
            if is_drag:
                return
            target: SamplingMode = "key-wave" if act == "key-wave" else "click-wave"
            if snap.mode != target:
                self._engine.set_mode(target)
            self._last_synced_mode = target
            self._engine.trigger_key_wave(zone_index)
            self._spawn_studio_ripple(cx, cy, _rgb_hex(snap.static_zones[zone_index]))
            self._refresh_button_styles()
            return
        self._kbd_last_drag_zone = zone_index
        zones = list(snap.static_zones)
        zones[zone_index] = self._brush_color
        self._engine.set_static_zones((zones[0], zones[1], zones[2], zones[3]))
        if snap.mode != "static":
            self._engine.set_mode("static")
        self._last_synced_mode = "static"
        if not is_drag:
            self._spawn_studio_ripple(cx, cy, _rgb_hex(self._brush_color))
        self._refresh_button_styles()

    def _render_keyboard_canvas(self, zones: ZoneColors) -> None:
        sig = (zones, self._kbd_hover_idx)
        if sig == self._last_rendered_kbd:
            return
        self._last_rendered_kbd = sig
        deck_base = RGBColor(8, 11, 17)
        key_base = RGBColor(16, 22, 33)
        strip_base = RGBColor(14, 19, 28)
        white = RGBColor(255, 255, 255)

        for strip in self._zone_strips:
            c = zones[strip.zone]
            lit = (c.r + c.g + c.b) > 0
            pill_bg = _rgb_hex(_blend_color(c, strip_base, 0.78)) if lit else "#111620"
            bar_bg = _rgb_hex(c) if lit else "#263246"
            pill_outline = _rgb_hex(_blend_color(c, white, 0.2)) if lit else "#283548"
            self._kbd_canvas.itemconfigure(strip.rect_id, fill=pill_bg, outline=pill_outline)
            self._kbd_canvas.itemconfigure(strip.bar_id, fill=bar_bg)
            self._kbd_canvas.itemconfigure(
                strip.txt_id,
                text=f"Z{strip.zone + 1}  {_rgb_hex(c).upper()}",
                fill=_TEXT if lit else _MUTED,
            )

        for idx, node in enumerate(self._kbd_nodes):
            c = zones[node.spec.zone]
            lit = (c.r + c.g + c.b) > 0
            hovered = idx == self._kbd_hover_idx
            if lit:
                glow_hex = _rgb_hex(_blend_color(c, deck_base, 0.42))
                cap_hex = _rgb_hex(_blend_color(c, key_base, 0.14))
                outline_hex = "#ffffff" if hovered else _rgb_hex(_blend_color(c, white, 0.24))
                txt_hex = _contrast_fg(c)
            else:
                glow_hex = "#0a0e16"
                cap_hex = "#161c26"
                outline_hex = _ACCENT if hovered else "#283344"
                txt_hex = "#94a3b8"
            self._kbd_canvas.itemconfigure(node.glow_id, fill=glow_hex)
            self._kbd_canvas.itemconfigure(
                node.cap_id,
                fill=cap_hex,
                outline=outline_hex,
                width=2 if hovered else 1,
            )
            self._kbd_canvas.itemconfigure(node.txt_id, fill=txt_hex)

    def _pull_snapshot_to_controls(self) -> None:
        snap = self._engine.get_snapshot()
        self._fps_var.set(round(snap.fps, 1))
        self._smooth_var.set(round(snap.smoothing, 2))
        self._sat_var.set(round(snap.saturation, 2))
        self._gamma_var.set(round(snap.gamma, 2))
        self._min_b_var.set(round(snap.min_brightness, 2))
        self._crop_var.set(round(snap.crop_top, 2))
        self._wave_speed_var.set(round(snap.wave_speed, 2))
        self._wave_speed_label_var.set(f"{snap.wave_speed:.1f}x")
        self._speed_var.set(snap.effect_speed)
        self._pause_var.set(snap.paused)
        self._night_var.set(snap.night_mode)
        self._battery_var.set(snap.battery_saver)
        self._auto_prof_var.set(snap.auto_profiles)
        self._smart_switch_var.set(snap.smart_switch)
        self._typing_color_shift_var.set(snap.typing_color_shift)
        self._shockwave_on_click_var.set(snap.mode == "click-wave")
        self._last_synced_mode = snap.mode
        if snap.mode in ("click-wave", "key-wave"):
            self._kbd_action_var.set(snap.mode)
        elif snap.mode == "static":
            self._kbd_action_var.set("paint")
        self._startup_var.set(is_startup_enabled())
        self._refresh_button_styles()

    def _refresh_button_styles(self) -> None:
        snap = self._engine.get_snapshot()
        for mode_id, btn in self._mode_buttons.items():
            active = snap.mode == mode_id
            btn.configure(
                bg=_ACCENT if active else _BTN_BG,
                fg=_ACCENT_TEXT if active else _TEXT,
                font=("Segoe UI", 9, "bold" if active else "normal"),
            )
        self._bright_low_btn.configure(
            bg=_ACCENT if snap.brightness == Brightness.LOW else _BTN_BG,
            fg=_ACCENT_TEXT if snap.brightness == Brightness.LOW else _TEXT,
        )
        self._bright_high_btn.configure(
            bg=_ACCENT if snap.brightness == Brightness.HIGH else _BTN_BG,
            fg=_ACCENT_TEXT if snap.brightness == Brightness.HIGH else _TEXT,
        )
        self._wave_btn.configure(text=f"Wave: {snap.wave_direction.title()}")
        self._idle_btn.configure(text=_format_idle(snap.idle_timeout_sec))
        for btn, color in zip(self._static_buttons, snap.static_zones, strict=True):
            btn.configure(bg=_rgb_hex(color), fg=_contrast_fg(color))
        for pname, pbtn in self._studio_preset_buttons.items():
            active_p = snap.mode == "static" and snap.static_zones == COLOR_PRESETS[pname]
            pbtn.configure(
                bg=_ACCENT if active_p else _BTN_BG,
                fg=_ACCENT_TEXT if active_p else _TEXT,
            )
        self._sync_studio_action_styles()
        pairs = [f"{exe} -> {m}" for exe, m in sorted(snap.app_profiles.items())]
        self._profiles_label.configure(text="Rules: " + ("  |  ".join(pairs) if pairs else "None"))

    def _select_mode(self, mode: SamplingMode) -> None:
        self._engine.set_mode(mode)
        self._shockwave_on_click_var.set(mode == "click-wave")
        self._last_synced_mode = mode
        if mode in ("click-wave", "key-wave"):
            self._kbd_action_var.set(mode)
        elif mode == "static":
            self._kbd_action_var.set("paint")
        self._refresh_button_styles()

    def _set_brightness(self, brightness: Brightness) -> None:
        self._engine.set_brightness(brightness)
        self._refresh_button_styles()

    def _apply_preset(self, preset_name: str) -> None:
        self._engine.apply_preset(preset_name)
        self._shockwave_on_click_var.set(False)
        self._kbd_action_var.set("paint")
        self._last_synced_mode = "static"
        self._refresh_button_styles()

    def _apply_combo(self, combo_name: str) -> None:
        self._engine.apply_smart_combo(combo_name)
        self._refresh_button_styles()

    def _on_slider_change(self) -> None:
        if self._syncing_ui:
            return
        wspd = float(self._wave_speed_var.get())
        self._wave_speed_label_var.set(f"{wspd:.1f}x")
        crop = float(self._crop_var.get())
        self._engine.update_tuning(
            fps=float(self._fps_var.get()),
            smoothing=float(self._smooth_var.get()),
            saturation=float(self._sat_var.get()),
            gamma=float(self._gamma_var.get()),
            min_brightness=float(self._min_b_var.get()),
            crop_top=crop,
            crop_bottom=crop,
            wave_speed=wspd,
        )

    def _on_hw_speed(self) -> None:
        self._engine.set_effect_speed(int(self._speed_var.get()))

    def _toggle_wave_dir(self) -> None:
        curr = self._engine.get_snapshot().wave_direction
        nxt: Literal["left", "right"] = "left" if curr == "right" else "right"
        self._engine.set_wave_direction(nxt)
        self._refresh_button_styles()

    def _cycle_idle_timeout(self) -> None:
        curr = self._engine.get_snapshot().idle_timeout_sec
        try:
            nxt = _IDLE_OPTIONS[(_IDLE_OPTIONS.index(curr) + 1) % len(_IDLE_OPTIONS)]
        except ValueError:
            nxt = _IDLE_OPTIONS[0]
        self._engine.set_idle_timeout(nxt)
        self._refresh_button_styles()

    def _pick_zone_color(self, zone_index: int) -> None:
        zones = list(self._engine.get_snapshot().static_zones)
        picked, _ = colorchooser.askcolor(
            color=_rgb_hex(zones[zone_index]),
            title=f"Pick Zone {zone_index + 1} Color",
            parent=self.root,
        )
        if picked is None:
            return
        zones[zone_index] = RGBColor(int(picked[0]), int(picked[1]), int(picked[2])).clamped()
        self._engine.set_static_zones((zones[0], zones[1], zones[2], zones[3]))
        self._engine.set_mode("static")
        self._refresh_button_styles()

    def _set_brush_color(self, color: RGBColor) -> None:
        c = color.clamped()
        self._brush_color = c
        self._shockwave_on_click_var.set(False)
        self._kbd_action_var.set("paint")
        self._brush_preview.configure(
            text=f" {_rgb_hex(c).upper()} ",
            bg=_rgb_hex(c),
            fg=_contrast_fg(c),
        )
        if c not in self._recent_colors and (c.r + c.g + c.b) > 0:
            self._recent_colors = [c, *self._recent_colors[:4]]
            for rb, rc in zip(self._recent_buttons, self._recent_colors, strict=True):
                rb.configure(bg=_rgb_hex(rc))
        self._sync_studio_action_styles()

    def _on_kbd_action_change(self) -> None:
        act = self._kbd_action_var.get()
        if act == "click-wave":
            self._shockwave_on_click_var.set(True)
            self._engine.set_mode("click-wave")
            self._last_synced_mode = "click-wave"
        elif act == "key-wave":
            self._shockwave_on_click_var.set(False)
            self._engine.set_mode("key-wave")
            self._last_synced_mode = "key-wave"
        elif act == "paint":
            self._shockwave_on_click_var.set(False)
            if self._engine.get_snapshot().mode != "static":
                self._engine.set_mode("static")
            self._last_synced_mode = "static"
        else:
            self._shockwave_on_click_var.set(False)
        self._refresh_button_styles()

    def _pick_brush_color(self) -> None:
        picked, _ = colorchooser.askcolor(
            color=_rgb_hex(self._brush_color), title="Pick Custom Brush Color", parent=self.root
        )
        if picked is None:
            return
        self._set_brush_color(RGBColor(int(picked[0]), int(picked[1]), int(picked[2])).clamped())

    def _paint_all_zones(self) -> None:
        c = self._brush_color
        self._engine.set_static_zones((c, c, c, c))
        self._engine.set_mode("static")
        self._kbd_action_var.set("paint")
        self._shockwave_on_click_var.set(False)
        self._last_synced_mode = "static"
        self._refresh_button_styles()

    def _bind_app(self) -> None:
        exe = self._app_entry.get().strip().lower()
        mode = self._app_mode_var.get()
        if exe and mode in ALL_MODES:
            self._engine.set_app_profile(exe, mode)  # type: ignore[arg-type]
            self._refresh_button_styles()

    def _unbind_app(self) -> None:
        exe = self._app_entry.get().strip().lower()
        if exe:
            self._engine.remove_app_profile(exe)
            self._refresh_button_styles()

    def _on_pause_toggle(self) -> None:
        if bool(self._pause_var.get()) != self._engine.is_paused:
            self._engine.toggle_pause()

    def _on_night_toggle(self) -> None:
        self._engine.set_night_mode(bool(self._night_var.get()))

    def _on_battery_toggle(self) -> None:
        self._engine.set_battery_saver(bool(self._battery_var.get()))

    def _on_auto_prof_toggle(self) -> None:
        self._engine.set_auto_profiles(bool(self._auto_prof_var.get()))

    def _on_smart_switch_toggle(self) -> None:
        self._engine.set_smart_switch(bool(self._smart_switch_var.get()))

    def _on_typing_color_shift_toggle(self) -> None:
        self._engine.set_typing_color_shift(bool(self._typing_color_shift_var.get()))

    def _on_wave_on_click_toggle(self) -> None:
        if self._shockwave_on_click_var.get():
            self._kbd_action_var.set("click-wave")
            self._engine.set_mode("click-wave")
            self._last_synced_mode = "click-wave"
        elif self._engine.get_snapshot().mode in ("click-wave", "key-wave"):
            self._kbd_action_var.set("paint")
            self._engine.set_mode("typing")
            self._last_synced_mode = "typing"
        self._refresh_button_styles()

    def _on_startup_toggle(self) -> None:
        set_startup_enabled(bool(self._startup_var.get()))

    def _schedule_refresh(self) -> None:
        if self._closed:
            return
        snap = self._engine.get_snapshot()
        pwr = "AC" if snap.on_ac else "Battery"
        pct = f" {snap.battery_percent}%" if snap.battery_percent is not None else ""
        flags = []
        if snap.night_mode:
            flags.append("Night")
        if snap.smart_switch:
            flags.append("Smart")
        if snap.idle_dimmed:
            flags.append("Idle Sleep")
        extra = f" | {' '.join(flags)}" if flags else ""
        self._status_var.set("Paused" if snap.paused else f"{snap.mode} | {pwr}{pct}{extra}")
        self._pause_var.set(snap.paused)
        self._night_var.set(snap.night_mode)
        self._auto_prof_var.set(snap.auto_profiles)
        self._smart_switch_var.set(snap.smart_switch)
        self._typing_color_shift_var.set(snap.typing_color_shift)
        self._shockwave_on_click_var.set(snap.mode == "click-wave")
        if snap.mode != self._last_synced_mode:
            self._last_synced_mode = snap.mode
            if snap.mode in ("click-wave", "key-wave"):
                self._kbd_action_var.set(snap.mode)
            elif self._kbd_action_var.get() in ("click-wave", "key-wave"):
                self._kbd_action_var.set("paint")

        if snap.timer_remaining_sec > 0:
            mm, ss = divmod(snap.timer_remaining_sec, 60)
            self._timer_var.set(f"{snap.timer_label}: {mm:02d}:{ss:02d}")
        else:
            self._timer_var.set("Timer: Off")
        self._active_app_var.set(f"Active App: {snap.active_app or 'none'}")

        for idx, color in enumerate(snap.current_zones):
            hex_c = _rgb_hex(color)
            self._preview_canvas.itemconfigure(self._zone_rects[idx], fill=hex_c)
            self._preview_canvas.itemconfigure(
                self._zone_labels[idx], text=f"Z{idx + 1} {hex_c.upper()}"
            )

        self._render_keyboard_canvas(snap.current_zones)
        self._step_studio_ripples(snap.wave_speed)

        sig = (
            snap.mode,
            snap.brightness,
            snap.wave_direction,
            snap.idle_timeout_sec,
            snap.static_zones,
            len(snap.app_profiles),
        )
        if sig != self._last_ui_sig:
            self._last_ui_sig = sig
            self._refresh_button_styles()
        self.root.after(33, self._schedule_refresh)

    def _handle_close(self) -> None:
        if self._hide_on_close:
            self.root.withdraw()
            return
        self.close()
        if self._on_window_close is not None:
            self._on_window_close()

    def show(self) -> None:
        if self._closed:
            return
        self.root.after(0, self._do_show)

    def _do_show(self) -> None:
        self._pull_snapshot_to_controls()
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self.root.after(0, self.root.destroy)
        except tk.TclError:
            pass

    def mainloop(self) -> None:
        self.root.mainloop()


class AsyncControlPanelHandle:
    """Manages a ControlPanelWindow running inside a dedicated GUI thread."""

    def __init__(
        self,
        engine: ScreenRgbEngine,
        *,
        on_window_close: Callable[[], None] | None = None,
    ) -> None:
        self._engine = engine
        self._on_window_close = on_window_close
        self._window: ControlPanelWindow | None = None
        self._ready = threading.Event()
        self._thread = threading.Thread(target=self._run, name="loq-rgb-gui", daemon=True)
        self._thread.start()
        self._ready.wait(timeout=3.0)

    def _run(self) -> None:
        self._window = ControlPanelWindow(
            self._engine,
            hide_on_close=True,
            on_window_close=self._on_window_close,
        )
        self._ready.set()
        self._window.mainloop()

    def show(self) -> None:
        if self._window is not None and not self._window._closed:
            self._window.show()

    def close(self) -> None:
        if self._window is not None:
            self._window.close()
        self._thread.join(timeout=2.0)


def launch_control_panel_async(
    engine: ScreenRgbEngine,
    *,
    on_window_close: Callable[[], None] | None = None,
) -> AsyncControlPanelHandle:
    """Spawn the Tkinter Control Panel on its own thread (for tray-first launch)."""
    return AsyncControlPanelHandle(engine, on_window_close=on_window_close)
