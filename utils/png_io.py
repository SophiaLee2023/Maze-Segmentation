"""PNG loading helper for the maze tools."""
from __future__ import annotations

from pathlib import Path

from PIL import Image


def read_png(path: Path) -> Image.Image:
    """Read a PNG as RGB, compositing any transparency over black."""
    with Image.open(path, formats=["PNG"]) as image:
        if image.mode.startswith("I"):
            # Pillow clips 16-bit grayscale to 255 instead of rescaling it.
            image = image.convert("I").point(lambda value: value / 257).convert("L")

        rgba = image.convert("RGBA")

    background = Image.new("RGBA", rgba.size, (0, 0, 0, 255))
    return Image.alpha_composite(background, rgba).convert("RGB")
