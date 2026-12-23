"""Merge similar colors."""
from __future__ import annotations

from collections.abc import Iterable, Mapping

from utils.colors import Color, ColorRange

# Colors picked together that differ by at most this per channel become one.
MERGE_DISTANCE = 24


def merge_similar(
    colors: Iterable[Color],
    pixel_counts: Mapping[Color, int],
    existing: Iterable[ColorRange] = (),
) -> list[Color]:
    """Return the few most common colors that represent all the given ones.

    Colors already represented by an existing range are left out.
    """
    represented = list(existing)
    merged = []
    for color in sorted(colors, key=lambda c: (-pixel_counts.get(c, 0), c)):
        if not any(
            all(
                low - MERGE_DISTANCE <= value <= high + MERGE_DISTANCE
                for value, low, high in zip(color, *color_range)
            )
            for color_range in represented
        ):
            merged.append(color)
            represented.append((color, color))
    return merged
