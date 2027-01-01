"""settings.ini: channels next/previous may visit, the overlay's colours and program options."""

import configparser
import os
import re
import sys
from pathlib import Path

if getattr(sys, "frozen", False):  # the installed app: its own folder is replaced on upgrade
    CONFIG = Path(os.environ.get("APPDATA", Path.home())) / "DCS-Discord" / "settings.ini"
else:  # from source: a file in the current folder wins over the project's
    CONFIG = Path.cwd() / "settings.ini"
    if not CONFIG.is_file():
        CONFIG = Path(__file__).resolve().parent.parent / "settings.ini"
KEYS = ("allow_channels", "skip_channels")
COLORS_SECTION = "colors"  # every other section is a server
DEFAULT_COLORS = {
    "current_channel_color": "879be1",
    "speaker_color": "ffffff",
    "prev_next_channel_color": "e0e0e0",
    "channel_list_color": "e0e0e0",
}
COLOR = re.compile(r"#?([0-9a-fA-F]{6})(\s+[#;].*)?")  # RRGGBB, optional comment
COMMENT = re.compile(r"(^|\s+)[#;].*")  # "# ..." or "; ..." after an entry
# Options for the whole program. They may stand anywhere in the file, but not indented, and are
# taken out before the rest is read, so they need no [section].
OPTIONS = re.compile(r"^(debug_discord_events|settings_editor)[ \t]*=(.*)$", re.MULTILINE | re.IGNORECASE)
DEFAULT_EDITOR = "notepad.exe %f"
_options = (None, {})  # (when the file was changed, the options read then)


class FilterError(Exception):
    """settings.ini exists but cannot be used."""


def read(path):
    """The parsed file, or None if there is none."""
    if not path.exists():
        return None
    # Comments after entries are removed by us, not by configparser, which would also cut
    # server names containing "#". A server may be called DEFAULT, so that name is not special.
    parser = configparser.ConfigParser(delimiters=("=",), interpolation=None, default_section="\0")
    try:
        parser.read_string(OPTIONS.sub("", path.read_text(encoding="utf-8-sig")), source=path.name)
    except (OSError, UnicodeError, configparser.Error) as error:
        raise FilterError(f"cannot read {path.name}: {error}")
    return parser


def option(name, path=None):
    """The value of a program-wide option, or "" if settings.ini does not set it."""
    global _options
    path = path or CONFIG
    try:
        stamp = (path, path.stat().st_mtime_ns)
        if stamp != _options[0]:
            found = OPTIONS.findall(path.read_text(encoding="utf-8-sig"))
            _options = (stamp, {key.lower(): COMMENT.sub("", value).strip() for key, value in found})
    except (OSError, UnicodeError):
        return ""
    return _options[1].get(name, "")


def debug_events():
    """True if Discord's messages are to be logged. Off unless settings.ini says so."""
    return option("debug_discord_events").lower() in ("1", "yes", "true", "on")


def load(path=None):
    """Return {server name in lower case: rules}. No file means no filtering."""
    path = path or CONFIG
    parser = read(path)
    servers = {}
    for server in parser.sections() if parser else []:
        if server.casefold() == COLORS_SECTION:
            continue
        rules = parser[server]
        if set(rules) - set(KEYS):
            raise FilterError(f"{path.name}: [{server}] may only contain {' and '.join(KEYS)}")
        servers[server.casefold()] = {key: entries(rules.get(key, "")) for key in KEYS}
    return servers


def load_colors(path=None):
    """Return (colours as RRGGBB by name, list of problems). Anything unusable keeps its default."""
    path = path or CONFIG
    colors, problems = dict(DEFAULT_COLORS), []
    try:
        parser = read(path)
    except FilterError as error:
        return colors, [str(error)]
    for section in parser.sections() if parser else []:
        if section.casefold() != COLORS_SECTION:
            continue
        for key, value in parser[section].items():
            match = COLOR.fullmatch(value.strip())
            if key not in colors:
                problems.append(f"{path.name}: unknown colour '{key}'")
            elif not match:
                problems.append(f"{path.name}: {key} must look like #RRGGBB")
            else:
                colors[key] = match.group(1).lower()
    return colors, problems


def entries(value):
    """One entry per line, without comments."""
    lines = (COMMENT.sub("", line).strip() for line in value.splitlines())
    return [line for line in lines if line]


def matches(name, pattern):
    """True if the pattern is the channel's name, or a regular expression covering all of it."""
    if name.casefold() == pattern.casefold():
        return True  # so that names such as "Training (quiet)" need no escaping
    try:
        return re.fullmatch(pattern, name, re.IGNORECASE) is not None
    except re.error:
        return False


def allowed(servers, server, name):
    """allow_channels is applied first (if given), then skip_channels."""
    rules = servers.get((server or "").casefold())
    if not rules:
        return True
    allow = rules["allow_channels"]
    if allow and not any(matches(name, p) for p in allow):
        return False
    return not any(matches(name, p) for p in rules["skip_channels"])
