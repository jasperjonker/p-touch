"""Build a native bundle, test the exact bundled executable, then create local packages."""

import argparse
import hashlib
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
APP = DIST / "ptouch-labels"
MAC_APP = DIST / "P-touch Labels.app"
DESKTOP = ROOT / "desktop"


def run(*args, cwd=ROOT):
    print("+", *args, flush=True)
    subprocess.run(args, cwd=cwd, check=True)


def app_icon(suffix):
    """Use the editor's vector logo for native Windows and macOS packages."""
    from PIL import Image
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer

    logo = QSvgRenderer(str(ROOT / "src/ptouch/assets/logo.svg"))
    if not logo.isValid():
        raise ValueError("The application icon is missing or damaged.")
    side = 1024 if suffix == ".icns" else 256
    raster = QImage(side, side, QImage.Format.Format_RGBA8888)
    raster.fill(0)
    with QPainter(raster) as painter:
        logo.render(painter)
    dest = ROOT / "build" / ("ptouch" + suffix)
    dest.parent.mkdir(parents=True, exist_ok=True)
    Image.frombytes("RGBA", (side, side), bytes(raster.bits())).save(dest)
    return dest


def write_guide(guide):
    guide.mkdir(exist_ok=True, parents=True)
    for name in (
        "compact-option.png",
        "print-review.png",
        "adapted.png",
        "cable-plan.png",
        "library.png",
        "filter.png",
    ):
        shutil.copy2(ROOT / "docs" / name, guide / name)
    for name in (
        "usage",
        "comparison",
        "printing",
        "import-compatibility",
        "troubleshooting",
        "qualification",
        "installation",
        "linux-checks",
    ):
        docs = (ROOT / f"docs/{name}.md").read_text(encoding="utf-8")
        docs = docs.replace("../src/ptouch/examples/", "../Examples/")
        # Technical references live in the separate source archive.
        docs = re.sub(
            r"\[([^\]]+)\]\(\.\./(scripts/check_linux\.py|CONTRIBUTING\.md)\)",
            r"\1 (`\2` in the source archive)",
            docs,
        )
        (guide / f"{name}.md").write_text(docs, encoding="utf-8")


def build():
    if sys.platform == "darwin":
        # Include resources before signing the assembled .app.
        write_guide(ROOT / "build" / "Guide")
    if sys.platform in ("win32", "darwin"):
        app_icon(".ico" if sys.platform == "win32" else ".icns")
    os.environ.setdefault("PYINSTALLER_CONFIG_DIR", str(ROOT / "build" / "cache"))
    run(
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--log-level",
        "WARN",
        DESKTOP / "labels.spec",
    )
    if sys.platform != "darwin":
        shutil.copytree(ROOT / "src/ptouch/examples", APP / "Examples")
        write_guide(APP / "Guide")
    if sys.platform == "win32":
        shutil.copy2(APP / "ptouch.exe", APP / "p-touch.exe")
    elif sys.platform.startswith("linux"):
        (APP / "p-touch").symlink_to("ptouch")
        shutil.copy2(DESKTOP / "ptouch-labels.desktop", APP)


def check_macos_layout(folder):
    """Make sure the dlopen target can be found with a clean environment."""
    frameworks = folder.parent / "Frameworks"
    library = frameworks / "libfribidi.dylib"
    if not library.is_file():
        raise RuntimeError("The macOS bundle is missing FriBidi.")
    (extension,) = (frameworks / "PIL").glob("_imagingft*.so")
    load_commands = subprocess.check_output(["otool", "-l", extension], text=True)
    for entry in re.findall(r"^\s*path (.+?) \(offset \d+\)", load_commands, re.MULTILINE):
        if entry.startswith("@loader_path"):
            target = Path(entry.replace("@loader_path", str(extension.parent), 1))
            if (target / library.name).resolve() == library.resolve():
                return
    raise RuntimeError("Pillow's bundled search path does not include the macOS text library.")


