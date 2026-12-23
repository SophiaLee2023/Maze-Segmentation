"""Find a maze that is surrounded by a colored outline."""
from __future__ import annotations

import functools

import numpy as np
from PIL import Image, ImageDraw

from utils.colors import ColorRange
from utils.segmentation import components

# How far each channel may be from the outline's colors.
OUTLINE_TOLERANCE = 16


@functools.lru_cache(maxsize=1)
def outside_outline(
    width: int, height: int, rgb: bytes, outline: tuple[ColorRange, ...]
) -> np.ndarray | None:
    """Return which pixels are outside the maze: the outline and all around it.

    Return None if no unbroken outline is found. Results are cached, so they must
    not be changed.
    """
    pixels = np.frombuffer(rgb, np.uint8).reshape(height, width, 3).astype(np.int16)
    is_outline = np.zeros((height, width), bool)
    for low, high in outline:
        near = (pixels >= np.array(low) - OUTLINE_TOLERANCE) & (
            pixels <= np.array(high) + OUTLINE_TOLERANCE
        )
        is_outline |= near.all(axis=2)

    # Fill from a border added around the image, up to the outline. The copy is
    # needed because Pillow cannot draw on an image that shares an array's memory.
    barrier = Image.fromarray(np.pad(is_outline, 1).astype(np.uint8)).copy()
    ImageDraw.floodfill(barrier, (0, 0), 2)
    inside = (np.asarray(barrier)[1:-1, 1:-1] != 2) & ~is_outline

    # Through a gap, the fill reaches the maze and leaves little but the outline.
    if np.count_nonzero(inside) <= np.count_nonzero(is_outline):
        return None

    # Drop specks within the outline, such as text drawn over it.
    labels, sizes = components(
        bytearray(inside.astype(np.uint8).tobytes()), width, height, 4
    )
    largest = sizes.index(max(sizes)) + 1
    return np.array(labels).reshape(height, width) != largest
