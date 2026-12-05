"""Kata's settings: the menu's choices, saved as JSON so the next run starts with them.

Settings holds what the menu changes and the next run keeps: the size (each sprite pixel drawn as
a scale x scale block), whether wandering is paused, and whether Kata stays on top of other
windows. Sit and Sleep are orders for this run only, so they aren't here.

The file is one JSON object: {"version": 1, "scale": 3, "paused": false, "on_top": true}. load()
never raises. A missing or unreadable file, one that isn't UTF-8 JSON, JSON that isn't an object,
or a version other than the number 1 gives all the defaults. In a readable file, a value that is
missing, of the wrong type or out of range gives that field's default, and the rest are kept:
`true` is not a size, even though Python counts a bool as an int, and `1` is not a yes. Unknown
keys are ignored, and a byte order mark, which some text editors add, is allowed. load() also says
what fell back and why, so the app can log it.

save() writes the whole file beside the old one and swaps it in, so a crash mid-save never leaves
half a file. It raises OSError when it can't save; whether that matters is the app's call.

This module is plain Python with no Qt. The path is passed in.
"""

from __future__ import annotations

import dataclasses
import json
import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

VERSION = 1
SCALES = (2, 3, 4)  # the sizes the menu offers


@dataclass(frozen=True)
class Settings:
    scale: int = 3  # one of SCALES
    paused: bool = False  # wandering paused: Kata doesn't walk
    on_top: bool = True  # Kata stays on top of other windows


@dataclass(frozen=True)
class Loaded:
    """What load() found: the settings, and what fell back to a default.

    `fallbacks` is empty when the file was read whole. A problem with the whole file gives all the
    defaults and one reason: "missing", "unreadable", "not-utf-8", "not-json", "not-an-object" or
    "other-version". Otherwise it names the fields that fell back, in the order Settings has them.
    """

    settings: Settings
    fallbacks: tuple[str, ...]


def _is_bool(value: object) -> bool:
    return type(value) is bool


def _is_scale(value: object) -> bool:
    return type(value) is int and value in SCALES


# Whether a value read from the file will do, for each field of Settings.
_VALID: dict[str, Callable[[object], bool]] = {"scale": _is_scale, "paused": _is_bool, "on_top": _is_bool}


def load(path: Path) -> Loaded:
    """The settings saved at `path`, with defaults wherever the file can't be trusted."""
    try:
        text = path.read_text(encoding="utf-8-sig")  # -sig: skip a byte order mark if there is one
    except FileNotFoundError:
        return _defaults("missing")
    except UnicodeDecodeError:
        return _defaults("not-utf-8")
    except OSError:
        return _defaults("unreadable")
    try:
        data = json.loads(text)
    except ValueError, RecursionError:  # bad JSON, a number too long, nesting too deep
        return _defaults("not-json")
    if not isinstance(data, dict):
        return _defaults("not-an-object")
    version = data.get("version")
    if type(version) is not int or version != VERSION:
        return _defaults("other-version")
    kept: dict[str, Any] = {}  # each value checked by _VALID, which mypy can't follow
    fallbacks: list[str] = []
    for field in dataclasses.fields(Settings):
        value = data.get(field.name)  # None when missing, which no field accepts
        if _VALID[field.name](value):
            kept[field.name] = value
        else:
            fallbacks.append(field.name)
    return Loaded(dataclasses.replace(Settings(), **kept), tuple(fallbacks))


def save(settings: Settings, path: Path) -> None:
    """Write `settings` to `path`, making its folder if need be. Raises OSError if it can't."""
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {"version": VERSION, **dataclasses.asdict(settings)}
    temporary = path.with_name(path.name + ".tmp")
    try:
        temporary.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        os.replace(temporary, path)  # all at once: the old file or the new, never half of one
    except OSError:
        temporary.unlink(missing_ok=True)
        raise


def _defaults(reason: str) -> Loaded:
    return Loaded(Settings(), (reason,))
