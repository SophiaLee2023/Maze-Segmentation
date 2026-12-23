"""Named color presets, stored in one JSON file."""
from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass, replace
from pathlib import Path

from utils.colors import ColorRange, range_text, sort_ranges

RANGE_PATTERN = re.compile(r"#([0-9a-f]{6})(?:-#([0-9a-f]{6}))?", re.IGNORECASE)


@dataclass(frozen=True)
class Preset:
    ground: tuple[ColorRange, ...]
    wall: tuple[ColorRange, ...]
    threshold: int
    # Colors of a line around the maze. It is masked out, with everything outside it.
    outline: tuple[ColorRange, ...] = ()
    # The app's defaults, which also apply to older presets without these settings.
    smoothing: int = 2
    connectivity: int = 4
    min_size: int = 1

    def sorted(self) -> Preset:
        """Return this preset with sorted colors and no duplicates."""
        return replace(
            self,
            ground=tuple(sort_ranges(self.ground)),
            wall=tuple(sort_ranges(self.wall)),
        )


def presets_path() -> Path:
    """Return the presets file in the repo, or beside a packaged executable."""
    if getattr(sys, "frozen", False):
        # A packaged app's own files are unpacked to a temporary folder.
        return Path(sys.executable).resolve().parent / "presets.json"
    return Path(__file__).resolve().parent.parent / "presets.json"


def _parse_range(text: str) -> ColorRange:
    match = RANGE_PATTERN.fullmatch(text)
    if match is None:
        raise ValueError(f"invalid color {text!r}")
    low, high = match[1], match[2] or match[1]
    return tuple(bytes.fromhex(low)), tuple(bytes.fromhex(high))


def _parse_connectivity(value: int) -> int:
    if value not in (4, 8):
        raise ValueError(f"invalid connectivity {value!r}")
    return value


def load_presets(path: Path) -> dict[str, Preset]:
    """Read all presets. Raise ValueError if the file is damaged."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}

    try:
        return {
            name: Preset(
                ground=tuple(map(_parse_range, entry["ground"])),
                wall=tuple(map(_parse_range, entry["wall"])),
                threshold=min(255, max(0, int(entry["threshold"]))),
                outline=tuple(map(_parse_range, entry.get("outline", ()))),
                smoothing=min(2, max(0, int(entry.get("smoothing", Preset.smoothing)))),
                connectivity=_parse_connectivity(
                    entry.get("connectivity", Preset.connectivity)
                ),
                min_size=max(1, int(entry.get("min_size", Preset.min_size))),
            )
            for name, entry in json.loads(text).items()
        }
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        raise ValueError(f"The presets file {path} is damaged: {error}") from error


def save_presets(path: Path, presets: dict[str, Preset]) -> None:
    """Write all presets, replacing the file only once fully written."""
    data = {
        name: {
            "threshold": preset.threshold,
            "smoothing": preset.smoothing,
            "connectivity": preset.connectivity,
            "min_size": preset.min_size,
            "ground": [range_text(entry, "-") for entry in preset.ground],
            "wall": [range_text(entry, "-") for entry in preset.wall],
        }
        | (
            {"outline": [range_text(entry, "-") for entry in preset.outline]}
            if preset.outline
            else {}
        )
        for name, preset in presets.items()
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    temporary.replace(path)
