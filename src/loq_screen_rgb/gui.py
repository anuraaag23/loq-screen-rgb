"""Dark-mode 3-tab Tkinter Control Panel Studio for LOQ Screen RGB."""

from __future__ import annotations

import threading
import tkinter as tk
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
# Full Lenovo LOQ QWERTY + Arrow + Numpad layout: (label, width_units, zone_index)
_KEYBOARD_ROWS: tuple[tuple[tuple[str, float, int], ...], ...] = (
    (
        ("Esc", 1.0, 0), ("F1", 0.9, 0), ("F2", 0.9, 0), ("F3", 0.9, 0),
        ("F4", 0.9, 1), ("F5", 0.9, 1), ("F6", 0.9, 1), ("F7", 0.9, 2),
        ("F8", 0.9, 2), ("F9", 0.9, 2), ("F10", 0.9, 2), ("F11", 0.9, 3),
        ("F12", 0.9, 3), ("Del", 1.0, 3), ("Num", 0.9, 3), ("/", 0.9, 3),
        ("*", 0.9, 3), ("-", 0.9, 3),
    ),
    (
        ("`", 0.9, 0), ("1", 0.9, 0), ("2", 0.9, 0), ("3", 0.9, 0),
        ("4", 0.9, 1), ("5", 0.9, 1), ("6", 0.9, 1), ("7", 0.9, 2),
        ("8", 0.9, 2), ("9", 0.9, 2), ("0", 0.9, 2), ("-", 0.9, 2),
        ("=", 0.9, 3), ("Bksp", 1.7, 3), ("7", 0.9, 3), ("8", 0.9, 3),
        ("9", 0.9, 3), ("+", 0.9, 3),
    ),
    (
        ("Tab", 1.3, 0), ("Q", 0.9, 0), ("W", 0.9, 0), ("E", 0.9, 0),
        ("R", 0.9, 1), ("T", 0.9, 1), ("Y", 0.9, 1), ("U", 0.9, 2),
        ("I", 0.9, 2), ("O", 0.9, 2), ("P", 0.9, 2), ("[", 0.9, 3),
        ("]", 0.9, 3), ("\\", 1.3, 3), ("4", 0.9, 3), ("5", 0.9, 3),
        ("6", 0.9, 3), (".", 0.9, 3),
    ),
    (
        ("Caps", 1.5, 0), ("A", 0.9, 0), ("S", 0.9, 0), ("D", 0.9, 0),
        ("F", 0.9, 1), ("G", 0.9, 1), ("H", 0.9, 1), ("J", 0.9, 2),
        ("K", 0.9, 2), ("L", 0.9, 2), (";", 0.9, 2), ("'", 0.9, 3),
        ("Enter", 2.0, 3), ("1", 0.9, 3), ("2", 0.9, 3), ("3", 0.9, 3),
        ("Ent", 0.9, 3),
    ),
    (
        ("Shift", 1.9, 0), ("Z", 0.9, 0), ("X", 0.9, 0), ("C", 0.9, 0),
        ("V", 0.9, 1), ("B", 0.9, 1), ("N", 0.9, 1), ("M", 0.9, 2),
        (",", 0.9, 2), (".", 0.9, 2), ("/", 0.9, 2), ("Shift", 1.6, 3),
        ("^", 0.9, 3), ("0", 1.8, 3), ("<", 0.9, 3), ("v", 0.9, 3),
        (">", 0.9, 3),
    ),
    (
        ("Ctrl", 1.1, 0), ("Win", 0.9, 0), ("Alt", 0.9, 0),
        ("Space", 5.2, 1), ("Alt", 0.9, 2), ("Fn", 0.9, 2),
        ("Ctrl", 1.1, 3), ("Z1", 1.3, 0), ("Z2", 1.3, 1),
        ("Z3", 1.3, 2), ("Z4", 1.3, 3),
    ),
)


def _rgb_hex(c: RGBColor) -> str:
    return f"#{c.r:02x}{c.g:02x}{c.b:02x}"


