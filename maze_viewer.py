#!/usr/bin/env python3
"""Desktop image viewer for maze segmentation."""
from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from PIL import Image

from ui.color_panel import ColorPanel
from ui.image_preview import ImagePreview
from ui.preset_bar import PresetBar
from utils.png_io import read_png
from utils.presets import Preset, presets_path
from utils.segmentation import binary_pixels, colorize_regions, segment_by_color

DEFAULT_THRESHOLD = 35
PROCESS_DELAY_MS = 150


class MazeViewer(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Maze Segmentation Viewer")
        self.geometry("1200x780")
        self.minsize(1000, 560)

        self.source_path: Path | None = None
        self.rgb: bytes | None = None
        self.picking_panel: ColorPanel | None = None
        self.process_after_id: str | None = None
        self.status = tk.StringVar(value="Open a PNG image to begin.")

        self._build_header()
        self._build_controls()
        ttk.Label(self, textvariable=self.status, padding=(14, 2)).pack(fill="x")
        self._build_previews()

    # Layout

    def _build_header(self) -> None:
        header = ttk.Frame(self, padding=12)
        header.pack(fill="x")

        ttk.Label(
            header, text="Maze Segmentation", font=("TkDefaultFont", 16, "bold")
        ).pack(side="left")
        ttk.Button(header, text="Open image…", command=self.open_image).pack(
            side="right"
        )
        self.preset_bar = PresetBar(
            header,
            presets_path(),
            get_current=self._current_preset,
            apply=self._apply_preset,
            set_status=self.status.set,
        )
        self.preset_bar.pack(side="right", padx=(0, 24))

    def _build_controls(self) -> None:
        controls = ttk.LabelFrame(self, text="Segmentation settings", padding=10)
        controls.pack(fill="x", padx=12, pady=(0, 10))
        controls.columnconfigure(1, weight=1)

        colors = ttk.Frame(controls)
        colors.grid(row=0, column=0, columnspan=3, sticky="ew")
        self.ground_panel = ColorPanel(
            colors, "Ground colors", self.toggle_picking, self._schedule_process
        )
        self.wall_panel = ColorPanel(
            colors, "Wall colors (optional)", self.toggle_picking, self._schedule_process
        )
        self.color_panels = (self.ground_panel, self.wall_panel)
        for column, panel in enumerate(self.color_panels):
            colors.columnconfigure(column, weight=1, uniform="colors")
            panel.grid(
                row=0, column=column, sticky="nsew", padx=(0 if column == 0 else 8, 0)
            )

        self._build_region_controls(controls)
        self._build_threshold_control(controls)
        self._build_action_buttons(controls)

    def _build_region_controls(self, parent: ttk.LabelFrame) -> None:
        filters = ttk.Frame(parent)
        filters.grid(row=1, column=0, sticky="w", pady=(10, 0))

        self.radius = tk.StringVar(value="1")
        self.connectivity = tk.StringVar(value="4")
        self.minimum = tk.StringVar(value="1")

        for column, (label, variable, values) in enumerate(
            (
                ("Smoothing radius", self.radius, ("0", "1", "2")),
                ("Connectivity", self.connectivity, ("4", "8")),
            )
        ):
            ttk.Label(filters, text=label).grid(row=0, column=column, sticky="w")
            ttk.Combobox(
                filters,
                textvariable=variable,
                values=values,
                width=5,
                state="readonly",
            ).grid(row=1, column=column, sticky="w", padx=(0, 10))

        ttk.Label(filters, text="Minimum region pixels").grid(
            row=0, column=2, sticky="w"
        )
        ttk.Entry(filters, textvariable=self.minimum, width=8).grid(
            row=1, column=2, sticky="w"
        )

        for setting in (self.radius, self.connectivity, self.minimum):
            setting.trace_add("write", lambda *_: self._schedule_process())

    def _build_threshold_control(self, parent: ttk.LabelFrame) -> None:
        group = ttk.Frame(parent)
        group.grid(row=1, column=1, sticky="ew", padx=16, pady=(10, 0))
        group.columnconfigure(0, weight=1)

        self.threshold = DEFAULT_THRESHOLD
        self.threshold_position = tk.DoubleVar()
        self.threshold_text = tk.StringVar()
        ttk.Label(group, text="Ground color threshold").grid(
            row=0, column=0, sticky="w"
        )
        ttk.Label(group, textvariable=self.threshold_text, width=9).grid(
            row=0, column=1, sticky="e"
        )
        ttk.Scale(
            group,
            from_=0,
            to=255,
            variable=self.threshold_position,
            command=self._on_threshold_drag,
        ).grid(row=1, column=0, columnspan=2, sticky="ew")
        self._set_threshold(DEFAULT_THRESHOLD)

    def _build_action_buttons(self, parent: ttk.LabelFrame) -> None:
        actions = ttk.Frame(parent)
        actions.grid(row=1, column=2, sticky="se", pady=(10, 0))

        ttk.Button(actions, text="Process", command=self.process).pack(
            side="left", padx=4
        )
        ttk.Button(
            actions,
            text="Save bitmap…",
            command=lambda: self.save_result(self.binary_preview, "binary"),
        ).pack(side="left", padx=4)
        ttk.Button(
            actions,
            text="Save regions…",
            command=lambda: self.save_result(self.regions_preview, "regions"),
        ).pack(side="left", padx=(4, 0))

    def _build_previews(self) -> None:
        frame = ttk.Frame(self, padding=(12, 6, 12, 12))
        frame.pack(fill="both", expand=True)
        frame.rowconfigure(0, weight=1)

        self.input_preview = ImagePreview(frame, "Input image")
        self.binary_preview = ImagePreview(frame, "Binary walkability")
        self.regions_preview = ImagePreview(frame, "Connected regions")
        self.previews = (self.input_preview, self.binary_preview, self.regions_preview)
        for column, preview in enumerate(self.previews):
            frame.columnconfigure(column, weight=1, uniform="preview")
            preview.grid(
                row=0, column=column, sticky="nsew", padx=(0 if column == 0 else 5, 0)
            )

    # Opening and saving

    def open_image(self) -> None:
        filename = filedialog.askopenfilename(
            title="Open maze image",
            filetypes=(("PNG images", "*.png"), ("All files", "*.*")),
        )
        if not filename:
            return

        source_path = Path(filename)
        try:
            image = read_png(source_path)
        except Exception as error:
            messagebox.showerror(
                "Could not open image", f"Choose a valid PNG image.\n\n{error}"
            )
            return

        for preview in self.previews:
            preview.clear()
        for panel in self.color_panels:
            panel.enable_picking()
        self._set_picking(None)

        self.source_path = source_path
        self.rgb = image.tobytes()
        self.status.set(f"Loaded {source_path.name} · {image.width} × {image.height}")
        self.input_preview.set_image(image)
        self.process()

    def save_result(self, preview: ImagePreview, suffix: str) -> None:
        if preview.image is None or self.source_path is None:
            messagebox.showinfo("No result", "Open an image and process it first.")
            return

        filename = filedialog.asksaveasfilename(
            defaultextension=".png",
            initialfile=f"{self.source_path.stem}-{suffix}.png",
            filetypes=(("PNG image", "*.png"),),
        )
        if not filename:
            return

        try:
            preview.image.save(filename, format="PNG")
        except OSError as error:
            messagebox.showerror("Could not save image", str(error))
            return
        self.status.set(f"Saved {filename}")

    # Presets

    def _current_preset(self) -> Preset:
        return Preset(
            ground=tuple(self.ground_panel.ranges),
            wall=tuple(self.wall_panel.ranges),
            threshold=self.threshold,
        )

    def _apply_preset(self, preset: Preset) -> None:
        self.ground_panel.replace(preset.ground)
        self.wall_panel.replace(preset.wall)
        self._set_threshold(preset.threshold)

    # Color picking

    def toggle_picking(self, panel: ColorPanel) -> None:
        if self.picking_panel is panel:
            self._set_picking(None)
            self.status.set("Finished picking colors.")
            return

        self._set_picking(panel)
        kind = "ground" if panel is self.ground_panel else "wall"
        self.status.set(
            f"Click a {kind} pixel to add its color, or drag a box to add "
            "every color inside it."
        )

    def _set_picking(self, active_panel: ColorPanel | None) -> None:
        self.picking_panel = active_panel
        for panel in self.color_panels:
            panel.set_picking(panel is active_panel)
        if active_panel is None:
            self.input_preview.stop_picking()
        else:
            self.input_preview.start_picking(self._add_picked_colors)

    def _add_picked_colors(self, region: Image.Image | None) -> None:
        """Add every distinct color in the picked region to the active list."""
        if region is None:
            self.status.set("Click or drag inside the image to sample colors.")
            return
        if self.picking_panel is not None:
            counts = region.getcolors(region.width * region.height)
            self.picking_panel.add((color, color) for _, color in counts)

    # Segmentation

    def _set_threshold(self, threshold: int) -> None:
        self.threshold = threshold
        self.threshold_position.set(threshold)
        self.threshold_text.set(f"{threshold} / 255")

    def _on_threshold_drag(self, position: str) -> None:
        threshold = round(float(position))
        if threshold != self.threshold:
            self.threshold = threshold
            self.threshold_text.set(f"{threshold} / 255")
            self._schedule_process()

    def _schedule_process(self) -> None:
        """Process soon, combining rapid setting changes into one update."""
        if self.rgb is None:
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
        if self.rgb is None or self.input_preview.image is None:
            return

        minimum = self._minimum_region()
        if minimum is None:
            # Not a dialog: this also runs while the value is being typed.
            self.status.set(
                "Minimum region pixels must be a whole number of at least 1. "
                "Results have not been updated."
            )
            return

        size = width, height = self.input_preview.image.size
        try:
            mask, labels, region_sizes = segment_by_color(
                width,
                height,
                self.rgb,
                self.ground_panel.ranges,
                self.wall_panel.ranges,
                self.threshold,
                int(self.radius.get()),
                int(self.connectivity.get()),
                minimum,
            )
            binary_image = Image.frombytes("L", size, binary_pixels(mask))
            regions_image = Image.frombytes("RGB", size, colorize_regions(labels))
        except Exception as error:
            messagebox.showerror("Segmentation error", str(error))
            return

        self.binary_preview.set_image(binary_image)
        self.regions_preview.set_image(regions_image)
        self._show_summary(width, height, region_sizes)

    def _show_summary(self, width: int, height: int, region_sizes: list[int]) -> None:
        if not self.ground_panel.ranges:
            self.status.set(
                f"{width} × {height} · Pick at least one ground color from the "
                "input image to find walkable areas."
            )
            return

        largest = ", ".join(map(str, sorted(region_sizes, reverse=True)[:5]))
        self.status.set(
            f"{width} × {height} · "
            f"{len(self.ground_panel.ranges)} ground / "
            f"{len(self.wall_panel.ranges)} wall color(s) · "
            f"{len(region_sizes)} connected region(s) · "
            f"largest: {largest or 'none'} pixels"
        )


if __name__ == "__main__":
    MazeViewer().mainloop()
