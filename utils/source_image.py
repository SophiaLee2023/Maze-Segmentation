"""The image being worked on, which can be a part of a larger one."""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image

from utils.colors import ColorRange
from utils.outline import outside_outline
from utils.segmentation import ColorImage


class SourceImage:
    """The part of an image inside a (left, top, right, bottom) box."""

    def __init__(
        self, path: Path, whole: Image.Image, box: tuple[int, int, int, int]
    ) -> None:
        self.path = path
        self.image = whole.crop(box)
        self.colors = ColorImage(self.image)
        self._whole = whole
        self._box = box
        self._outline: tuple[ColorRange, ...] = ()
        self._outside: np.ndarray | None = None

    def outside(self, outline: tuple[ColorRange, ...]) -> np.ndarray | None:
        """Return which pixels are outside an outline, or None if there is none.

        The last result is kept, because finding it takes long in large images.
        """
        if outline != self._outline:
            self._outline = outline
            self._outside = self._find_outside(outline) if outline else None
        return self._outside

    def _find_outside(self, outline: tuple[ColorRange, ...]) -> np.ndarray | None:
        if self.image.size == self._whole.size:
            return outside_outline(self.colors, outline)

        # The box can cut the outline, so look for it in the whole image.
        outside = outside_outline(ColorImage(self._whole), outline)
        if outside is None:
            return None
        left, top, right, bottom = self._box
        # A copy, so that the rest of the large array is not kept.
        return outside[top:bottom, left:right].copy()
