"""Panel for viewing and editing a list of picked colors."""
from __future__ import annotations

import math
import tkinter as tk
from collections.abc import Callable, Iterable
from tkinter import ttk

from ui.context_menu import ContextMenu, position_in_window
from utils.colors import ColorRange, color_hex, range_text, sort_ranges

SWATCH_SIZE = 18
SWATCH_PITCH = SWATCH_SIZE + 4


class ColorPanel(ttk.LabelFrame):
    """A scrollable grid of color swatches picked from the input image."""

    def __init__(
        self,
        parent: ttk.Frame,
        title: str,
        on_pick: Callable[[ColorPanel], None],
        on_change: Callable[[], None],
    ) -> None:
        super().__init__(parent, text=title, padding=8)
        self.ranges: list[ColorRange] = []
        self.selected: set[int] = set()
        self.selection_anchor = 0
        self.content_height = 1
        self.on_change = on_change
        self.columnconfigure(0, weight=1)

        self.swatches = tk.Canvas(
            self,
            width=SWATCH_PITCH * 8,
            height=SWATCH_PITCH * 3,
            background="white",
            borderwidth=0,
            highlightthickness=0,
        )
        self.swatches.grid(row=0, column=0, sticky="nsew")
        self.scrollbar = ttk.Scrollbar(
            self, orient="vertical", command=self.swatches.yview
        )
        self.scrollbar.grid(row=0, column=1, sticky="ns", padx=(0, 8))
        self.swatches.configure(yscrollcommand=self._on_scroll)
        # Placed on the window, not the panel, so that it is never clipped.
        self.tooltip = tk.Label(
            self.winfo_toplevel(),
            background="#ffffe0",
            foreground="black",
            relief="solid",
            borderwidth=1,
            padx=4,
        )

        self.swatches.bind("<Configure>", lambda _event: self._layout())
        self.swatches.bind("<Motion>", self._show_tooltip)
        self.swatches.bind("<Leave>", lambda _event: self.tooltip.place_forget())
        self.swatches.bind("<Button-1>", self._on_click)
        self.swatches.bind("<Delete>", lambda _event: self.remove_selected())
        self.swatches.bind("<Control-a>", lambda _event: self.select_all())
        for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.swatches.bind(sequence, self._on_mousewheel)

        self.pick_button = ttk.Button(
            self,
            text="Pick",
            command=lambda: on_pick(self),
            state="disabled",
        )
        self.pick_button.grid(row=0, column=2, sticky="new", padx=2, pady=2)
        self.menu = ContextMenu(
            self.swatches,
            {"Remove": self.remove_selected},
            is_available=self._select_for_menu,
        )
        self._select(set())

    def enable_picking(self) -> None:
        self.pick_button.configure(state="normal")

    def set_picking(self, active: bool) -> None:
        self.pick_button.configure(text="Done" if active else "Pick")

    def add(self, ranges: Iterable[ColorRange]) -> None:
        existing = set(self.ranges)
        self._set_ranges([*self.ranges, *ranges])
        # Sorting can put new colors anywhere, so scroll to the first of them.
        for index, color_range in enumerate(self.ranges):
            if color_range not in existing:
                top = index // self._columns() * SWATCH_PITCH
                self.swatches.yview_moveto(top / self.content_height)
                break

    def replace(self, ranges: Iterable[ColorRange]) -> None:
        self._set_ranges(ranges)
        self.swatches.yview_moveto(0)

    def select_all(self) -> None:
        self._select(set(range(len(self.ranges))))

    def remove_selected(self) -> None:
        if self.selected:
            self._set_ranges(
                color_range
                for index, color_range in enumerate(self.ranges)
                if index not in self.selected
            )

    def _set_ranges(self, ranges: Iterable[ColorRange]) -> None:
        self.ranges = sort_ranges(ranges)
        self.selection_anchor = 0
        self.tooltip.place_forget()
        self._layout()
        self._select(set())
        self.on_change()

    def _select(self, selected: set[int]) -> None:
        self.selected = selected
        self._draw()

    def _columns(self) -> int:
        return max(1, self.swatches.winfo_width() // SWATCH_PITCH)

    def _layout(self) -> None:
        """Fit the scrollable area to the number of swatches."""
        rows = math.ceil(len(self.ranges) / self._columns())
        self.content_height = max(rows * SWATCH_PITCH, self.swatches.winfo_height())
        self.swatches.configure(scrollregion=(0, 0, 1, self.content_height))
        self._draw()

    def _on_scroll(self, first: str, last: str) -> None:
        self.scrollbar.set(first, last)
        self.tooltip.place_forget()
        self._draw()

    def _draw(self) -> None:
        """Draw only the visible swatches, so long lists stay responsive."""
        canvas = self.swatches
        canvas.delete("all")
        columns = self._columns()
        first_row = max(0, int(canvas.canvasy(0)) // SWATCH_PITCH)
        last_row = int(canvas.canvasy(canvas.winfo_height())) // SWATCH_PITCH
        stop = min(len(self.ranges), (last_row + 1) * columns)

        for index in range(first_row * columns, stop):
            row, column = divmod(index, columns)
            left = column * SWATCH_PITCH + 3
            top = row * SWATCH_PITCH + 3
            right, bottom = left + SWATCH_SIZE, top + SWATCH_SIZE
            low, high = self.ranges[index]
            selected = index in self.selected
            canvas.create_rectangle(
                left, top, right, bottom, fill=color_hex(low), width=0
            )
            if low != high:
                # Presets may contain ranges; show both ends.
                canvas.create_polygon(
                    right, top, right, bottom, left, bottom, fill=color_hex(high)
                )
            canvas.create_rectangle(
                left,
                top,
                right,
                bottom,
                outline="#0a64ff" if selected else "#808080",
                width=3 if selected else 1,
            )

    def _swatch_at(self, x: int, y: int) -> int | None:
        column = x // SWATCH_PITCH
        row = int(self.swatches.canvasy(y)) // SWATCH_PITCH
        index = row * self._columns() + column
        if 0 <= column < self._columns() and 0 <= index < len(self.ranges):
            return index
        return None

    def _on_click(self, event: tk.Event) -> None:
        self.swatches.focus_set()
        index = self._swatch_at(event.x, event.y)
        if index is None:
            self._select(set())
        elif event.state & 0x0001:  # Shift
            first, last = sorted((self.selection_anchor, index))
            self._select(self.selected | set(range(first, last + 1)))
        else:
            self.selection_anchor = index
            control_held = event.state & 0x0004
            self._select(self.selected ^ {index} if control_held else {index})

    def _select_for_menu(self, x: int, y: int) -> bool:
        """Select the right-clicked swatch, unless it is part of the selection."""
        index = self._swatch_at(x, y)
        if index is None:
            return False
        self.tooltip.place_forget()
        self.swatches.focus_set()
        if index not in self.selected:
            self.selection_anchor = index
            self._select({index})
        return True

    def _on_mousewheel(self, event: tk.Event) -> str:
        scroll_up = event.num == 4 or event.delta > 0
        top = self.swatches.canvasy(0) + (-SWATCH_PITCH if scroll_up else SWATCH_PITCH)
        self.swatches.yview_moveto(max(0, top) / self.content_height)
        return "break"

    def _show_tooltip(self, event: tk.Event) -> None:
        index = self._swatch_at(event.x, event.y)
        if index is None:
            self.tooltip.place_forget()
            return

        self.tooltip.configure(text=range_text(self.ranges[index]))
        x, y = position_in_window(event)
        right = self.winfo_toplevel().winfo_width() - self.tooltip.winfo_reqwidth()
        self.tooltip.place(x=min(x + 12, right), y=y + 16)
        self.tooltip.lift()
