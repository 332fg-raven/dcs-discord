"""Where the bridge's messages go: the console if there is one, and a buffer the tray app shows."""

import sys
import threading
from collections import deque
from datetime import datetime

lines = deque(maxlen=500)  # (number, text), for the log window
log_file = None  # set by the tray app
_count = 0
_lock = threading.Lock()


def timestamp():
    """Local date and time with the offset from UTC: 2026-01-31 18:05:09.123+01:00"""
    return datetime.now().astimezone().isoformat(sep=" ", timespec="milliseconds")


def show(line, keep=True):
    """Report a line. Lines with keep=False (who is speaking) are never written to disk."""
    global _count
    with _lock:
        _count += 1
        text = f"{timestamp()}  {line}"
        lines.append((_count, text))
        if log_file and keep:
            try:
                with open(log_file, "a", encoding="utf-8") as handle:
                    handle.write(text + "\n")
            except OSError:
                pass
    if sys.stdout:  # None in the windowed app
        # the console may not be able to display every character of a name
        print(text.encode(sys.stdout.encoding, "replace").decode(sys.stdout.encoding), flush=True)
