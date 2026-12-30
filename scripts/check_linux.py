"""Test the local Linux bundle as an ordinary user in disposable rootless Podman containers.

Use only existing base images. Install desktop libraries before copying the app.
Run the app with no mounts, printer access or network.
"""

import argparse
import hashlib
import platform
import shlex
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

IMAGES = {
    "fedora:45": "dnf -q -y install tar gzip cups-client nss glib2 fontconfig freetype "
    "dbus-libs libstdc++ alsa-lib libglvnd-glx libglvnd-egl libglvnd-opengl mesa-libgbm "
    "libxkbcommon-x11 libX11-xcb libXfixes libXcomposite libXdamage libXrandr libXtst libXi libxkbfile "
    "xcb-util-cursor xcb-util-keysyms xcb-util-wm xcb-util-image xcb-util-renderutil "
    "liberation-sans-fonts",
    "archlinux:base": "pacman -Syu --noconfirm --needed tar gzip cups nss glib2 fontconfig "
    "freetype2 dbus gcc-libs alsa-lib libglvnd mesa libxkbcommon-x11 libx11 libxfixes libxcomposite "
    "libxdamage libxrandr libxtst libxi libxkbfile xcb-util-cursor xcb-util-keysyms "
    "xcb-util-wm xcb-util-image xcb-util-renderutil ttf-liberation",
}
APT = (
    "apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -qq -y "
    "--no-install-recommends tar gzip cups-client libnss3 libglib2.0-0t64 libfontconfig1 "
    "libfreetype6 libdbus-1-3 libstdc++6 libasound2t64 libgl1 libegl1 libopengl0 libgbm1 "
    "libxkbcommon-x11-0 libx11-xcb1 libxfixes3 libxcb-dri3-0 libxcomposite1 libxdamage1 libxrandr2 libxtst6 libxi6 "
    "libxkbfile1 libxcb-cursor0 libxcb-keysyms1 libxcb-icccm4 libxcb-image0 libxcb-render-util0 "
    "libxcb-shape0 libxcb-xinerama0 libxcb-randr0 libxcb-sync1 libxcb-xfixes0 fonts-liberation"
)
IMAGES.update(dict.fromkeys(("ubuntu:24.04", "ubuntu:26.04", "debian:13"), APT))

PLATFORM = """
set -eu
. /etc/os-release
echo "Testing $PRETTY_NAME"
"""
CHECK = """
test "$(id -u)" != 0
./ptouch --version
./p-touch 'M3 washers' --width 9 --preview /tmp/label.png
test -r Guide/usage.md
test -s _internal/libfribidi.so.0
test -r Examples/inventory-refresh.csv
./ptouch --open Examples/cables.ptouch --proof /tmp/proof.html
./ptouch --open Examples/asset-tags.ptouch --preview /tmp/asset.png
./p-touch --open Examples/inventory.ptouch --page 7 --preview /tmp/row7.png
test -s /tmp/asset.png
test -s /tmp/row7.png
test -s /tmp/label.png
test -s /tmp/proof.html
echo "Both commands, public guide, project examples, PNG and proof passed"
for lib in _internal/libQt6WebEngineCore.so.6 _internal/PySide6/Qt/plugins/platforms/libqxcb.so; do
  LD_LIBRARY_PATH="$PWD/_internal" ldd "$lib" | awk '/not found/ {print $1, "not found"; missing = 1} END {exit missing}'
done
./ptouch --verify-offline
"""