def _format_idle(sec: int) -> str:
    return "Idle Off: Never" if sec <= 0 else f"Idle Off: {sec // 60}m"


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
        self._kbd_keys: list[tuple[int, int, int]] = []
        self._kbd_hover_rect: int | None = None
        self._last_ui_sig: object = None
        self._brush_color = RGBColor(0, 220, 255)
        self._shockwave_on_click_var = tk.BooleanVar(value=True)
        self._kbd_action_var = tk.StringVar(value="click-wave")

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
        w = max(500, int(width))
        h = max(220, int(height))
        max_units = max(sum(wu for _, wu, _ in row) for row in _KEYBOARD_ROWS)
        unit_px = max(26.0, (w - 28.0) / max_units)
        row_count = len(_KEYBOARD_ROWS)
        row_step = max(28.0, min(68.0, (h - 24.0) / row_count))
        key_h = max(22.0, row_step - 7.0)
        gap = max(3.0, unit_px * 0.10)
        total_w = max_units * unit_px
        x_start = max(10.0, (w - total_w) / 2.0)
        total_h = row_count * row_step
        y_start = max(8.0, (h - total_h) / 2.0)
        font_sz = max(7, min(11, int(key_h * 0.25)))

        idx = 0
        for r_idx, row in enumerate(_KEYBOARD_ROWS):
            x_cur = x_start
            y0 = y_start + r_idx * row_step
            for _label, width_u, _z_idx in row:
                kw = width_u * unit_px - gap
                rect, txt, _z = self._kbd_keys[idx]
                self._kbd_canvas.coords(rect, x_cur, y0, x_cur + kw, y0 + key_h)
                self._kbd_canvas.coords(txt, x_cur + kw / 2.0, y0 + key_h / 2.0)
                self._kbd_canvas.itemconfigure(txt, font=("Segoe UI", font_sz, "bold"))
                x_cur += width_u * unit_px
                idx += 1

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
        kbd_card = self._make_card(tab_kbd, expand=True)
        tk.Label(
            kbd_card,
            text="Interactive Full-Keyboard Studio (Click Any Key)",
            bg=_CARD,
            fg=_TEXT,
            font=("Segoe UI", 11, "bold"),
        ).pack(anchor="w", padx=14, pady=(10, 2))
        tk.Label(
            kbd_card,
            text="4-Zone Hardware (LOQ / Legion ITE 8295): keys in the same zone share 1 LED. Click any key for Wave, or pick a swatch below to Paint!",
            bg=_CARD,
            fg=_MUTED,
            font=("Segoe UI", 9),
            justify="left",
        ).pack(anchor="w", padx=14, pady=(0, 6))

        self._kbd_canvas = tk.Canvas(
            kbd_card, width=880, height=310, bg="#080b11", highlightthickness=0
        )
        self._kbd_canvas.pack(fill="both", expand=True, padx=14, pady=(0, 10))
        for row in _KEYBOARD_ROWS:
            for label, _width_u, z_idx in row:
                rect = self._kbd_canvas.create_rectangle(
                    0, 0, 20, 20, fill="#1f2937", outline="#334155", width=1
                )
                txt = self._kbd_canvas.create_text(
                    10,
                    10,
                    text=label,
                    fill="#f1f5f9",
                    font=("Segoe UI", 9, "bold"),
                )
                self._kbd_canvas.tag_bind(
                    rect, "<Button-1>", lambda _e, z=z_idx: self._on_kbd_key_click(z)
                )
                self._kbd_canvas.tag_bind(
                    txt, "<Button-1>", lambda _e, z=z_idx: self._on_kbd_key_click(z)
                )
                self._kbd_canvas.tag_bind(
                    rect, "<Enter>", lambda _e, r=rect: self._on_kbd_hover(r, True)
                )
                self._kbd_canvas.tag_bind(
                    rect, "<Leave>", lambda _e, r=rect: self._on_kbd_hover(r, False)
                )
                self._kbd_canvas.tag_bind(
                    txt, "<Enter>", lambda _e, r=rect: self._on_kbd_hover(r, True)
                )
                self._kbd_keys.append((rect, txt, z_idx))
        self._layout_keyboard_canvas(880, 310)
        self._kbd_canvas.bind(
            "<Configure>", lambda e: self._layout_keyboard_canvas(e.width, e.height)
        )

        swatch_card = self._make_card(tab_kbd)
        shdr = tk.Frame(swatch_card, bg=_CARD)
        shdr.pack(fill="x", padx=14, pady=(8, 4))
        tk.Label(
            shdr,
            text="1-Click Color Brush (Click a swatch, then click any key above)",
            bg=_CARD,
            fg=_TEXT,
            font=("Segoe UI", 9, "bold"),
        ).pack(side="left")
        self._brush_preview = tk.Label(
            shdr, text="  Brush  ", bg=_rgb_hex(self._brush_color), fg="#000000", font=("Segoe UI", 8, "bold")
        )
        self._brush_preview.pack(side="right")

        sw_grid = tk.Frame(swatch_card, bg=_CARD)
        sw_grid.pack(fill="x", padx=12, pady=(0, 6))
        for col_idx in range(6):
            sw_grid.columnconfigure(col_idx, weight=1)
        for idx, (cname, col) in enumerate(_SWATCH_COLORS):
            luma = 0.299 * col.r + 0.587 * col.g + 0.114 * col.b
            tk.Button(
                sw_grid,
                text=cname,
                width=7,
                relief="flat",
                bg=_rgb_hex(col),
                fg="#000000" if luma > 130 else "#ffffff",
                cursor="hand2",
                font=("Segoe UI", 8, "bold"),
                pady=3,
                command=lambda c=col: self._set_brush_color(c),
            ).grid(row=idx // 6, column=idx % 6, padx=3, pady=3, sticky="ew")

        ktools = tk.Frame(swatch_card, bg=_CARD)
        ktools.pack(fill="x", padx=12, pady=(2, 10))
        tk.Button(
            ktools,
            text="Pick Custom Color...",
            relief="flat",
            bg=_ACCENT,
            fg=_ACCENT_TEXT,
            cursor="hand2",
            font=("Segoe UI", 8, "bold"),
            padx=8,
            pady=3,
            command=self._pick_brush_color,
        ).pack(side="left", padx=(0, 4))
        tk.Button(
            ktools,
            text="Paint All Keys",
            relief="flat",
            bg=_BTN_BG,
            fg=_TEXT,
            cursor="hand2",
            font=("Segoe UI", 8),
            padx=8,
            pady=3,
            command=self._paint_all_zones,
        ).pack(side="left", padx=4)
        tk.Button(
            ktools,
            text="Cyberpunk Split",
            relief="flat",
            bg=_BTN_BG,
            fg=_TEXT,
            cursor="hand2",
            font=("Segoe UI", 8),
            padx=8,
            pady=3,
            command=lambda: self._apply_preset("cyberpunk"),
        ).pack(side="left", padx=4)
        for act_label, act_val in (
            ("Wave on Click", "click-wave"),
            ("Key Shockwave", "key-wave"),
            ("Paint Brush", "paint"),
        ):
            tk.Radiobutton(
                ktools,
                text=act_label,
                variable=self._kbd_action_var,
                value=act_val,
                bg=_CARD,
                fg=_ACCENT if act_val == "click-wave" else _TEXT,
                selectcolor=_BG,
                activebackground=_CARD,
                activeforeground=_TEXT,
                font=("Segoe UI", 8, "bold" if act_val == "click-wave" else "normal"),
                command=self._on_kbd_action_change,
            ).pack(side="right", padx=4)

        wrow = tk.Frame(swatch_card, bg=_CARD)
        wrow.pack(fill="x", padx=12, pady=(0, 10))
        tk.Label(
            wrow,
            text="Wave Speed:",
            bg=_CARD,
            fg=_MUTED,
            font=("Segoe UI", 8, "bold"),
        ).pack(side="left")
        tk.Scale(
            wrow,
            variable=self._wave_speed_var,
            from_=0.4,
            to=2.5,
            resolution=0.1,
            orient="horizontal",
            length=170,
            bg=_CARD,
            fg=_TEXT,
            troughcolor=_BG,
            highlightthickness=0,
            font=("Segoe UI", 8),
            command=lambda _v: self._on_slider_change(),
        ).pack(side="left", padx=(6, 16))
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
        ).pack(side="left")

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

    def _pull_snapshot_to_controls(self) -> None:
        snap = self._engine.get_snapshot()
        self._fps_var.set(round(snap.fps, 1))
        self._smooth_var.set(round(snap.smoothing, 2))
        self._sat_var.set(round(snap.saturation, 2))
        self._gamma_var.set(round(snap.gamma, 2))
        self._min_b_var.set(round(snap.min_brightness, 2))
        self._crop_var.set(round(snap.crop_top, 2))
        self._wave_speed_var.set(round(snap.wave_speed, 2))
        self._speed_var.set(snap.effect_speed)
        self._pause_var.set(snap.paused)
        self._night_var.set(snap.night_mode)
        self._battery_var.set(snap.battery_saver)
        self._auto_prof_var.set(snap.auto_profiles)
        self._smart_switch_var.set(snap.smart_switch)
        self._typing_color_shift_var.set(snap.typing_color_shift)
        self._shockwave_on_click_var.set(snap.mode == "click-wave")
        if snap.mode in ("click-wave", "key-wave"):
            self._kbd_action_var.set(snap.mode)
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
            luma = 0.299 * color.r + 0.587 * color.g + 0.114 * color.b
            btn.configure(bg=_rgb_hex(color), fg="#000000" if luma > 140 else "#ffffff")
        pairs = [f"{exe} -> {m}" for exe, m in sorted(snap.app_profiles.items())]
        self._profiles_label.configure(text="Rules: " + ("  |  ".join(pairs) if pairs else "None"))

    def _select_mode(self, mode: SamplingMode) -> None:
        self._engine.set_mode(mode)
        self._shockwave_on_click_var.set(mode == "click-wave")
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
        self._refresh_button_styles()

    def _apply_combo(self, combo_name: str) -> None:
        self._engine.apply_smart_combo(combo_name)
        self._refresh_button_styles()

    def _on_slider_change(self) -> None:
        if self._syncing_ui:
            return
        crop = float(self._crop_var.get())
        self._engine.update_tuning(
            fps=float(self._fps_var.get()),
            smoothing=float(self._smooth_var.get()),
            saturation=float(self._sat_var.get()),
            gamma=float(self._gamma_var.get()),
            min_brightness=float(self._min_b_var.get()),
            crop_top=crop,
            crop_bottom=crop,
            wave_speed=float(self._wave_speed_var.get()),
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
        self._brush_color = color.clamped()
        self._shockwave_on_click_var.set(False)
        self._kbd_action_var.set("paint")
        luma = 0.299 * self._brush_color.r + 0.587 * self._brush_color.g + 0.114 * self._brush_color.b
        self._brush_preview.configure(
            bg=_rgb_hex(self._brush_color), fg="#000000" if luma > 130 else "#ffffff"
        )

    def _on_kbd_action_change(self) -> None:
        act = self._kbd_action_var.get()
        if act == "click-wave":
            self._shockwave_on_click_var.set(True)
            self._engine.set_mode("click-wave")
        elif act == "key-wave":
            self._shockwave_on_click_var.set(False)
            self._engine.set_mode("key-wave")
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
        self._refresh_button_styles()

    def _on_kbd_hover(self, rect_id: int, entering: bool) -> None:
        if self._kbd_hover_rect is not None and self._kbd_hover_rect != rect_id:
            self._kbd_canvas.itemconfigure(self._kbd_hover_rect, outline="#334155", width=1)
        if entering:
            self._kbd_hover_rect = rect_id
            self._kbd_canvas.itemconfigure(rect_id, outline=_ACCENT, width=2)
        elif self._kbd_hover_rect == rect_id:
            self._kbd_hover_rect = None
            self._kbd_canvas.itemconfigure(rect_id, outline="#334155", width=1)

    def _on_kbd_key_click(self, zone_index: int) -> None:
        act = self._kbd_action_var.get()
        curr_mode = self._engine.get_snapshot().mode
        if act in ("click-wave", "key-wave") or self._shockwave_on_click_var.get():
            target: SamplingMode = "key-wave" if act == "key-wave" else "click-wave"
            if curr_mode != target:
                self._engine.set_mode(target)
            self._engine.trigger_key_wave(zone_index)
            self._refresh_button_styles()
            return
        zones = list(self._engine.get_snapshot().static_zones)
        zones[zone_index] = self._brush_color
        self._engine.set_static_zones((zones[0], zones[1], zones[2], zones[3]))
        self._engine.set_mode("static")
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
        elif self._engine.get_snapshot().mode in ("click-wave", "key-wave"):
            self._kbd_action_var.set("paint")
            self._engine.set_mode("typing")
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
        if snap.mode in ("click-wave", "key-wave"):
            self._kbd_action_var.set(snap.mode)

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

        for rect, txt, z_idx in self._kbd_keys:
            c = snap.current_zones[z_idx]
            luma = 0.299 * c.r + 0.587 * c.g + 0.114 * c.b
            fill_hex = _rgb_hex(c) if (c.r + c.g + c.b) > 0 else "#181d27"
            self._kbd_canvas.itemconfigure(rect, fill=fill_hex)
            self._kbd_canvas.itemconfigure(txt, fill="#0b1117" if luma > 135 else "#e6edf3")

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
