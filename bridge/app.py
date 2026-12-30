"""The DCS-Discord tray app: runs the bridge. It starts in the tray; a log window opens from there."""

import argparse
import ctypes
import hashlib
import json
import os
import queue
import shutil
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter.scrolledtext import ScrolledText

import channel_filter
import dcs_discord
import dcs_module
import log
import tray
from version import version

# SHA-256 of default settings.ini files shipped earlier with settings switched on
OLD_DEFAULTS = {"fee3b99c9596e3c7826010d912ff5921f874b2b1c492b66660dab94a4a0335b1",
                "b2e4aec65f21f186f33840bc96d89ac77d8b63295d8908d806e63f7c2e515521",
                "9d978f939b800d2ec243d532f7fb56b355457f9bb3e807107bc9410f695ef999"}
MUTEX = "DCS-Discord-Bridge"  # also named in the installer, so it can ask to close the app
# how the taskbar knows the app, also set on the Start menu shortcut by the installer
APP_ID = "DCS-Discord.Bridge"
DATA_DIR = dcs_discord.TOKEN_FILE.parent
FOLDERS = DATA_DIR / "dcs_folders.json"  # where the module was installed, for uninstalling
BUNDLE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
ICON = BUNDLE / "icon.ico" if getattr(sys, "frozen", False) else BUNDLE / "bridge" / "icon.ico"


