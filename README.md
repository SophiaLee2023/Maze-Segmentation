# Maze Segmentation Desktop App

A Tkinter desktop app for segmenting maze images. Open a PNG and pick one or
more hallway ground colors, and optionally wall colors, from the image. Adjust
the color-threshold slider, then inspect and save the binary walkability mask or
connected-region labels. Each image preview has its own zoom controls and a Fit
button.

## Run

```sh
python -m pip install -r requirements.txt
python maze_viewer.py
```

## Ground and wall colors

Colors are picked from the input image into two lists. A pixel is walkable if it
is within the threshold of a ground entry and closer to it than to any wall
entry. A pixel that matches both equally counts as wall. Wall colors are
optional, but help when walls and hallways look similar.

Each list has the same controls:

- **Pick from image** stays on until you press **Done picking**. Click a pixel
  to add its color, or drag a box to add every color inside it. The box snaps to
  whole image pixels; zoom in to select precisely.
- **Swatches** show each picked color once, sorted with grays first, then by hue,
  each from dark to light. Hover over one to see its hex value. Click to select,
  Ctrl-click to select several, Shift-click for a run, or press Ctrl+A for all.
- **Remove** (or the Delete key) removes the selected colors.

### Presets

**Save…** stores both color lists and the threshold under a name. Choose a name
from **Color preset** to load it again, with or without an image open. Loading
replaces the current colors, and asks first if they are not saved. A preset
whose colors are unsorted is sorted and saved back when loaded. **Delete**
removes the chosen preset.

Presets are kept in `presets.json` in the repo folder, so they can be committed
and shared. A packaged executable keeps its own `presets.json` beside it.

## Results

Results update automatically when a setting changes. White pixels in the binary
output are walkable, and each color in the region output represents a connected
walkable area. Transparent areas of the PNG are treated as black.

Hold the left mouse button and drag inside a preview to pan it (while
picking colors, use the input image's scrollbars instead). Scroll over a
preview to zoom smoothly around the pointer; use the **+**, **−**, and **Fit**
controls for zooming with buttons.

## Project layout

- `maze_viewer.py` is the desktop application's main window.
- `ui/` contains its parts:
  - `image_preview.py` is a zoomable preview with panning and color picking.
  - `color_panel.py` is a scrollable list of color swatches.
  - `preset_bar.py` saves, loads, and deletes color presets.
- `utils/` contains code that does not depend on the window:
  - `segmentation.py` contains the image-processing functions.
  - `colors.py` formats and sorts colors.
  - `presets.py` reads and writes the presets file.
  - `png_io.py` reads PNG images.
- `tests/` contains the tests, one file per module plus `test_viewer.py`, which
  drives the real window and is skipped without a display.
- `map.png` is a sample image.
- `presets.json` contains the saved color presets.

## Development

Run the tests from the repo folder:

```sh
python -m unittest discover tests
```

Package a standalone executable:

```sh
python -m pip install -r requirements-build.txt
pyinstaller --onefile --windowed maze_viewer.py
```
