import json
import select
import socket

import dcs_discord
from dcs_discord import VoiceChannel
from discord_rpc import DiscordError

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
        others, own, notices, title, members, *_ = self.channel.status()
        self.assertEqual((others, own, notices, title, members), (["Viper"], "Me", [], "Flight", 2))

    def test_join_and_leave_notices(self):
        self.channel.add(member("3", "Texaco"))
        self.assertEqual(self.channel.notices(), ["Texaco joined"])
        self.channel.remove(member("3", "Texaco"))
        self.assertEqual(self.channel.notices(), ["Texaco left"])

    def test_long_names_are_cut(self):
        self.channel.upsert(member("4", "x" * 100))
        self.assertEqual(len(self.channel.names["4"]), dcs_discord.MAX_NAME_LENGTH)


class ChannelPickerTest(TempDirTest):
    def picker(self, count, selected):
        entries = [(str(i), f"Channel {i}") for i in range(count)]
        return dcs_discord.ChannelPicker("900", entries, str(selected))

    def test_selection_wraps_around(self):
        picker = self.picker(3, 2)
        picker.move(1)
        self.assertEqual(picker.selected, "0")
        picker.move(-1)
        self.assertEqual(picker.selected, "2")

    def test_long_lists_scroll_with_the_selection(self):
        view = self.picker(40, 20).view("0")
        self.assertEqual(len(view["rows"]), dcs_discord.MAX_LIST_ROWS)
        self.assertEqual(view["rows"][view["selected"] - 1], "Channel 20")
        self.assertIsNone(view["current"])

        view = self.picker(40, 39).view("39")
        self.assertEqual((view["rows"][-1], view["selected"], view["current"]), ("Channel 39", 15, 15))

    def test_selection_stays_near_a_deleted_channel(self):
        picker = self.picker(4, 2)
        picker.update([("0", "a"), ("1", "b"), ("3", "d")])
        self.assertEqual(picker.selected, "3")


BACK = "< Servers (Server)"
SERVERS = ["Server", "Wing", "Chat only"]


class FakeDiscord:
    """Answers the requests made when listing and joining channels."""

    CHANNELS = ["Lobby", "Flight", "Tanker", "AFK"]  # ids "1" to "4", on "Server"
    OTHER = ["Ramp", "Range"]  # ids "11" and "12", on "Wing"
    GUILDS = {"900": "Server", "901": "Wing", "902": "Chat only"}

    def __init__(self, refused=()):
        self.current, self.refused = "2", refused
        self.names = {str(i): name for i, name in enumerate(self.CHANNELS, 1)}
        self.names.update({str(i): name for i, name in enumerate(self.OTHER, 11)})
        self.guilds = {channel_id: "900" if int(channel_id) < 10 else "901" for channel_id in self.names}
        self.people = {}  # channel id -> number of people
        self.unreadable = set()
        self.asked = []  # channel ids GET_CHANNEL was called for

    def request(self, command, args=None, evt=None, timeout=None):
        if command == "GET_CHANNELS":
            return {"channels": [{"id": channel_id, "name": name, "type": dcs_discord.VOICE_CHANNEL}
                                 for channel_id, name in self.names.items()
                                 if self.guilds[channel_id] == args["guild_id"]]}
        if command == "GET_GUILDS":
            self.asked.append("guilds")
            return {"guilds": [{"id": guild_id, "name": name} for guild_id, name in self.GUILDS.items()]}
        if command == "GET_CHANNEL":
            channel_id = args["channel_id"]
            self.asked.append(channel_id)
            if channel_id in self.unreadable:
                raise DiscordError(4005, "no")
            return {"position": int(channel_id), "voice_states": [{}] * self.people.get(channel_id, 0)}
        if command == "GET_GUILD":
            return {"name": self.GUILDS[args["guild_id"]]}
        if command == "SELECT_VOICE_CHANNEL" and args["channel_id"] not in self.refused:
            self.current = args["channel_id"]
        if command == "GET_SELECTED_VOICE_CHANNEL" and self.current:
            return {"id": self.current, "guild_id": self.guilds[self.current], "name": self.names[self.current]}
        return None if command == "GET_SELECTED_VOICE_CHANNEL" else {}


