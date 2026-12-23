"""Controls for saving, loading, and deleting color presets."""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from pathlib import Path
from tkinter import messagebox, simpledialog, ttk

from utils.presets import Preset, load_presets, save_presets


class PresetBar(ttk.Frame):
    def __init__(
        self,
        parent: ttk.Frame,
        path: Path,
        get_current: Callable[[], Preset],
        apply: Callable[[Preset], None],
        set_status: Callable[[str], None],
    ) -> None:
        super().__init__(parent)
        self.path = path
        self.get_current = get_current
        self.apply = apply
        self.set_status = set_status
        # The preset last saved or loaded, to detect unsaved color changes.
        self.active_name = ""
        self.active_preset: Preset | None = None

        ttk.Label(self, text="Color preset").pack(side="left", padx=(0, 6))
        self.selected_name = tk.StringVar()
        self.name_box = ttk.Combobox(
            self,
            textvariable=self.selected_name,
            width=22,
            state="readonly",
            postcommand=self._refresh_names,
        )
        self.name_box.pack(side="left")
        self.name_box.bind("<<ComboboxSelected>>", lambda _event: self.load())
        ttk.Button(self, text="Save…", command=self.save).pack(side="left", padx=4)
        ttk.Button(self, text="Delete", command=self.delete).pack(side="left")

    def save(self) -> None:
        preset = self.get_current()
        if not preset.ground and not preset.wall:
            messagebox.showinfo("No colors", "Pick some colors before saving a preset.")
            return

        name = simpledialog.askstring(
            "Save color preset",
            "Preset name:",
            initialvalue=self.active_name,
            parent=self,
        )
        name = (name or "").strip()
        if not name:
            return

        presets = self._read()
        if presets is None:
            return
        if name in presets and not messagebox.askyesno(
            "Replace preset?", f"Replace the existing preset “{name}”?"
        ):
            return

        presets[name] = preset
        if self._write(presets):
            self._activate(name, preset)
            self.set_status(f"Saved color preset “{name}”.")

    def load(self) -> None:
        name = self.selected_name.get()
        presets = self._read()
        if presets is None or name not in presets or not self._confirm_replace(name):
            self.selected_name.set(self.active_name)
            return

        preset = presets[name].sorted()
        if preset != presets[name]:
            presets[name] = preset
            self._write(presets)

        self.apply(preset)
        self._activate(name, preset)
        self.set_status(f"Loaded color preset “{name}”.")

    def delete(self) -> None:
        name = self.active_name
        if not name:
            self.set_status("Choose a color preset to delete first.")
            return
        if not messagebox.askyesno("Delete preset?", f"Delete the preset “{name}”?"):
            return

        presets = self._read()
        if presets is None:
            return
        presets.pop(name, None)
        if self._write(presets):
            self._activate("", None)
            self.set_status(f"Deleted color preset “{name}”.")

    def _confirm_replace(self, name: str) -> bool:
        """Ask before discarding colors that are not saved in a preset."""
        current = self.get_current()
        has_colors = current.ground or current.wall
        if not has_colors or current == self.active_preset:
            return True
        return messagebox.askyesno(
            "Replace colors?",
            f"Loading “{name}” replaces your current colors, which are not saved "
            "in a preset. Continue?",
        )

    def _activate(self, name: str, preset: Preset | None) -> None:
        self.active_name = name
        self.active_preset = preset
        self.selected_name.set(name)

    def _refresh_names(self) -> None:
        self.name_box.configure(values=sorted(self._read() or (), key=str.casefold))

    def _read(self) -> dict[str, Preset] | None:
        """Read presets fresh from disk, or report why that failed."""
        try:
            return load_presets(self.path)
        except (OSError, ValueError) as error:
            messagebox.showerror("Could not read color presets", str(error))
            return None

    def _write(self, presets: dict[str, Preset]) -> bool:
        try:
            save_presets(self.path, presets)
        except OSError as error:
            messagebox.showerror("Could not save color presets", str(error))
            return False
        return True
