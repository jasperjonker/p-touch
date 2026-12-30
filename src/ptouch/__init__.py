"""Label design and printing for the Brother PT-P950NW."""

import sys

if sys.platform == "win32":
    # Pillow discovers FriBidi when its text engine is first imported. Loading
    # the packaged x64 DLL by absolute path avoids any change to the user's PATH.
    import ctypes
    from pathlib import Path

    _fribidi = ctypes.WinDLL(str(Path(__file__).with_name("windows-x64") / "fribidi.dll"))
