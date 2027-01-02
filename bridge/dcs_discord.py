"""Bridge: tells the DCS overlay who is speaking in your Discord voice channel,
and switches channels when you press the keys bound in DCS."""

import argparse
import ctypes
import json
import os
import re
import socket
import sys
import time
import urllib.error
import urllib.request
from ctypes import wintypes
from pathlib import Path

import channel_filter
from log import show
from version import version

ADDRESS = ("127.0.0.1", 7788)  # must match PORT in DCS-Discord-Colors.lua
HEARTBEAT = 0.5  # seconds
MAX_NAMES = 10
MAX_NAME_LENGTH = 32
MAX_CHANNEL_LENGTH = 26  # leaves room for the member count on one line
MAX_NEIGHBOR_LENGTH = 24  # two of these share a line
NOTICE_SECONDS = 5  # how long "joined" and "left" stay on screen
MAX_NOTICES = 5
VOICE_CHANNEL = 2  # Discord channel type
JOIN_TIMEOUT = 5  # seconds to wait for Discord to move you
STEPS = {"next": 1, "prev": -1}
MAX_LIST_ROWS = 15  # must match the GameGUI script; longer channel lists scroll
LIST_STEPS = {"listPrev": -1, "listNext": 1}
LIST_COMMANDS = ("list", "listJoin", *LIST_STEPS)
LIST_REFRESH = 1.0  # seconds between reading the people counts, while the list is shown

# Public client id of Discord's own StreamKit overlay, which needs no app registration.
CLIENT_ID = "207646673902501888"
TOKEN_URL = "https://streamkit.discord.com/overlay/token"
TOKEN_FILE = Path(os.environ.get("APPDATA", Path.home())) / "DCS-Discord" / "token.json"
# whose channels are listed while you are not in voice
LAST_SERVER_FILE = TOKEN_FILE.with_name("last_server.txt")

CHANNEL_EVENTS = (
    "VOICE_STATE_CREATE",
    "VOICE_STATE_UPDATE",
    "VOICE_STATE_DELETE",
    "SPEAKING_START",
    "SPEAKING_STOP",
)


class AuthError(Exception):
    pass


