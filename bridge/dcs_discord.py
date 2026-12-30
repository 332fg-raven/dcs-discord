"""Bridge: tells the DCS overlay who is speaking in your Discord voice channel,
and switches channels when you press the keys bound in DCS."""

import argparse
import ctypes
import json
import os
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

ADDRESS = ("127.0.0.1", 7788)  # must match PORT in DCS-Discord-GameGUI.lua
HEARTBEAT = 0.5  # seconds
MAX_NAMES = 10
MAX_NAME_LENGTH = 32
MAX_CHANNEL_LENGTH = 26  # leaves room for the member count on one line
MAX_NEIGHBOUR_LENGTH = 24  # two of these share a line
NOTICE_SECONDS = 5  # how long "joined" and "left" stay on screen
MAX_NOTICES = 5
VOICE_CHANNEL = 2  # Discord channel type
JOIN_TIMEOUT = 5  # seconds to wait for Discord to move you
STEPS = {"next": 1, "prev": -1}

# Public client id of Discord's own StreamKit overlay, which needs no app registration.
CLIENT_ID = "207646673902501888"
TOKEN_URL = "https://streamkit.discord.com/overlay/token"
TOKEN_FILE = Path(os.environ.get("APPDATA", Path.home())) / "DCS-Discord" / "token.json"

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


class VoiceChannel:
    """Member names of the current voice channel, and who among them is speaking."""

    def __init__(self, self_id=None):
        self.self_id = self_id
        self.positions = {}  # channel id -> place in Discord's channel list
        self.locked = set()  # channel ids that have refused us
        self.servers = {}  # server id -> name
        self.announced = None  # server whose channels were last printed
        self.join(None)

    def join(self, channel_id, title=None, guild_id=None):
        self.channel_id = channel_id
        self.guild_id = guild_id
        self.neighbours = (None, None)  # names that "previous" and "next" would go to
        self.title = (title or "Voice call")[:MAX_CHANNEL_LENGTH] if channel_id else None
        self.names = {}
        self.speaking = []  # user ids, in the order they started
        self.recent = {}  # user id -> (expiry time, "name joined" or "name left")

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
        return others[:MAX_NAMES], own, self.notices(), self.title, len(self.names), self.neighbours


class Colors:
    """The overlay colours, read again whenever settings.ini changes."""

    def __init__(self):
        self.stamp = ()
        self.values = {}

    def current(self):
        try:
            stamp = channel_filter.CONFIG.stat().st_mtime_ns
        except OSError:
            stamp = None
        if stamp != self.stamp:
            self.stamp = stamp
            self.values, problems = channel_filter.load_colors()
            for problem in problems:
                show(problem)
        return self.values


FD_READ = 1


def readable_event(sock):
    """A Windows event that is signalled when the socket has something to read, so that it can be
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

    def send(self, others, own=None, notices=(), channel=None, members=0, neighbours=(None, None)):
        notices = list(notices)
        previous, following = neighbours
        packet = json.dumps(
            {"speaking": others, "self": own, "notices": notices, "channel": channel, "members": members,
             "prev": previous, "next": following, "colors": self.colors.current()},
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
        """Commands DCS has sent since the last call."""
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
                found.append(json.loads(data)["command"])
            except (ValueError, KeyError, TypeError):
                pass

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
    if subscribe:
        for event in CHANNEL_EVENTS:
            ipc.request("SUBSCRIBE", {"channel_id": selected_id}, evt=event)
    for entry in (selected or {}).get("voice_states") or []:
        channel.upsert(entry)


def list_channels(ipc, channel):
    """(id, name) of this server's voice channels, in Discord's order."""
    from discord_rpc import DiscordError

    listed = ipc.request("GET_CHANNELS", {"guild_id": channel.guild_id})["channels"]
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


def server_name(ipc, channel):
    from discord_rpc import DiscordError

    if channel.guild_id not in channel.servers:
        try:
            name = ipc.request("GET_GUILD", {"guild_id": channel.guild_id}).get("name")
        except DiscordError:
            name = None
        if not name:
            return ""  # not remembered, so it is asked again
        channel.servers[channel.guild_id] = name
    return channel.servers[channel.guild_id]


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


def neighbour(channel, listed, filters, server, step):
    others = destinations(channel, listed, filters, server, step)
    return others[0][1][:MAX_NEIGHBOUR_LENGTH] if others else None


def load_server(ipc, channel):
    """Read the channel list ahead of time, and say what next/previous will visit."""
    if not channel.guild_id:
        return
    listed = list_channels(ipc, channel)
    server = server_name(ipc, channel)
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
    channel.neighbours = tuple(neighbour(channel, listed, filters, server, step) for step in (-1, 1))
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


def switch_channel(ipc, channel, step, link):
    """Move to the next (step 1) or previous (step -1) voice channel that will let us in."""
    if not channel.channel_id:
        show("Not switching: you are not in a voice channel.")
        return
    if not channel.guild_id:
        show("Not switching: this is a direct call, not a server channel.")
        return

    try:
        filters = channel_filter.load()  # read on every press, so edits apply at once
    except channel_filter.FilterError as error:
        # not switching at all is safer than visiting channels you meant to skip
        show(f"Not switching: {error}")
        return

    listed = list_channels(ipc, channel)
    if channel.channel_id not in [channel_id for channel_id, _ in listed]:
        show("Not switching: your channel is not in the server's voice channel list.")
        return

    server = server_name(ipc, channel)
    if filters and not server:
        show("Not switching: could not get the server's name to apply settings.ini.")
        return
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
    load_server(ipc, channel)  # neighbours of where we are now


def run_session(ipc, link, on_status=lambda text: None):
    ipc.connect()
    user = authenticate(ipc).get("user", {})
    show(f"Connected to Discord as {user.get('username', '?')}")
    on_status(f"Connected as {user.get('username', '?')}")

    channel = VoiceChannel(user.get("id"))
    ipc.request("SUBSCRIBE", evt="VOICE_CHANNEL_SELECT")
    follow(ipc, channel)
    load_server(ipc, channel)
    link.commands()  # drop key presses made while we were not connected

    while True:
        for command in link.commands():
            if command in STEPS:
                switch_channel(ipc, channel, STEPS[command], link)
                link.send(*channel.status())
        message = ipc.poll()
        if message is None:
            if link.heartbeat_due():
                link.send(*channel.status())
            # sleep until Discord or DCS has something for us, or the overlay wants a heartbeat
            ipc.wait(link.until_heartbeat(), link.readable)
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
    while True:
        for turn in turns:
            for _ in range(4):
                link.send(*turn, channel="Demo flight", members=4, neighbours=("Demo tanker", "Demo strike"))
                time.sleep(HEARTBEAT)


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


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(0)
