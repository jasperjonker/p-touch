#!/usr/bin/env python3
"""Compatibility launcher for existing desktop entries and shell scripts."""
import os
from pathlib import Path
import sys

if __name__ == "__main__":
    project = Path(__file__).resolve().parent
    uv = Path.home() / ".local/bin/uv"
    os.execvp(str(uv) if uv.is_file() else "uv",
              ["uv", "run", "--project", str(project), "ptouch", *sys.argv[1:]])
