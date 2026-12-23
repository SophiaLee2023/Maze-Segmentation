"""Color types, formatting, and sorting."""
from __future__ import annotations

import colorsys
from collections.abc import Iterable

Color = tuple[int, int, int]
# Inclusive per-channel (low, high) bounds; both are equal for a single color.
ColorRange = tuple[Color, Color]

# Colors whose channels differ by less than this look gray, so hue is ignored.
GRAY_CHROMA = 24
HUE_GROUPS = 12


def color_hex(color: Color) -> str:
    return "#{:02x}{:02x}{:02x}".format(*color)


def range_text(color_range: ColorRange, separator: str = " – ") -> str:
    """Return one hex value, or both ends of a range."""
    low, high = color_range
    if low == high:
        return color_hex(low)
    return f"{color_hex(low)}{separator}{color_hex(high)}"


def _sort_key(color_range: ColorRange) -> tuple[int, int, ColorRange]:
    red, green, blue = color_range[0]
    brightness = red * 299 + green * 587 + blue * 114
    if max(red, green, blue) - min(red, green, blue) < GRAY_CHROMA:
        return -1, brightness, color_range

    hue = colorsys.rgb_to_hsv(red, green, blue)[0]
    # Rounding keeps reds on both sides of the hue wheel's seam together.
    return round(hue * HUE_GROUPS) % HUE_GROUPS, brightness, color_range


def sort_ranges(ranges: Iterable[ColorRange]) -> list[ColorRange]:
    """Remove duplicates and sort: grays first, then by hue, dark to light."""
    return sorted(set(ranges), key=_sort_key)
