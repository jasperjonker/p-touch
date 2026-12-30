# Install P-touch Labels

This is a development build for the PT-P950NW. [Linux offline results](linux-checks.md) cover the standalone tar archive. Windows Server 2025 and macOS 26 passed [offline package checks](qualification.md#cross-platform-checks). Local packages have no publisher signature. Use only builds you trust.

## Linux bundle

Choose a matching processor architecture. Keep the archive and its `.sha256` file together. In a new directory, verify and extract the bundle, then launch as your normal desktop user.

```sh
sha256sum -c ptouch-labels-linux-x86_64.tar.gz.sha256
tar -xzf ptouch-labels-linux-x86_64.tar.gz
./ptouch-labels/ptouch --offline
```

The archive contains Python, Qt WebEngine, fonts and the print engine. Keep `_internal` and both command names in place. A checksum detects a changed download. It cannot establish who published the package. The Fedora RPM and Debian package install the app under `/opt/ptouch-labels`, both command names under `/usr/bin` and a desktop entry. For a trial, the extracted bundle runs without installing a package.

### Native Linux packages

After checking the corresponding checksum, install the matching local file using the distribution package manager. The following names are for the x86-64 development build. Install only one package type. The Fedora RPM is unsigned. If your system requires signatures, use a trusted build or the extracted archive.

| Platform | Install | Remove |
| --- | --- | --- |
| Fedora 45 | `sudo dnf install ./ptouch-labels-0.2.0~dev0-1.fc45.x86_64.rpm` | `sudo dnf remove ptouch-labels` |
| Debian 13, Ubuntu 24.04 and 26.04 | `sudo apt install ./ptouch-labels_0.2.0~dev0-1_amd64.deb` | `sudo apt remove ptouch-labels` |

Launch **P-touch Labels** or run `ptouch --offline`. The bundle includes editable projects and sample tables in `Examples`. In a system package that folder is `/opt/ptouch-labels/Examples`. Save modified copies in your own documents folder.

### Desktop prerequisites

On a normal desktop, most of these are already present. The [clean-environment check](../scripts/check_linux.py) lists the complete dependencies for minimal images. The optional commands below cover common missing Qt libraries. Printing over Linux USB also needs [CUPS and device access](printing.md#set-up-cups).

**Ubuntu 24.04, Ubuntu 26.04 and Debian 13**

```sh
sudo apt update
sudo apt install libnss3 libasound2t64 libegl1 libgl1 libopengl0 libgbm1 libxkbcommon-x11-0 \
  libxcb-cursor0 libxcb-icccm4 libxcb-keysyms1 libxcb-shape0 libxcb-xinerama0 libxcb-xkb1 \
  libxcb-dri3-0 libxfixes3 libxkbfile1 libxcomposite1 libxdamage1 libxrandr2 libxtst6 fonts-liberation
```

**Fedora 45**

```sh
sudo dnf install nss alsa-lib libglvnd-glx libglvnd-egl libglvnd-opengl mesa-libgbm \
  libxkbcommon-x11 libX11-xcb libXfixes libXcomposite libXdamage libXrandr libXtst libXi \
  libxkbfile xcb-util-cursor xcb-util-keysyms xcb-util-wm xcb-util-image xcb-util-renderutil \
  liberation-sans-fonts
```

**Arch Linux**

```sh
sudo pacman -Syu --needed nss alsa-lib libglvnd mesa libxkbcommon-x11 libx11 libxfixes \
  libxcomposite libxdamage libxrandr libxtst libxi libxkbfile xcb-util-cursor \
  xcb-util-keysyms xcb-util-wm xcb-util-image xcb-util-renderutil ttf-liberation
```

## Windows x64 development builds

Check the [qualification record](qualification.md#cross-platform-checks) before testing. Windows Server 2025 tested the native installer, ZIP and editor. The separate local Wine build passed installer and command-line tests. The graphical editor needs a native Windows 11 test.

- For a portable trial, extract `ptouch-labels-windows-x64.zip` in a new folder. Keep the entire `ptouch-labels` folder together. Open **P-touch Labels.exe**, or run `.\ptouch.exe --offline` in PowerShell from the extracted folder.
- The per-user Inno Setup installer, `ptouch-labels-windows-x64.exe`, defaults to `%LOCALAPPDATA%\Programs\P-touch Labels`. Launch from the Start menu and remove it using Installed apps.
- Run `.\ptouch.exe --verify-engine` for the rendering and simulated transport checks. Use `.\ptouch.exe --verify-offline` to include the editor. Both command names are available in the installation folder.

## Apple Silicon development preview

The local `ptouch-labels-macos-arm64-preview.tar.gz` is a portable test build targeting macOS 26. Its contents were inspected on Linux. It has not been launched on a Mac. It contains the Python runtime, editor, examples, guide and the FriBidi text library in `runtime/fribidi`. The launchers set the library path for their own process. Its launchers are unsigned. Extract it into an empty directory and keep the files together. On a trusted test system, use **P-touch Labels.command** or run `./ptouch --offline` from the extracted `ptouch-labels` directory. Use `./ptouch --verify-offline` to test with simulated devices.

The separate native macOS build produces a package for `/Applications/P-touch Labels.app`. Both command names live in `Contents/MacOS`. Find the guide and example projects in `Contents/Resources`. The app ran from the expanded package on the macOS 26 runner. Interactive installation, publisher signing and notarization remain open before distribution.

Do not bypass platform security checks or replace a working USB driver to try these builds. Use [the source checkout](#run-from-source) if you have a trusted development environment. Follow the [printer guide](printing.md) to check a connection separately.

## Run from source

Use Python 3.11 or later with a supported PySide6 wheel. The locked development environment uses Python 3.13 and [uv](https://docs.astral.sh/uv/getting-started/installation/). On Linux the source and wheel installations need FriBidi for text layout. Install the distribution package `libfribidi0` on Ubuntu or Debian and `fribidi` on Fedora or Arch. The standalone desktop bundles this library. From the folder containing `pyproject.toml`, run the following on Linux or Windows. The Apple Silicon command is below.

```sh
uv sync --locked
uv run --no-sync ptouch --offline
uv run --no-sync p-touch "M3 washers" --width 9 --preview label.png
```

For source or wheel checks on **Apple Silicon with macOS 26**, use the separate [FriBidi library needed by Pillow](https://pillow.readthedocs.io/en/stable/installation/basic-installation.html#macos). The source archive includes a compatible shared library and license. From a trusted checkout after syncing, prefix the Python command with its directory.

```sh
DYLD_LIBRARY_PATH="$PWD/desktop/macos-arm64" .venv/bin/python -m ptouch --offline
```

For a persistent installation in a tool environment, use `uv tool install .` from that folder. For pip, activate a clean virtual environment and run `python -m pip install .`. Installing from source needs an initial dependency download. The installed editor works offline. See [building and testing](../CONTRIBUTING.md) for native packages.

## Upgrading

Close the old editor and back up your library. Launch the new build separately before replacing the old one. On first use the Qt app validates and copies legacy `library.json` to `library-v2.json`. It keeps the original in place. Migration preserves old layouts that followed the cassette. Save files explicitly to share current designs and keep the target tape width.

| Desktop | Default library folder |
| --- | --- |
| Linux | `~/.local/share/ptouch-labels` or `$XDG_DATA_HOME/ptouch-labels` |
| Windows | `%LOCALAPPDATA%\ptouch-labels` |
| macOS | `~/Library/Application Support/ptouch-labels` |

The desktop stores the connection preference in `printer.json`. The legacy host and serial files use the platform configuration folder, typically `~/.config/ptouch-labels` on Linux. Projects, drafts and tables can contain private information. Include them in your normal backups.

Confirm that your drafts, images and sizes reopen before switching versions. If migration pauses, keep a backup of both files and see [recovery](troubleshooting.md#my-library-will-not-save). To revert, close Qt and reopen the previous application with its original library. Edits made in the new app remain in its separate library. The previous app cannot read the new projects.

When upgrading the extracted bundle, put it in a fresh folder. Keep the previous one until you have verified startup and your projects. The installation and the per-user library are separate. Removing the app does not require deleting designs.
