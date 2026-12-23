"""Pixel thresholding and connected-region helpers for maze images.

Images can have tens of millions of pixels, so all work on pixels is done by NumPy
and SciPy, and colors are compared only once for each distinct color.
"""
from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from PIL import Image
from scipy import ndimage

from utils.colors import Color, ColorRange

# At this threshold, a pixel goes to whichever of ground and wall is closer.
NEUTRAL_THRESHOLD = 35
# Pixels counted at a time, which limits the memory needed.
COUNT_CHUNK = 1 << 23


def _count_values(values: np.ndarray, size: int) -> np.ndarray:
    """Return how often each integer below `size` occurs."""
    values = values.ravel()
    counts = np.zeros(size, np.int64)
    for start in range(0, len(values), COUNT_CHUNK):
        counts += np.bincount(values[start : start + COUNT_CHUNK], minlength=size)
    return counts


class ColorImage:
    """An image's pixels, stored as positions in a list of its distinct colors."""

    def __init__(self, image: Image.Image) -> None:
        pixels = np.asarray(image)
        codes = pixels[..., 0].astype(np.uint32)
        for channel in (1, 2):
            codes <<= 8
            codes |= pixels[..., channel]

        counts = _count_values(codes, 1 << 24)
        present = np.flatnonzero(counts)
        self.counts = counts[present]
        self.colors = np.stack(
            (present >> 16, present >> 8 & 255, present & 255), axis=1
        ).astype(np.int16)
        positions = np.zeros(1 << 24, np.min_scalar_type(len(present)))
        positions[present] = np.arange(len(present))
        self._positions = positions[codes]

    @property
    def shape(self) -> tuple[int, int]:
        """The height and width."""
        return self._positions.shape

    def count_colors(self) -> dict[Color, int]:
        """Return how many pixels have each distinct color."""
        return dict(zip(map(tuple, self.colors.tolist()), self.counts.tolist()))

    def distances(self, ranges: Sequence[ColorRange]) -> np.ndarray:
        """Return each distinct color's distance to its nearest color range.

        The distance is the largest per-channel difference, and 0 inside a range.
        """
        nearest = np.full(len(self.colors), 255, np.int16)
        for low, high in np.array(ranges, np.int16).reshape(-1, 2, 3):
            outside = np.maximum(low - self.colors, self.colors - high)
            nearest = np.minimum(nearest, outside.max(axis=1).clip(0))
        return nearest

    def pixels_with(self, chosen: np.ndarray) -> np.ndarray:
        """Return which pixels have a color that is True in `chosen`."""
        return chosen[self._positions]


def color_threshold_mask(
    image: ColorImage,
    ground_ranges: Sequence[ColorRange],
    wall_ranges: Sequence[ColorRange],
    threshold: int,
) -> np.ndarray:
    """Return which pixels match the ground colors.

    Walkable pixels are within the threshold of a ground range. If there are
    wall ranges, the threshold also sets how ground and wall compete: at
    NEUTRAL_THRESHOLD the closer one wins, and walls win ties. Each step above
    gives ground a head start of 1, and each step below requires it to be closer
    by 1 more. Without this, walls would cancel out the threshold whenever the
    color lists cover most of the image.
    """
    if not ground_ranges:
        return np.zeros(image.shape, bool)

    ground = image.distances(ground_ranges)
    walkable = ground <= threshold
    if wall_ranges:
        head_start = threshold - NEUTRAL_THRESHOLD
        walkable &= ground < image.distances(wall_ranges) + head_start
    return image.pixels_with(walkable)


def _window_sums(values: np.ndarray, radius: int, axis: int) -> np.ndarray:
    """Add up each value and those up to `radius` away from it along an axis."""
    values = np.moveaxis(values, axis, 0)
    sums = values.copy()
    for distance in range(1, radius + 1):
        sums[distance:] += values[:-distance]
        sums[:-distance] += values[distance:]
    return np.moveaxis(sums, 0, axis)


def smooth(mask: np.ndarray, radius: int) -> np.ndarray:
    """Apply a square-neighborhood majority filter to a boolean mask.

    Neighborhoods are clipped at the image border, and the majority is taken
    over the pixels that remain. Ties keep the original pixel value.
    """
    if radius <= 0:
        return mask

    # The smallest type that holds a whole neighborhood is by far the fastest.
    counts = mask.astype(np.min_scalar_type((2 * radius + 1) ** 2))
    sizes = []
    for axis, length in enumerate(mask.shape):
        counts = _window_sums(counts, radius, axis)
        sizes.append(_window_sums(np.ones(length, counts.dtype), radius, 0))
    sizes = np.multiply.outer(*sizes)
    is_tie = (counts == sizes // 2) & (sizes % 2 == 0)
    return (counts > sizes // 2) | (is_tie & mask)


def components(mask: np.ndarray, connectivity: int) -> tuple[np.ndarray, np.ndarray]:
    """Label each connected True region from 1, and return the pixel counts."""
    neighbors = ndimage.generate_binary_structure(2, 2 if connectivity == 8 else 1)
    labels, count = ndimage.label(mask, neighbors)
    return labels, _count_values(labels, count + 1)[1:]


def segment_by_color(
    image: ColorImage,
    ground_ranges: Sequence[ColorRange],
    wall_ranges: Sequence[ColorRange],
    threshold: int,
    noise_radius: int,
    connectivity: int,
    min_region: int,
    masked: np.ndarray | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Return each pixel's region, or 0 if not walkable, and the regions' sizes.

    Pixels that are True in `masked` are never walkable.
    """
    mask = color_threshold_mask(image, ground_ranges, wall_ranges, threshold)
    mask = smooth(mask, noise_radius)
    if masked is not None:
        mask = mask & ~masked
    labels, region_sizes = components(mask, connectivity)

    if min_region > 1:
        # Drop small regions and renumber the remaining ones from 1.
        kept = region_sizes >= min_region
        new_labels = np.zeros(len(kept) + 1, labels.dtype)
        new_labels[1:][kept] = np.arange(1, np.count_nonzero(kept) + 1)
        labels = new_labels[labels]
        region_sizes = region_sizes[kept]

    return labels, region_sizes
