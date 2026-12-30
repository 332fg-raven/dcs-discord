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

    def test_program_options_need_no_section(self):
        self.write("debug_discord_events = yes  # for now\n[Server]\nskip_channels = AFK\n")
        self.assertTrue(channel_filter.debug_events())
        self.assertEqual(list(channel_filter.load()), ["server"])

    def test_example_settings_are_valid(self):
        example = ROOT / "settings.example.ini"
        self.assertEqual(channel_filter.load(example), {})
        self.assertEqual(channel_filter.load_colors(example), (channel_filter.DEFAULT_COLORS, []))