def verify(folder=None):
    folder = folder or (MAC_APP / "Contents" / "MacOS" if sys.platform == "darwin" else APP)
    if sys.platform == "darwin":
        check_macos_layout(folder)
    exe = folder / ("ptouch.exe" if os.name == "nt" else "ptouch")
    with TemporaryDirectory(prefix="ptouch-bundle-") as tmp:
        run(exe, "--version", cwd=tmp)
        run(exe.with_name("p-touch" + exe.suffix), "--version", cwd=tmp)
        target = Path(tmp) / "offline.png"
        run(exe, "M3 washers", "--width", "9", "--preview", target, cwd=tmp)
        if not target.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"):
            raise RuntimeError("The packaged editor did not export a PNG.")
        resources = folder.parent / "Resources" if sys.platform == "darwin" else folder
        guide = resources / "Guide"
        if not (guide / "usage.md").is_file():
            raise RuntimeError("The offline guide is missing.")
        for doc in guide.glob("*.md"):
            for link in re.findall(r"\]\(([^)]+)\)", doc.read_text(encoding="utf-8")):
                if "://" not in link and not (guide / link.split("#")[0]).exists():
                    raise RuntimeError(f"Broken offline link in {doc.name}: {link}")
        proof = Path(tmp) / "cables.html"
        run(exe, "--open", resources / "Examples" / "cables.ptouch", "--proof", proof, cwd=tmp)
        if proof.read_text(encoding="utf-8").count("Half cut · Full cut") != 3:
            raise RuntimeError("Cannot prepare three pairs from the packaged cable project.")
        run(exe, "--verify-offline", cwd=tmp)


def rpm_package():
    with TemporaryDirectory(prefix="ptouch-rpm-") as tmp:
        run(
            "rpmbuild",
            "-bb",
            "--define",
            f"_topdir {tmp}",
            "--define",
            f"_tmppath {tmp}",
            "--define",
            f"bundle_root {DIST}",
            DESKTOP / "labels.rpm.spec",
        )
        (package,) = (Path(tmp) / "RPMS").glob("*/*.rpm")
        return Path(shutil.copy2(package, DIST))


def deb_package():
    arch = {"x86_64": "amd64", "aarch64": "arm64"}[platform.machine()]
    release = version("p-touch").replace(".dev", "~dev")
    package = DIST / f"ptouch-labels_{release}-1_{arch}.deb"
    with TemporaryDirectory(prefix="ptouch-deb-") as tmp:
        root = Path(tmp)
        root.chmod(0o755)
        shutil.copytree(APP, root / "opt/ptouch-labels", symlinks=True)
        commands = root / "usr/bin"
        commands.mkdir(parents=True)
        for name in ("ptouch", "p-touch"):
            (commands / name).symlink_to("../../opt/ptouch-labels/ptouch")
        for origin, target in (
            (APP / "ptouch-labels.desktop", "applications/ptouch-labels.desktop"),
            (
                APP / "_internal/ptouch/assets/logo.svg",
                "icons/hicolor/scalable/apps/ptouch-labels.svg",
            ),
        ):
            destination = root / "usr/share" / target
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(origin, destination)
        size = sum((f.lstat().st_size + 1023) // 1024 for f in root.rglob("*"))
        control = root / "DEBIAN/control"
        control.parent.mkdir()
        control.write_text(
            (DESKTOP / "labels.deb.control")
            .read_text(encoding="utf-8")
            .format(version=release, arch=arch, size=size),
            encoding="utf-8",
        )
        run("dpkg-deb", "--root-owner-group", "-Zgzip", "-z5", "--build", root, package)
    return package


def windows_zip(folder: Path, target: Path) -> Path:
    # Source distributions use a reproducible 1970 timestamp. ZIP starts in 1980.
    with ZipFile(target, "w", ZIP_DEFLATED, strict_timestamps=False) as archive:
        for path in sorted(folder.rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(folder.parent))
    return target


def package():
    if sys.platform.startswith("linux"):
        archive = DIST / f"ptouch-labels-linux-{platform.machine()}.tar.gz"
        run("tar", "-czf", archive, "-C", DIST, APP.name)
        yield archive
        if shutil.which("rpmbuild") and Path("/etc/fedora-release").exists():
            yield rpm_package()
        if shutil.which("dpkg-deb") and platform.machine() in {"x86_64", "aarch64"}:
            yield deb_package()
    elif sys.platform == "win32":
        yield windows_zip(APP, DIST / "ptouch-labels-windows-x64.zip")
        compiler = shutil.which("iscc") or next(
            (
                folder / f"Inno Setup {release}/ISCC.exe"
                for release in (6, 7)
                for folder in (
                    Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)")),
                    Path(os.environ.get("ProgramFiles", "C:/Program Files")),
                    Path(os.environ["LOCALAPPDATA"]) / "Programs",
                )
                if (folder / f"Inno Setup {release}/ISCC.exe").is_file()
            ),
            None,
        )
        if not compiler:
            raise RuntimeError("Portable ZIP ready. Install Inno Setup 6 or 7 to build setup.")
        run(compiler, DESKTOP / "windows.iss")
        yield DIST / "ptouch-labels-windows-x64.exe"
    elif sys.platform == "darwin":
        package = DIST / f"ptouch-labels-macos-{platform.machine()}.pkg"
        run("codesign", "--verify", "--deep", "--strict", MAC_APP)
        run(
            "pkgbuild",
            "--component",
            MAC_APP,
            "--install-location",
            "/Applications",
            "--identifier",
            "local.ptouch.labels",
            "--version",
            "0.2.0",
            package,
        )
        yield package


