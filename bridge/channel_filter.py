"""settings.ini: channels and servers to offer, the overlay's colors and program options."""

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
# The two color sets in settings.ini, and the choice of servers for the channel list. Every other
# section is a server.
COLOR_SECTIONS = {"primary": "colors", "secondary": "colors_secondary"}
SERVER_LIST = "server_list"
SERVER_KEYS = ("allow_servers", "skip_servers")
DEFAULT_COLORS = {  # the primary set: yellow
    "current_channel_color": "ffff80",
    "speaker_color": "ffff00",
    "channel_list_color": "bfbf00",
}
WHITE_COLORS = ("879be1", "ffffff", "e0e0e0")  # for white, which has no lighter shade
SECONDARY_COLOR = "00c000"  # the secondary set starts as a dim green, for night
DARK_COLORS = ("00008b", "000000", "202020")  # for black, which has no lighter or darker shade
# colored "< previous | next >", which is gone: ignored, and taken out of settings.ini
OLD_COLORS = ("prev_next_channel_color",)
SET_BY_DCS = "# set in DCS"  # marks the lines the app wrote, which it may replace
COLOR = re.compile(r"#?([0-9a-fA-F]{6})(\s+[#;].*)?")  # RRGGBB, optional comment
COMMENT = re.compile(r"(^|\s+)[#;].*")  # "# ..." or "; ..." after an entry
# Options for the whole program. They may stand anywhere in the file, but not indented, and are
# taken out before the rest is read, so they need no [section].
OPTIONS = re.compile(r"^(debug_discord_events|settings_editor|brightness_step|text_shadow|check_for_updates)[ \t]*=(.*)$", re.MULTILINE | re.IGNORECASE)
DEFAULT_EDITOR = "notepad.exe %f"
DEFAULT_BRIGHTNESS_STEP = 5  # percent; as in the GameGUI script
SECTION = re.compile(r"[ \t]*\[(.+)\]")
_options = (None, {})  # (when the file was changed, the options read then)


def color_set(main):
    """The three colors that go with the one picked in DCS, which is the speakers' color.

    White gives blue and white. Otherwise your channel is lighter and the others darker.
    """
    if main == "ffffff":
        return dict(zip(DEFAULT_COLORS, WHITE_COLORS))
    if main == "000000":
        return dict(zip(DEFAULT_COLORS, DARK_COLORS))
    parts = [int(main[i:i + 2], 16) for i in (0, 2, 4)]
    lighter = "".join(f"{(part + 256) // 2:02x}" for part in parts)
    darker = "".join(f"{int(part * 0.75 + 0.5):02x}" for part in parts)
    return dict(zip(DEFAULT_COLORS, (lighter, main, darker)))


def default_colors(which):
    return dict(DEFAULT_COLORS) if which == "primary" else color_set(SECONDARY_COLOR)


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


def brightness_step():
    """Percent one press of the brighter or dimmer key changes the text by, from 1 to 75."""
    value = option("brightness_step").rstrip("% ")
    return int(value) if re.fullmatch("[0-9]{1,2}", value) and 1 <= int(value) <= 75 else DEFAULT_BRIGHTNESS_STEP


def text_shadow(path=None):
    """True if the overlay's text has a shadow. On unless settings.ini says otherwise."""
    return option("text_shadow", path).lower() not in ("0", "no", "false", "off")


def load(path=None):
    """Return {server name in lower case: rules}. No file means no filtering."""
    path = path or CONFIG
    parser = read(path)
    servers = {}
    for server in parser.sections() if parser else []:
        if server.casefold() in (*COLOR_SECTIONS.values(), SERVER_LIST):
            continue
        rules = parser[server]
        if set(rules) - set(KEYS):
            raise FilterError(f"{path.name}: [{server}] may only contain {' and '.join(KEYS)}")
        servers[server.casefold()] = {key: entries(rules.get(key, "")) for key in KEYS}
    return servers


def load_server_rules(path=None):
    """Which servers the channel list offers. No file or no section means all of them."""
    path = path or CONFIG
    parser = read(path)
    found = {key: [] for key in SERVER_KEYS}
    for section in parser.sections() if parser else []:
        if section.casefold() != SERVER_LIST:
            continue
        if set(parser[section]) - set(SERVER_KEYS):
            raise FilterError(f"{path.name}: [{section}] may only contain {' and '.join(SERVER_KEYS)}")
        for key, value in parser[section].items():
            found[key] += entries(value)
    return found


