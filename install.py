"""Copy the DCS module into your DCS Saved Games folder, or remove it with --uninstall."""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "bridge"))
import dcs_module


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dcs", type=Path, help="DCS Saved Games folder (default: the most recently used)")
    parser.add_argument("--uninstall", action="store_true")
    args = parser.parse_args()

    target = args.dcs
    if target is None:
        profiles = dcs_module.find_profiles()
        if not profiles:
            print("No DCS folder found under Saved Games. Pass one with --dcs.")
            return 1
        target = profiles[0]
        if len(profiles) > 1:
            print("Other DCS folders (use --dcs to pick one):", ", ".join(p.name for p in profiles[1:]))
    if not target.is_dir():
        print(f"{target} is not a folder.")
        return 1

    if args.uninstall:
        dcs_module.uninstall(target)
        print(f"Removed from {target}")
        return 0

    dcs_module.install(target)
    backup = dcs_module.reset_bindings(target)
    if backup:
        print(f"The DCS-Discord keys have changed. Your saved bindings were moved to {backup}.\n"
              "Bind your keys again under Options > Controls > DCS-Discord.")
    print(f"Installed into {target}\nRestart DCS to load it.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