def fetch_token(code):
    request = urllib.request.Request(
        TOKEN_URL,
        data=json.dumps({"code": code}).encode(),
        headers={"Content-Type": "application/json", "User-Agent": "DCS-Discord/1.0"},
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            token = json.load(response).get("access_token")
    except urllib.error.HTTPError as error:
        raise AuthError(f"token request failed: HTTP {error.code}")
    if not token:
        raise AuthError("no access token in the reply")
    return token


def authenticate(ipc):
    """Log in with the saved token, or ask for permission in the Discord window."""
    from discord_rpc import DiscordError

    try:
        token = json.loads(TOKEN_FILE.read_text(encoding="utf-8"))["access_token"]
        return ipc.request("AUTHENTICATE", {"access_token": token})
    except (OSError, ValueError, KeyError, DiscordError):
        pass

    show("Approve the request in the Discord window...")
    try:
        code = ipc.request("AUTHORIZE", {"client_id": CLIENT_ID, "scopes": ["rpc"]}, timeout=120)["code"]
        token = fetch_token(code)
        reply = ipc.request("AUTHENTICATE", {"access_token": token})
    except DiscordError as error:
        raise AuthError(f"authorization refused ({error})")

    TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    TOKEN_FILE.write_text(json.dumps({"access_token": token}), encoding="utf-8")
    return reply


def load_last_server():
    """The id of the server you were last in voice on, or None."""
    try:
        return LAST_SERVER_FILE.read_text(encoding="utf-8").strip() or None
    except (OSError, UnicodeError):
        return None


def save_last_server(guild_id):
    try:
        LAST_SERVER_FILE.parent.mkdir(parents=True, exist_ok=True)
        LAST_SERVER_FILE.write_text(guild_id, encoding="utf-8")
    except OSError as error:
        show(f"Could not remember the server for the channel list: {error}")


class ChannelPicker:
    """The channel list in the overlay: a server's channels and the one selected."""

    def __init__(self, guild_id, entries, selected, locked=()):
        self.guild_id = guild_id
        self.entries = entries  # (channel id, name)
        self.selected = selected  # channel id
        self.locked = locked  # channel ids that have refused us
        self.counts = {}  # channel id -> people there, or None if Discord would not say
        self.refreshed = time.monotonic()

    def _index(self):
        ids = [channel_id for channel_id, _ in self.entries]
        return ids.index(self.selected) if self.selected in ids else 0

    def move(self, step):
        self.selected = self.entries[(self._index() + step) % len(self.entries)][0]

    def update(self, entries):
        """Take a new list, staying near the old selection if that channel is gone."""
        index = self._index()
        self.entries = entries
        if self.selected not in [channel_id for channel_id, _ in entries]:
            self.selected = entries[min(index, len(entries) - 1)][0]

    def _start(self):
        return max(0, min(self._index() - MAX_LIST_ROWS // 2, len(self.entries) - MAX_LIST_ROWS))

    def shown(self):
        """The entries that fit in the overlay, around the selection."""
        start = self._start()
        return self.entries[start:start + MAX_LIST_ROWS]

    def _row(self, channel_id, name, count):
        people = "" if count is None else f" ({count})"
        return name + people + (" (locked)" if channel_id in self.locked else "")

    def view(self, current, here=None):
        """The rows that fit, as sent to DCS. "selected" and "current" count from 1.

        "here" is the number of people in your channel, which is known without asking."""
        shown = self.shown()
        ids = [channel_id for channel_id, _ in shown]
        rows = [self._row(channel_id, name, here if channel_id == current else self.counts.get(channel_id))
                for channel_id, name in shown]
        return {"rows": rows, "selected": self._index() - self._start() + 1,
                "current": ids.index(current) + 1 if current in ids else None}

    def until_refresh(self):
        return max(0.0, self.refreshed + LIST_REFRESH - time.monotonic())


class VoiceChannel:
    """Member names of the current voice channel, and who among them is speaking."""

    def __init__(self, self_id=None, last_guild_id=None):
        self.self_id = self_id
        self.last_guild_id = last_guild_id  # the server you were last in voice on
        self.positions = {}  # channel id -> place in Discord's channel list
        self.locked = set()  # channel ids that have refused us
        self.servers = {}  # server id -> name
        self.announced = None  # server whose channels were last printed
        self.picker = None  # the channel list, while it is shown
        self.join(None)

    def join(self, channel_id, title=None, guild_id=None):
        self.channel_id = channel_id
        self.guild_id = guild_id
        self.neighbors = (None, None)  # names that "previous" and "next" would go to
        self.title = (title or "Voice call")[:MAX_CHANNEL_LENGTH] if channel_id else None
        self.names = {}
        self.speaking = []  # user ids, in the order they started
        self.recent = {}  # user id -> (expiry time, "name joined" or "name left")

    @property
    def list_guild_id(self):
        """The server whose channels are listed: yours, or the last one while you are not in voice."""
        return self.guild_id if self.channel_id else self.last_guild_id

    def upsert(self, entry):
        user = entry.get("user") or {}
        if user.get("id"):
            name = entry.get("nick") or user.get("global_name") or user.get("username") or "?"
            self.names[user["id"]] = name[:MAX_NAME_LENGTH]

    def add(self, entry):
        """Someone arrived, as opposed to being listed or updated."""
        user_id = (entry.get("user") or {}).get("id")
        is_new = user_id not in self.names
        self.upsert(entry)
        if is_new and user_id in self.names:
            self._notice(user_id, "joined")

    def remove(self, entry):
        user_id = (entry.get("user") or {}).get("id")
        self.set_speaking(user_id, False)
        if user_id in self.names:
            self._notice(user_id, "left")
            del self.names[user_id]

    def _notice(self, user_id, what):
        if user_id != self.self_id:
            self.recent.pop(user_id, None)  # keep the list in the order things happened
            self.recent[user_id] = (time.monotonic() + NOTICE_SECONDS, f"{self.names[user_id]} {what}")

    def notices(self):
        now = time.monotonic()
        self.recent = {user_id: item for user_id, item in self.recent.items() if item[0] > now}
        return [text for _, text in self.recent.values()][-MAX_NOTICES:]

    def set_speaking(self, user_id, speaking):
        if speaking and user_id not in self.speaking:
            self.speaking.append(user_id)
        elif not speaking and user_id in self.speaking:
            self.speaking.remove(user_id)

    def status(self):
        """What to send to DCS, in the order of DcsLink.send's arguments."""
        others = [self.names.get(user_id, "?") for user_id in self.speaking if user_id != self.self_id]
        own = self.names.get(self.self_id, "?") if self.self_id in self.speaking else None
        listing = self.picker.view(self.channel_id, len(self.names)) if self.picker else None
        return others[:MAX_NAMES], own, self.notices(), self.title, len(self.names), self.neighbors, listing


class Colors:
    """The two sets of overlay colors, read again whenever settings.ini changes."""

    def __init__(self):
        self.stamp = ()
        self.values = {}  # "primary" and "secondary" -> colors by name

    def current(self):
        try:
            stamp = channel_filter.CONFIG.stat().st_mtime_ns
        except OSError:
            stamp = None
        if stamp != self.stamp:
            self.stamp = stamp
            found = []
            for which in channel_filter.COLOR_SECTIONS:
                self.values[which], problems = channel_filter.load_colors(which=which)
                found += [problem for problem in problems if problem not in found]
            for problem in found:
                show(problem)
        return self.values

    def choose(self, message):
        """Save what was picked in DCS. What the message does not name is left as it is."""
        for which in channel_filter.COLOR_SECTIONS:
            main = message.get(which)
            if not isinstance(main, str) or not re.fullmatch("[0-9a-fA-F]{6}", main):
                continue
            try:
                channel_filter.save_colors(which, channel_filter.color_set(main.lower()))
            except (OSError, UnicodeError, channel_filter.FilterError) as error:
                show(f"Could not save the color picked in DCS: {error}")
        shadow = message.get("textShadow")
        if isinstance(shadow, bool):
            try:
                channel_filter.save_text_shadow(shadow)
            except (OSError, UnicodeError, channel_filter.FilterError) as error:
                show(f"Could not save the text shadow setting picked in DCS: {error}")
        self.stamp = ()  # read again, even if the file's time looks the same


FD_READ = 1


def readable_event(sock):
    """A Windows event that is signaled when the socket has something to read, so that it can be
    waited for together with Discord's pipe."""
    ws2 = ctypes.WinDLL("ws2_32")
    ws2.WSACreateEvent.restype = wintypes.HANDLE
    ws2.WSAEventSelect.argtypes = (ctypes.c_size_t, wintypes.HANDLE, ctypes.c_long)
    ws2.WSAResetEvent.argtypes = (wintypes.HANDLE,)
    event = ws2.WSACreateEvent()
    if not event or ws2.WSAEventSelect(sock.fileno(), event, FD_READ):
        raise OSError("cannot watch the DCS socket")
    return event, lambda: ws2.WSAResetEvent(event)


class DcsLink:
    def __init__(self):
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.socket.bind(("127.0.0.1", 0))  # DCS replies to this port
        self.socket.setblocking(False)
        self.readable, self._reset_readable = readable_event(self.socket)
        self.last_sent = 0.0
        self.colors = Colors()
        self.last_names = []
        self.last_notices = []

    def send(self, others, own=None, notices=(), channel=None, members=0, neighbors=(None, None),
             listing=None):
        notices = list(notices)
        previous, following = neighbors
        colors = self.colors.current()
        packet = json.dumps(
            {"speaking": others, "self": own, "notices": notices, "channel": channel, "members": members,
             "prev": previous, "next": following, "list": listing, "colors": colors["primary"],
             "secondaryColors": colors["secondary"], "brightnessStep": channel_filter.brightness_step(),
             "textShadow": channel_filter.text_shadow()},
            ensure_ascii=False,
        )
        self.socket.sendto(packet.encode("utf-8"), ADDRESS)
        self.last_sent = time.monotonic()
        names = others + ([f"{own} (you)"] if own else [])
        if names != self.last_names:
            show("Speaking: " + (", ".join(names) or "-"), keep=False)
            self.last_names = names
        for notice in notices:
            if notice not in self.last_notices:
                show(notice, keep=False)
        self.last_notices = notices

    def commands(self):
        """Commands DCS has sent since the last call. Color choices are applied here, as they
        don't need Discord and mustn't be dropped with old key presses."""
        self._reset_readable()  # before reading, so that nothing arriving now is missed
        found = []
        while True:
            try:
                data = self.socket.recv(1024)
            except BlockingIOError:
                return found
            except ConnectionResetError:
                continue  # Windows reports that nothing was listening when we last sent
            try:
                message = json.loads(data)
                command = message["command"]
            except (ValueError, KeyError, TypeError):
                continue
            if command == "colors":
                self.colors.choose(message)
            else:
                found.append(command)

    def heartbeat_due(self):
        return self.until_heartbeat() == 0

    def until_heartbeat(self):
        return max(0.0, self.last_sent + HEARTBEAT - time.monotonic())


def follow(ipc, channel):
    """Subscribe to the voice channel you are in now, dropping the previous one."""
    from discord_rpc import DiscordError

    selected = ipc.request("GET_SELECTED_VOICE_CHANNEL")
    selected_id = selected["id"] if selected else None

    if channel.channel_id and channel.channel_id != selected_id:
        for event in CHANNEL_EVENTS:
            try:
                ipc.request("UNSUBSCRIBE", {"channel_id": channel.channel_id}, evt=event)
            except DiscordError:
                pass  # the old channel may no longer exist

    subscribe = selected_id and selected_id != channel.channel_id
    channel.join(selected_id, (selected or {}).get("name"), (selected or {}).get("guild_id"))
    if channel.guild_id and channel.guild_id != channel.last_guild_id:
        channel.last_guild_id = channel.guild_id
        save_last_server(channel.guild_id)
    if subscribe:
        for event in CHANNEL_EVENTS:
            ipc.request("SUBSCRIBE", {"channel_id": selected_id}, evt=event)
    for entry in (selected or {}).get("voice_states") or []:
        channel.upsert(entry)


def list_channels(ipc, channel, guild_id):
    """(id, name) of a server's voice channels, in Discord's order."""
    from discord_rpc import DiscordError

    listed = ipc.request("GET_CHANNELS", {"guild_id": guild_id})["channels"]
    voice = {item["id"]: item.get("name") or "" for item in listed if item.get("type") == VOICE_CHANNEL}
    # The list comes unordered and without positions, so ask for each once and remember it.
    for channel_id in voice:
        if channel_id not in channel.positions:
            try:
                details = ipc.request("GET_CHANNEL", {"channel_id": channel_id})
                channel.positions[channel_id] = details.get("position", 0)
            except DiscordError:
                channel.positions[channel_id] = 0
    order = sorted(voice, key=lambda channel_id: (channel.positions[channel_id], int(channel_id)))
    return [(channel_id, voice[channel_id]) for channel_id in order]


def server_name(ipc, channel, guild_id):
    from discord_rpc import DiscordError

    if guild_id not in channel.servers:
        try:
            name = ipc.request("GET_GUILD", {"guild_id": guild_id}).get("name")
        except DiscordError:
            name = None
        if not name:
            return ""  # not remembered, so it is asked again
        channel.servers[guild_id] = name
    return channel.servers[guild_id]


def destinations(channel, listed, filters, server, step):
    """Ids and names that next (step 1) or previous (step -1) would try, in order."""
    ids = [channel_id for channel_id, _ in listed]
    if channel.channel_id not in ids:
        return []
    index = ids.index(channel.channel_id)
    around = [listed[(index + step * offset) % len(ids)] for offset in range(1, len(ids))]
    others = [(i, name) for i, name in around if channel_filter.allowed(filters, server, name)]
    # Channels that refused before come last, in case you have been given access since.
    return sorted(others, key=lambda item: item[0] in channel.locked)


def neighbor(channel, listed, filters, server, step):
    others = destinations(channel, listed, filters, server, step)
    return others[0][1][:MAX_NEIGHBOR_LENGTH] if others else None


def picker_entries(channel, listed, filters, server):
    """The rows of the channel list: what next/previous visit, and always where you are."""
    return [(channel_id, name[:MAX_CHANNEL_LENGTH])
            for channel_id, name in listed
            if channel_id == channel.channel_id or channel_filter.allowed(filters, server, name)]


def load_server(ipc, channel):
    """Read the channel list ahead of time, and say what next/previous will visit."""
    picker, channel.picker = channel.picker, None  # closed unless it can be brought up to date
    if not channel.channel_id:
        if picker and picker.guild_id == channel.last_guild_id:
            channel.picker = picker  # stays open after leaving; the next refresh brings it up to date
        return
    if not channel.guild_id:
        return
    listed = list_channels(ipc, channel, channel.guild_id)
    server = server_name(ipc, channel, channel.guild_id)
    first_visit = channel.guild_id != channel.announced
    channel.announced = channel.guild_id
    try:
        filters = channel_filter.load()
    except channel_filter.FilterError as error:
        if first_visit:
            show(str(error))
        return
    if filters and not server:
        return
    channel.neighbors = tuple(neighbor(channel, listed, filters, server, step) for step in (-1, 1))
    if picker and picker.guild_id == channel.guild_id:
        entries = picker_entries(channel, listed, filters, server)
        if entries:
            picker.update(entries)
            channel.picker = picker
    if first_visit:
        visited = [name for _, name in listed if channel_filter.allowed(filters, server, name)]
        show(f"Server '{server}': next/previous visit {len(visited)} of {len(listed)} voice channels.")
        if len(visited) < len(listed):
            show("  " + ", ".join(visited))


def try_join(ipc, channel_id):
    """Ask Discord to move us. True only if we really end up in that channel."""
    from discord_rpc import DiscordError

    try:
        # force: needed when already in voice; your key press is the consent
        ipc.request("SELECT_VOICE_CHANNEL", {"channel_id": channel_id, "force": True}, timeout=JOIN_TIMEOUT)
    except (DiscordError, ConnectionError):
        return False  # a broken pipe shows up again on the next request
    # A locked channel may be refused without an error, so look where we are.
    for _ in range(5):
        selected = ipc.request("GET_SELECTED_VOICE_CHANNEL")
        if selected and selected["id"] == channel_id:
            return True
        time.sleep(0.1)
    return False


def server_channels(ipc, channel, refusal, listing=False):
    """(channels, filters, server name) to choose from, or None after saying why there are none.

    With "listing" you need not be in voice: the server you were last on will do."""
    from discord_rpc import DiscordError

    if not channel.channel_id and not listing:
        show(f"{refusal}: you are not in a voice channel.")
        return None
    guild_id = channel.list_guild_id
    if not guild_id:
        if channel.channel_id:
            show(f"{refusal}: this is a direct call, not a server channel.")
        else:
            show(f"{refusal}: join a voice channel in Discord once, so that the server to list is known.")
        return None

    try:
        filters = channel_filter.load()  # read on every press, so edits apply at once
    except channel_filter.FilterError as error:
        # not switching at all is safer than visiting channels you meant to skip
        show(f"{refusal}: {error}")
        return None

    try:
        listed = list_channels(ipc, channel, guild_id)
    except DiscordError as error:  # such as a server you have since left
        show(f"{refusal}: could not read the server's channels ({error}). Join a voice channel in Discord.")
        return None
    if channel.channel_id and channel.channel_id not in [channel_id for channel_id, _ in listed]:
        show(f"{refusal}: your channel is not in the server's voice channel list.")
        return None

    server = server_name(ipc, channel, guild_id)
    if filters and not server:
        show(f"{refusal}: could not get the server's name to apply settings.ini.")
        return None
    return listed, filters, server


def list_entries(ipc, channel, refusal):
    """The rows for the channel list, or None after saying why there are none."""
    found = server_channels(ipc, channel, refusal, listing=True)
    if not found:
        return None
    entries = picker_entries(channel, *found)
    if not entries:
        show(f"{refusal}: settings.ini leaves no channel to list.")
    return entries or None


def switch_channel(ipc, channel, step, link):
    """Move to the next (step 1) or previous (step -1) voice channel that will let us in."""
    found = server_channels(ipc, channel, "Not switching")
    if not found:
        return
    listed, filters, server = found
    others = [channel_id for channel_id, _ in destinations(channel, listed, filters, server, step)]
    if not others:
        show("Not switching: settings.ini leaves no other channel to go to.")
        return
    for target in others:
        if try_join(ipc, target):
            channel.locked.discard(target)
            break
        channel.locked.add(target)
        link.send(*channel.status())  # keep the overlay alive during a long search
    else:
        show("Not switching: no other channel would let you in.")
    follow(ipc, channel)
    load_server(ipc, channel)  # neighbors of where we are now


def member_counts(ipc, channel_ids):
    """People in each channel. Discord has no call that tells this for several at once."""
    from discord_rpc import DiscordError

    counts = {}
    for channel_id in channel_ids:
        try:
            details = ipc.request("GET_CHANNEL", {"channel_id": channel_id})
            counts[channel_id] = len(details.get("voice_states") or [])
        except DiscordError:
            counts[channel_id] = None
    return counts


def count_shown(ipc, channel, only_new=False):
    """Read the counts of the rows on screen, or only of those that have just scrolled into view."""
    picker = channel.picker
    wanted = [channel_id for channel_id, _ in picker.shown()
              if channel_id != channel.channel_id and not (only_new and channel_id in picker.counts)]
    picker.counts.update(member_counts(ipc, wanted))


def refresh_list(ipc, channel):
    """Bring the open channel list and its counts up to date, if it is time. True if it was."""
    if not channel.picker or channel.picker.until_refresh():
        return False
    entries = list_entries(ipc, channel, "Channel list closed")
    if entries:
        channel.picker.update(entries)
        count_shown(ipc, channel)
        channel.picker.refreshed = time.monotonic()
    else:
        channel.picker = None
    return True


def list_command(ipc, channel, command):
    """Show or hide the channel list, move in it, or join the selected channel."""
    if command == "list":
        if channel.picker:
            channel.picker = None
            return
        entries = list_entries(ipc, channel, "No channel list")
        if entries:
            selected = channel.channel_id or entries[0][0]
            channel.picker = ChannelPicker(channel.list_guild_id, entries, selected, channel.locked)
            count_shown(ipc, channel)
    elif not channel.picker:
        return  # these keys do nothing while the list is hidden
    elif command in LIST_STEPS:
        channel.picker.move(LIST_STEPS[command])
        count_shown(ipc, channel, only_new=True)
    elif command == "listJoin":
        join_selected(ipc, channel)


def join_selected(ipc, channel):
    target = channel.picker.selected
    # read again, so that a changed settings.ini or a deleted channel is noticed
    entries = list_entries(ipc, channel, "Not switching")
    if not entries:
        channel.picker = None
        return
    if target not in [channel_id for channel_id, _ in entries]:
        channel.picker.update(entries)
        show("Not switching: that channel is no longer in the list.")
        return
    if target == channel.channel_id:
        channel.picker = None
        return

    if try_join(ipc, target):
        channel.locked.discard(target)
        channel.picker = None
    else:
        channel.locked.add(target)
        show("Not switching: that channel would not let you in.")
    follow(ipc, channel)
    load_server(ipc, channel)  # also marks a refused channel in the list


def run_session(ipc, link, on_status=lambda text: None):
    ipc.connect()
    user = authenticate(ipc).get("user", {})
    show(f"Connected to Discord as {user.get('username', '?')}")
    on_status(f"Connected as {user.get('username', '?')}")

    channel = VoiceChannel(user.get("id"), load_last_server())
    ipc.request("SUBSCRIBE", evt="VOICE_CHANNEL_SELECT")
    follow(ipc, channel)
    load_server(ipc, channel)
    link.commands()  # drop key presses made while we were not connected

    while True:
        for command in link.commands():
            if command in STEPS:
                switch_channel(ipc, channel, STEPS[command], link)
                link.send(*channel.status())
            elif command in LIST_COMMANDS:
                list_command(ipc, channel, command)
                link.send(*channel.status())
        message = ipc.poll()
        if message is None:
            if refresh_list(ipc, channel):
                link.send(*channel.status())
                continue
            if link.heartbeat_due():
                link.send(*channel.status())
            # sleep until Discord or DCS has something for us, or the overlay wants a heartbeat
            timeout = link.until_heartbeat()
            if channel.picker:
                timeout = min(timeout, channel.picker.until_refresh())
            ipc.wait(timeout, link.readable)
            continue

        event, data = message.get("evt"), message.get("data") or {}
        if event == "VOICE_CHANNEL_SELECT":
            follow(ipc, channel)
            load_server(ipc, channel)
        elif event == "VOICE_STATE_CREATE":
            channel.add(data)
        elif event == "VOICE_STATE_UPDATE":
            channel.upsert(data)
        elif event == "VOICE_STATE_DELETE":
            channel.remove(data)
        elif event in ("SPEAKING_START", "SPEAKING_STOP"):
            channel.set_speaking(data.get("user_id"), event == "SPEAKING_START")
        else:
            continue
        link.send(*channel.status())


def run_demo(link):
    """Send made-up speakers, to check the DCS overlay without Discord."""
    show("Demo mode. Press Ctrl+C to stop.")
    turns = [
        (["Viper 1-1"], None, []),
        ([], "Me", ["Texaco joined"]),
        (["Overlord", "Viper 1-1"], "Me", ["Texaco joined"]),
        ([], None, ["Texaco left"]),
    ]
    picker = ChannelPicker(None, [("1", "Demo tanker"), ("2", "Demo flight"), ("3", "Demo strike")], "2")
    picker.counts = {"1": 2, "3": 0}
    while True:
        for number, turn in enumerate(turns):
            for _ in range(4):
                listing = picker.view("2", 4) if number >= 2 else None  # shown half of the time
                link.send(*turn, channel="Demo flight", members=4, neighbors=("Demo tanker", "Demo strike"),
                          listing=listing)
                link.commands()  # only the colors matter here
                time.sleep(HEARTBEAT)
            picker.move(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true", help="send made-up speakers, without Discord")
    args = parser.parse_args()

    show(f"DCS-Discord {version()}")
    link = DcsLink()
    if args.demo:
        run_demo(link)

    return run_bridge(link)


def run_bridge(link, on_status=lambda text: None):
    """Stay connected to Discord. Returns 1 only if logging in failed."""
    from discord_rpc import DiscordIPC, DiscordError

    last_problem = None
    while True:
        ipc = DiscordIPC(CLIENT_ID)
        try:
            on_status("Connecting to Discord")
            run_session(ipc, link, on_status)
        except AuthError as error:
            # Stop here: retrying would keep popping up the permission dialog.
            show(f"Could not log in: {error}")
            on_status("Login failed")
            return 1
        except (OSError, DiscordError, ValueError) as error:
            if str(error) != last_problem:
                show(f"{error}. Retrying...")
                last_problem = str(error)
        finally:
            ipc.close()

        on_status("Waiting for Discord")
        link.send([])
        time.sleep(5)
        link.commands()  # colors chosen in DCS apply without Discord; key presses are dropped


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(0)
