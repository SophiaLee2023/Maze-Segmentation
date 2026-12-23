#!/usr/bin/env python3
"""Desktop image viewer for maze segmentation."""
from __future__ import annotations

import math
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import numpy as np
from PIL import Image

from ui.color_panel import ColorPanel
from ui.context_menu import ContextMenu
from ui.crop_dialog import ask_crop
from ui.image_preview import CLICK_TOLERANCE, ImagePreview
from ui.preset_bar import PresetBar
from ui.resizable_row import ResizableRow
from utils.colors import ColorRange
from utils.png_io import read_png
from utils.presets import Preset, presets_path
from utils.result_images import bitmap_image, regions_image
from utils.route import nearest_walkable, shortest_route
from utils.segmentation import NEUTRAL_THRESHOLD, segment_by_color
from utils.similar_colors import merge_similar
from utils.source_image import SourceImage

# The ground and wall colors.
ColorLists = tuple[tuple[ColorRange, ...], tuple[ColorRange, ...]]

PROCESS_DELAY_MS = 150
# Holding a key can repeat as quick releases and presses, so releases must last.
KEY_RELEASE_DELAY_MS = 60
# Loaded at startup, if it exists.
DEFAULT_PRESET = "tlo"
DEFAULT_RADIUS = str(Preset.smoothing)
DEFAULT_CONNECTIVITY = str(Preset.connectivity)
DEFAULT_MINIMUM = str(Preset.min_size)
# Merged colors stand for a range of shades, so they need more tolerance.
MERGED_THRESHOLD = 50


