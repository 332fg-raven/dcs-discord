import os

import app
import dcs_module
import version

from . import ROOT
from .support import TempDirTest


class DcsModuleTest(TempDirTest):
    def test_install_and_uninstall(self):
        dcs_module.install(self.folder)
        installed = self.folder / dcs_module.MOD
        self.assertTrue((installed / "entry.lua").is_file())
        self.assertTrue((self.folder / dcs_module.HOOK).is_file())
        number = (ROOT / "VERSION").read_text().strip()
        self.assertEqual((installed / "version.lua").read_text(), f'dcs_discord_version = "{number}"\n')

        dcs_module.uninstall(self.folder)
        self.assertFalse(installed.exists())
        self.assertFalse((self.folder / dcs_module.HOOK).exists())

    def test_find_profiles(self):
        saved = self.folder / "Saved Games"
        for name in ("DCS.old", "DCS.new"):
            (saved / name / "Logs").mkdir(parents=True)
            (saved / name / "Logs/dcs.log").touch()
        os.utime(saved / "DCS.old/Logs/dcs.log", (1000, 1000))
        (saved / "DCS.never_played/Config").mkdir(parents=True)
        (saved / "DCS Updater Utility").mkdir()
        self.patch("pathlib.Path.home", lambda: self.folder)

        found = [folder.name for folder in dcs_module.find_profiles()]
        self.assertEqual(found, ["DCS.new", "DCS.old", "DCS.never_played"])


class VersionTest(TempDirTest):
    def test_version_file_holds_a_version_number(self):
        self.assertRegex((ROOT / "VERSION").read_text().strip(), r"^\d+\.\d+\.\d+$")

    def test_built_app_shows_what_the_build_wrote(self):
        (self.folder / "version.txt").write_text("1.2.3-abc1234\n")
        self.patch("version.BUNDLE", self.folder)
        self.assertEqual(version.version(), "1.2.3-abc1234")

    def test_source_without_git_shows_the_version_file(self):
        (self.folder / "VERSION").write_text("1.2.3\n")
        self.patch("version.BUNDLE", self.folder)
        self.patch("version.subprocess.run", self.no_git)
        self.assertEqual(version.version(), "1.2.3")

    @staticmethod
    def no_git(*args, **kwargs):
        raise OSError("git is not installed")


class EditorCommandTest(TempDirTest):
    def test_file_is_quoted_and_added_if_missing(self):
        self.patch("app.shutil.which", lambda program: None)
        for pattern in ("edit %f", 'edit "%f"', "edit"):
            self.assertEqual(app.editor_command(pattern, r"C:\a b\settings.ini"),
                             r'edit "C:\a b\settings.ini"', pattern)
