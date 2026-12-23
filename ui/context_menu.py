"""Right-click menus drawn inside the window.

A tk.Menu is a separate window that the desktop positions, and some desktops
(such as WSLg, which shows Linux windows on Windows) can put it in the wrong place.
"""
from __future__ import annotations

import sys
import tkinter as tk
from collections.abc import Callable

# Tk on macOS numbers the right mouse button 2 instead of 3.
RIGHT_BUTTON = 2 if sys.platform == "darwin" else 3
LEFT_BUTTON_HELD = 0x0100

BACKGROUND = "#ffffff"
ACTIVE_BACKGROUND = "#dbe8fb"


def _corner_in_window(widget: tk.Misc) -> tuple[int, int]:
    """Return a widget's top-left corner relative to the window's."""
    window = widget.winfo_toplevel()
    return (
        widget.winfo_rootx() - window.winfo_rootx(),
        widget.winfo_rooty() - window.winfo_rooty(),
    )


def _contains(widget: tk.Misc, x: int, y: int) -> bool:
    """Return whether a position relative to a widget is inside it."""
    return 0 <= x < widget.winfo_width() and 0 <= y < widget.winfo_height()


def position_in_window(event: tk.Event) -> tuple[int, int]:
    """Return the pointer position relative to the window's top-left corner.

    This avoids event.x_root, which is wrong whenever the desktop and Tk disagree
    about where the window is on the screen.
    """
    left, top = _corner_in_window(event.widget)
    return left + event.x, top + event.y


class ContextMenu(tk.Frame):
    """A menu that opens at the pointer when a widget is right-clicked.

    is_available gets the clicked position in the widget, and may prevent opening.
    """

    def __init__(
        self,
        widget: tk.Misc,
        commands: dict[str, Callable[[], None]],
        is_available: Callable[[int, int], bool] = lambda _x, _y: True,
    ) -> None:
        self.window = widget.winfo_toplevel()
        super().__init__(
            self.window, background="#808080", padx=1, pady=1, cursor="arrow"
        )
        self.widget = widget
        self.commands = commands
        self.is_available = is_available
        self.is_open = False
        self._window_size = (0, 0)
        self._previous_focus: tk.Misc | None = None

        self.items = {label: self._add_item(label) for label in commands}
        self._targets: list[tk.Misc] = []
        self.attach(widget)
        self.bind("<Button>", self._on_press)
        self.bind("<Escape>", self._on_escape)
        self.bind("<KeyPress>", lambda _event: "break")
        self.window.bind("<Configure>", self._on_window_change, add="+")

    def attach(self, widget: tk.Misc) -> None:
        """Also open this menu when another widget is right-clicked."""
        self._targets.append(widget)
        widget.bind(f"<Button-{RIGHT_BUTTON}>", self._on_right_click)

    def _add_item(self, label: str) -> tk.Label:
        item = tk.Label(
            self,
            text=label,
            anchor="w",
            background=BACKGROUND,
            foreground="black",
            padx=12,
            pady=5,
        )
        item.pack(fill="x")
        item.bind("<Enter>", lambda _event: item.configure(background=ACTIVE_BACKGROUND))
        item.bind("<Leave>", lambda _event: item.configure(background=BACKGROUND))

        def on_release(event: tk.Event) -> None:
            # A press can be cancelled by moving away before letting go.
            if _contains(item, event.x, event.y):
                self.invoke(label)

        item.bind("<ButtonRelease-1>", on_release)
        return item

    def invoke(self, label: str) -> None:
        self.close()
        self.commands[label]()

    def open_if_available(self, x: int, y: int) -> None:
        left, top = _corner_in_window(self.widget)
        if self.is_available(x - left, y - top):
            self.open(x, y)

    def open(self, x: int, y: int) -> None:
        """Open at a position in the window, moved as needed to fit inside it."""
        self.close()
        for item in self.items.values():
            item.configure(background=BACKGROUND)
        self.update_idletasks()
        self._window_size = self.window.winfo_width(), self.window.winfo_height()
        width, height = self._window_size
        self.place(
            x=max(0, min(x, width - self.winfo_reqwidth())),
            y=max(0, min(y, height - self.winfo_reqheight())),
        )
        self.lift()
        self.update_idletasks()  # Only a menu that is on screen can be grabbed.
        self.is_open = True

        self._previous_focus = self.window.focus_get()
        self.focus_set()
        # Sends clicks outside the menu here, so that they only close it.
        self.grab_set()

    def close(self) -> None:
        if not self.is_open:
            return
        self.is_open = False
        self.grab_release()
        self.place_forget()
        if self._previous_focus is not None and self._previous_focus.winfo_exists():
            self._previous_focus.focus_set()
        self._previous_focus = None

    def _on_right_click(self, event: tk.Event) -> str:
        # Opening during a drag would hide the drag's end from the widget.
        if not event.state & LEFT_BUTTON_HELD:
            self.open_if_available(*position_in_window(event))
        return "break"  # Sliders would otherwise jump to the pointer.

    def _on_press(self, event: tk.Event) -> None:
        """Close on a press outside. A right-click then opens the menu there."""
        if _contains(self, event.x, event.y) or event.num not in (1, 2, 3):
            return  # Other buttons are the mouse wheel.

        x, y = position_in_window(event)
        self.close()
        if event.num == RIGHT_BUTTON:
            for menu in self.window.winfo_children():
                if isinstance(menu, ContextMenu) and menu._covers(x, y):
                    menu.open_if_available(x, y)
                    break

    def _covers(self, x: int, y: int) -> bool:
        """Return whether a position in the window is on one of the widgets."""
        for widget in self._targets:
            left, top = _corner_in_window(widget)
            if widget.winfo_viewable() and _contains(widget, x - left, y - top):
                return True
        return False

    def _on_escape(self, _event: tk.Event) -> str:
        self.close()
        return "break"

    def _on_window_change(self, event: tk.Event) -> None:
        # Moving the window also ends up here, but the menu moves along with it.
        if (
            self.is_open
            and event.widget is self.window
            and (event.width, event.height) != self._window_size
        ):
            self.close()