class MazeViewer(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Maze Segmentation Viewer")
        self.geometry("1200x780")
        self.minsize(1000, 560)

        self.source: SourceImage | None = None
        # The preset's outline colors. The outline and all around it are masked out.
        self.outline: tuple[ColorRange, ...] = ()
        self.picking_panel: ColorPanel | None = None
        self.solving = False
        # The (x, y) pixel clicked first, until the second one is clicked.
        self.route_start: tuple[int, int] | None = None
        self.colors: ColorLists = ((), ())
        # Earlier colors, oldest first, each with the threshold that the change
        # after them raised, if it did.
        self.color_history: list[tuple[ColorLists, int | None]] = []
        self.process_after_id: str | None = None
        self.hide_original_after_id: str | None = None
        # The original is shown over the preview under the pointer while space is held.
        self.space_held = False
        self.hovered_preview: ImagePreview | None = None

        self._build_controls()
        self._build_previews()

        self.bind("<Button-1>", self._on_click)
        self.bind("<KeyPress-space>", self._on_space_press)
        self.bind("<KeyRelease-space>", self._on_space_release)
        for sequence in ("<Control-z>", "<Control-Lock-Z>"):
            self.bind(sequence, self._on_undo_key)
        # These also receive the events of every widget in the window.
        self.bind("<Enter>", self._on_pointer_enter)
        self.bind("<Leave>", lambda _event: self._set_hovered_preview(None))
        # The key's release goes elsewhere if the window loses focus meanwhile.
        self.bind("<FocusOut>", lambda _event: self._hide_original())

        self.preset_bar.load_if_saved(DEFAULT_PRESET)
        print("Open a PNG to begin.")

    def destroy(self) -> None:
        self._cancel_scheduled_process()
        self._cancel_hide_original()
        super().destroy()

    # Layout

    def _build_controls(self) -> None:
        controls = ttk.LabelFrame(self, text="Settings", padding=10)
        controls.pack(fill="x", padx=12, pady=10)
        controls.columnconfigure(1, weight=1)

        self._build_file_controls(controls)

        colors = ttk.Frame(controls)
        colors.grid(row=1, column=0, columnspan=2, sticky="ew")
        self.ground_panel = ColorPanel(
            colors, "Ground", self.toggle_picking, self._on_colors_changed
        )
        self.wall_panel = ColorPanel(
            colors, "Walls", self.toggle_picking, self._on_colors_changed
        )
        self.color_panels = (self.ground_panel, self.wall_panel)
        for column, panel in enumerate(self.color_panels):
            colors.columnconfigure(column, weight=1, uniform="colors")
            panel.grid(
                row=0, column=column, sticky="nsew", padx=(0 if column == 0 else 8, 0)
            )

        self._build_region_controls(controls)
        self._build_threshold_control(controls)

    def _build_file_controls(self, parent: ttk.LabelFrame) -> None:
        row = ttk.Frame(parent)
        row.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 10))
        ttk.Button(row, text="Open image…", command=self.open_image).pack(side="left")
        self.solve_button = ttk.Button(
            row, text="Solve", command=self.toggle_solving, state="disabled"
        )
        self.solve_button.pack(side="left", padx=(8, 0))
        self.preset_bar = PresetBar(
            row,
            presets_path(),
            get_current=self._current_preset,
            apply=self._apply_preset,
        )
        self.preset_bar.pack(side="right")

    def _build_region_controls(self, parent: ttk.LabelFrame) -> None:
        filters = ttk.Frame(parent)
        filters.grid(row=2, column=0, sticky="w", pady=(10, 0))

        self.radius = tk.StringVar(value=DEFAULT_RADIUS)
        self.connectivity = tk.StringVar(value=DEFAULT_CONNECTIVITY)
        self.minimum = tk.StringVar(value=DEFAULT_MINIMUM)

        self.setting_menus: list[ContextMenu] = []
        # Settings without a list of values are typed in.
        for column, (label, variable, default, values) in enumerate(
            (
                ("Smoothing", self.radius, DEFAULT_RADIUS, ("0", "1", "2")),
                ("Connectivity", self.connectivity, DEFAULT_CONNECTIVITY, ("4", "8")),
                ("Min. size", self.minimum, DEFAULT_MINIMUM, None),
            )
        ):
            ttk.Label(filters, text=label).grid(
                row=0, column=column, sticky="w", padx=(0, 10)
            )
            if values:
                field = ttk.Combobox(
                    filters,
                    textvariable=variable,
                    values=values,
                    width=5,
                    state="readonly",
                )
            else:
                field = ttk.Entry(filters, textvariable=variable, width=8)
            field.grid(row=1, column=column, sticky="w", padx=(0, 10))
            self.setting_menus.append(
                ContextMenu(
                    field,
                    {"Reset": lambda setting=variable, value=default: setting.set(value)},
                )
            )

        for setting in (self.radius, self.connectivity, self.minimum):
            setting.trace_add("write", lambda *_: self._schedule_process())

    def _build_threshold_control(self, parent: ttk.LabelFrame) -> None:
        group = ttk.Frame(parent)
        group.grid(row=2, column=1, sticky="ew", padx=(16, 0), pady=(10, 0))
        group.columnconfigure(0, weight=1)

        self.threshold = NEUTRAL_THRESHOLD
        # Whether the user chose the threshold, by dragging or loading a preset.
        self.threshold_chosen = False
        self.threshold_position = tk.DoubleVar()
        self.threshold_text = tk.StringVar()
        ttk.Label(group, text="Threshold").grid(row=0, column=0, sticky="w")
        ttk.Label(group, textvariable=self.threshold_text, width=9).grid(
            row=0, column=1, sticky="e"
        )
        slider = ttk.Scale(
            group,
            from_=0,
            to=255,
            variable=self.threshold_position,
            command=self._on_threshold_drag,
            style=self._create_slider_style(),
        )
        slider.grid(row=1, column=0, columnspan=2, sticky="ew")
        self.setting_menus.append(ContextMenu(slider, {"Reset": self.reset_threshold}))
        self._set_threshold(NEUTRAL_THRESHOLD)

    def _create_slider_style(self) -> str:
        """Give sliders a plain handle. The usual one has a line in the middle."""
        # Tk does not hold a reference, so keep the image alive here.
        self.slider_handle = tk.PhotoImage(master=self, width=12, height=18)
        self.slider_handle.put("#707070", to=(0, 0, 12, 18))
        self.slider_handle.put("#f5f5f5", to=(1, 1, 11, 17))

        style = ttk.Style(self)
        style.element_create("Plain.Scale.slider", "image", self.slider_handle)
        name = "Plain.Horizontal.TScale"
        handle = ("Plain.Scale.slider", {"side": "left", "sticky": ""})
        style.layout(
            name,
            [("Horizontal.Scale.trough", {"sticky": "nswe", "children": [handle]})],
        )
        return name

    def _build_previews(self) -> None:
        row = ResizableRow(self)
        row.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        self.input_preview, self.binary_preview, self.regions_preview = (
            ImagePreview(row, title, lambda title=title: self.save_image(title))
            for title in ("Original", "Bitmap", "Regions")
        )
        self.previews = (self.input_preview, self.binary_preview, self.regions_preview)
        row.set_widgets(self.previews)

    # Opening and saving

    def open_image(self) -> None:
        filename = filedialog.askopenfilename(
            title="Open maze image",
            filetypes=(("PNG images", "*.png"), ("All files", "*.*")),
        )
        if not filename:
            return

        path = Path(filename)
        try:
            image = read_png(path)
        except Exception as error:
            messagebox.showerror(
                "Could not open image", f"Choose a valid PNG image.\n\n{error}"
            )
            return

        box = ask_crop(self, image)
        if box is None:
            return

        for preview in self.previews:
            preview.clear()
        for panel in self.color_panels:
            panel.enable_picking()
        self._set_picking(None)
        self._set_solving(False)
        self.solve_button.configure(state="normal")

        self.source = SourceImage(path, image, box)
        image = self.source.image
        print(f"Loaded {path.name} · {image.width} × {image.height}")
        self.input_preview.set_image(image)
        self.binary_preview.overlay = self.regions_preview.overlay = image
        self.process()

    def save_image(self, title: str) -> None:
        """Save the image shown in the preview with the given title."""
        preview = next(p for p in self.previews if p.cget("text") == title)
        if preview.image is None or self.source is None:
            return

        filename = filedialog.asksaveasfilename(
            defaultextension=".png",
            initialfile=f"{self.source.path.stem}-{title.lower()}.png",
            filetypes=(("PNG image", "*.png"),),
        )
        if not filename:
            return

        try:
            preview.image.save(filename, format="PNG")
        except OSError as error:
            messagebox.showerror("Could not save image", str(error))
            return
        print(f"Saved {filename}")

    # Showing the original over the results

    def _on_click(self, event: tk.Event) -> None:
        # A clicked button keeps the keyboard, so space would press it again.
        if event.widget.winfo_class() == "TButton":
            self.focus_set()

    def _on_space_press(self, event: tk.Event) -> None:
        # Space types in text fields, and presses buttons reached with Tab.
        if event.widget.winfo_class() in ("TEntry", "TButton"):
            return
        self._cancel_hide_original()
        self.space_held = True
        self._update_overlays()

    def _on_space_release(self, _event: tk.Event) -> None:
        self._cancel_hide_original()
        self.hide_original_after_id = self.after(
            KEY_RELEASE_DELAY_MS, self._hide_original
        )

    def _hide_original(self) -> None:
        self._cancel_hide_original()
        self.space_held = False
        self._update_overlays()

    def _on_pointer_enter(self, event: tk.Event) -> None:
        # The zoom level is a widget of its own, inside the canvas.
        widgets = (event.widget, event.widget.master)
        self._set_hovered_preview(
            next((p for p in self.previews if p.canvas in widgets), None)
        )

    def _set_hovered_preview(self, preview: ImagePreview | None) -> None:
        self.hovered_preview = preview
        self._update_overlays()

    def _update_overlays(self) -> None:
        for preview in (self.binary_preview, self.regions_preview):
            preview.show_overlay(self.space_held and preview is self.hovered_preview)

    def _cancel_hide_original(self) -> None:
        if self.hide_original_after_id is not None:
            self.after_cancel(self.hide_original_after_id)
            self.hide_original_after_id = None

    # Presets

    def _current_preset(self) -> Preset:
        return Preset(
            ground=tuple(self.ground_panel.ranges),
            wall=tuple(self.wall_panel.ranges),
            threshold=self.threshold,
            outline=self.outline,
            smoothing=int(self.radius.get()),
            connectivity=int(self.connectivity.get()),
            # Text that is not a valid size counts as the default.
            min_size=self._minimum_region() or Preset.min_size,
        )

    def _apply_preset(self, preset: Preset) -> None:
        self.outline = preset.outline
        self._replace_colors((preset.ground, preset.wall))
        self.color_history.clear()
        self._set_threshold(preset.threshold)
        self.threshold_chosen = True
        self.radius.set(str(preset.smoothing))
        self.connectivity.set(str(preset.connectivity))
        self.minimum.set(str(preset.min_size))
        # The outline or threshold can differ even if the colors do not.
        self._schedule_process()

    # Color picking

    def toggle_picking(self, panel: ColorPanel) -> None:
        if self.picking_panel is panel:
            self._set_picking(None)
            print("Done picking.")
            return

        self._set_picking(panel)
        kind = "ground" if panel is self.ground_panel else "wall"
        print(f"Click a {kind} color, or drag a box around several.")

    def _set_picking(self, active_panel: ColorPanel | None) -> None:
        self.picking_panel = active_panel
        for panel in self.color_panels:
            panel.set_picking(panel is active_panel)
        if active_panel is None:
            self.input_preview.stop_picking()
        else:
            self.input_preview.start_picking(self._add_picked_colors)

    def _add_picked_colors(self, region: Image.Image | None) -> None:
        """Add a clicked color as it is, or the main colors of a picked box."""
        if region is None:
            print("Pick inside the image.")
            return
        panel = self.picking_panel
        if panel is None or self.source is None:
            return

        colors = [color for _, color in region.getcolors(region.width * region.height)]
        if region.size == (1, 1):
            # Clicking a color is deliberate, even if it is close to another one.
            panel.add([(colors[0], colors[0])])
            return

        merged = merge_similar(colors, self.source.colors.count_colors(), panel.ranges)
        if not merged:
            print("Already covered by similar colors.")
            return
        threshold = self.threshold
        panel.add((color, color) for color in merged)
        if (
            len(merged) < len(colors)
            and not self.threshold_chosen
            and threshold != MERGED_THRESHOLD
        ):
            self._set_threshold(MERGED_THRESHOLD)
            self.color_history[-1] = (self.color_history[-1][0], threshold)

    def _on_colors_changed(self) -> None:
        colors = tuple(tuple(panel.ranges) for panel in self.color_panels)
        if colors != self.colors:
            self.color_history.append((self.colors, None))
            self.colors = colors
        self._schedule_process()

    def _replace_colors(self, colors: ColorLists) -> None:
        """Change both lists without adding to the history."""
        history = self.color_history.copy()
        for panel, ranges in zip(self.color_panels, colors):
            if tuple(panel.ranges) != ranges:
                panel.replace(ranges)
        self.color_history = history

    def undo_colors(self) -> None:
        """Take back the last time colors were picked or removed."""
        if not self.color_history:
            print("Nothing to undo.")
            return
        colors, raised_from = self.color_history.pop()
        self._replace_colors(colors)
        # Leave the threshold alone if the user has changed it since.
        if raised_from is not None and not self.threshold_chosen:
            self._set_threshold(raised_from)

    def _on_undo_key(self, event: tk.Event) -> None:
        if event.widget.winfo_class() != "TEntry":
            self.undo_colors()

    # Solving

    def toggle_solving(self) -> None:
        self._set_solving(not self.solving)
        if self.solving:
            self._clear_route()
            print("Click the start and the end of a route in the bitmap.")

    def _set_solving(self, solving: bool) -> None:
        """Turn solving on or off. A finished route stays visible."""
        self.solving = solving
        self.solve_button.configure(text="Done" if solving else "Solve")
        self.binary_preview.set_click_handler(self._add_route_end if solving else None)
        if self.route_start is not None:
            self._clear_route()

    def _clear_route(self) -> None:
        self.route_start = None
        self.binary_preview.show_route([])

    def _add_route_end(self, pixel: tuple[int, int] | None) -> None:
        """Start a route at a clicked pixel, or finish the one already started."""
        preview = self.binary_preview
        if pixel is None:
            print("Click inside the bitmap.")
            return

        walkable = np.asarray(preview.image) == 0
        # Paths can be thinner than a screen pixel, so allow for a near miss.
        reach = math.ceil(CLICK_TOLERANCE / preview.scale)
        found = nearest_walkable(walkable, pixel[::-1], reach)
        if found is None:
            print("Click a path, not a wall.")
            return

        if self.route_start is None:
            self.route_start = found[::-1]
            preview.show_route([self.route_start])
            return

        start = self.route_start[::-1]
        route = shortest_route(walkable, start, found, int(self.connectivity.get()))
        self._clear_route()
        if route is None:
            messagebox.showerror("No route", "No route connects these two points.")
            return
        preview.show_route([(column, row) for row, column in route])

    # Segmentation

    def _set_threshold(self, threshold: int) -> None:
        self.threshold = threshold
        self.threshold_position.set(threshold)
        self.threshold_text.set(f"{threshold} / 255")

    def reset_threshold(self) -> None:
        self._set_threshold(NEUTRAL_THRESHOLD)
        self.threshold_chosen = False
        self._schedule_process()

    def _on_threshold_drag(self, position: str) -> None:
        self.threshold_chosen = True
        threshold = round(float(position))
        if threshold != self.threshold:
            self.threshold = threshold
            self.threshold_text.set(f"{threshold} / 255")
            self._schedule_process()

    def _schedule_process(self) -> None:
        """Process soon, combining rapid setting changes into one update."""
        if self.source is None:
            return
        self._cancel_scheduled_process()
        self.process_after_id = self.after(PROCESS_DELAY_MS, self.process)

    def _cancel_scheduled_process(self) -> None:
        if self.process_after_id is not None:
            self.after_cancel(self.process_after_id)
            self.process_after_id = None

    def _minimum_region(self) -> int | None:
        """Return the entered minimum region size, or None if it is invalid."""
        try:
            minimum = int(self.minimum.get())
        except ValueError:
            return None
        return minimum if minimum >= 1 else None

    def process(self) -> None:
        self._cancel_scheduled_process()
        if self.source is None:
            return

        minimum = self._minimum_region()
        if minimum is None:
            # Not a dialog: this also runs while the value is being typed.
            print("Min. size must be a whole number, 1 or more. Results not updated.")
            return

        try:
            outside = self.source.outside(self.outline)
            labels, region_sizes = segment_by_color(
                self.source.colors,
                self.ground_panel.ranges,
                self.wall_panel.ranges,
                self.threshold,
                int(self.radius.get()),
                int(self.connectivity.get()),
                minimum,
                outside,
            )
            bitmap = bitmap_image(labels > 0, outside)
            regions = regions_image(labels, len(region_sizes), outside)
        except Exception as error:
            messagebox.showerror("Segmentation error", str(error))
            return

        # The walls may have changed, so the route may no longer be right.
        self._clear_route()
        self.binary_preview.set_image(bitmap)
        self.regions_preview.set_image(regions)
        if self.outline and outside is None:
            print("No closed outline found, so nothing is masked out.")
        self._show_summary(region_sizes)

    def _show_summary(self, region_sizes: np.ndarray) -> None:
        ground, walls = (len(panel.ranges) for panel in self.color_panels)
        if not ground:
            print("Pick a ground color.")
            return

        print(
            f"{ground} ground, {walls} wall colors · {len(region_sizes)} regions · "
            f"largest {region_sizes.max(initial=0)} px"
        )


if __name__ == "__main__":
    MazeViewer().mainloop()
