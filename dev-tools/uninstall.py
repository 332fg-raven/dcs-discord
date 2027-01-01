"""Remove only the DCS module, to see how DCS runs without it. The app and your settings stay.

Removes it from every DCS folder under Saved Games that has it, or from the one given with --dcs.
To put it back: py install.py, or run setup again.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bridge"))
import dcs_module


def installed(folder):
    return (folder / dcs_module.MOD).exists() or (folder / dcs_module.HOOK).exists()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dcs", type=Path, help="remove from this DCS Saved Games folder only")
    args = parser.parse_args()

    folders = [args.dcs] if args.dcs else dcs_module.find_profiles()
    targets = [folder for folder in folders if installed(folder)]
    if not targets:
        print(f"The module is not installed in {args.dcs or 'any DCS folder under Saved Games'}.")
        return 0

    failed = False
    for target in targets:
        try:
            dcs_module.uninstall(target)
        except OSError as error:
            print(f"Could not remove from {target}: {error}")
        if installed(target):  # uninstall skips files it cannot delete
            print(f"Not fully removed from {target}. Close DCS and run this again.")
            failed = True
        else:
            print(f"Removed from {target}")
    print("Restart DCS if it is running.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
