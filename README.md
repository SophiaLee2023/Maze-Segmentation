# Maze Segmentation

A desktop app that turns a map image of a maze into a bitmap of its walls, colors
its connected regions, and finds the shortest route between two points.

![The app with a maze open and a solved route in red](demo.png)

## Run

```sh
python -m pip install -r requirements.txt
python maze_viewer.py
```

## Use

1. **Open image…** and choose a PNG. Drag a box to crop it, or press **Import** to
   use all of it.
2. Choose a **Preset**, or **Pick** ground and wall colors from the original image.
3. Adjust the settings until the bitmap matches the maze. **Save…** keeps the
   colors and settings as a preset in `presets.json`.
4. Press **Solve** and click two points in the bitmap to draw the route.

| Control | Action |
| --- | --- |
| Scroll / drag | Zoom / pan |
| Drag between previews | Resize them |
| Hold space over a result | Show the original |
| Right-click a preview | Fit, or save the image |
| Right-click a setting | Reset it |
| Right-click a color | Remove it |
| Ctrl+Z | Undo a color change |

In the bitmap, walls are white, paths are black, and masked areas are gray.
