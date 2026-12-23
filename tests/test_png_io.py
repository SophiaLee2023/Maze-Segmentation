import tempfile
import unittest
from pathlib import Path

from PIL import Image

from utils.png_io import read_png


class ReadPngTests(unittest.TestCase):
    def read(self, image):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "image.png"
            image.save(path)
            return read_png(path)

    def test_transparency_is_composited_over_black(self):
        result = self.read(Image.new("RGBA", (1, 1), (200, 100, 50, 0)))
        self.assertEqual(result.mode, "RGB")
        self.assertEqual(result.getpixel((0, 0)), (0, 0, 0))

    def test_palette_image(self):
        image = Image.new("RGB", (2, 2), (10, 20, 30)).quantize(4)
        self.assertEqual(self.read(image).getpixel((0, 0)), (10, 20, 30))

    def test_16_bit_grayscale_is_rescaled(self):
        for value, expected in ((0, 0), (257 * 128, 128), (65535, 255)):
            image = Image.new("I;16", (1, 1), value)
            self.assertEqual(self.read(image).getpixel((0, 0)), (expected,) * 3)