def installed_check(rpm):
    # Runs only in the freshly created, disconnected rootless container.
    installed = (
        """
    export HOME=/tmp
    cd /opt/ptouch-labels
    test -f /usr/share/applications/ptouch-labels.desktop
    test -f /usr/share/icons/hicolor/scalable/apps/ptouch-labels.svg
    ptouch --version
    p-touch --version
    """
        + CHECK
    )
    install = (
        "dnf -y --cacheonly install /tmp/ptouch.rpm && rpm -V ptouch-labels"
        if rpm
        else "dpkg --install /tmp/ptouch.deb && dpkg --verify ptouch-labels"
    )
    uninstall = "rpm -e ptouch-labels" if rpm else "dpkg --remove ptouch-labels"
    kind = "rpm" if rpm else "deb"
    return (
        PLATFORM
        + f"""
    cat >/tmp/ptouch.{kind}
    {install} || exit 1
    echo "{kind.upper()} installed and verified"
    setpriv --reuid=1001 --regid=1001 --clear-groups sh -eu -c {shlex.quote(installed)}
    {uninstall}
    test ! -e /opt/ptouch-labels
    test ! -L /usr/bin/ptouch
    test ! -L /usr/bin/p-touch
    test ! -e /usr/share/applications/ptouch-labels.desktop
    echo "{kind.upper()} uninstall passed"
    """
    )


# Exercise the ordinary executable and desktop shortcuts with a real window manager.
# This runs inside an isolated X server with a temporary user profile and no devices.
RESTART_CHECK = """
set -eu
export XDG_DATA_HOME="$(mktemp -d)" QT_QPA_PLATFORM=xcb LANG=C.UTF-8
profile="$XDG_DATA_HOME/ptouch-labels"
openbox > /tmp/ptouch-wm.log 2>&1 &
wm=$!
trap 'kill "$wm" 2>/dev/null || true' EXIT
start_editor() {
    ./ptouch --offline "$@" &
    app=$!
    window=$(timeout 25 xdotool search --onlyvisible --sync --name '^P-touch Labels$' | head -1)
    test -n "$window"
    xdotool windowactivate --sync "$window"
    sleep 1
}
expect_draft() {
    for attempt in $(seq 1 120); do
        if test -e "$profile/library-v2.json" && jq -e "$1" "$profile/library-v2.json" >/dev/null; then
            return
        fi
        kill -0 "$app"
        sleep .1
    done
    echo "Missing expected draft state: $1"
    exit 1
}
close_editor() {
    xdotool key --clearmodifiers alt+F4
    wait "$app"
    test ! -e "$profile/editor.lock"
}
jq '.design.page=6' Examples/inventory.ptouch > /tmp/row7.ptouch
start_editor --open /tmp/row7.ptouch
expect_draft '.draft.page==6 and .draft.batch.rows[6].cells[0]=="0048"'
xdotool key ctrl+n
expect_draft '.paused.page==6 and .draft.items[0].value=="Label"'
xdotool type --delay 70 --clearmodifiers 'M3 washers'
xdotool key Return
expect_draft '.draft.items[0].value=="M3 washers" and .paused.page==6'
close_editor
start_editor
xdotool key ctrl+n
expect_draft '.paused==null and .draft.page==6 and .draft.batch.rows[6].cells==["0048","Pump G","2"]'
expect_draft '(.draft.batch.rows | length)==12 and all(.draft.batch.rows[]; .selected)'
close_editor
echo "Ordinary launch, quick label, restart and row-seven quantities passed"
"""

DISPLAY_CHECK = """
export XDG_RUNTIME_DIR="$(mktemp -d)"
export LIBGL_ALWAYS_SOFTWARE=1
echo "Testing Qt on X11"
xvfb-run -a -s "-screen 0 1600x1000x24 -nolisten tcp" timeout 90 sh -ec {restart}
xvfb-run -a -s "-screen 0 1600x1000x24 -nolisten tcp" env QT_QPA_PLATFORM=xcb ./ptouch --verify-offline
echo "Testing Qt on Wayland"
export WAYLAND_DISPLAY=ptouch-test
weston --no-config --backend=headless --width=1600 --height=1000 --idle-time=0 \\
    --socket="$WAYLAND_DISPLAY" --log=/tmp/weston.log &
compositor=$!
trap 'kill "$compositor" 2>/dev/null || true' EXIT
for attempt in $(seq 1 100); do
    test -S "$XDG_RUNTIME_DIR/$WAYLAND_DISPLAY" && break
    kill -0 "$compositor" 2>/dev/null || { cat /tmp/weston.log; exit 1; }
    sleep 0.1
done
test -S "$XDG_RUNTIME_DIR/$WAYLAND_DISPLAY" || { cat /tmp/weston.log; exit 1; }
QT_QPA_PLATFORM=wayland ./ptouch --verify-offline
echo "X11 and Wayland editor checks passed"
""".replace("{restart}", shlex.quote(RESTART_CHECK))