def check_windows_setup(package, scratch):
    """Exercise installation and removal in the disposable Windows CI profile only."""
    if os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted":
        print("Windows setup checksum passed. Installation needs a clean Windows profile.")
        return
    target = scratch / "P-touch Labels"
    flags = ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"]
    run(package, *flags, "/NOICONS", "/DIR=" + str(target), cwd=scratch)
    try:
        if not (target / "P-touch Labels.exe").is_file():
            raise RuntimeError("The desktop launcher was not installed.")
        verify(target)
    finally:
        run(target / "unins000.exe", *flags, cwd=scratch)
    if (target / "ptouch.exe").exists():
        raise RuntimeError("Windows setup left its command-line tools behind.")


def verify_packages():
    """Exercise extracted bundles. Only hosted Windows CI runs its installer."""
    patterns = {"darwin": "ptouch-labels-macos-*.pkg", "win32": "ptouch-labels-windows-x64.exe"}
    packages = list(DIST.glob(patterns.get(sys.platform, "ptouch-labels-linux-*.tar.gz")))
    if sys.platform == "win32":
        packages.extend(DIST.glob("ptouch-labels-windows-x64.zip"))
    if sys.platform.startswith("linux"):
        packages.extend(DIST.glob("ptouch-labels-*.rpm"))
        packages.extend(DIST.glob("ptouch-labels_*.deb"))
    if not packages:
        raise RuntimeError("Build the current platform package first.")
    for package in packages:
        expected = (
            package.with_name(package.name + ".sha256").read_text(encoding="utf-8").split()[0]
        )
        with package.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                raise ValueError(f"Unexpected contents in {package.name}.")
        with TemporaryDirectory(prefix="ptouch-unpacked-") as folder:
            root = Path(folder)
            if package.suffix == ".rpm":
                run("rpm", "--checksig", "--nosignature", package)
                with subprocess.Popen(["rpm2cpio", package], stdout=subprocess.PIPE) as process:
                    subprocess.run(
                        ["cpio", "-idm", "--no-absolute-filenames", "./opt/ptouch-labels/*"],
                        stdin=process.stdout,
                        cwd=root,
                        check=True,
                    )
                    if process.wait():
                        raise RuntimeError("Could not extract the local RPM.")
                verify(root / "opt" / "ptouch-labels")
            elif package.suffix == ".deb":
                run("dpkg-deb", "--extract", package, root)
                verify(root / "opt" / "ptouch-labels")
            elif package.suffix == ".pkg":
                run("pkgutil", "--expand-full", package, root / "pkg")
                (bundle,) = (root / "pkg").rglob("P-touch Labels.app")
                verify(bundle / "Contents" / "MacOS")
            elif package.suffix == ".zip":
                shutil.unpack_archive(package, root)
                if not (root / "ptouch-labels" / "P-touch Labels.exe").is_file():
                    raise RuntimeError("Missing Windows desktop launcher.")
                verify(root / "ptouch-labels")
            elif package.suffix == ".gz":
                with tarfile.open(package) as archive:
                    archive.extractall(root, filter="data")
                verify(root / "ptouch-labels")
            elif package.name == "ptouch-labels-windows-x64.exe":
                check_windows_setup(package, root)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--step", choices=("build", "verify", "package", "verify-packages", "all"), default="all"
    )
    step = parser.parse_args().step
    if sys.platform == "darwin":
        if platform.machine() != "arm64":
            parser.error("The macOS desktop build currently targets Apple Silicon.")
        # The final app must provide its own text library even on a development machine.
        for key in ("DYLD_LIBRARY_PATH", "DYLD_FALLBACK_LIBRARY_PATH"):
            os.environ.pop(key, None)
    if step in ("build", "all"):
        build()
    if step in ("verify", "all"):
        verify()
    if step in ("package", "all"):
        for path in package():
            with path.open("rb") as stream:
                checksum = hashlib.file_digest(stream, "sha256").hexdigest()
            path.with_name(path.name + ".sha256").write_text(
                f"{checksum}  {path.name}\n", encoding="utf-8"
            )
            print("Created", path, flush=True)
    if step in ("verify-packages", "all"):
        verify_packages()


if __name__ == "__main__":
    main()
