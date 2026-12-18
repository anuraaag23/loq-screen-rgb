"""Persistent JSON preferences and Windows startup registration."""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .protocol import ZONE_COUNT, Brightness, RGBColor, ZoneColors

_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
_RUN_VALUE_NAME = "LoqScreenRGB"


def default_config_path() -> Path:
    """Return the per-user AppData path for saved settings."""
    appdata = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    return Path(appdata) / "loq-screen-rgb" / "config.json"


def project_root_dir() -> Path:
    """Return the repository root containing ``launch_tray.pyw``."""
    return Path(__file__).resolve().parents[2]


def _default_app_profiles() -> dict[str, str]:
    return {
        "vlc.exe": "movie",
        "mpv.exe": "movie",
        "mpc-hc64.exe": "movie",
        "spotify.exe": "music",
        "code.exe": "ambient",
        "windowsterminal.exe": "typing",
    }


@dataclass
class AppConfig:
    """Serializable user settings for LOQ Screen RGB."""

    mode: str = "vibrant"
    brightness: int = int(Brightness.HIGH)
    fps: float = 15.0
    smoothing: float = 0.35
    saturation: float = 1.35
    gamma: float = 0.85
    min_brightness: float = 0.0
    crop_top: float = 0.08
    crop_bottom: float = 0.08
    delta: int = 3
    monitor: int = 0
    battery_saver: bool = True
    night_mode: bool = False
    idle_timeout_sec: int = 0
    hotkeys: bool = True
    auto_profiles: bool = False
    smart_switch: bool = False
    app_profiles: dict[str, str] = field(default_factory=_default_app_profiles)
    effect_speed: int = 2
    wave_speed: float = 1.0
    wave_direction: str = "right"
    typing_color_shift: bool = False
    exit_mode: str = "keep"
    exit_color: list[int] = field(default_factory=lambda: [0, 180, 255])
    static_zones: list[list[int]] = field(
        default_factory=lambda: [
            [0, 210, 255],
            [40, 130, 255],
            [170, 60, 255],
            [255, 0, 170],
        ]
    )

    def get_static_zones(self) -> ZoneColors:
        zones: list[RGBColor] = []
        for idx in range(ZONE_COUNT):
            raw = self.static_zones[idx] if idx < len(self.static_zones) else [0, 180, 255]
            r = int(raw[0]) if len(raw) > 0 else 0
            g = int(raw[1]) if len(raw) > 1 else 180
            b = int(raw[2]) if len(raw) > 2 else 255
            zones.append(RGBColor(r, g, b).clamped())
        return (zones[0], zones[1], zones[2], zones[3])

    def set_static_zones(self, zones: ZoneColors) -> None:
        self.static_zones = [[z.r, z.g, z.b] for z in zones]

    def get_exit_color(self) -> RGBColor:
        c = self.exit_color
        if len(c) != 3:
            return RGBColor(0, 180, 255)
        return RGBColor(int(c[0]), int(c[1]), int(c[2])).clamped()


def load_config(path: Path | None = None) -> AppConfig:
    """Load saved config from JSON, falling back cleanly to defaults."""
    target = path or default_config_path()
    if not target.exists():
        return AppConfig()
    try:
        raw: dict[str, Any] = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return AppConfig()

    defaults = AppConfig()
    merged: dict[str, Any] = asdict(defaults)
    for key, val in raw.items():
        if key in merged:
            merged[key] = val
    try:
        return AppConfig(**merged)
    except (TypeError, ValueError):
        return defaults


def save_config(config: AppConfig, path: Path | None = None) -> None:
    """Persist ``config`` atomically to JSON."""
    target = path or default_config_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps(asdict(config), indent=2), encoding="utf-8")
    tmp.replace(target)


def build_startup_command() -> str:
    """Build the Windows Run command invoking ``launch_tray.pyw`` via ``pythonw.exe``."""
    launcher = project_root_dir() / "launch_tray.pyw"
    py_exe = Path(sys.executable)
    pythonw = py_exe.with_name("pythonw.exe")
    exe = pythonw if pythonw.exists() else py_exe
    return f'"{exe}" "{launcher}"'


def is_startup_enabled(*, subkey: str = _RUN_KEY, value_name: str = _RUN_VALUE_NAME) -> bool:
    """Return True if the Windows Run entry for LOQ Screen RGB exists."""
    if os.name != "nt":
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, subkey, 0, winreg.KEY_READ) as key:
            val, _ = winreg.QueryValueEx(key, value_name)
            return bool(val)
    except OSError:
        return False


def repair_startup_entry(*, subkey: str = _RUN_KEY, value_name: str = _RUN_VALUE_NAME) -> None:
    """If startup Run points to a missing pythonw.exe, update it to the active interpreter."""
    if os.name != "nt":
        return
    import shlex
    import winreg

    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, subkey, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE
        ) as key:
            val, _ = winreg.QueryValueEx(key, value_name)
            if not isinstance(val, str) or not val.strip():
                return
            exe = shlex.split(val, posix=False)[0].strip('"')
            if Path(exe).exists():
                return
            winreg.SetValueEx(key, value_name, 0, winreg.REG_SZ, build_startup_command())
    except OSError:
        pass


def set_startup_enabled(
    enabled: bool,
    *,
    subkey: str = _RUN_KEY,
    value_name: str = _RUN_VALUE_NAME,
    command: str | None = None,
) -> bool:
    """Enable or disable automatic launch at Windows sign-in."""
    if os.name != "nt":
        return False
    import winreg

    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, subkey, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            winreg.SetValueEx(key, value_name, 0, winreg.REG_SZ, command or build_startup_command())
        else:
            try:
                winreg.DeleteValue(key, value_name)
            except FileNotFoundError:
                pass
    return is_startup_enabled(subkey=subkey, value_name=value_name)
