import json
import select
import socket

import dcs_discord
from dcs_discord import VoiceChannel

from .support import TempDirTest


def member(user_id, name):
    return {"user": {"id": user_id, "username": name}}


class VoiceChannelTest(TempDirTest):
    def setUp(self):
        super().setUp()
        self.channel = VoiceChannel(self_id="1")
        self.channel.join("100", "Flight", "900")
        self.channel.upsert(member("1", "Me"))
        self.channel.upsert(member("2", "Viper"))

    def test_own_voice_is_reported_apart_from_others(self):
        self.channel.set_speaking("1", True)
        self.channel.set_speaking("2", True)
        others, own, notices, title, members, _ = self.channel.status()
        self.assertEqual((others, own, notices, title, members), (["Viper"], "Me", [], "Flight", 2))

    def test_join_and_leave_notices(self):
        self.channel.add(member("3", "Texaco"))
        self.assertEqual(self.channel.notices(), ["Texaco joined"])
        self.channel.remove(member("3", "Texaco"))
        self.assertEqual(self.channel.notices(), ["Texaco left"])

    def test_long_names_are_cut(self):
        self.channel.upsert(member("4", "x" * 100))
        self.assertEqual(len(self.channel.names["4"]), dcs_discord.MAX_NAME_LENGTH)


class DestinationsTest(TempDirTest):
    LISTED = [("1", "Lobby"), ("2", "Flight"), ("3", "Tanker"), ("4", "AFK")]

    def names(self, step, filters=None, locked=()):
        channel = VoiceChannel()
        channel.join("2", "Flight", "900")
        channel.locked.update(locked)
        found = dcs_discord.destinations(channel, self.LISTED, filters or {}, "server", step)
        return [name for _, name in found]

    def test_next_and_previous_wrap_around(self):
        self.assertEqual(self.names(1), ["Tanker", "AFK", "Lobby"])
        self.assertEqual(self.names(-1), ["Lobby", "AFK", "Tanker"])

    def test_skipped_channels_are_left_out(self):
        filters = {"server": {"allow_channels": [], "skip_channels": ["AFK"]}}
        self.assertEqual(self.names(1, filters), ["Tanker", "Lobby"])

    def test_refused_channels_come_last(self):
        self.assertEqual(self.names(1, locked={"3"}), ["AFK", "Lobby", "Tanker"])


class DcsLinkTest(TempDirTest):
    def setUp(self):
        super().setUp()
        self.dcs = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.addCleanup(self.dcs.close)
        self.dcs.bind(("127.0.0.1", 0))
        self.dcs.settimeout(5)
        self.patch("dcs_discord.ADDRESS", self.dcs.getsockname())
        self.patch("dcs_discord.show", lambda *args, **kwargs: None)
        self.link = dcs_discord.DcsLink()
        self.addCleanup(self.link.socket.close)

    def test_status_reaches_dcs_and_commands_come_back(self):
        self.link.send(["Viper"], channel="Flight", members=2)
        data, bridge = self.dcs.recvfrom(4096)
        packet = json.loads(data)
        self.assertEqual((packet["speaking"], packet["channel"], packet["members"]), (["Viper"], "Flight", 2))

        self.dcs.sendto(b"not json", bridge)
        self.dcs.sendto(b'{"command": "next"}', bridge)
        select.select([self.link.socket], [], [], 5)
        self.assertEqual(self.link.commands(), ["next"])
