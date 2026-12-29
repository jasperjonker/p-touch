"""Local designs and draft. Pending print jobs never enter the library."""

import json
from pathlib import Path
from tempfile import NamedTemporaryFile


class Library:
    def __init__(self, directory):
        self.path = Path(directory) / "library.json"
        self.error = None
        self.data = {}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or not isinstance(data.get("saved", []), list):
                raise TypeError("Invalid design library.")
            designs = list(data.get("saved", []))
            if data.get("draft") is not None:
                designs.append(data["draft"])
            for design in designs:
                if not isinstance(design, dict) or not isinstance(design.get("items"), list):
                    raise TypeError("Invalid label in the design library.")
            self.data = data
        except FileNotFoundError:
            pass
        except (OSError, ValueError, TypeError) as exc:
            self.error = f"Cannot read saved designs. Saving paused. {exc}"

    def save(self, data):
        """Replace the library only after the new snapshot is safely written."""
        if self.error:
            raise ValueError(self.error)
        library = {key: data[key] for key in ("draft", "saved", "quality") if key in data}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = None
        try:
            with NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=self.path.parent, delete=False
            ) as f:
                temp = Path(f.name)
                json.dump(library, f)
            temp.replace(self.path)
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)
        self.data = library
