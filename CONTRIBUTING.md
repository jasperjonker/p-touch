# Contributing to P-touch Labels

## Run locally

Install the [Linux prerequisites](README.md#1-install-the-linux-prerequisites) and [uv](https://docs.astral.sh/uv/getting-started/installation/). The checkout uses Python 3.13. Node.js 24 and npm are only needed for the editor’s formatting and lint tools.

```sh
uv sync --locked --group dev
npm ci --ignore-scripts
```

Run `uv run ptouch` to launch the checkout. Opening the editor checks for a connected printer. Use the simulated checks below for development without hardware.

## Check a change

With the environment prepared, run the same quick checks used for pull requests.

```sh
.venv/bin/ruff format --check .
.venv/bin/ruff check .
npm run check
.venv/bin/python -m unittest -v
./labels.py --version
.venv/bin/python scripts/check_package.py
```

To apply formatting, use `.venv/bin/ruff format .` and `npm run format`. Keep mechanical formatting changes separate from changes to application behavior.

The unit tests use offline previews, synthetic printer status and simulated print submission. The package check builds the source archive and wheel, installs the wheel in a temporary environment outside the checkout, checks both commands and loads the editor assets. It may download dependencies. Use `uv build` to keep release artifacts under `dist/`.

### Exercise the editor

From a graphical desktop, run `.venv/bin/python scripts/check_window.py`. To run the same simulated session against the installed wheel, add `--editor` to the package check.

A virtual display also works. Install the Xvfb, Xauth and D-Bus packages listed for your system in the [Linux workflow](.github/workflows/linux.yml), then run the following command.

```sh
GDK_BACKEND=x11 GSK_RENDERER=cairo LIBGL_ALWAYS_SOFTWARE=1 WEBKIT_DISABLE_DMABUF_RENDERER=1 \
  dbus-run-session -- xvfb-run -a -s '-screen 0 1440x1000x24' \
  .venv/bin/python scripts/check_package.py --editor
```

To refresh the screenshots on a graphical desktop, run the simulated session with a separate output directory. Review `offline.png` and the other captures before replacing `docs/editor.png`.

```sh
PTOUCH_SCREENSHOTS="$PWD/build/screens" .venv/bin/python scripts/check_window.py
```

Keep the test library temporary and use fake device and submission callbacks. Never use `--test` or `--print` to check a build. Both send real jobs when used with a connected printer.

### GitHub Actions

Every pull request runs the editor formatting and lint checks and the Fedora 45 tests, including the installed wheel. Pushes to `main` and manual **Linux checks** runs add Ubuntu 24.04, Ubuntu 26.04, Debian 13 and Arch. These runs exercise the installed editor on a virtual display in each distribution.

Use the [Actions tab](https://github.com/jasperjonker/p-touch/actions/workflows/linux.yml) to inspect individual jobs. The logs record the date, distribution, font and library versions. Include the date when reporting Arch failures. Physical checks are [optional and separate](docs/printing.md#optional-hardware-checklist).

## Find the code

| Area | Files under `src/ptouch/` |
| --- | --- |
| Commands and launchers | `cli.py` and `__main__.py`. The root `labels.py` forwards legacy calls to uv. |
| Layout and rendering | `design.py`, `artwork.py`, `fonts.py`, `templates.py` and `numbering.py` |
| Tape geometry, job preparation and printing | `media.py`, `jobs.py`, `raster.py` and `printer.py` |
| Desktop window, preview and storage | `studio.py`, `preview.py` and `library.py` |
| Editor interface | `assets/studio.html`, `assets/studio.css` and the scripts in `assets/` |

The editor loads local files in the order defined by `resources.py`. When adding a script, include it in that list and check the installed wheel. The JavaScript files share a classic script scope. `scripts/lint-editor.mjs` checks them together so references between files are visible to ESLint.

Add regression tests in `tests/`. Keep user drafts, serial numbers, device rules and generated desktop shortcuts out of Git. For print changes, check the actual raster data and final feed with a simulated queue before considering a physical test.
