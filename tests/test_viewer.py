"""Tests that drive the real window. Skipped when no display is available."""
import json
import tempfile
import time
import tkinter as tk
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from PIL import Image

import maze_viewer
from ui.image_preview import ImagePreview

GROUND, WALL = (200, 200, 200), (180, 180, 180)


def single(color):
    return color, color


def display_available():
    try:
        tk.Tk().destroy()
    except tk.TclError:
        return False
    return True


@unittest.skipUnless(display_available(), "needs a display")
class ViewerTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.presets = self.folder / "presets.json"

        # A real dialog would block the tests, so each one must be expected.
        for module in ("messagebox", "simpledialog", "filedialog"):
            for name in {
                "messagebox": ("showerror", "showinfo", "askyesno"),
                "simpledialog": ("askstring",),
                "filedialog": ("askopenfilename", "asksaveasfilename"),
            }[module]:
                patcher = mock.patch(
                    f"tkinter.{module}.{name}",
                    side_effect=AssertionError(f"unexpected {name}"),
                )
                setattr(self, name, patcher.start())
                self.addCleanup(patcher.stop)

        with mock.patch.object(maze_viewer, "presets_path", lambda: self.presets):
            self.viewer = maze_viewer.MazeViewer()
        self.addCleanup(self.viewer.destroy)
        self.errors = []
        self.viewer.report_callback_exception = lambda *error: self.errors.append(error)
        self.addCleanup(lambda: self.assertEqual(self.errors, []))
        self.viewer.update()

    def answer(self, dialog, value=None):
        dialog.side_effect = None
        dialog.return_value = value

    def wait(self, condition):
        deadline = time.monotonic() + 5
        while not condition():
            self.assertLess(time.monotonic(), deadline, "timed out")
            self.viewer.update()
            time.sleep(0.002)

    def settle(self):
        """Wait for scheduled zooming and processing to finish."""
        self.wait(
            lambda: self.viewer.process_after_id is None
            and all(p._zoom_after_id is None for p in self.viewer.previews)
        )
        self.viewer.update()

    def open(self, image):
        path = self.folder / "maze.png"
        image.save(path)
        self.answer(self.askopenfilename, str(path))
        self.viewer.open_image()
        self.settle()

    def open_maze(self):
        """Open a ground-colored image whose right half is wall."""
        image = Image.new("RGB", (40, 20), GROUND)
        image.paste(WALL, (20, 0, 40, 20))
        self.open(image)

    def drag(self, start, end=None):
        """Drag between two canvas points, or click if only one is given."""
        preview = self.viewer.input_preview
        start, end = (SimpleNamespace(x=x, y=y) for x, y in (start, end or start))
        preview._start_drag(start)
        preview._drag(end)
        preview._end_drag(end)

    def mask_colors(self):
        image = self.viewer.binary_preview.image
        return image.getpixel((5, 10)), image.getpixel((35, 10))

    def test_picking_ground_and_wall_colors_updates_results(self):
        self.open_maze()
        self.assertIn("Pick at least one ground color", self.viewer.status.get())

        self.viewer.ground_panel.pick_button.invoke()
        self.drag((5, 5))
        self.settle()
        self.assertEqual(self.viewer.ground_panel.ranges, [single(GROUND)])
        self.assertEqual(self.mask_colors(), (255, 255))

        self.viewer.wall_panel.pick_button.invoke()
        self.drag((30, 5))
        self.settle()
        self.assertEqual(self.viewer.wall_panel.ranges, [single(WALL)])
        self.assertEqual(self.mask_colors(), (255, 0))

    def test_box_adds_each_color_once_and_outside_click_adds_none(self):
        self.open_maze()
        self.viewer.ground_panel.pick_button.invoke()
        self.drag((30, 10), (10, 2))
        self.drag((30, 10), (10, 2))
        self.drag((100, 100))
        self.assertEqual(
            self.viewer.ground_panel.ranges, [single(WALL), single(GROUND)]
        )

    def test_removing_selected_colors(self):
        panel = self.viewer.ground_panel
        panel.add(single((value,) * 3) for value in (30, 10, 20))
        panel._select({0, 2})
        panel.remove_button.invoke()
        self.assertEqual(panel.ranges, [single((20,) * 3)])

    def test_invalid_minimum_keeps_results_and_reports_in_status(self):
        self.open_maze()
        before = self.viewer.binary_preview.image
        self.viewer.minimum.set("abc")
        self.settle()
        self.assertIn("whole number", self.viewer.status.get())
        self.assertIs(self.viewer.binary_preview.image, before)

    def test_saving_results(self):
        self.answer(self.showinfo)
        self.viewer.save_result(self.viewer.binary_preview, "binary")
        self.showinfo.assert_called_once()

        self.open_maze()
        path = self.folder / "result.png"
        self.answer(self.asksaveasfilename, str(path))
        self.viewer.save_result(self.viewer.binary_preview, "binary")
        with Image.open(path) as saved:
            self.assertEqual(saved.size, (40, 20))

        self.answer(self.asksaveasfilename, str(self.folder / "missing" / "a.png"))
        self.answer(self.showerror)
        self.viewer.save_result(self.viewer.regions_preview, "regions")
        self.showerror.assert_called_once()

    def test_preset_round_trip_and_unsaved_warning(self):
        viewer, bar = self.viewer, self.viewer.preset_bar
        viewer.ground_panel.add([single(GROUND)])
        viewer.wall_panel.add([single(WALL)])
        viewer._set_threshold(20)
        saved = viewer._current_preset()
        self.answer(self.askstring, " mine ")
        bar.save()

        # Unsaved changes: declining keeps them, accepting restores the preset.
        viewer._set_threshold(50)
        bar.selected_name.set("mine")
        self.answer(self.askyesno, False)
        bar.load()
        self.assertEqual(viewer.threshold, 50)
        self.answer(self.askyesno, True)
        bar.load()
        self.assertEqual(viewer._current_preset(), saved)
        self.assertEqual(viewer.threshold_text.get(), "20 / 255")

        bar.delete()
        self.assertEqual(json.loads(self.presets.read_text()), {})

    def test_loading_unsorted_preset_sorts_and_saves_it(self):
        unsorted = {"threshold": 1, "ground": ["#030303", "#010101"], "wall": []}
        self.presets.write_text(json.dumps({"a": unsorted, "b": unsorted}))
        self.viewer.preset_bar.selected_name.set("a")
        self.viewer.preset_bar.load()
        stored = json.loads(self.presets.read_text())
        self.assertEqual(stored["a"]["ground"], ["#010101", "#030303"])
        self.assertEqual(stored["b"], unsorted)

    def test_damaged_presets_are_never_overwritten(self):
        self.presets.write_text("{oops")
        self.viewer.ground_panel.add([single(GROUND)])
        self.answer(self.askstring, "new")
        self.answer(self.showerror)
        self.viewer.preset_bar.save()
        self.showerror.assert_called_once()
        self.assertEqual(self.presets.read_text(), "{oops")

    def test_zoomed_drawing_matches_image_and_pick_box_snaps_to_pixels(self):
        # Each pixel's color is its position, so drawn pixels can be identified.
        image = Image.new("RGB", (250, 200))
        image.putdata([(x, y, 0) for y in range(200) for x in range(250)])
        self.open(image)
        preview: ImagePreview = self.viewer.input_preview
        picked = []

        for scale in (0.6, 1, 3.7, 12):
            with self.subTest(scale=scale):
                preview.stop_picking()
                preview.zoom_at(scale / preview.scale, 60, 50)
                self.settle()
                preview.start_picking(picked.append)

                start = SimpleNamespace(x=20, y=15)
                end = SimpleNamespace(x=95, y=72)
                preview._start_drag(start)
                preview._drag(end)
                box = tuple(map(int, preview.canvas.coords(preview._pick_box)))
                left, top, right, bottom = preview._picked_pixels(end)
                preview._end_drag(end)

                self.assertEqual(
                    picked[-1].getextrema()[:2],
                    ((left, right - 1), (top, bottom - 1)),
                )
                self.assertEqual(self.drawn(box[0], box[1]), (left, top))
                # Zoomed out, the next screen pixel can skip image pixels.
                outside_x, outside_y = self.drawn(box[2], box[3])
                self.assertGreaterEqual(outside_x, right)
                self.assertGreaterEqual(outside_y, bottom)
                inside_x, inside_y = self.drawn(box[2] - 1, box[3] - 1)
                self.assertLess(inside_x, right)
                self.assertLess(inside_y, bottom)

    def drawn(self, x, y):
        """Return the image position drawn at a scrolled canvas point."""
        preview = self.viewer.input_preview
        left, top = map(int, preview.canvas.coords(preview._image_item))
        color = preview.tk.call(str(preview._photo), "get", x - left, y - top)
        red, green, _blue = map(int, preview.tk.splitlist(color))
        return red, green

    def test_deep_zoom_only_draws_the_visible_part(self):
        self.open(Image.new("RGB", (1000, 1000)))
        preview = self.viewer.input_preview
        preview.zoom(12 / preview.scale)
        self.settle()
        self.assertEqual(preview.displayed_size, (12000, 12000))
        self.assertLessEqual(preview._photo.width(), preview.canvas.winfo_width() + 1)


if __name__ == "__main__":
    unittest.main()
