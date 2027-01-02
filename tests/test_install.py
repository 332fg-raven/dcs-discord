import os
from unittest import mock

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

    def save_binding(self, text="mine"):
        saved = self.folder / dcs_module.BINDINGS / "keyboard" / "Keyboard.diff.lua"
        saved.parent.mkdir(parents=True, exist_ok=True)
        saved.write_text(text, encoding="utf-8")
        return saved

    def test_bindings_are_kept_while_their_version_is_the_same(self):
        saved = self.save_binding()
        for _ in range(2):  # first without a version file, then with one
            self.assertIsNone(dcs_module.reset_bindings(self.folder))
            self.assertEqual(saved.read_text(encoding="utf-8"), "mine")

    def test_bindings_of_an_older_version_are_set_aside_once(self):
        saved = self.save_binding("old")
        dcs_module.reset_bindings(self.folder)
        self.patch("dcs_module.BINDINGS_VERSION", 2)

        backup = dcs_module.reset_bindings(self.folder)
        self.assertEqual((backup / "keyboard" / "Keyboard.diff.lua").read_text(encoding="utf-8"), "old")
        self.assertFalse(saved.exists())

        self.save_binding("new")
        self.assertIsNone(dcs_module.reset_bindings(self.folder))  # the next update keeps them
        self.assertEqual(saved.read_text(encoding="utf-8"), "new")

    def test_a_downgrade_keeps_the_bindings_and_their_version(self):
        saved = self.save_binding()
        self.patch("dcs_module.BINDINGS_VERSION", 2)
        dcs_module.reset_bindings(self.folder)
        saved = self.save_binding()
        with mock.patch("dcs_module.BINDINGS_VERSION", 1):
            self.assertIsNone(dcs_module.reset_bindings(self.folder))
        self.assertIsNone(dcs_module.reset_bindings(self.folder))  # upgrading again
        self.assertTrue(saved.is_file())

    def test_an_earlier_backup_is_not_overwritten(self):
        (self.folder / "Config/Input/DCS-Discord.bak").mkdir(parents=True)
        self.save_binding()
        self.patch("dcs_module.BINDINGS_VERSION", 2)
        self.assertEqual(dcs_module.reset_bindings(self.folder).name, "DCS-Discord.bak2")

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
