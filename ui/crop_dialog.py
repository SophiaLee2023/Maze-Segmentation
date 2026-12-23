"""Dialog for choosing which part of an image to import."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageTk

# (left, top, right, bottom) in image pixels.
Box = tuple[int, int, int, int]

MARGIN = 12
MAX_ENLARGEMENT = 16
# How close to an edge, in screen pixels, a press drags that edge.
EDGE_REACH = 8
# Pointer movement, in screen pixels, up to which a press changes nothing.
CLICK_TOLERANCE = 3
OUTSIDE_BRIGHTNESS = 0.35


class CropDialog(tk.Toplevel):
    """Shows the image with a box to drag, which starts as the whole image.

    `result` is the box once the user presses Import, and None until then.
    """

    def __init__(self, parent: tk.Tk, image: Image.Image) -> None:
        super().__init__(parent)
        self.title("Crop image")
        width = min(900, self.winfo_screenwidth() - 100)
        height = min(800, self.winfo_screenheight() - 150)
        self.geometry(f"{width}x{height}")
        self.minsize(420, 320)
        self.transient(parent)

        self.image = image
        self.box: Box = (0, 0, *image.size)
        self.result: Box | None = None
        self.scale = 1.0
        self._offset = (0, 0)
        self._bright: Image.Image | None = None
        self._dark: Image.Image | None = None
        self._photo: ImageTk.PhotoImage | None = None
        # The pressed point, the box at that time, and the sides being dragged.
        self._drag_start: tuple[int, int] | None = None
        self._drag_box = self.box
        self._drag_sides: tuple[int, ...] = ()

        # Packed first so that a small window never hides them.
        buttons = ttk.Frame(self, padding=(12, 0, 12, 12))
        buttons.pack(side="bottom", fill="x")
        self.size_text = tk.StringVar()
        ttk.Label(buttons, textvariable=self.size_text).pack(side="left")
        ttk.Button(buttons, text="Import", command=self.accept).pack(side="right")
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(
            side="right", padx=4
        )

        self.canvas = tk.Canvas(self, highlightthickness=0, cursor="crosshair")
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", self._on_resize)
        self.canvas.bind("<Motion>", self._show_cursor)
        self.canvas.bind("<ButtonPress-1>", self._start_drag)
        self.canvas.bind("<B1-Motion>", self._drag)
        self.canvas.bind("<ButtonRelease-1>", self._end_drag)
        self.bind("<Return>", lambda _event: self.accept())
        self.bind("<Escape>", lambda _event: self.destroy())
        self.focus_set()

    def accept(self) -> None:
        self.result = self.box
        self.destroy()

    # Drawing

    def _on_resize(self, event: tk.Event) -> None:
        width, height = self.image.size
        self.scale = min(
            MAX_ENLARGEMENT,
            max(1, event.width - 2 * MARGIN) / width,
            max(1, event.height - 2 * MARGIN) / height,
        )
        size = max(1, round(width * self.scale)), max(1, round(height * self.scale))
        self._offset = (event.width - size[0]) // 2, (event.height - size[1]) // 2
        shrinking = self.scale < 1
        self._bright = self.image.resize(
            size,
            Image.Resampling.BOX if shrinking else Image.Resampling.NEAREST,
            reducing_gap=2.0 if shrinking else None,
        )
        self._dark = self._bright.point(lambda value: value * OUTSIDE_BRIGHTNESS)
        self._photo = ImageTk.PhotoImage(self._bright, master=self)
        self.canvas.delete("all")
        self.canvas.create_image(*self._offset, anchor="nw", image=self._photo)
        self.outline = self.canvas.create_rectangle(0, 0, 0, 0, outline="white")
        self._draw()

    def _set_box(self, box: Box) -> None:
        self.box = box
        self._draw()

    def _draw(self) -> None:
        left, top, right, bottom = self.box
        self.size_text.set(f"{right - left} × {bottom - top}")
        if self._photo is None:
            return
        shown = tuple(round(value * self.scale) for value in self.box)
        frame = self._dark.copy()
        frame.paste(self._bright.crop(shown), shown[:2])
        self._photo.paste(frame)
        x, y = self._offset
        self.canvas.coords(
            self.outline, x + shown[0], y + shown[1], x + shown[2] - 1, y + shown[3] - 1
        )

    # Dragging

    def _sides_at(self, x: int, y: int) -> tuple[int, ...]:
        """Return which sides of the box are at a canvas point, as box indexes."""
        left, top, right, bottom = (
            value * self.scale + self._offset[index % 2]
            for index, value in enumerate(self.box)
        )
        sides = []
        for position, across, near, far, start, end, first in (
            (x, y, left, right, top, bottom, 0),
            (y, x, top, bottom, left, right, 1),
        ):
            if not start - EDGE_REACH <= across <= end + EDGE_REACH:
                continue
            distance, side = min(
                (abs(position - near), first), (abs(position - far), first + 2)
            )
            if distance <= EDGE_REACH:
                sides.append(side)
        return tuple(sides)

    def _show_cursor(self, event: tk.Event) -> None:
        sides = self._sides_at(event.x, event.y)
        cursor = "crosshair"
        if len(sides) == 2:
            cursor = "sizing"
        elif sides:
            cursor = "sb_v_double_arrow" if sides[0] % 2 else "sb_h_double_arrow"
        self.canvas.configure(cursor=cursor)

    def _start_drag(self, event: tk.Event) -> None:
        self._drag_start = event.x, event.y
        self._drag_box = self.box
        self._drag_sides = self._sides_at(event.x, event.y)

    def _drag(self, event: tk.Event) -> None:
        """Move the pressed sides, or draw a new box if there are none."""
        if self._drag_start is None:
            return
        start = self._drag_start
        moved = max(abs(event.x - start[0]), abs(event.y - start[1]))
        if moved <= CLICK_TOLERANCE:
            self._set_box(self._drag_box)
            return

        x, y = self._image_point(event.x, event.y)
        box = list(self._drag_box)
        if self._drag_sides:
            for side in self._drag_sides:
                box[side] = y if side % 2 else x
        else:
            box = [*self._image_point(*start), x, y]
        self._set_box(self._ordered(box))

    def _end_drag(self, _event: tk.Event) -> None:
        self._drag_start = None

    def _image_point(self, x: int, y: int) -> tuple[int, int]:
        """Return the image point closest to a canvas point."""
        return tuple(
            min(size, max(0, round((value - offset) / self.scale)))
            for value, offset, size in zip((x, y), self._offset, self.image.size)
        )

    def _ordered(self, box: list[int]) -> Box:
        """Put the sides in order, and keep at least one pixel between them."""
        ordered = [0] * 4
        for axis, size in enumerate(self.image.size):
            low, high = sorted((box[axis], box[axis + 2]))
            low = min(low, size - 1)
            ordered[axis], ordered[axis + 2] = low, max(high, low + 1)
        return tuple(ordered)


def ask_crop(parent: tk.Tk, image: Image.Image) -> Box | None:
    """Let the user choose a part of an image. Return None if they cancel."""
    dialog = CropDialog(parent, image)
    dialog.wait_visibility()
    dialog.grab_set()
    parent.wait_window(dialog)
    return dialog.result
