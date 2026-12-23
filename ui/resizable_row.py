"""A row of widgets, resized by dragging the gaps between them.

Tk's own paned windows are not used: in one, the gaps stray from the pointer once
the window has been resized, and the other lets widgets shrink to nothing.
"""
from __future__ import annotations

import tkinter as tk
from collections.abc import Sequence
from tkinter import ttk

GAP = 8
# The smallest part of the row's width that a widget can be given.
MIN_SHARE = 0.12


class ResizableRow(ttk.Frame):
    """Starts with equal widths, and keeps their proportions if its own changes."""

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self.gaps: list[ttk.Frame] = []
        self._widgets: Sequence[tk.Widget] = ()
        # Each widget's part of the width that the gaps leave.
        self._shares: list[float] = []
        # Where in the gap the pointer took hold of it.
        self._grip = 0

    def set_widgets(self, widgets: Sequence[tk.Widget]) -> None:
        """Show widgets, which must be children of this row, from left to right."""
        self._widgets = widgets
        self._shares = [1 / len(widgets)] * len(widgets)
        for index in range(len(widgets) - 1):
            gap = ttk.Frame(self, cursor="sb_h_double_arrow")
            gap.bind("<ButtonPress-1>", self._start_drag)
            gap.bind("<B1-Motion>", lambda event, index=index: self._drag(event, index))
            self.gaps.append(gap)
        self._arrange()

    def _arrange(self) -> None:
        # Positions are relative, so Tk updates them when the row is resized.
        all_gaps = GAP * len(self.gaps)
        start = 0.0
        for index, (widget, share) in enumerate(zip(self._widgets, self._shares)):
            widget.place(
                relx=start,
                x=round(GAP * index - start * all_gaps),
                relwidth=share,
                width=round(-share * all_gaps),
                relheight=1,
            )
            start += share
            if index < len(self.gaps):
                self.gaps[index].place(
                    relx=start,
                    x=round(GAP * index - start * all_gaps),
                    width=GAP,
                    relheight=1,
                )

    def _start_drag(self, event: tk.Event) -> None:
        self._grip = event.x

    def _drag(self, event: tk.Event, index: int) -> None:
        """Move a gap, which resizes only the widgets on both sides of it."""
        available = self.winfo_width() - GAP * len(self.gaps)
        if available <= 0:
            return
        left = event.x_root - self.winfo_rootx() - self._grip - GAP * index
        before = sum(self._shares[:index])
        both = self._shares[index] + self._shares[index + 1]
        share = min(both - MIN_SHARE, max(MIN_SHARE, left / available - before))
        self._shares[index : index + 2] = share, both - share
        self._arrange()
