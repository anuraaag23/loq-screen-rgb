"""Screen-reactive 4-zone RGB keyboard lighting for Lenovo LOQ / Legion laptops."""

from .protocol import (
    DEFAULT_PID,
    DEFAULT_VID,
    HID_USAGE_ID,
    HID_USAGE_PAGE,
    REPORT_LENGTH,
    Brightness,
    EffectMode,
    RGBColor,
    build_feature_report,
)

__all__ = [
    "Brightness",
    "DEFAULT_PID",
    "DEFAULT_VID",
    "EffectMode",
    "HID_USAGE_ID",
    "HID_USAGE_PAGE",
    "REPORT_LENGTH",
    "RGBColor",
    "build_feature_report",
]
