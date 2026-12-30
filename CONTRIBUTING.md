# Development

Use Python 3.13 with [uv](https://docs.astral.sh/uv/getting-started/installation/), Node.js 24 for editor checks and a working Qt desktop runtime. See [installation](docs/installation.md) for Linux dependencies. The app renders labels locally. No printer, cloud service or Brother desktop installation is needed to develop the editor.

On Apple Silicon with macOS 26, source and wheel tests need the [separate FriBidi library](desktop/macos-arm64/README.md). After syncing the source checkout, prefix the Python command with its library directory. The portable Mac launchers and the native app build handle this dependency separately.

```sh
DYLD_LIBRARY_PATH="$PWD/desktop/macos-arm64" .venv/bin/python -m ptouch --offline
DYLD_LIBRARY_PATH="$PWD/desktop/macos-arm64" .venv/bin/python scripts/check_rendering.py
```

## Check a change

```sh
uv sync --locked --group dev --group package
npm ci --ignore-scripts
npm run check
uv run --no-sync ruff format --check .
uv run --no-sync ruff check .
uv run --no-sync python -m unittest -v
uv run --no-sync python scripts/check_large_batch.py
uv run --no-sync python scripts/check_window.py
uv run --no-sync python scripts/check_trials.py
uv run --no-sync python scripts/check_package.py --editor
```

The [large batch check](scripts/check_large_batch.py) builds a temporary Excel workbook, reopens a project without its source workbook and checks 500 distinct QR values at both resolutions. Its preparation time excludes workbook creation and decoding. It does not measure operator time, printer speed or tape consumption.

Run the Qt checks under an ordinary user account. The window tests use offscreen Qt, a temporary library, simulated status and simulated submission. Use `--screenshots /path/to/output` on `check_window.py` to inspect the actual widgets. Choose a new directory for screenshots. Repeat with `--scale 1.5` to check high display scaling. On Linux run `uv run --no-sync python scripts/check_displays.py` to move one window between simulated HD and 4K displays. It opens the actual connection picker with the mouse, measures all four options, selects with both pointer and keyboard, and checks long grouped menus. The package check builds the source archive and wheel, installs the wheel into a separate environment and tests both entry points outside the checkout. It can require package downloads.

Use `npm run format` and `uv run --no-sync ruff format .` for formatting. Run `uv lock` after changing locked Python dependencies. See [.github/workflows/linux.yml](.github/workflows/linux.yml) for the Linux distribution and native desktop matrices.

## How a label reaches the printer

- [resources.py](src/ptouch/resources.py) combines local HTML, CSS and scripts. [studio.py](src/ptouch/studio.py) hosts them in Qt WebEngine. Qt owns the file dialogs, asynchronous printer work, confirmation and close checks. Keep the browser restricted to local editor content.
- [project.py](src/ptouch/project.py) validates portable files. [library.py](src/ptouch/library.py) keeps drafts, saved designs and paused work separate from the legacy library. Data, artwork and identifiers travel with the design. Live targets and unsent jobs stay local.
- [tabular.py](src/ptouch/tabular.py) reads data snapshots and proposes refresh matches. [brother.py](src/ptouch/brother.py) converts selected Brother sheets into editable objects with a report. Keep external data inert.
- [design.py](src/ptouch/design.py) measures in 360 dpi design dots. [numbering.py](src/ptouch/numbering.py) resolves common sizes and lengths before rendering any selected page. [preview.py](src/ptouch/preview.py) ignores stale requests. The offline [proof](src/ptouch/proof.py) follows the same plan.
- [jobs.py](src/ptouch/jobs.py) validates rows and quantities, then prepares a fixed byte stream for one confirmation. [finishing.py](src/ptouch/finishing.py) decides where each physical copy ends. [media.py](src/ptouch/media.py) holds the first model profile. Check geometry and cutter behavior against the [PT-P950NW raster reference](https://download.brother.com/welcome/docp100407/cv_ptp900_eng_raster_102.pdf) before extending it.
- Keep USB adapters in [usb_transport.py](src/ptouch/usb_transport.py) and network discovery separate from [network delivery](src/ptouch/network.py). Recheck the selected device after confirmation. Never automatically retry an interrupted transfer.

## Build the native desktop

Build on the target OS. The script assembles a PyInstaller bundle, exercises it from a temporary directory, builds native packages, writes checksums and verifies the artifacts.

```sh
uv run --no-sync python scripts/build_desktop.py
```

For separate stages use `--step build`, `--step verify`, `--step package` and `--step verify-packages` in that order. The Linux build writes `dist/ptouch-labels/ptouch`, the `p-touch` alias and a tar archive. Fedora with `rpmbuild` also creates an RPM. Extraction checks require `rpm2cpio` and `cpio`. Use `dpkg-deb` to produce and re-extract a Debian package. Windows builds a portable ZIP and uses Inno Setup 6 or 7 for the installer. The local compatibility check used 6.7.4. Only the hosted Windows workflow installs and removes the unsigned setup under a temporary directory. macOS uses `codesign`, `pkgbuild` and `pkgutil`. Check [third-party notices](desktop/NOTICE.md) and signing requirements before distribution. Keep the bundled WebEngine version current.

For a prebuilt Linux archive with local Podman base images, try the [clean-environment checks](docs/linux-checks.md) below.

```sh
uv run --no-sync python scripts/check_linux.py fedora:45
uv run --no-sync python scripts/check_linux.py ubuntu:24.04
uv run --no-sync python scripts/check_linux.py ubuntu:26.04
uv run --no-sync python scripts/check_linux.py debian:13
uv run --no-sync python scripts/check_linux.py archlinux:base
uv run --no-sync python scripts/check_linux.py ubuntu:24.04 --displays
uv run --no-sync python scripts/check_linux.py fedora:45 --rpm
uv run --no-sync python scripts/check_linux.py debian:13 --deb
uv run --no-sync python scripts/check_linux.py ubuntu:24.04 --deb
uv run --no-sync python scripts/check_linux.py ubuntu:26.04 --deb
```

The Ubuntu 24.04 `--displays` check also launches the ordinary executable on an isolated X server. It uses Openbox and xdotool in that temporary desktop to test keyboard input, a quick label, normal shutdown and resuming row seven after restart. It checks the temporary library for ID `0048`, the original name, the selected records and two copies.

## Reproduce the comparison tasks

Run `uv run --no-sync python scripts/build_trials.py` from a clean checkout to make `dist/ptouch-trials/index.html` and the portable `dist/ptouch-trials.zip`. Supply a new output folder as a positional argument for later builds. The [builder](scripts/build_trials.py) refuses to overwrite earlier results.

Open the extracted index in a browser. The kit includes editable designs, proofs and equivalent Excel and CSV inputs. Both tables have a deliberate error in the final ID. Correct row 12, then compare the full job with the supplied proof. Review pair 07 separately. The [trial check](scripts/check_trials.py) exercises both data sources in the Qt editor and checks the worksheet with synthetic readings. It uses temporary files, a simulated device and cancelled confirmations.

The worksheet separates rehearsals from physical measurements. It records four paired rounds in alternating order for each timed task. Leave cells blank for missing observations. The sheet reports medians and total waste only for comparable complete pairs. A local JSON file stores the raw readings. Keep personal results outside the checkout. Follow the [qualification procedure](docs/qualification.md) for each route before making performance claims.

## Hardware checks are separate

The standalone app's `--verify-engine` checks the full raster stream against [reviewed reference digests](scripts/check_rendering.py) and runs a loopback printer simulation. Run `uv run --no-sync python scripts/check_rendering.py` to check the reference data alone. This covers both resolutions for all seven widths and all five included projects. A difference means the output has changed. Inspect the decoded pages, copy order, finishing flags and font engine versions before updating any expected digest. Windows x64 uses the [bundled FriBidi library](src/ptouch/windows-x64/README.md) so that the same text layout engine is available on each desktop.

The standalone app's `--verify-offline` uses only simulated devices. It starts a temporary SNMP responder and TCP receiver on loopback so that the actual network client can be checked without a LAN or printer. The local endpoints close at the end of the check. `ptouch --usb --status` reads a real cassette without printing. `--test` and `--print` consume tape. Never put them in CI. Keep device identifiers, network addresses, local udev rules, private projects and customer spreadsheets out of commits. Record physical results separately using the [release checks](docs/qualification.md).
