"""The version shown in the log and the window title."""

import subprocess
import sys
from pathlib import Path

BUNDLE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))


def version():
    """Such as 0.9.4-1a2b3c4: the VERSION file and the git commit."""
    try:  # written by installer/build.ps1
        return (BUNDLE / "version.txt").read_text(encoding="utf-8").strip()
    except OSError:
        pass
    try:  # run from source
        number = (BUNDLE / "VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        return ""
    try:
        commit = subprocess.run(["git", "-C", str(BUNDLE), "rev-parse", "--short", "HEAD"],
                                capture_output=True, text=True, check=True,
                                creationflags=subprocess.CREATE_NO_WINDOW).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return number
    return f"{number}-{commit}"
