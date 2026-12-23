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


def bitmap_image(
    size: tuple[int, int], mask: bytes | bytearray, masked: np.ndarray | None = None
) -> Image.Image:
    """Draw a 0/1 walkability mask as white walls (1) on black (0).

    The image has one bit per pixel, or a palette if there are masked areas (2).
    """
    width, height = size
    is_wall = np.frombuffer(mask, np.uint8).reshape(height, width) == 0
    if masked is None:
        return Image.fromarray(is_wall)

    image = Image.fromarray(np.where(masked, 2, is_wall).astype(np.uint8))
    image.putpalette(BITMAP_PALETTE)
    return image


def regions_image(
    size: tuple[int, int], labels: list[int], masked: np.ndarray | None = None
) -> Image.Image:
    """Draw each connected region in its own color, and the walls in black."""
    image = Image.frombytes("RGB", size, colorize_regions(labels))
    if masked is not None:
        image.paste(MASK_COLOR, mask=Image.fromarray(masked))
    return image


def colorize_regions(labels: list[int]) -> bytes:
    """Give each non-zero connected-region label a stable bright RGB color.

    Colors are unique for up to COLOR_LEVELS**3 (about 8.7 million) regions.
    """
    pixels = bytearray(len(labels) * 3)

    for pixel_index, label in enumerate(labels):
        if not label:
            continue

        code = label * COLOR_STEP % COLOR_LEVELS**3
        color = (
            code // COLOR_LEVELS**2 + COLOR_MINIMUM,
            code // COLOR_LEVELS % COLOR_LEVELS + COLOR_MINIMUM,
            code % COLOR_LEVELS + COLOR_MINIMUM,
        )
        offset = pixel_index * 3
        pixels[offset : offset + 3] = bytes(color)

    return bytes(pixels)
