# P-touch Labels development build

This local build includes the editor and bundled runtime. Keep the directory intact.
Launch ptouch on Linux, P-touch Labels.exe on Windows or P-touch Labels.app on macOS.
Use the command-line executable with --verify-engine to check layout and simulated printing.
Use --verify-offline for the complete editor check.

The included third-party files retain their own licenses. See the bundled metadata,
the Liberation font license under ptouch/fonts, and the upstream projects for source
and license information. Qt and its helper libraries remain separate shared objects.
This build has no publisher signature or claim of distribution clearance.

- [Qt for Python](https://www.qt.io/qt-for-python) and [Qt sources](https://download.qt.io/official_releases/qt/)
- [Qt WebEngine third-party notices](https://doc.qt.io/qt-6/qtwebengine-licensing.html)
- [Python](https://www.python.org/downloads/source/) and [PyInstaller](https://pyinstaller.org/)
- [libusb](https://libusb.info/) and [PyUSB](https://github.com/pyusb/pyusb)
- [Liberation Fonts](https://github.com/liberation-fonts/liberation-fonts)
- Windows x64 uses a dynamically loaded [FriBidi 1.0.18](https://packages.msys2.org/packages/mingw-w64-ucrt-x86_64-fribidi) under LGPL 2.1 or later. See ptouch/windows-x64 for the license, provenance and replacement instructions. The [corresponding source](https://mirror.msys2.org/mingw/sources/mingw-w64-fribidi-1.0.18-1.src.tar.zst) includes the MSYS2 build recipe.
- Linux includes its own copy of the build system's shared [FriBidi library](https://github.com/fribidi/fribidi) and the LGPL 2.1 text under licenses/fribidi. The Fedora 45 development build uses [1.0.18](https://src.fedoraproject.org/rpms/fribidi/tree/f45).
- macOS 26 on Apple Silicon uses a separate [FriBidi 1.0.18 library](https://formulae.brew.sh/formula/fribidi) from Homebrew. The license and source references are under runtime/fribidi in the portable preview and licenses/fribidi in the native package resources.
