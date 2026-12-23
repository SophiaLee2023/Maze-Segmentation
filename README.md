# Maze Segmentation Desktop App

A Tkinter desktop app for segmenting maze images. Open a PNG, crop it,
and load a color preset or pick the ground and wall colors from the image. Adjust
the threshold slider, then inspect and save the bitmap of walls or the connected
regions. Each image preview zooms on its own.

## Run

```sh
python -m pip install -r requirements.txt
python maze_viewer.py
```

## Opening an image

**Open image…** first shows the image with a crop box. Drag a new box, or drag its
edges and corners, then press **Import** (or Enter). To import everything, press
**Import** right away. Smaller parts are quicker to work with. To choose another
part, open the image again.

## Ground and wall colors

Colors are picked from the input image into two lists. A pixel is walkable if it
is within the threshold of a ground color. Wall colors are optional, but help
when walls and hallways look similar.

With wall colors, the threshold slider also sets the balance between the lists:

- At **35**, the default, each pixel goes to whichever list has the closer color,
  and ties count as wall.
- **Higher** values favor ground, and can override wall colors you picked.
- **Lower** values keep only ground that is clearly different from the walls, and
  can drop ground colors you picked.

Each list has the same controls:

- **Pick** stays on until you press **Done**. Click a pixel to add its color, or
  drag a box to add the main colors inside it. The box snaps to whole image
  pixels; zoom in to select precisely.
- **Swatches** show each picked color once, sorted with grays first, then by hue,
  each from dark to light. Hover over one to see its hex value. Click to select,
  Ctrl-click to select several, Shift-click for a run, or press Ctrl+A for all.
- **Right-click** a swatch and choose **Remove** to remove it. If it is one of
  several selected colors, they are all removed. The Delete key does the same.
- **Ctrl+Z** takes back the last pick or removal in either list, one step at a time.
  Loading a preset starts over.

A box merges colors that are at most 24 apart in red, green, and blue into the
most common one, and skips those already covered by the list. The first merge
raises the threshold to 50 to make up for it, unless you set the threshold
yourself. A click always adds the exact color.

### Presets

**Save…** stores both color lists and all settings under a name. Choose a name
from **Preset** to load it again, with or without an image open. Loading
replaces the current colors and settings, and asks first if they are not saved.
A preset whose colors are unsorted is sorted and saved back when loaded.
**Delete** removes the chosen preset.

The `tlo` preset is loaded when the app starts, if it exists. To use another one,
change `DEFAULT_PRESET` in `maze_viewer.py`.

Presets can contain color ranges, such as `#500000-#ff4b4b`, which match every color
between both ends in red, green, and blue. `tlo` uses a few of them to recognize the
yellow and red walls. A range is shown as a swatch with both ends.

A preset can also have an `outline`: the colors of a closed line around the maze.
That line and everything outside it are then masked out: they are gray in the
results, and neither wall nor walkable. This also works if you import only a part of
the image. The `tlo` preset has the blue of the clover's edge. Add an outline to
another preset by editing `presets.json`; copies saved from a preset keep it.

Presets are kept in `presets.json` in the repo folder, so they can be committed
and shared. A packaged executable keeps its own `presets.json` beside it.

## Results

Results update automatically when a setting changes. Right-click a setting's
slider or box and choose **Reset** to restore its default.

**Smoothing** removes specks, and lines that are one or two pixels wide, such as
those drawn across the map. It suits images in which each block of the maze is about
10 pixels wide. Set it to 0 for images with much smaller blocks, whose walls and
paths it would erase.

Messages, such as the number of regions found or where a file was saved, are
printed in the terminal. Errors that stop an action open a dialog.

In **Bitmap**, walls are white (1) and walkable areas are black (0). It is saved
as a 1-bit PNG or, if the preset masks out the outside, as a palette PNG in which
masked areas are gray (2). Each color in **Regions** represents a connected
walkable area. Transparent areas of the opened PNG are treated as black.

- **Drag** with the left mouse button to pan a preview. While picking colors, use
  the original image's scrollbars instead.
- **Drag the gap** between two previews to resize them.
- **Scroll** to zoom around the pointer. The zoom level is shown in the
  bottom-right corner.
- **Right-click** a preview for **Fit**, which shows the whole image again, and
  **Save image…**, which saves it at full size.
- **Hold the space bar** with the pointer over **Bitmap** or **Regions** to see the
  original image there, at the same zoom and position. Panning and zooming still
  work.

### Solving

Press **Solve**, then click two points in **Bitmap** to draw the shortest route
between them in red. An error appears if no route connects them. Click again to
start another route, and press **Done** to stop. Dragging and scrolling still work.

A click close to a path counts as on it. Zoom in to choose a point precisely. Routes
move straight or diagonally, and pass between walls that touch at a corner only if
**Connectivity** is 8. The route is not part of the saved image, and is removed when
a setting changes.

## Project layout

- `maze_viewer.py` is the desktop application's main window.
- `ui/` contains its parts:
  - `image_preview.py` is a zoomable preview with panning, color picking, and routes.
  - `resizable_row.py` lets the previews be resized by dragging between them.
  - `context_menu.py` draws right-click menus inside the window.
  - `crop_dialog.py` asks which part of an image to import.
  - `color_panel.py` is a scrollable list of color swatches.
  - `preset_bar.py` saves, loads, and deletes color presets.
- `utils/` contains code that does not depend on the window:
  - `segmentation.py` tells walls from paths and finds the connected regions.
  - `route.py` finds the shortest route between two points.
  - `result_images.py` draws the bitmap and the regions.
  - `similar_colors.py` merges similar colors picked together.
  - `source_image.py` holds the imported part of an image.
  - `outline.py` finds what lies outside the maze's outline.
  - `colors.py` formats and sorts colors.
  - `presets.py` reads and writes the presets file.
  - `png_io.py` reads PNG images.
- `presets.json` contains the saved color presets.

## Packaging

Package a standalone executable:

```sh
python -m pip install -r requirements.txt pyinstaller
pyinstaller --onefile --windowed maze_viewer.py
```
