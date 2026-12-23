"""Find a maze that is surrounded by a colored outline."""
from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from utils.colors import ColorRange
from utils.segmentation import ColorImage, components

# How far each channel may be from the outline's colors.
OUTLINE_TOLERANCE = 16


def outside_outline(
    image: ColorImage, outline: Sequence[ColorRange]
) -> np.ndarray | None:
    """Return which pixels are outside the maze: the outline and all around it.

    Return None if no unbroken outline is found.
    """
    is_outline = image.pixels_with(image.distances(outline) <= OUTLINE_TOLERANCE)
    labels, sizes = components(~is_outline, 4)

    # Areas that reach the image's border are not enclosed. Label 0 is the outline.
    borders = (labels[0], labels[-1], labels[:, 0], labels[:, -1])
    sizes = np.concatenate(([0], sizes))
    sizes[np.unique(np.concatenate(borders))] = 0

    # Through a gap, the surroundings reach the maze, and hardly anything is
    # enclosed compared to the size of the outline.
    if sizes.sum() <= np.count_nonzero(is_outline):
        return None
    # Smaller areas are specks within the outline, such as text drawn over it.
    return labels != sizes.argmax()
