import tempfile
import unittest
from pathlib import Path

from utils.presets import Preset, load_presets, save_presets


class PresetTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "settings" / "presets.json"

    def test_round_trip(self):
        color = ((1, 2, 3), (1, 2, 3))
        presets = {"Clover – é": Preset((color, ((0, 0, 0), (255, 16, 9))), (), 42)}
        save_presets(self.path, presets)
        self.assertEqual(load_presets(self.path), presets)

    def test_missing_file_has_no_presets(self):
        self.assertEqual(load_presets(self.path), {})

    def test_damaged_files_are_reported(self):
        self.path.parent.mkdir()
        bad_color = '{"a": {"ground": ["red"], "wall": [], "threshold": 1}}'
        for text in ("{", "[]", '{"a": {}}', bad_color):
            self.path.write_text(text)
            with self.subTest(text), self.assertRaises(ValueError):
                load_presets(self.path)
