# FriBidi for Windows x64

Pillow's [text layout support](https://pillow.readthedocs.io/en/stable/installation/building-from-source.html) needs a separate FriBidi library on Windows. Without it Pillow can fall back to basic layout, moving text and adjacent objects by one or more printer dots. P-touch Labels loads this shared library from the package directory before initializing Pillow. It does not change the system DLL search path.

The library is FriBidi 1.0.18, distributed under [LGPL 2.1 or later](COPYING). The DLL is the unmodified `ucrt64/bin/libfribidi-0.dll` from the [MSYS2 UCRT64 build](https://packages.msys2.org/packages/mingw-w64-ucrt-x86_64-fribidi), renamed `fribidi.dll` for Pillow. The license is from `ucrt64/share/licenses/fribidi/COPYING` in the same archive.

- [Binary archive](https://mirror.msys2.org/mingw/ucrt64/mingw-w64-ucrt-x86_64-fribidi-1.0.18-1-any.pkg.tar.zst) with SHA-256 `4837d3626349c617aaa2db3d116f9b7ea208b11644f507a6a83eab36bb3ac920`
- Installed library SHA-256 `4c775e98b38991c93affaf71f088306b37fd2c0d94ff8a90c4906db4669746c9`
- [Corresponding source and build recipe](https://mirror.msys2.org/mingw/sources/mingw-w64-fribidi-1.0.18-1.src.tar.zst) and [upstream source](https://github.com/fribidi/fribidi/releases/tag/v1.0.18)

The library remains replaceable with an ABI-compatible build. With the app closed, replace the DLL in this folder. Run `ptouch.exe --verify-engine` on a bundled desktop to check the resulting print geometry. Linux and macOS desktop builds include separate FriBidi shared libraries for their Pillow wheels.