def check(base, archive, *, displays=False):
    packaged = archive.suffix in (".rpm", ".deb")
    with archive.open("rb") as stream:
        checksum = hashlib.file_digest(stream, "sha256").hexdigest()
    expected = archive.with_name(archive.name + ".sha256").read_text(encoding="utf-8").split()[0]
    if checksum != expected:
        raise ValueError("Package checksum mismatch.")
    tag = "localhost/ptouch-check-" + uuid4().hex
    with TemporaryDirectory(prefix="ptouch-deps-") as root:
        path = Path(root) / "Containerfile"
        install = IMAGES[base] + (" util-linux" if packaged else "")
        if displays:
            install += " xvfb xauth weston libgl1-mesa-dri libegl-mesa0 libwayland-cursor0"
            install += " openbox xdotool jq"
        path.write_text(
            f"FROM docker.io/library/{base}\nRUN {install} > /dev/null\n", encoding="utf-8"
        )
        subprocess.run(
            ["podman", "build", "--pull=never", "--layers=false", "--rm", "--tag", tag, root],
            check=True,
            timeout=600,
        )
    try:
        with archive.open("rb") as source:
            subprocess.run(
                [
                    "podman",
                    "run",
                    "--rm",
                    "--pull=never",
                    "--network=none",
                    "--shm-size=512m",
                    "--user=0:0" if packaged else "--user=1001:1001",
                    "--workdir=/tmp",
                    "--env=HOME=/tmp",
                    "-i",
                    tag,
                    "sh",
                    "-ec",
                    installed_check(archive.suffix == ".rpm")
                    if packaged
                    else PLATFORM
                    + "tar xzf -\ncd ptouch-labels\n"
                    + (DISPLAY_CHECK if displays else CHECK),
                ],
                stdin=source,
                check=True,
                timeout=450 if displays else 180,
            )
    finally:
        # Remove only the uniquely named image created by this invocation.
        subprocess.run(["podman", "image", "rm", tag], check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", choices=IMAGES)
    parser.add_argument(
        "--rpm", action="store_true", help="Install, check and remove the RPM in disposable Fedora"
    )
    parser.add_argument(
        "--deb", action="store_true", help="Check native installation in Debian or Ubuntu"
    )
    parser.add_argument(
        "--displays", action="store_true", help="Check X11 and Wayland on Ubuntu 24.04"
    )
    args = parser.parse_args()
    if args.displays and (args.rpm or args.deb or args.base != "ubuntu:24.04"):
        parser.error("--displays requires an Ubuntu 24.04 tar bundle check")
    if args.deb and IMAGES[args.base] != APT:
        parser.error("--deb requires Debian or Ubuntu")
    if args.rpm and args.base != "fedora:45":
        parser.error("--rpm requires fedora:45")
    dist = Path(__file__).resolve().parents[1] / "dist"
    if args.rpm:
        packages = list(dist.glob(f"ptouch-labels-*.{platform.machine()}.rpm"))
        if len(packages) != 1:
            parser.error("Build exactly one Fedora RPM in dist first.")
        archive = packages[0]
    elif args.deb:
        packages = list(dist.glob("ptouch-labels_*.deb"))
        if len(packages) != 1:
            parser.error("Build exactly one Debian package in dist first.")
        archive = packages[0]
    else:
        archive = dist / f"ptouch-labels-linux-{platform.machine()}.tar.gz"
    if not archive.exists():
        parser.error("Create a Linux archive with scripts/build_desktop.py first.")
    check(args.base, archive, displays=args.displays)
