"""Build the sdist and wheel, then exercise a clean installation away from the source."""

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


def check(folder: Path, editor: bool) -> None:
    env = os.environ.copy()
    for key in (
        "PYTHONPATH",
        "PYTHONHOME",
        "VIRTUAL_ENV",
        "PTOUCH_SERIAL",
        "PTOUCH_QUEUE",
        "PTOUCH_HOST",
    ):
        env.pop(key, None)
    env["XDG_CONFIG_HOME"] = str(folder / "config")
    env["XDG_DATA_HOME"] = str(folder / "data")

    def run(*args, cwd=folder):
        print("+", *args, flush=True)
        subprocess.run(args, cwd=cwd, env=env, check=True)

    # uv build first produces the source archive, then builds the wheel from it.
    run("uv", "build", "--out-dir", folder, cwd=ROOT)
    (wheel,) = folder.glob("*.whl")
    venv = folder / "installed"
    commands = venv / ("Scripts" if os.name == "nt" else "bin")
    python = commands / ("python.exe" if os.name == "nt" else "python")
    run("uv", "venv", "--python", sys.executable, venv)
    run("uv", "pip", "install", "--python", python, wheel)
    run("uv", "pip", "check", "--python", python)
    for command in ("ptouch", "p-touch"):
        run(commands / (command + (".exe" if os.name == "nt" else "")), "--version")
    # Exercise the same package contracts as the checkout tests, but in a
    # directory containing only the installed files and the copied test.
    shutil.copy(ROOT / "tests" / "test_package.py", folder)
    run(python, "-m", "unittest", "-v", "test_package.py")
    if editor:
        for name in ("check_loopback", "check_rendering"):
            shutil.copy(ROOT / "scripts" / f"{name}.py", folder)
        for name in ("build_trials.py", "trials.html", "check_window.py", "check_trials.py"):
            shutil.copy(ROOT / "scripts" / name, folder)
        for name in ("check_window.py", "check_trials.py"):
            run(python, folder / name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--editor", action="store_true", help="Also run the simulated Qt window")
    with TemporaryDirectory(prefix="ptouch-wheel-") as temp:
        check(Path(temp), parser.parse_args().editor)
