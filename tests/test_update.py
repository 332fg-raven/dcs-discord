import hashlib
import io
import json
import unittest
import urllib.error
from pathlib import Path

import channel_filter
import update
from tests.support import TempDirTest

SETUP = b"a setup"
NAME = "DCS-Discord-Setup-1.2.0.exe"


def release(tag="v1.2.0", names=(NAME, "SHA256SUMS.txt")):
    assets = [{"name": name, "browser_download_url": f"https://example.invalid/{name}"} for name in names]
    return json.dumps({"tag_name": tag, "assets": assets}).encode()


class UpdateTest(TempDirTest):
    def setUp(self):
        super().setUp()
        self.answers = {update.LATEST: release()}
        self.patch("urllib.request.urlopen", self.urlopen)
        self.patch("tempfile.tempdir", str(self.folder))
        self.signatures = {}  # file name -> (status, signer); others are unsigned
        self.patch("update.signature", lambda path: self.signatures.get(Path(path).name, ("NotSigned", "")))
        self.patch("sys.executable", "app.exe")

    def urlopen(self, request, timeout, context):
        if request.full_url not in self.answers:
            raise urllib.error.URLError("no network")
        return io.BytesIO(self.answers[request.full_url])

    def found(self, setup=SETUP, listed=SETUP):
        found = update.find("1.1.9-1a2b3c4")
        self.answers[found.setup_url] = setup
        self.answers[found.sums_url] = f"{hashlib.sha256(listed).hexdigest()}  {NAME}\n".encode()
        return found

    def downloads(self):
        return list(self.folder.glob(update.FOLDER_PREFIX + "*"))

    def test_only_a_newer_release_is_offered(self):
        self.assertEqual(update.find("1.1.9").version, "1.2.0")
        self.assertEqual(update.find("0.9.10").version, "1.2.0")
        self.assertIsNone(update.find("1.2.0-1a2b3c4"))
        self.assertIsNone(update.find("1.10.0"))

    def test_an_unusable_answer_is_an_error(self):
        for answer in (release(names=("SHA256SUMS.txt",)), release(tag="latest"), b"not JSON", b"{}"):
            self.answers[update.LATEST] = answer
            with self.assertRaises(update.UpdateError):
                update.find("1.0.0")
        self.answers.clear()
        with self.assertRaises(update.UpdateError):
            update.find("1.0.0")

    def test_the_setup_is_downloaded(self):
        setup = update.download(self.found())
        self.assertEqual((setup.name, setup.read_bytes()), (NAME, SETUP))
        update.download(self.found())
        self.assertEqual(len(self.downloads()), 1)  # the earlier one is removed

    def test_a_damaged_download_is_removed(self):
        with self.assertRaises(update.UpdateError):
            update.download(self.found(setup=b"something else"))
        self.assertEqual(self.downloads(), [])

    def test_a_signed_app_wants_the_same_signer(self):
        self.signatures["app.exe"] = ("Valid", "CN=Us")
        for signature in (("NotSigned", ""), ("Valid", "CN=Other"), ("HashMismatch", "CN=Us")):
            self.signatures[NAME] = signature
            with self.assertRaises(update.UpdateError):
                update.download(self.found())
        self.signatures[NAME] = ("Valid", "CN=Us")
        update.download(self.found())

    def test_settings_decide_about_the_check_at_start(self):
        self.patch("winreg.OpenKey", self.no_key)
        self.assertFalse(update.check_at_start())  # neither setup nor settings.ini says
        update.set_check_at_start(True)
        self.assertTrue(update.check_at_start())
        update.set_check_at_start(False)
        self.assertFalse(update.check_at_start())
        self.assertEqual(channel_filter.load(), {})
        self.assertEqual(self.config.read_text(encoding="utf-8").count("check_for_updates"), 1)

    def no_key(self, *args):
        raise FileNotFoundError


if __name__ == "__main__":
    unittest.main()
