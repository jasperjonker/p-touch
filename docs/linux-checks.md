# Linux compatibility checks

On 29 December 2026 the following container images passed installation, offline rendering and simulated desktop printing checks. The Arch result applies to the packages available that day.

| System | System Python | GTK 4 | WebKitGTK 6 | Liberation fonts | Result |
| --- | --- | --- | --- | --- | --- |
| Fedora 45 | 3.15.3 | 4.24.2-2.fc45 | 2.54.5-1.fc45 | 2.1.5-16.fc45 | Pass |
| Ubuntu 24.04.5 LTS | 3.12.3 | 4.14.5+ds-0ubuntu0.10 | 2.52.6-0ubuntu0.24.04.2 | 1:2.1.5-3 | Pass |
| Ubuntu 26.04.1 LTS | 3.14.4 | 4.22.4+ds-0ubuntu0.2 | 2.52.6-0ubuntu0.26.04.2 | 1:2.1.5-3build1 | Pass |
| Debian 13 | 3.13.5 | 4.18.6+ds-2 | 2.54.5-1~deb13u1 | 1:2.1.5-3 | Pass |
| Arch Linux, rolling | 3.14.10 | 1:4.24.2-1 | 2.54.6-1 | 2.1.5-2 | Pass |

## What was checked

- Each distribution used its own Python in a virtual environment for `python -m pip install .`. Both command names worked, a 9 mm PNG rendered offline and the installed GTK editor ran on a virtual display.
- The locked checkout used uv 0.14.0, Python 3.13.18 (3.13.5 on Debian) and PyGObject 3.58.2. Checks covered fonts, rendering, template dimensions, numbering, label order, copies, resolution, cut commands, USB errors and submission errors.
- The package check built a wheel from the source archive and installed it outside the checkout. The editor used a temporary design library, a simulated printer and a simulated print queue. Checks included editing, undo, reopening an older design, a changed cassette, cancelling, a missing receipt and closing with unsent labels.

The initial Fedora run needed `cairo-gobject-devel` to compile PyGObject. Arch needed `gobject-introspection-runtime` to load the Cairo typelib. The [prerequisite lists](../README.md#1-install-the-linux-prerequisites) include both fixes.

These checks ran locally in rootless containers. See [Contributing](../CONTRIBUTING.md#check-a-change) for reproduction steps and [Linux checks](../.github/workflows/linux.yml) for ongoing CI. Real USB access, print quality, cutter behavior and tape savings still need the [optional hardware check](printing.md#optional-hardware-checklist).
