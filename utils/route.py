"""Find the shortest route between two pixels of a maze."""
from __future__ import annotations

import numpy as np

# The cost of a straight and of a diagonal step, close to 1 and the square root of 2.
STRAIGHT, DIAGONAL = 5, 7

# (row, column) in an image.
Pixel = tuple[int, int]


def nearest_walkable(walkable: np.ndarray, pixel: Pixel, radius: int) -> Pixel | None:
    """Return the walkable pixel closest to a pixel, or None if all are too far."""
    row, column = pixel
    top, left = max(0, row - radius), max(0, column - radius)
    nearby = walkable[top : row + radius + 1, left : column + radius + 1]
    rows, columns = np.nonzero(nearby)
    distances = np.hypot(rows + top - row, columns + left - column)
    if distances.min(initial=np.inf) > radius:
        return None
    closest = distances.argmin()
    return int(rows[closest]) + top, int(columns[closest]) + left


def shortest_route(
    walkable: np.ndarray, start: Pixel, end: Pixel, connectivity: int
) -> list[Pixel] | None:
    """Return the corners of the shortest route, or None if there is no route.

    The route moves in 8 directions. With a connectivity of 4, it never moves
    diagonally past the corner of a wall. Both ends are included, even if they are
    the same pixel.

    This is Dijkstra's algorithm. Costs are small whole numbers, so all pixels with
    the same cost are handled at once, which is fast in images with millions of them.
    """
    if not (walkable[start] and walkable[end]):
        return None

    # A border of walls keeps steps inside the image.
    padded = np.pad(walkable, 1)
    width = padded.shape[1]
    walkable = padded.ravel()
    first, last = ((row + 1) * width + column + 1 for row, column in (start, end))
    straight = (1, -1, width, -width)
    diagonal = [(x, y) for y in (width, -width) for x in (1, -1)]
    steps = np.array([*straight, *(x + y for x, y in diagonal)])

    unvisited = walkable.copy()
    unvisited[first] = False
    # Which of the steps reached each pixel.
    arrivals = np.zeros(walkable.size, np.uint8)
    # The pixels first reached at each cost, while they are still needed.
    reached = {0: np.array([first])}
    cost = 0

    def visit(pixels: np.ndarray, step: int) -> np.ndarray:
        pixels = pixels + steps[step]
        pixels = pixels[unvisited[pixels]]
        unvisited[pixels] = False
        arrivals[pixels] = step
        return pixels

    while unvisited[last]:
        if not reached:
            return None
        cost += 1
        found = []
        pixels = reached.get(cost - STRAIGHT)
        if pixels is not None:
            found += [visit(pixels, step) for step in range(4)]
        pixels = reached.pop(cost - DIAGONAL, None)
        if pixels is not None:
            for step, (x, y) in enumerate(diagonal, 4):
                if connectivity == 4:
                    is_open = walkable[pixels + x] & walkable[pixels + y]
                    found.append(visit(pixels[is_open], step))
                else:
                    found.append(visit(pixels, step))
        if any(map(len, found)):
            reached[cost] = np.concatenate(found)

    # Walk back from the end, keeping only the pixels where the direction changes.
    corners = [last]
    pixel, previous = last, None
    while pixel != first:
        step = arrivals[pixel]
        if previous is not None and step != previous:
            corners.append(pixel)
        pixel -= int(steps[step])
        previous = step
    corners.append(first)
    return [(pixel // width - 1, pixel % width - 1) for pixel in reversed(corners)]
