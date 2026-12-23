import unittest

from utils.segmentation import (
    color_threshold_mask,
    colorize_regions,
    components,
    segment_by_color,
    smooth,
)


class SegmentationTests(unittest.TestCase):
    def test_threshold_is_inclusive_and_checks_every_channel(self):
        rgb = bytes((100, 100, 100, 110, 90, 100, 100, 100, 111, 89, 100, 100))
        mask = color_threshold_mask(4, 1, rgb, [((100,) * 3, (100,) * 3)], [], 10)
        self.assertEqual(list(mask), [1, 1, 0, 0])

    def test_ground_ranges_are_inclusive_and_combined(self):
        rgb = b"".join(bytes([value] * 3) for value in (9, 10, 20, 21, 200, 201))
        ranges = [((10,) * 3, (20,) * 3), ((200,) * 3, (200,) * 3)]
        mask = color_threshold_mask(6, 1, rgb, ranges, [], 0)
        self.assertEqual(list(mask), [0, 1, 1, 0, 1, 0])

    def test_no_ground_colors_means_nothing_is_walkable(self):
        self.assertEqual(color_threshold_mask(2, 1, bytes(6), [], [], 255), bytes(2))

    def test_wall_colors_claim_closer_pixels_and_ties(self):
        rgb = b"".join(bytes([value] * 3) for value in (100, 109, 110, 111, 120))
        ground = [((100,) * 3, (100,) * 3)]
        wall = [((120,) * 3, (120,) * 3)]
        mask = color_threshold_mask(5, 1, rgb, ground, wall, 50)
        self.assertEqual(list(mask), [1, 1, 0, 0, 0])
        # Walls never make a pixel beyond the ground threshold walkable.
        mask = color_threshold_mask(5, 1, rgb, ground, wall, 5)
        self.assertEqual(list(mask), [1, 0, 0, 0, 0])

    def test_wall_color_carves_out_of_ground_range(self):
        rgb = b"".join(bytes([value] * 3) for value in (10, 15, 20))
        ground, wall = [((10,) * 3, (20,) * 3)], [((15,) * 3, (15,) * 3)]
        mask = color_threshold_mask(3, 1, rgb, ground, wall, 0)
        self.assertEqual(list(mask), [1, 0, 1])

    def test_smoothing_preserves_open_area_at_image_border(self):
        mask = bytearray([1] * 25)
        mask[12] = 0
        self.assertEqual(smooth(mask, 5, 5, 1), bytearray([1] * 25))

    def test_smoothing_uses_clipped_majority_at_border(self):
        # The corner sees 3 of 4 walkable pixels.
        mask = bytearray([1, 1, 0, 1, 0, 0, 0, 0, 0])
        self.assertEqual(smooth(mask, 3, 3, 1)[0], 1)

    def test_smoothing_tie_keeps_original(self):
        mask = bytearray([1, 0, 1, 0])
        self.assertEqual(smooth(mask, 2, 2, 1), mask)

    def test_connectivity(self):
        mask = bytearray([1, 0, 0, 1])
        self.assertEqual(components(mask, 2, 2, 4)[1], [1, 1])
        self.assertEqual(components(mask, 2, 2, 8)[1], [2])

    def test_small_regions_are_removed_and_labels_renumbered(self):
        rgb = b"".join(bytes([value] * 3) for value in (9, 0, 9, 9, 0, 9, 9, 9))
        mask, labels, sizes = segment_by_color(8, 1, rgb, [((9,) * 3, (9,) * 3)], [], 0, 0, 4, 2)
        self.assertEqual(list(mask), [0, 0, 1, 1, 0, 1, 1, 1])
        self.assertEqual(labels, [0, 0, 1, 1, 0, 2, 2, 2])
        self.assertEqual(sizes, [2, 3])

    def test_region_colors_are_unique(self):
        pixels = colorize_regions(list(range(20_001)))
        colors = {pixels[i : i + 3] for i in range(0, len(pixels), 3)}
        self.assertEqual(len(colors), 20_001)
