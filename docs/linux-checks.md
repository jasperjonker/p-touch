# Linux offline qualification

The x86-64 tar archive was exercised on 30 December 2026. The application uses the Qt WebEngine and Python runtime and the dynamically loaded FriBidi text layout library from its own bundle. Desktop libraries such as NSS, ALSA, glibc, OpenGL and X11 come from the target distribution. This avoids linking required desktop components to a newer build host's glibc.

| Disposable root filesystem | Offline commands, proof and simulated Qt editor |
| --- | --- |
| Fedora 45 | Passed |
| Ubuntu 24.04 LTS | Passed |
| Ubuntu 26.04 LTS | Passed |
| Debian 13 | Passed |
| Arch Linux rolling base | Passed |

[The check script](../scripts/check_linux.py) builds disposable images from already available local base images using rootless Podman. Package managers need access to their repositories during dependency setup. The application then runs as UID 1001 with no printer access, no host mounts and no network. The test uses the offscreen Qt platform plugin with the Chromium sandbox enabled. Missing session bus and graphics service messages are expected in these containers.

Each offscreen run exercises the normal CLI startup and shutdown path with a temporary library, exclusive locking, both command names, a 9 mm PNG, a six-label HTML proof, the native-to-editor bridge, simulated USB and network status, projects, imports, queue recovery, drafts and all preset widths. An additional Ubuntu 24.04 run passed under X11 with Xvfb and Wayland with Weston using software rendering. These checks do not cover the host desktop shell, GPU acceleration, physical hardware access or installed upgrades. The [release checklist](qualification.md) tracks those separately.

## Compatibility with the previous editor

The plain text, two-line and drawer-label reference cases produced the same default full-cut raster bytes as the earlier Linux application at revision `b5aa07e`. The comparison covered seven tape widths at 360 × 360 and 360 × 720 dpi. Changed smart-fit cases are checked separately. The original Linux desktop remains usable from its own checkout and keeps its own library file.

## Native package tests

The Linux bundle was installed, checked and removed inside disconnected containers. Fedora 45 used DNF for the unsigned local RPM. Debian 13, Ubuntu 24.04 and Ubuntu 26.04 used dpkg for the local Debian package. Each ran both commands, PNG and proof generation and the editor suite as a non-root user. The checks also verified the desktop entry, icon, installed files and removal of both aliases. These tests left the host package database untouched.

On the Fedora development host, the Python wheel was installed in a clean virtual environment and the Linux packages were independently extracted and run outside the checkout. For reproducible commands see [Contributing](../CONTRIBUTING.md).