def installed_folders():
    try:
        return json.loads(FOLDERS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def manage_module(install, targets):
    """Used by the installer. Returns a process exit code."""
    known = installed_folders()
    failed = False
    for target in targets or (known if not install else []):
        try:
            if install:
                dcs_module.install(Path(target))
                if getattr(sys, "frozen", False):  # lets the DCS module start this app
                    (Path(target) / dcs_module.MOD / "app_path.lua").write_text(
                        f"return [[{sys.executable}]]\n", encoding="utf-8")
                if target not in known:
                    known.append(target)
            else:
                dcs_module.uninstall(Path(target))
        except OSError as error:
            log.show(f"Could not {'install into' if install else 'remove from'} {target}: {error}")
            failed = True
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if install and getattr(sys, "frozen", False):
        ensure_settings()
    FOLDERS.write_text(json.dumps(known if install else []), encoding="utf-8")
    return 1 if failed else 0


def ensure_settings():
    """Put the default settings.ini (all commented out) in place.

    An existing file is left alone, unless it is an old default that was never edited.
    """
    if channel_filter.CONFIG.exists():
        text = channel_filter.CONFIG.read_text(encoding="utf-8-sig", errors="replace")
        untouched = hashlib.sha256(text.encode()).hexdigest() in OLD_DEFAULTS
    if not channel_filter.CONFIG.exists() or untouched:
        channel_filter.CONFIG.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(BUNDLE / "settings.example.ini", channel_filter.CONFIG)


def editor_command(pattern, path):
    """The command line for a settings_editor pattern: %f is the file, and is added if missing."""
    parts = pattern.replace('"%f"', "%f").split("%f")
    if len(parts) == 1:
        parts = [pattern + " ", ""]
    command = f'"{path}"'.join(os.path.expandvars(part) for part in parts)
    if not command.startswith('"'):
        program, space, rest = command.partition(" ")
        found = shutil.which(program)  # also finds .cmd files, such as VS Code's "code"
        if found:
            command = f'"{found}"{space}{rest}'
    return command


def run_editor(pattern):
    command = editor_command(pattern, channel_filter.CONFIG)
    program = command.split('"')[1] if command.startswith('"') else command
    # a script would otherwise flash a console window
    hidden = subprocess.CREATE_NO_WINDOW if program.lower().endswith((".cmd", ".bat")) else 0
    subprocess.Popen(command, creationflags=hidden)


def open_settings():
    """Open settings.ini with the settings_editor command, or in Notepad if that doesn't work."""
    ensure_settings()
    pattern = channel_filter.option("settings_editor") or channel_filter.DEFAULT_EDITOR
    try:
        run_editor(pattern)
    except OSError as error:
        log.show(f"Could not start '{pattern}': {error}. Using Notepad.")
        run_editor(channel_filter.DEFAULT_EDITOR)


class App:
    def __init__(self, show_window):
        self.status = "Starting"
        self.requests = queue.Queue()  # from the tray thread to the window's thread
        self.retry = threading.Event()
        self.shown = 0

        # before any window exists, so the taskbar files it under this id
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        self.root = tk.Tk()
        self.root.title(f"DCS-Discord {version()}".strip())
        self.root.geometry("900x420")
        self.root.iconbitmap(default=str(ICON))
        self.text = ScrolledText(self.root, state="disabled", wrap="word", font=("Consolas", 10))
        self.text.pack(fill="both", expand=True)
        self.retry_button = tk.Button(self.root, text="Retry login", command=self.retry_login)
        # closing or minimizing only hides the window; Exit in the tray menu quits
        self.root.protocol("WM_DELETE_WINDOW", self.root.withdraw)
        self.root.bind("<Unmap>", self.on_unmap)
        if not show_window:
            self.root.withdraw()

        self.tray = tray.TrayIcon(ICON, self.menu, on_click=lambda: self.requests.put("toggle"),
                                  on_show=lambda: self.requests.put("show"))

    def menu(self):
        return [("Settings", open_settings), ("Exit", lambda: self.requests.put("exit"))]

    def retry_login(self):
        self.retry_button.pack_forget()
        self.retry.set()

    def on_unmap(self, event):
        if event.widget is self.root and self.root.state() == "iconic":
            self.root.withdraw()

    def set_status(self, status):
        self.status = status
        self.tray.set_tooltip(f"DCS-Discord: {status}")

    def bridge(self):
        try:
            log.show(f"DCS-Discord {version()}")
            link = dcs_discord.DcsLink()
            while True:
                dcs_discord.run_bridge(link, self.set_status)  # returns only if the login failed
                self.requests.put("login failed")
                self.retry.wait()
                self.retry.clear()
        except Exception as error:  # show it: there is no console to see a traceback in
            log.show(f"The bridge stopped: {error!r}")
            self.set_status("Stopped, see the window")
            self.requests.put("show")

    def poll(self):
        while not self.requests.empty():
            request = self.requests.get()
            if request == "exit":
                self.root.quit()
                return
            if request == "toggle" and self.root.state() == "normal":
                self.root.withdraw()
            else:
                if request == "login failed":
                    self.retry_button.pack(before=self.text, anchor="w", padx=4, pady=4)
                self.root.deiconify()
                self.root.lift()
                self.root.focus_force()

        new = [(number, line) for number, line in list(log.lines) if number > self.shown]
        if new:
            self.shown = new[-1][0]
            at_end = self.text.yview()[1] >= 0.999
            self.text.configure(state="normal")
            self.text.insert("end", "".join(line + "\n" for _, line in new))
            self.text.delete("1.0", "end-501l")
            self.text.configure(state="disabled")
            if at_end:
                self.text.see("end")
        self.root.after(200, self.poll)

    def run(self):
        self.tray.start()
        if not self.tray.added:
            self.root.deiconify()  # never run invisibly
        threading.Thread(target=self.bridge, daemon=True).start()
        self.poll()
        self.root.mainloop()
        self.tray.stop()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("link", nargs="?", help=argparse.SUPPRESS)  # the dcs-discord: link, unused
    parser.add_argument("--autostart", action="store_true", help="started by DCS: stay in the tray")
    parser.add_argument("--show", action="store_true", help="open the window at start")
    parser.add_argument("--install-dcs", nargs="+", metavar="FOLDER", help="install the DCS module and exit")
    parser.add_argument("--uninstall-dcs", nargs="*", metavar="FOLDER", help="remove the DCS module and exit")
    args = parser.parse_args()

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if args.install_dcs:
        return manage_module(True, args.install_dcs)
    if args.uninstall_dcs is not None:
        return manage_module(False, args.uninstall_dcs)

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    mutex = kernel32.CreateMutexW(None, False, MUTEX)  # held until the process ends
    if not mutex or ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        if not args.autostart:  # never pop a window up over the game
            tray.show_running_copy()
        return 0

    log.log_file = DATA_DIR / "bridge.log"
    log.log_file.unlink(missing_ok=True)
    if getattr(sys, "frozen", False):
        ensure_settings()
    App(args.show).run()  # in the tray unless --show; Discord asks for approval by itself
    return 0


if __name__ == "__main__":
    sys.exit(main())
