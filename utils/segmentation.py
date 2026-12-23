"""Pixel thresholding and connected-region helpers for maze images."""
from __future__ import annotations

import collections
import functools
import itertools
from collections.abc import Sequence

import numpy as np
from PIL import Image, ImageChops

from utils.colors import Color, ColorRange

# At this threshold, a pixel goes to whichever of ground and wall is closer.
NEUTRAL_THRESHOLD = 35


@functools.lru_cache(maxsize=1)
def _palette(rgb: bytes) -> tuple[list[Color], list[int]]:
    """Return the distinct colors and each pixel's index into them."""
    pixels = list(zip(rgb[0::3], rgb[1::3], rgb[2::3]))
    positions = {color: index for index, color in enumerate(dict.fromkeys(pixels))}
    return list(positions), [positions[pixel] for pixel in pixels]


@functools.lru_cache(maxsize=1)
def count_colors(rgb: bytes) -> dict[Color, int]:
    """Return how many pixels have each distinct color."""
    colors, pixel_colors = _palette(rgb)
    counts = collections.Counter(pixel_colors)
    return {color: counts[index] for index, color in enumerate(colors)}


@functools.lru_cache(maxsize=1024)
def _channel_distances(low: int, high: int) -> list[int]:
    """Return the distance from each channel value to an inclusive range."""
    return [max(low - value, value - high, 0) for value in range(256)]


@functools.lru_cache(maxsize=4)
def _palette_distances(rgb: bytes, ranges: tuple[ColorRange, ...]) -> bytes:
    """Return each distinct color's distance to its nearest color range.

    The distance is the largest per-channel difference, and 0 inside a range.
    Working on distinct colors keeps long color lists fast, and caching lets the
    threshold change without measuring again.
    """
    colors, _ = _palette(rgb)
    palette = Image.frombytes(
        "RGB", (len(colors), 1), bytes(itertools.chain.from_iterable(colors))
    )
    channels = palette.split()
    nearest = Image.new("L", palette.size, 255)
    for low, high in ranges:
        red, green, blue = (
            channel.point(_channel_distances(channel_low, channel_high))
            for channel, channel_low, channel_high in zip(channels, low, high)
        )
        distance = ImageChops.lighter(ImageChops.lighter(red, green), blue)
        nearest = ImageChops.darker(nearest, distance)
    return nearest.tobytes()


def color_threshold_mask(
    width: int,
    height: int,
    rgb: bytes | bytearray,
    ground_ranges: Sequence[ColorRange],
    wall_ranges: Sequence[ColorRange],
    threshold: int,
) -> bytearray:
    """Mark pixels that match the ground colors.

    Walkable pixels are within the threshold of a ground range. If there are
    wall ranges, the threshold also sets how ground and wall compete: at
    NEUTRAL_THRESHOLD the closer one wins, and walls win ties. Each step above
    gives ground a head start of 1, and each step below requires it to be closer
    by 1 more. Without this, walls would cancel out the threshold whenever the
    color lists cover most of the image.
    """
    if not ground_ranges:
        return bytearray(width * height)

    rgb = bytes(rgb)
    ground_distances = _palette_distances(rgb, tuple(ground_ranges))
    if wall_ranges:
        wall_distances = _palette_distances(rgb, tuple(wall_ranges))
        head_start = threshold - NEUTRAL_THRESHOLD
        walkable = [
            ground <= threshold and ground < wall + head_start
            for ground, wall in zip(ground_distances, wall_distances)
        ]
    else:
        walkable = [ground <= threshold for ground in ground_distances]

    _, pixel_colors = _palette(rgb)
    return bytearray(map(walkable.__getitem__, pixel_colors))


def _window_ranges(length: int, radius: int) -> list[tuple[int, int]]:
    """Return the clipped [start, end) window around each position."""
    return [
        (max(0, position - radius), min(length, position + radius + 1))
        for position in range(length)
    ]


def smooth(
    mask: bytes | bytearray,
    width: int,
    height: int,
    radius: int,
) -> bytearray:
    """Apply a square-neighborhood majority filter to a binary mask.

    Neighborhoods are clipped at the image border, and the majority is taken
    over the pixels that remain. Ties keep the original pixel value.
    """
    if radius <= 0:
        return bytearray(mask)

    filtered = bytearray(len(mask))
    rows = [mask[y * width : (y + 1) * width] for y in range(height)]
    x_windows = _window_ranges(width, radius)

    for y, (y_start, y_end) in enumerate(_window_ranges(height, radius)):
        column_sums = map(sum, zip(*rows[y_start:y_end]))
        prefix = list(itertools.accumulate(column_sums, initial=0))
        row_count = y_end - y_start

        for x, (x_start, x_end) in enumerate(x_windows):
            # Positive when most of the neighborhood is walkable, 0 for a tie.
            balance = 2 * (prefix[x_end] - prefix[x_start]) - row_count * (
                x_end - x_start
            )
            if balance > 0 or (balance == 0 and rows[y][x]):
                filtered[y * width + x] = 1

    return filtered


def components(
    mask: bytes | bytearray,
    width: int,
    height: int,
    connectivity: int,
) -> tuple[list[int], list[int]]:
    """Label each connected walkable region and return its pixel counts."""
    labels = [0] * len(mask)
    neighbors = ((-1, 0), (1, 0), (0, -1), (0, 1))

    if connectivity == 8:
        neighbors += ((-1, -1), (1, -1), (-1, 1), (1, 1))

    region_sizes = []
    next_label = 0

    for start, walkable in enumerate(mask):
        if not walkable or labels[start]:
            continue

        next_label += 1
        labels[start] = next_label
        queue = collections.deque([start])
        region_size = 0

        while queue:
            pixel_index = queue.popleft()
            region_size += 1
            x = pixel_index % width
            y = pixel_index // width

            for dx, dy in neighbors:
                neighbor_x = x + dx
                neighbor_y = y + dy
                if not (0 <= neighbor_x < width and 0 <= neighbor_y < height):
                    continue

                neighbor_index = neighbor_y * width + neighbor_x
                if mask[neighbor_index] and not labels[neighbor_index]:
                    labels[neighbor_index] = next_label
                    queue.append(neighbor_index)

        region_sizes.append(region_size)

    return labels, region_sizes


def segment_by_color(
    width: int,
    height: int,
    rgb: bytes | bytearray,
    ground_ranges: Sequence[ColorRange],
    wall_ranges: Sequence[ColorRange],
    threshold: int,
    noise_radius: int,
    connectivity: int,
    min_region: int,
    masked: np.ndarray | None = None,
) -> tuple[bytearray, list[int], list[int]]:
    """Create a color-based walkability mask and connected-region labels.

    Pixels that are True in `masked` are never walkable.
    """
    mask = color_threshold_mask(
        width, height, rgb, ground_ranges, wall_ranges, threshold
    )
    mask = smooth(mask, width, height, noise_radius)
    if masked is not None:
        walkable = np.frombuffer(mask, np.uint8).astype(bool) & ~masked.ravel()
        mask = bytearray(walkable.astype(np.uint8).tobytes())
    labels, region_sizes = components(mask, width, height, connectivity)

    if min_region > 1:
        # Drop small regions and renumber the remaining ones from 1.
        new_labels = [0]
        kept_sizes = []
        for size in region_sizes:
            if size >= min_region:
                kept_sizes.append(size)
                new_labels.append(len(kept_sizes))
            else:
                new_labels.append(0)

        labels = [new_labels[label] for label in labels]
        region_sizes = kept_sizes
        mask = bytearray(label > 0 for label in labels)

    return mask, labels, region_sizes
