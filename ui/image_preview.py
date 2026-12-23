"""Zoomable, pannable image preview with color picking."""
from __future__ import annotations

import math
import sys
import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from PIL import Image, ImageTk

MIN_ZOOM = 0.05
MAX_ZOOM = 12.0
BUTTON_ZOOM_FACTOR = 1.25
WHEEL_ZOOM_FACTOR = 1.12
ZOOM_DELAY_MS = 16
# Pointer movement, in screen pixels, up to which a press still counts as a click.
CLICK_TOLERANCE = 3
FIT_MARGIN = 8

# Called with the picked part of the image, or None for a pick outside it.
PickCallback = Callable[[Image.Image | None], None]


class ImagePreview(ttk.LabelFrame):
    """Shows one image. Drag to pan, or to pick pixels while picking is on."""

    def __init__(self, parent: ttk.Frame, title: str) -> None:
        super().__init__(parent, text=title, padding=5)
        self.image: Image.Image | None = None
        self.scale = 1.0
        self.fits_window = True
        # Size of the whole image at the zoom scale currently drawn.
        self.displayed_size = (1, 1)

        self._photo: ImageTk.PhotoImage | None = None
        self._image_item: int | None = None
        self._render_after_id: str | None = None
        self._zoom_after_id: str | None = None
        # The image point to keep under a canvas point: (x, y, canvas x, canvas y).
        self._zoom_anchor: tuple[float, float, float, float] | None = None

        self._on_pick: PickCallback | None = None
        self._pick_box: int | None = None
        self._drag_start: tuple[int, int] | None = None
        self._drag_moved = False

        self.rowconfigure(1, weight=1)
        self.columnconfigure(0, weight=1)
        self._build_toolbar()
        self._build_canvas()

    def _build_toolbar(self) -> None:
        toolbar = ttk.Frame(self)
        toolbar.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 4))

        ttk.Button(
            toolbar,
            text="−",
            width=3,
            command=lambda: self.zoom(1 / BUTTON_ZOOM_FACTOR),
        ).pack(side="left")
        self.zoom_text = tk.StringVar(value="100%")
        ttk.Label(
            toolbar, textvariable=self.zoom_text, width=7, anchor="center"
        ).pack(side="left", padx=3)
        ttk.Button(
            toolbar,
            text="+",
            width=3,
            command=lambda: self.zoom(BUTTON_ZOOM_FACTOR),
        ).pack(side="left")
        ttk.Button(toolbar, text="Fit", command=self.fit).pack(side="right")

    def _build_canvas(self) -> None:
        self.canvas = tk.Canvas(
            self, bg="#e9edf1", highlightthickness=0, cursor="hand2"
        )
        x_scrollbar = ttk.Scrollbar(
            self, orient="horizontal", command=self.canvas.xview
        )
        y_scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.grid(row=1, column=0, sticky="nsew")
        y_scrollbar.grid(row=1, column=1, sticky="ns")
        x_scrollbar.grid(row=2, column=0, sticky="ew")

        def on_scroll(scrollbar: ttk.Scrollbar, first: str, last: str) -> None:
            scrollbar.set(first, last)
            self._schedule_render()

        self.canvas.configure(
            xscrollcommand=lambda first, last: on_scroll(x_scrollbar, first, last),
            yscrollcommand=lambda first, last: on_scroll(y_scrollbar, first, last),
        )

        self.canvas.bind("<ButtonPress-1>", self._start_drag)
        self.canvas.bind("<B1-Motion>", self._drag)
        self.canvas.bind("<ButtonRelease-1>", self._end_drag)
        self.canvas.bind("<Configure>", self._on_resize)
        for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.canvas.bind(sequence, self._on_mousewheel)

    # Image

    def set_image(self, image: Image.Image) -> None:
        """Show an image, keeping the zoom and position chosen by the user."""
        self.image = image
        if self.fits_window:
            self.fit()
        else:
            self._show()

    def clear(self) -> None:
        self._cancel_pending_zoom()
        self.canvas.delete("all")
        self.canvas.configure(scrollregion=(0, 0, 1, 1))
        self.image = None
        self.scale = 1.0
        self.fits_window = True
        self.displayed_size = (1, 1)
        self.zoom_text.set("100%")
        self._photo = None
        self._image_item = None
        self._pick_box = None
        self._drag_start = None

    def _show(self) -> None:
        """Apply the current zoom scale and draw the image."""
        self.displayed_size = (
            max(1, round(self.image.width * self.scale)),
            max(1, round(self.image.height * self.scale)),
        )
        self.canvas.configure(scrollregion=(0, 0, *self.displayed_size))
        self.zoom_text.set(f"{self.scale * 100:.0f}%")
        self._render()

    def _schedule_render(self) -> None:
        if self._render_after_id is None:
            self._render_after_id = self.after_idle(self._render)

    def _render(self) -> None:
        """Draw only the visible part of the image, so deep zoom stays cheap."""
        if self._render_after_id is not None:
            self.after_cancel(self._render_after_id)
            self._render_after_id = None
        if self.image is None:
            return

        canvas = self.canvas
        width, height = self.displayed_size
        left = max(0, int(canvas.canvasx(0)))
        top = max(0, int(canvas.canvasy(0)))
        right = min(width, int(canvas.canvasx(canvas.winfo_width())) + 1)
        bottom = min(height, int(canvas.canvasy(canvas.winfo_height())) + 1)
        if right <= left or bottom <= top:
            return

        x_ratio = self.image.width / width
        y_ratio = self.image.height / height
        visible = self.image.resize(
            (right - left, bottom - top),
            resample=Image.Resampling.NEAREST,
            box=(
                left * x_ratio,
                top * y_ratio,
                min(self.image.width, right * x_ratio),
                min(self.image.height, bottom * y_ratio),
            ),
        )
        photo = ImageTk.PhotoImage(visible, master=self)

        if self._image_item is None:
            self._image_item = canvas.create_image(left, top, anchor="nw", image=photo)
        else:
            canvas.itemconfigure(self._image_item, image=photo)
            canvas.coords(self._image_item, left, top)
        # Tk does not hold a reference, so keep the photo alive here.
        self._photo = photo

    # Zooming

    def fit(self) -> None:
        """Shrink the image to fit the window, without enlarging small images."""
        if self.image is None:
            return

        self._cancel_pending_zoom()
        self.canvas.update_idletasks()
        self.scale = min(
            1.0,
            max(1, self.canvas.winfo_width() - FIT_MARGIN) / self.image.width,
            max(1, self.canvas.winfo_height() - FIT_MARGIN) / self.image.height,
        )
        self.fits_window = True
        self._show()

    def zoom(self, factor: float) -> None:
        """Zoom around the center of the preview."""
        self.zoom_at(
            factor, self.canvas.winfo_width() / 2, self.canvas.winfo_height() / 2
        )

    def zoom_at(self, factor: float, x: float, y: float) -> None:
        """Zoom while keeping the image point under a canvas point in place."""
        if self.image is None:
            return
        scale = max(MIN_ZOOM, min(MAX_ZOOM, self.scale * factor))
        if scale == self.scale:
            return

        self.scale = scale
        self.fits_window = False
        self.zoom_text.set(f"{scale * 100:.0f}%")
        width, height = self.displayed_size
        self._zoom_anchor = (
            self.canvas.canvasx(x) * self.image.width / width,
            self.canvas.canvasy(y) * self.image.height / height,
            x,
            y,
        )
        # Combine rapid wheel events into one redraw.
        if self._zoom_after_id is None:
            self._zoom_after_id = self.after(ZOOM_DELAY_MS, self._apply_pending_zoom)

    def _apply_pending_zoom(self) -> None:
        self._zoom_after_id = None
        if self._zoom_anchor is None or self.image is None:
            return

        image_x, image_y, x, y = self._zoom_anchor
        self._zoom_anchor = None
        self._show()
        width, height = self.displayed_size
        # Tk clamps the view to the scroll region.
        self.canvas.xview_moveto((image_x * width / self.image.width - x) / width)
        self.canvas.yview_moveto((image_y * height / self.image.height - y) / height)
        self._render()

    def _cancel_pending_zoom(self) -> None:
        if self._zoom_after_id is not None:
            self.after_cancel(self._zoom_after_id)
        self._zoom_after_id = None
        self._zoom_anchor = None

    def _on_mousewheel(self, event: tk.Event) -> str:
        if self._pick_box is not None:
            return "break"  # Zooming would move the box being drawn.

        if event.num == 4:
            steps = 1
        elif event.num == 5:
            steps = -1
        else:
            steps = event.delta / (10 if sys.platform == "darwin" else 120)
        self.zoom_at(WHEEL_ZOOM_FACTOR**steps, event.x, event.y)
        return "break"

    def _on_resize(self, event: tk.Event) -> None:
        if event.width > 1 and event.height > 1 and self.fits_window:
            self.after_idle(self.fit)

    # Panning and picking

    def start_picking(self, on_pick: PickCallback) -> None:
        self._on_pick = on_pick
        self.canvas.configure(cursor="crosshair")

    def stop_picking(self) -> None:
        self._on_pick = None
        self.canvas.configure(cursor="hand2")

    def _start_drag(self, event: tk.Event) -> None:
        self._drag_start = (event.x, event.y)
        self._drag_moved = False
        if self._on_pick is not None:
            self._pick_box = self.canvas.create_rectangle(
                0, 0, 0, 0, outline="#ff00ff", width=2
            )
            self._draw_pick_box(event)
        else:
            self.canvas.scan_mark(event.x, event.y)
            self.canvas.configure(cursor="fleur")

    def _drag(self, event: tk.Event) -> None:
        if self._drag_start is None:
            return

        start_x, start_y = self._drag_start
        if max(abs(event.x - start_x), abs(event.y - start_y)) > CLICK_TOLERANCE:
            self._drag_moved = True

        if self._pick_box is not None:
            self._draw_pick_box(event)
        else:
            self.canvas.scan_dragto(event.x, event.y, gain=1)
            self._render()

    def _end_drag(self, event: tk.Event) -> None:
        if self._pick_box is not None:
            self.canvas.delete(self._pick_box)
            self._pick_box = None
            pixels = self._picked_pixels(event)
            if self._on_pick is not None:
                self._on_pick(self.image.crop(pixels) if pixels else None)

        self._drag_start = None
        self.canvas.configure(cursor="crosshair" if self._on_pick else "hand2")

    def _picked_pixels(self, event: tk.Event) -> tuple[int, int, int, int] | None:
        """Return the whole image pixels from the drag start to the pointer.

        The result is a (left, top, right, bottom) box clipped to the image, or
        None if it lies outside. A click or tiny drag selects a single pixel.
        """
        end = (event.x, event.y)
        start = self._drag_start if self._drag_moved else end
        if start is None or self.image is None:
            return None

        width, height = self.displayed_size
        # Sample at screen pixel centers, exactly as _render does.
        columns = sorted(
            int((self.canvas.canvasx(x) + 0.5) * self.image.width // width)
            for x in (start[0], end[0])
        )
        rows = sorted(
            int((self.canvas.canvasy(y) + 0.5) * self.image.height // height)
            for y in (start[1], end[1])
        )
        left, right = max(0, columns[0]), min(self.image.width, columns[1] + 1)
        top, bottom = max(0, rows[0]), min(self.image.height, rows[1] + 1)
        if left >= right or top >= bottom:
            return None
        return left, top, right, bottom

    def _draw_pick_box(self, event: tk.Event) -> None:
        """Outline the picked pixels, snapped to their displayed edges."""
        pixels = self._picked_pixels(event)
        if pixels is None:
            self.canvas.itemconfigure(self._pick_box, state="hidden")
            return

        x_ratio = self.displayed_size[0] / self.image.width
        y_ratio = self.displayed_size[1] / self.image.height
        left, top, right, bottom = pixels
        self.canvas.coords(
            self._pick_box,
            math.ceil(left * x_ratio - 0.5),
            math.ceil(top * y_ratio - 0.5),
            math.ceil(right * x_ratio - 0.5),
            math.ceil(bottom * y_ratio - 0.5),
        )
        self.canvas.itemconfigure(self._pick_box, state="normal")
