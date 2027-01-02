import tempfile
import unittest
from pathlib import Path
from unittest import mock


class TempDirTest(unittest.TestCase):
    """Gives each test an empty folder, and a settings.ini path that is not the developer's own."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.config = self.folder / "settings.ini"
        self.patch("channel_filter.CONFIG", self.config)
        self.patch("dcs_discord.LAST_SERVER_FILE", self.folder / "last_server.txt")

    def patch(self, target, value):
        patcher = mock.patch(target, value)
        patcher.start()
        self.addCleanup(patcher.stop)
