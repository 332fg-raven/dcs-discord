import re

import channel_filter

from . import ROOT
from .support import TempDirTest


class ChannelFilterTest(TempDirTest):
    def write(self, text):
        self.config.write_text(text, encoding="utf-8")

    def test_no_file_means_no_filtering(self):
        self.assertEqual(channel_filter.load(), {})
        self.assertTrue(channel_filter.allowed({}, "Server", "Lobby"))

    def test_allow_is_applied_before_skip(self):
        self.write("[My Server]\nallow_channels =\n  Flight .*\n  Lobby\nskip_channels = Flight 2  # busy\n")
        servers = channel_filter.load()
        visited = [name for name in ("Lobby", "Flight 1", "Flight 2", "AFK")
                   if channel_filter.allowed(servers, "my server", name)]
        self.assertEqual(visited, ["Lobby", "Flight 1"])

    def test_names_need_no_escaping(self):
        self.assertTrue(channel_filter.matches("Training (quiet)", "training (QUIET)"))
        self.assertFalse(channel_filter.matches("Flight 12", "Flight 1"))
        self.assertFalse(channel_filter.matches("Flight", "["))  # not a valid regular expression

    def test_unknown_key_is_refused(self):
        self.write("[Server]\nskip_channel = Lobby\n")
        with self.assertRaises(channel_filter.FilterError):
            channel_filter.load()

    def test_colors(self):
        self.write("[colors]\nspeaker_color = #FF0000  # red\ncurrent_channel_color = red\n")
        colors, problems = channel_filter.load_colors()
        self.assertEqual(colors["speaker_color"], "ff0000")
        self.assertEqual(colors["current_channel_color"],
                         channel_filter.DEFAULT_COLORS["current_channel_color"])
        self.assertEqual(len(problems), 1)

    def test_saving_colors_keeps_the_rest_of_the_file(self):
        green = channel_filter.color_set("40ff40")
        self.write("; my notes\n[Colors]\nspeaker_color = #123456\n[Server]\nskip_channels =\n    AFK\n")
        channel_filter.save_colors("primary", green)
        self.assertEqual(channel_filter.load_colors(), (green, []))
        self.assertEqual(list(channel_filter.load()), ["server"])
        text = self.config.read_text(encoding="utf-8")
        self.assertIn("; my notes", text)
        self.assertIn(";speaker_color = #123456", text)  # typed by hand, so kept as a comment

        channel_filter.save_colors("primary", channel_filter.color_set("ff4040"))
        text = self.config.read_text(encoding="utf-8")
        self.assertNotIn(green["speaker_color"], text)  # the app's own lines are just replaced
        self.assertEqual(text.count("speaker_color"), 2)

    def test_the_secondary_set_has_its_own_section_and_default(self):
        self.assertEqual(channel_filter.load_colors(which="secondary")[0]["speaker_color"],
                         channel_filter.SECONDARY_COLOR)
        channel_filter.save_colors("secondary", channel_filter.color_set("ffb000"))
        self.assertEqual(channel_filter.load_colors(which="secondary")[0],
                         channel_filter.color_set("ffb000"))
        self.assertEqual(channel_filter.load_colors()[0], channel_filter.DEFAULT_COLORS)
        self.assertEqual(channel_filter.load(), {})  # not taken for a server

    def test_saving_the_text_shadow_keeps_the_rest_of_the_file(self):
        self.assertTrue(channel_filter.text_shadow())
        self.write(";text_shadow = 1\n[Server]\nskip_channels =\n    AFK\ntext_shadow = off\n")
        self.assertFalse(channel_filter.text_shadow())
        channel_filter.save_text_shadow(True)
        self.assertTrue(channel_filter.text_shadow())
        text = channel_filter.CONFIG.read_text(encoding="utf-8")
        self.assertIn(";text_shadow = 1\n", text)
        self.assertNotIn("off", text)
        self.assertEqual(channel_filter.load()["server"]["skip_channels"], ["AFK"])

    def test_the_color_of_the_removed_previous_next_line_is_ignored(self):
        self.config.write_text("[colors]\nprev_next_channel_color = #bfbf00  # set in DCS\n", encoding="utf-8")
        self.assertEqual(channel_filter.load_colors(), (channel_filter.DEFAULT_COLORS, []))

    def test_the_unused_color_is_taken_out_of_the_color_sections_only(self):
        self.config.write_bytes(b"[colors]\r\nprev_next_channel_color = #bfbf00  # set in DCS\r\n"
                                b"speaker_color = #ffff00\r\n;prev_next_channel_color = #000000\r\n"
                                b"[Colors_Secondary]\r\nPrev_Next_Channel_Color=#009000\r\n")
        channel_filter.remove_old_colors()
        self.assertEqual(self.config.read_bytes(), b"[colors]\r\nspeaker_color = #ffff00\r\n"
                         b";prev_next_channel_color = #000000\r\n[Colors_Secondary]\r\n")

    def test_the_picked_color_is_the_speakers_and_white_gives_blue(self):
        self.assertEqual(channel_filter.color_set("ffffff")["current_channel_color"], "879be1")
        self.assertEqual(channel_filter.color_set("ffff00"), channel_filter.DEFAULT_COLORS)
        self.assertEqual(list(channel_filter.color_set("00c000").values()),
                         ["80e080", "00c000", "009000"])

    def test_a_broken_file_is_not_rewritten(self):
        self.write("not a settings file")
        with self.assertRaises(channel_filter.FilterError):
            channel_filter.save_colors("primary", channel_filter.color_set("ff4040"))
        self.assertEqual(self.config.read_text(encoding="utf-8"), "not a settings file")

    def test_dcs_starts_with_the_same_default_colors(self):
        lua = (ROOT / "dcs/Mods/Services/DCS-Discord/Scripts/DCS-Discord-Colors.lua").read_text("utf-8")
        for which in ("primary", "secondary"):
            table = re.search(which + r" = \{(.*?)\}", lua, re.DOTALL).group(1)
            self.assertEqual(dict(re.findall(r'(\w+_color) *= "(\w+)"', table)),
                             channel_filter.default_colors(which))

    def test_program_options_need_no_section(self):
        self.write("debug_discord_events = yes  # for now\n[Server]\nskip_channels = AFK\n")
        self.assertTrue(channel_filter.debug_events())
        self.assertEqual(list(channel_filter.load()), ["server"])

    def test_example_settings_are_valid(self):
        example = ROOT / "settings.example.ini"
        self.assertEqual(channel_filter.load(example), {})
        self.assertEqual(channel_filter.load_colors(example), (channel_filter.DEFAULT_COLORS, []))
