import unittest

from utils.colors import sort_ranges


class SortTests(unittest.TestCase):
    def test_grays_then_hues_dark_to_light_without_duplicates(self):
        expected = [
            (color, color)
            for color in (
                (34, 34, 34),
                (113, 113, 113),
                (90, 0, 8),  # Reds on both sides of the hue seam stay together.
                (143, 40, 36),
                (250, 0, 10),
                (78, 100, 50),
                (32, 64, 125),
            )
        ]
        self.assertEqual(sort_ranges([*reversed(expected), *expected]), expected)
