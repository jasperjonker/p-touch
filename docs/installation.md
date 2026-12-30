# Installation

[Install your system packages](../README.md#1-install-the-linux-prerequisites) first. Then download or clone the [P-touch repository](https://github.com/jasperjonker/p-touch) and open a terminal in its top directory.

P-touch is one Python package. Its Linux desktop libraries and fonts come from your distribution. Both installation methods below include the editor, command line tools and PySNMP for [Wi-Fi status checks](printing.md#connect-over-wi-fi). Only USB printing requires CUPS. The first install needs internet access to fetch dependencies.

P-touch temporarily builds Pillow from the [upstream security fix](https://github.com/python-pillow/Pillow/commit/f1d7ae17507a9131ee5f7599dd045a6ef4d40e08) for [GHSA-rr9w-vmjp-9cg9](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9). The package pins the commit and verifies the archive checksum. Install the image and font development libraries in the README before installing or upgrading. The first build can take a few minutes.

## Install with uv

[Install uv](https://docs.astral.sh/uv/getting-started/installation/) if needed. This creates an isolated application environment for your user account.

```sh
uv tool install .
ptouch --version
ptouch
```

If the shell cannot find `ptouch`, run `uv tool update-shell` and open a new terminal. You can also locate the installed commands with `uv tool dir --bin`.

## Install with pip

Use a virtual environment to keep the app separate from the system Python installation. Activate the environment again when opening a new shell.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
ptouch --version
ptouch
```

## Run from source

The checkout selects Python 3.13. Run `uv run --locked ptouch` to use its pinned dependencies. The command `uv run ptouch` also works.

The installed commands `ptouch` and `p-touch` are equivalent. You can use `python -m ptouch` when the active Python environment contains the package.

## Upgrading

Close the editor and finish any queued labels first. Update the source directory. Reinstall from that directory with `uv tool install --reinstall .` or run `python -m pip install --upgrade .` in the virtual environment.

- **Label appearance.** New simple labels and command line output use Liberation Sans Bold with automatic fitting. Earlier command line versions used Noto Sans with different spacing. Preview a familiar label before printing a large run.
- **Saved work.** Existing drafts and designs retain their settings. The library normally lives at `~/.local/share/ptouch-labels/library.json`. If you set `XDG_DATA_HOME`, look under `ptouch-labels` there instead. Back up the file with the editor closed.
- **Printer access.** USB remains the default. Printing checks the selected printer even when you specify a tape width. Use `--standard` to request standard resolution. [Check the connection](printing.md) if a script stops.
- **Shortcuts and scripts.** The `labels.py` launcher has been removed. Replace it with the installed `ptouch` command or use `uv run --project /path/to/p-touch ptouch` with the absolute path to your checkout. Keep any label text and options after `ptouch`.

## System requirements

The editor uses GTK 4.10 or newer, WebKitGTK 6, PyGObject and Cairo. Building the locked Python bindings requires GLib 2.80 or newer, including the `girepository-2.0` development files. See the [PyGObject installation guide](https://pygobject.gnome.org/getting_started.html). Older distributions may lack these libraries even if a newer Python is installed.

See the [tested versions and results](linux-checks.md). The [Linux checks](../.github/workflows/linux.yml) cover the target distributions listed in the README. Inspect [workflow results](https://github.com/jasperjonker/p-touch/actions/workflows/linux.yml) for the system versions and the outcome of individual runs. The checks use a simulated printer.