def load_colors(path=None, which="primary"):
    """Return (colors as RRGGBB by name, list of problems). Anything unusable keeps its default."""
    path = path or CONFIG
    colors, problems = default_colors(which), []
    try:
        parser = read(path)
    except FilterError as error:
        return colors, [str(error)]
    for section in parser.sections() if parser else []:
        if section.casefold() != COLOR_SECTIONS[which]:
            continue
        for key, value in parser[section].items():
            match = COLOR.fullmatch(value.strip())
            if key in OLD_COLORS:
                continue
            if key not in colors:
                problems.append(f"{path.name}: unknown color '{key}'")
            elif not match:
                problems.append(f"{path.name}: {key} must look like #RRGGBB")
            else:
                colors[key] = match.group(1).lower()
    return colors, problems


def save_colors(which, colors, path=None):
    """Write a color set into settings.ini, leaving the rest of the file as it is.

    A color typed in by hand is kept as a comment, so that picking one in DCS doesn't lose it.
    """
    path = path or CONFIG
    read(path)  # raises for a broken file, which must not be rewritten
    if load_colors(path, which) == (colors, []):
        return

    section = COLOR_SECTIONS[which]
    text, encoding = read_text(path)
    lines, inside, start = [], False, None
    for line in text.splitlines():
        header = SECTION.match(line)
        if header:
            inside = header.group(1).casefold() == section
        key, equals, value = line.partition("=")
        if inside and equals and key.strip().lower() in colors:
            if value.rstrip().endswith(SET_BY_DCS):
                continue
            line = ";" + line
        lines.append(line)
        if header and inside:
            start = len(lines)
    if start is None:
        lines += ([""] if lines else []) + [f"[{section}]"]
        start = len(lines)
    lines[start:start] = [f"{key} = #{value}  {SET_BY_DCS}" for key, value in colors.items()]
    write_lines(path, lines, text, encoding)


def remove_old_colors(path=None):
    """Take colors that are no longer used out of the color sections of settings.ini."""
    path = path or CONFIG
    read(path)  # raises for a broken file, which must not be rewritten
    text, encoding = read_text(path)
    lines, kept, inside = text.splitlines(), [], False
    for line in lines:
        header = SECTION.match(line)
        if header:
            inside = header.group(1).casefold() in COLOR_SECTIONS.values()
        key, equals, _ = line.partition("=")
        if not (inside and equals and key.strip().lower() in OLD_COLORS):
            kept.append(line)
    if kept != lines:
        write_lines(path, kept, text, encoding)


def save_text_shadow(on, path=None):
    """Write the shadow setting picked in DCS into settings.ini."""
    path = path or CONFIG
    read(path)  # raises for a broken file, which must not be rewritten
    if text_shadow(path) != on:
        save_option("text_shadow", on, SET_BY_DCS, path)


def save_option(name, on, comment, path=None):
    """Set a program-wide option to 1 or 0 in settings.ini, leaving the rest as it is."""
    path = path or CONFIG
    read(path)  # raises for a broken file, which must not be rewritten
    text, encoding = read_text(path)
    lines, start = [], None
    for line in text.splitlines():
        found = OPTIONS.match(line)
        if found and found.group(1).lower() == name:
            start = len(lines) if start is None else start
        else:
            lines.append(line)
    lines.insert(start or 0, f"{name} = {int(on)}  {comment}")
    write_lines(path, lines, text, encoding)
    global _options
    _options = (None, {})  # read again, even if the file's time looks the same


def read_text(path):
    """The file's text, empty if there is none, and its encoding: with or without a BOM."""
    data = path.read_bytes() if path.exists() else b""
    encoding = "utf-8-sig" if data.startswith(b"\xef\xbb\xbf") else "utf-8"
    return data.decode(encoding), encoding


def write_lines(path, lines, old, encoding):
    """Replace the file, keeping the kind of line endings its old text had."""
    newline = "\n" if "\n" in old and "\r\n" not in old else "\r\n"

    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")  # so that a half-written file is never left
    temporary.write_bytes((newline.join(lines) + newline).encode(encoding))
    os.replace(temporary, path)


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
    return not rules or passes(name, rules["allow_channels"], rules["skip_channels"])


def server_allowed(rules, name):
    """The same for [server_list]: allow_servers first, then skip_servers."""
    return passes(name, rules["allow_servers"], rules["skip_servers"])


def passes(name, allow, skip):
    if allow and not any(matches(name, p) for p in allow):
        return False
    return not any(matches(name, p) for p in skip)
