"""Copy the DCS module into a DCS Saved Games folder, or remove it."""

import shutil
import sys
from pathlib import Path

# The packaged app unpacks its data to sys._MEIPASS; from source it sits next to bridge/.
SOURCE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent)) / "dcs"
MOD = Path("Mods/Services/DCS-Discord")
HOOK = Path("Scripts/Hooks/DCS-Discord-hook.lua")


def find_profiles():
    """DCS Saved Games folders, most recently played first."""
    def played(folder):
        log = folder / "Logs/dcs.log"
        return log.stat().st_mtime if log.is_file() else 0

    folders = [folder for folder in (Path.home() / "Saved Games").glob("DCS*")
               if (folder / "Config").is_dir() or (folder / "Logs/dcs.log").is_file()]
    return sorted(folders, key=played, reverse=True)


def install(target):
    shutil.copytree(SOURCE / MOD, target / MOD, dirs_exist_ok=True)
    number = (SOURCE.parent / "VERSION").read_text(encoding="utf-8").strip()
    # Loaded by entry.lua and the GameGUI script
    (target / MOD / "version.lua").write_text(f'dcs_discord_version = "{number}"\n', encoding="utf-8")
    (target / HOOK).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(SOURCE / HOOK, target / HOOK)


def uninstall(target):
    shutil.rmtree(target / MOD, ignore_errors=True)
    (target / HOOK).unlink(missing_ok=True)
