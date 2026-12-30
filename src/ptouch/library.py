"""Local designs and drafts. Never persist a pending job or overwrite the GTK library."""

import json
import os
from pathlib import Path

from .project import portable, write_json


def _design(design, desktop):
    if not isinstance(design, dict) or not isinstance(design.get("items"), list):
        raise TypeError("Invalid label in the design library.")
    if not desktop:
        return design
    # Older drafts had no intended width or quantity. Validate a copy with defaults,
    # preserving their original follow-cassette behavior.
    result = portable({"tapeWidth": 9, "copies": 1, **design})
    for key in ("tapeWidth", "copies"):
        if key not in design:
            result.pop(key)
    return result


def _library(data, desktop):
    if not isinstance(data, dict) or not isinstance(data.get("saved", []), list):
        raise TypeError("Invalid design library.")
    if type(data.get("quality", True)) is not bool:
        raise TypeError("Invalid quality preference.")
    library = {key: data[key] for key in ("draft", "saved", "quality", "paused") if key in data}
    if "saved" in library:
        library["saved"] = [_design(design, desktop) for design in library["saved"]]
    for key in ("draft", "paused"):
        if library.get(key) is not None:
            library[key] = _design(library[key], desktop)
    return library


def _revision(stat):
    return stat.st_dev, stat.st_ino, stat.st_mtime_ns, stat.st_size


class Library:
    def __init__(self, directory, *, desktop=False):
        directory = Path(directory)
        legacy = directory / "library.json"
        self.desktop = desktop
        self.path = directory / "library-v2.json" if desktop else legacy
        self.error = None
        self.data = {}
        self.revision = None
        source = legacy if desktop and not self.path.exists() else self.path
        try:
            try:
                stream = source.open(encoding="utf-8")
            except FileNotFoundError:
                return
            with stream:
                if source == self.path:
                    self.revision = _revision(os.fstat(stream.fileno()))
                data = json.load(stream)
            if source != self.path:
                self.save(data)
            else:
                self.data = _library(data, desktop)
        except (OSError, KeyError, AttributeError, ValueError, TypeError, RecursionError) as exc:
            self.error = f"Cannot read saved designs. Saving paused. {exc}"

    def save(self, data):
        if self.error:
            raise ValueError(self.error)
        # A draft which fails the next launch's checks must never replace a usable library.
        library = _library(data, self.desktop)
        if self.desktop:
            self._replace(library)
        else:
            write_json(self.path, library)
        self.data = library

    def _replace(self, library):
        from PySide6.QtCore import QLockFile

        self.path.parent.mkdir(parents=True, exist_ok=True)
        lock = QLockFile(str(self.path) + ".lock")
        if not lock.tryLock(100):
            raise OSError("Cannot lock the local library. Use Save file to keep this project.")
        try:
            try:
                revision = _revision(self.path.stat())
            except FileNotFoundError:
                revision = None
            if self.revision != revision:
                raise ValueError(
                    "Saving paused. Another window changed the library. "
                    "Use Save file for this project and reopen the app."
                )
            if self.revision is not None and library == self.data:
                return
            write_json(self.path, library)
            self.revision = _revision(self.path.stat())
        finally:
            lock.unlock()
