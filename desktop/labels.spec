# PyInstaller builds on each target OS. The Qt hook collects the matching WebEngine helper.
from pathlib import Path
import sys

from PyInstaller.utils.hooks import (
    collect_data_files,
    collect_dynamic_libs,
    collect_submodules,
    copy_metadata,
)

ROOT = Path(SPECPATH).parent
mac = sys.platform == "darwin"
windows = sys.platform == "win32"
data = collect_data_files("ptouch", excludes=[] if windows else ["windows-x64/**"])
data += copy_metadata("p-touch", recursive=True)
data.append((str(ROOT / "desktop" / "NOTICE.md"), "."))
if mac:
    data += [
        (str(ROOT / "build" / "Guide"), "Guide"),
        (str(ROOT / "src" / "ptouch" / "examples"), "Examples"),
    ]
binaries = collect_dynamic_libs("libusb_package")
hidden = collect_submodules("zeroconf") + ["PySide6.QtSvg"]
if mac:
    # Pillow dlopens this leaf name. The bundled _imagingft extension's
    # @loader_path rpath points into Contents/Frameworks after collection.
    fribidi_dir = ROOT / "desktop" / "macos-arm64"
    binaries.append((str(fribidi_dir / "libfribidi.dylib"), "."))
    data += [(str(fribidi_dir / f), "licenses/fribidi") for f in ("COPYING", "README.md")]
if sys.platform.startswith("linux"):
    # Pillow loads this dependency at runtime, so static ELF analysis misses it.
    from PyInstaller.depend.bindepend import resolve_library_path

    fribidi = resolve_library_path("libfribidi.so.0")
    if not fribidi:
        raise RuntimeError("Install fribidi (Debian libfribidi0) before bundling.")
    binaries.append((fribidi, "."))
    data.append((str(ROOT / "src" / "ptouch" / "windows-x64" / "COPYING"), "licenses/fribidi"))
if windows:
    binaries.append(
        (str(ROOT / "src" / "ptouch" / "windows-x64" / "fribidi.dll"), "ptouch/windows-x64")
    )
    hidden += ["win32file", "win32event", "win32con", "pywintypes"]
a = Analysis(
    [str(ROOT / "desktop" / "launcher.py")],
    pathex=[str(ROOT / "src"), str(ROOT / "scripts")],
    hookspath=[str(ROOT / "desktop" / "hooks")],
    binaries=binaries,
    datas=data,
    hiddenimports=hidden,
    excludes=["tkinter", "PyQt6", "PyQt5", "PySide2", "matplotlib", "numpy", "pandas", "pytest"],
    noarchive=False,
)
if mac:
    # Pillow dlopens this leaf name. The bundled _imagingft extension's
    # @loader_path rpath points into Contents/Frameworks after collection.
    fribidi_dir = ROOT / "desktop" / "macos-arm64"
    binaries.append((str(fribidi_dir / "libfribidi.dylib"), "."))
    data += [(str(fribidi_dir / f), "licenses/fribidi") for f in ("COPYING", "README.md")]
if sys.platform.startswith("linux"):
    # Host GTK, glibc, ALSA and Mesa builds can require a newer ABI than the target.
    # Bundle the Qt/Python wheels while using each desktop's system libraries.
    a.exclude_system_libraries(list_of_exceptions=["libfribidi.so*"])
pyz = PYZ(a.pure)


def executable(name, console):
    return EXE(
        pyz,
        a.scripts,
        [],
        exclude_binaries=True,
        name=name,
        console=console,
        debug=False,
        strip=False,
        upx=False,
        icon=str(ROOT / "build" / "ptouch.ico") if windows else None,
    )


exe = executable("ptouch", True)
executables = [exe]
if windows:
    executables.append(executable("P-touch Labels", False))
elif mac:
    executables.append(executable("p-touch", True))
coll = COLLECT(*executables, a.binaries, a.datas, strip=False, upx=False, name="ptouch-labels")
if mac:
    app = BUNDLE(
        coll,
        name="P-touch Labels.app",
        icon=str(ROOT / "build" / "ptouch.icns"),
        bundle_identifier="local.ptouch.labels",
        info_plist={
            "CFBundleDisplayName": "P-touch Labels",
            "CFBundleShortVersionString": "0.2.0",
            "NSHighResolutionCapable": True,
            "NSLocalNetworkUsageDescription": "Find and send labels to a selected PT-P950NW on your network.",
            "NSBonjourServices": ["_pdl-datastream._tcp"],
        },
    )
