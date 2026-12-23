"""Draw the segmentation results as images."""
from __future__ import annotations

import numpy as np
from PIL import Image

MASK_COLOR = (128, 128, 128)
# Colors of the bitmap's values: 0 is walkable, 1 is wall, and 2 is masked out.
BITMAP_PALETTE = (0, 0, 0, 255, 255, 255, *MASK_COLOR)

# Region colors use channel values 40-245 so they stand out from black.
COLOR_MINIMUM = 40
COLOR_LEVELS = 206
# Roughly COLOR_LEVELS**3 / golden ratio, and coprime with COLOR_LEVELS, so
# consecutive labels get clearly different colors and none repeat early.
COLOR_STEP = 5_402_887


def bitmap_image(walkable: np.ndarray, masked: np.ndarray | None = None) -> Image.Image:
    """Draw walls in white (1) and walkable pixels in black (0).

    The image has one bit per pixel, or a palette if there are masked areas (2).
    """
    if masked is None:
        return Image.fromarray(~walkable)

    values = (~walkable).astype(np.uint8)
    values[masked] = 2
    image = Image.fromarray(values)
    image.putpalette(BITMAP_PALETTE)
    return image


def regions_image(
    labels: np.ndarray, region_count: int, masked: np.ndarray | None = None
) -> Image.Image:
    """Draw each connected region in its own color, and the walls in black."""
    image = Image.fromarray(region_colors(region_count)[labels])
    if masked is not None:
        image.paste(MASK_COLOR, mask=Image.fromarray(masked))
    return image


def region_colors(count: int) -> np.ndarray:
    """Return black for label 0, then a stable bright color for each region.

    Colors are unique for up to COLOR_LEVELS**3 (about 8.7 million) regions.
    """
    codes = np.arange(count + 1, dtype=np.int64) * COLOR_STEP % COLOR_LEVELS**3
    channels = (
        codes // COLOR_LEVELS**2,
        codes // COLOR_LEVELS % COLOR_LEVELS,
        codes % COLOR_LEVELS,
    )
    colors = (np.stack(channels, axis=1) + COLOR_MINIMUM).astype(np.uint8)
    colors[0] = 0
    return colors
