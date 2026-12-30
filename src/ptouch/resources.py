"""Assemble the installed editor assets. No server or JavaScript build is needed."""

from importlib.resources import as_file, files

from .project import load_project

SCRIPTS = (
    "state.js",
    "projects.js",
    "library.js",
    "batch.js",
    "canvas.js",
    "finishing.js",
    "numbering.js",
    "controls.js",
    "templates.js",
    "preview.js",
    "queue.js",
    "studio.js",
)


def editor_html():
    assets = files("ptouch").joinpath("assets")

    def read(name):
        return assets.joinpath(name).read_text(encoding="utf-8")

    html = read("studio.html")
    for marker, names in (("/*studio.css*/", ("studio.css",)), ("/*studio.js*/", SCRIPTS)):
        if html.count(marker) != 1:
            raise ValueError(f"Missing or duplicate editor placeholder {marker}")
        # Classic scripts share the editor's scope. Keep an explicit statement boundary.
        separator = "\n;\n" if names == SCRIPTS else "\n"
        html = html.replace(marker, separator.join(read(name) for name in names), 1)
    return html


EXAMPLES = {
    "equipment": "Equipment ID",
    "cables": "Cable pairs",
    "patch-panel": "Patch panel",
    "inventory": "Inventory",
    "asset-tags": "Asset tags",
}


def example(key):
    if key not in EXAMPLES:
        raise ValueError("Choose one of the installed example projects.")
    with as_file(files("ptouch").joinpath("examples", key + ".ptouch")) as path:
        return load_project(path)