class ChannelListTest(TempDirTest):
    def setUp(self):
        super().setUp()
        self.patch("dcs_discord.show", lambda *args, **kwargs: None)
        self.patch("dcs_discord.time.sleep", lambda seconds: None)
        self.start()

    def start(self, refused=()):
        self.discord = FakeDiscord(refused)
        self.channel = VoiceChannel()
        dcs_discord.follow(self.discord, self.channel)

    def press(self, *commands):
        for command in commands:
            dcs_discord.list_command(self.discord, self.channel, command)
        return self.channel.status()[-1]

    def test_list_is_filtered_but_keeps_your_channel(self):
        self.config.write_text("[Server]\nskip_channels =\n    Flight\n    AFK\n", encoding="utf-8")
        self.assertEqual(self.press("list"), {"rows": [BACK, "Lobby (0)", "Flight (0)", "Tanker (0)"],
                                              "selected": 3, "current": 3})
        self.assertIsNone(self.press("list"))

    def test_keys_do_nothing_while_the_list_is_hidden(self):
        self.assertIsNone(self.press("listPrev", "listNext"))
        self.assertEqual(self.discord.current, "2")

    def test_select_opens_the_list_and_closes_it_on_your_own_channel(self):
        self.assertEqual(self.press("listJoin")["selected"], 3)
        self.assertIsNone(self.press("listJoin"))
        self.assertEqual(self.discord.current, "2")

    def test_the_list_is_hidden_before_discord_is_asked_to_join(self):
        self.press("listJoin", "listNext")
        seen = []
        dcs_discord.list_command(self.discord, self.channel, "listJoin",
                                 lambda: seen.append((self.channel.picker, self.discord.current)))
        self.assertEqual(seen, [(None, "2")])
        self.assertEqual(self.discord.current, "3")

    def test_disconnect_leaves_voice_and_closes_the_list(self):
        for commands in (["list"], ["list", "listBack"]):
            self.start()
            self.assertIsNone(self.press(*commands, "listLeave"))
            self.assertEqual((self.discord.current, self.channel.channel_id), (None, None))

    def test_disconnect_does_nothing_while_the_list_is_hidden(self):
        self.press("listLeave")
        self.assertEqual(self.discord.current, "2")

    def test_disconnect_outside_voice_leaves_the_list_open(self):
        self.leave_voice()
        self.assertIsNotNone(self.press("list", "listLeave"))

    def test_a_list_left_alone_closes(self):
        for commands in (["list"], ["list", "listBack"]):
            self.press(*commands)
            self.channel.picker.used -= dcs_discord.LIST_IDLE - 1
            dcs_discord.refresh_list(self.discord, self.channel)
            self.assertIsNotNone(self.channel.picker)
            self.press("listNext")  # a key press starts the time again
            self.channel.picker.used -= dcs_discord.LIST_IDLE
            self.assertTrue(dcs_discord.refresh_list(self.discord, self.channel))
            self.assertIsNone(self.channel.picker)

    def test_joining_closes_the_list(self):
        self.assertIsNone(self.press("list", "listNext", "listJoin"))
        self.assertEqual((self.discord.current, self.channel.title), ("3", "Tanker"))

    def test_a_refused_channel_closes_the_list_and_is_marked(self):
        self.start(refused={"3"})
        self.assertIsNone(self.press("list", "listNext", "listJoin"))
        view = self.press("list")
        self.assertEqual((view["rows"][3], view["selected"]), ("Tanker (0) (locked)", 3))
        self.assertEqual(self.discord.current, "2")

    def test_broken_settings_close_the_list_without_switching(self):
        self.press("list", "listNext")
        self.config.write_text("not a settings file", encoding="utf-8")
        self.assertIsNone(self.press("listJoin"))
        self.assertEqual(self.discord.current, "2")

    def refresh(self):
        self.channel.picker.refreshed -= dcs_discord.LIST_REFRESH
        self.assertTrue(dcs_discord.refresh_list(self.discord, self.channel))
        return self.channel.status()[-1]

    def test_counts_are_shown_and_refreshed(self):
        self.discord.people = {"1": 2, "3": 5}
        self.channel.upsert(member("7", "Me"))
        self.assertEqual(self.press("list")["rows"], [BACK, "Lobby (2)", "Flight (1)", "Tanker (5)", "AFK (0)"])

        self.discord.people = {"1": 3}
        self.channel.upsert(member("8", "Viper"))
        self.assertEqual(self.refresh()["rows"], [BACK, "Lobby (3)", "Flight (2)", "Tanker (0)", "AFK (0)"])

    def test_nothing_is_asked_before_the_interval_or_while_hidden(self):
        self.assertFalse(dcs_discord.refresh_list(self.discord, self.channel))
        self.press("list")
        del self.discord.asked[:]
        self.assertFalse(dcs_discord.refresh_list(self.discord, self.channel))
        self.press("listNext")
        self.assertEqual(self.discord.asked, [])

    def test_only_rows_on_screen_are_counted(self):
        self.patch("dcs_discord.MAX_LIST_ROWS", 3)
        self.press("list")
        del self.discord.asked[:]
        self.press("listNext")  # AFK scrolls into view
        self.assertEqual(self.discord.asked, ["4"])
        self.press("listPrev")  # the rows on screen are already known
        self.assertEqual(self.discord.asked, ["4"])

    def test_a_channel_that_cannot_be_read_has_no_number(self):
        self.discord.unreadable = {"3"}
        self.assertIn("Tanker", self.press("list")["rows"])  # no "(n)" after it

    def test_broken_settings_close_the_list_at_the_next_refresh(self):
        self.press("list")
        self.config.write_text("not a settings file", encoding="utf-8")
        self.assertIsNone(self.refresh())

    def leave_voice(self):
        self.discord.current = None
        dcs_discord.follow(self.discord, self.channel)
        dcs_discord.load_server(self.discord, self.channel)

    def test_the_list_stays_open_after_leaving_voice(self):
        self.press("list")
        self.leave_voice()
        self.assertIsNone(self.refresh()["current"])

    def test_the_last_server_is_listed_and_joined_from_outside_voice(self):
        # a new session that starts outside voice, as after a restart of the app
        self.discord.current = None
        self.channel = VoiceChannel(last_guild_id=dcs_discord.load_last_server())
        dcs_discord.follow(self.discord, self.channel)
        dcs_discord.load_server(self.discord, self.channel)
        view = self.press("list")
        self.assertEqual((len(view["rows"]), view["selected"], view["current"]), (5, 1, None))
        self.assertIsNone(self.press("listNext", "listNext", "listJoin"))
        self.assertEqual((self.discord.current, self.channel.title), ("2", "Flight"))

    def test_the_server_list_opens_before_any_server_is_known(self):
        self.discord.current = None
        self.channel = VoiceChannel()
        dcs_discord.follow(self.discord, self.channel)
        self.assertEqual(self.press("list"), {"rows": SERVERS, "selected": 1, "current": None})

    def test_the_server_list_opens_when_settings_leave_no_channel(self):
        self.leave_voice()
        self.config.write_text("[Server]\nskip_channels =\n    .*\n", encoding="utf-8")
        self.assertEqual(self.press("list")["rows"], ["Server (unavailable)", "Wing", "Chat only"])

    def test_the_back_key_and_the_back_row_open_the_server_list(self):
        expected = {"rows": SERVERS, "selected": 1, "current": 1}
        self.assertEqual(self.press("list", "listBack"), expected)
        self.assertEqual(self.press("listBack"), expected)  # nothing further back
        self.assertIsNone(self.press("list"))
        self.assertEqual(self.press("list", "listPrev", "listPrev", "listJoin"), expected)

    def test_the_back_key_does_nothing_while_the_list_is_hidden(self):
        self.assertIsNone(self.press("listBack"))

    def test_a_channel_on_another_server_is_joined(self):
        view = self.press("list", "listBack", "listNext", "listJoin")
        self.assertEqual(view, {"rows": ["< Servers (Wing)", "Ramp (0)", "Range (0)"], "selected": 2,
                                "current": None})
        self.assertIsNone(self.press("listNext", "listJoin"))
        self.assertEqual((self.discord.current, self.channel.title, self.channel.guild_id), ("12", "Range", "901"))
        self.assertEqual(dcs_discord.load_last_server(), "901")

    def test_a_refusal_on_another_server_closes_the_list(self):
        self.start(refused={"11"})
        self.assertIsNone(self.press("list", "listBack", "listNext", "listJoin", "listJoin"))
        view = self.press("list", "listBack", "listNext", "listJoin")
        self.assertEqual(view["rows"], ["< Servers (Wing)", "Ramp (0) (locked)", "Range (0)"])
        self.assertEqual(self.discord.current, "2")

    def test_a_browsed_list_stays_when_you_are_moved(self):
        self.press("list", "listBack", "listNext", "listJoin")
        self.discord.current = "3"
        dcs_discord.follow(self.discord, self.channel)
        dcs_discord.load_server(self.discord, self.channel)
        self.assertEqual(self.refresh()["rows"][0], "< Servers (Wing)")

    def test_your_own_list_closes_when_you_are_moved_to_another_server(self):
        self.press("list")
        self.discord.current = "11"
        dcs_discord.follow(self.discord, self.channel)
        dcs_discord.load_server(self.discord, self.channel)
        self.assertIsNone(self.channel.picker)

    def test_the_back_row_stays_after_a_voice_channel_event(self):
        self.press("list")
        dcs_discord.load_server(self.discord, self.channel)
        self.assertEqual(self.channel.status()[-1]["rows"][0], BACK)

    def test_a_server_without_voice_channels_is_marked(self):
        view = self.press("list", "listBack", "listPrev", "listJoin")
        self.assertEqual((view["rows"][2], view["selected"]), ("Chat only (unavailable)", 3))

    def test_servers_are_filtered_but_keep_your_own(self):
        self.config.write_text("[server_list]\nskip_servers =\n    Server\n    Chat.*\n", encoding="utf-8")
        self.assertEqual(self.press("list", "listBack")["rows"], ["Server", "Wing"])
        self.press("list")
        self.config.write_text("[Server_List]\nallow_servers = Chat only\n", encoding="utf-8")
        self.assertEqual(self.press("list", "listBack")["rows"], ["Server", "Chat only"])

    def test_a_mistake_in_the_server_filter_closes_the_server_list(self):
        self.config.write_text("[server_list]\nskip_channels = Wing\n", encoding="utf-8")
        self.assertIsNone(self.press("list", "listBack"))

    def test_the_server_list_is_not_polled(self):
        self.press("list", "listBack")
        del self.discord.asked[:]
        self.assertFalse(dcs_discord.refresh_list(self.discord, self.channel))
        self.press("listNext")
        self.assertEqual(self.discord.asked, [])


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

        self.assertIsNone(packet["list"])

        self.dcs.sendto(b"not json", bridge)
        self.dcs.sendto(b'{"command": "listNext"}', bridge)
        select.select([self.link.socket], [], [], 5)
        self.assertEqual(self.link.commands(), ["listNext"])

    def test_brightness_step_comes_from_settings(self):
        for line, step in (("", 5), ("brightness_step = 2  # fine", 2), ("brightness_step = 200", 5)):
            self.config.write_text(line, encoding="utf-8")
            dcs_discord.channel_filter._options = (None, {})  # the file's time may look the same
            self.link.send([])
            self.assertEqual(json.loads(self.dcs.recvfrom(4096)[0])["brightnessStep"], step)

    def test_the_shadow_setting_is_sent_and_saved_when_changed_in_dcs(self):
        self.link.send([])
        data, bridge = self.dcs.recvfrom(4096)
        self.assertIs(json.loads(data)["textShadow"], True)
        self.dcs.sendto(b'{"command": "colors", "textShadow": false}', bridge)
        select.select([self.link.socket], [], [], 5)
        self.link.commands()
        self.link.send([])
        self.assertIs(json.loads(self.dcs.recvfrom(4096)[0])["textShadow"], False)
        self.assertIn("text_shadow = 0", self.config.read_text(encoding="utf-8"))

    def test_colors_picked_in_dcs_are_saved_and_sent_back(self):
        self.link.send([])
        bridge = self.dcs.recvfrom(4096)[1]
        self.dcs.sendto(b'{"command": "colors", "secondary": "FF4040", "primary": "red"}', bridge)
        select.select([self.link.socket], [], [], 5)
        self.assertEqual(self.link.commands(), [])  # dealt with by the link itself
        self.link.send([])
        packet = json.loads(self.dcs.recvfrom(4096)[0])
        self.assertEqual(packet["secondaryColors"], dcs_discord.channel_filter.color_set("ff4040"))
        self.assertEqual(packet["colors"], dcs_discord.channel_filter.DEFAULT_COLORS)
        self.assertNotIn("[colors]\n", self.config.read_text(encoding="utf-8"))  # "red" is not a color
