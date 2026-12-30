# FriBidi for Apple Silicon

Pillow's [macOS wheels](https://pillow.readthedocs.io/en/stable/installation/basic-installation.html#macos) require a separate FriBidi library for RAQM text shaping. The [Pillow loader](https://github.com/python-pillow/Pillow/blob/13.0.0/src/thirdparty/fribidi-shim/fribidi.c) opens `libfribidi.dylib` at runtime. A list of direct dependencies alone will miss it.

The shared library is the unmodified `lib/libfribidi.0.dylib` from the [Homebrew macOS 26 arm64 build of FriBidi 1.0.18](https://formulae.brew.sh/formula/fribidi), named `libfribidi.dylib` for Pillow. The [LGPL 2.1 or later license](COPYING) is from the same distribution. This directory includes no command-line programs from the bottle.

- [Binary archive](https://ghcr.io/v2/homebrew/core/fribidi/blobs/sha256:ae519b32a32cdee65b95c9f89bbe6d0ad995de5d4e0431f7486e055ffec9ad66) with published SHA-256 `ae519b32a32cdee65b95c9f89bbe6d0ad995de5d4e0431f7486e055ffec9ad66`
- Library SHA-256 before native app packaging `c2f948cf7b52b9898b1523a9e597f4a8dcaf8c63580c6cf865f9fdc5dc2152ad`
- [Corresponding source](https://github.com/fribidi/fribidi/releases/download/v1.0.18/fribidi-1.0.18.tar.xz) with SHA-256 `1de5e8073d035388b71d0b2d452b1da1f8caeea8a7702997b401fe1b6250727f` and the [Homebrew recipe](https://github.com/Homebrew/homebrew-core/blob/4eb7a05671483d9bb3b4cf021b695be151089637/Formula/f/fribidi.rb).

The portable preview uses a library search path scoped to the launched process. A native build collects the shared library in `Contents/Frameworks` and PyInstaller normalizes its load commands and applies ad hoc signing. The build checks the Pillow extension's runtime search path and runs the rendering tests without source-library path overrides. Follow normal signing requirements for distribution.

To use a compatible replacement in a local native build, place the rebuilt library under the same name in this source directory, rebuild and sign the bundle, and compare the output with `ptouch --verify-engine`. Native Mac qualification remains pending.
