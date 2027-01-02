"""Finds a newer release on GitHub, downloads its setup, checks it and runs it."""

import hashlib
import http.client
import json
import os
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import urllib.request
import winreg
from collections import namedtuple
from pathlib import Path

import channel_filter

REPOSITORY = "332fg-raven/dcs-discord"
LATEST = f"https://api.github.com/repos/{REPOSITORY}/releases/latest"  # never a draft or pre-release
RELEASES = f"https://github.com/{REPOSITORY}/releases"
REGISTRY_KEY = r"Software\DCS-Discord"  # written by setup, see installer/DCS-Discord.iss
SETUP_ARGUMENTS = "/SILENT /SUPPRESSMSGBOXES /NORESTART /UPDATE=yes"
FOLDER_PREFIX = "DCS-Discord-update-"
TIMEOUT = 20
MAX_SIZE = 200 * 1024 * 1024  # far more than a setup, so that a wrong answer can't fill the disk

Release = namedtuple("Release", "version setup_name setup_url sums_url")


class UpdateError(Exception):
    """An update that can't be looked up, downloaded or trusted."""


def numbers(version):
    """(0, 9, 8) for "0.9.8", "v0.9.8" or "0.9.8-1a2b3c4", or None."""
    match = re.match(r"v?([0-9]+)\.([0-9]+)\.([0-9]+)", version or "")
    return tuple(int(part) for part in match.groups()) if match else None


def check_at_start():
    """As settings.ini says, or else as chosen in setup. Off if neither says."""
    chosen = channel_filter.option("check_for_updates").lower()
    if chosen:
        return chosen in ("1", "yes", "true", "on")
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, REGISTRY_KEY) as key:
            return winreg.QueryValueEx(key, "CheckForUpdates")[0] == 1
    except OSError:
        return False


def set_check_at_start(on):
    channel_filter.save_option("check_for_updates", on, "# set in the tray menu")


def tls_context():
    """Checks servers against Windows' root certificates only.

    Python's default also takes the intermediates Windows has collected. An expired one among them
    makes it refuse a good server, as happens with GitHub; servers send the ones needed anyway.
    """
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)  # verifies the certificate and the host name
    for certificate, encoding, trust in ssl.enum_certificates("ROOT"):
        if encoding == "x509_asn" and (trust is True or ssl.Purpose.SERVER_AUTH.oid in trust):
            try:
                context.load_verify_locations(cadata=certificate)
            except ssl.SSLError:
                pass  # one that OpenSSL can't read
    return context


def open_url(url):
    if not url.startswith("https://"):
        raise UpdateError(f"GitHub gave an address that is not https: {url}")
    # nothing about the user or the computer goes with the request
    request = urllib.request.Request(url, headers={"User-Agent": "DCS-Discord"})
    return urllib.request.urlopen(request, timeout=TIMEOUT, context=tls_context())


def find(current):
    """The latest release if it is newer than the current version, else None."""
    try:
        with open_url(LATEST) as response:
            latest = json.load(response)
        found = numbers(latest["tag_name"])
        assets = {asset["name"]: asset["browser_download_url"] for asset in latest["assets"]}
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError) as error:
        raise UpdateError(f"GitHub could not be asked: {error}")
    if not found or not numbers(current):
        raise UpdateError(f"Can't compare version '{current}' with '{latest['tag_name']}'.")
    if found <= numbers(current):
        return None
    version = ".".join(map(str, found))
    name = f"DCS-Discord-Setup-{version}.exe"
    if name not in assets or "SHA256SUMS.txt" not in assets:
        raise UpdateError(f"Release {version} has no {name} or no SHA256SUMS.txt.")
    return Release(version, name, assets[name], assets["SHA256SUMS.txt"])


def fetch(url, path):
    size = 0
    with open_url(url) as response, open(path, "wb") as file:
        while True:
            data = response.read(65536)
            if not data:
                return
            size += len(data)
            if size > MAX_SIZE:
                raise UpdateError(f"{path.name} is far too large.")
            file.write(data)


def expected_hash(sums, name):
    """The hash SHA256SUMS.txt, as written by sha256sum, has for the file."""
    for line in sums.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1].lstrip("*") == name:
            return parts[0].lower()
    raise UpdateError(f"SHA256SUMS.txt does not list {name}.")


def download(release):
    """The path of the release's setup, downloaded into a new folder and checked."""
    for old in Path(tempfile.gettempdir()).glob(FOLDER_PREFIX + "*"):  # from earlier updates
        shutil.rmtree(old, ignore_errors=True)
    folder = Path(tempfile.mkdtemp(prefix=FOLDER_PREFIX))
    try:
        setup, sums = folder / release.setup_name, folder / "SHA256SUMS.txt"
        fetch(release.sums_url, sums)
        fetch(release.setup_url, setup)
        with open(setup, "rb") as file:
            digest = hashlib.sha256(file.read()).hexdigest()
        if digest != expected_hash(sums.read_text(encoding="utf-8", errors="replace"), setup.name):
            raise UpdateError("The download is damaged: its SHA-256 does not match.")
        check_signature(setup)
    except (OSError, http.client.HTTPException) as error:
        shutil.rmtree(folder, ignore_errors=True)
        raise UpdateError(f"The download failed: {error}")
    except UpdateError:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    return setup


def signature(path):
    """(Windows' verdict, the signer's name) of a file. The name is empty for an unsigned file."""
    script = ("$s = Get-AuthenticodeSignature -LiteralPath $env:DCSD_FILE; "
              "$s.Status.ToString(); $s.SignerCertificate.Subject")
    # a PSModulePath inherited from PowerShell 7 would keep Windows PowerShell from loading the command
    environment = {name: value for name, value in os.environ.items() if name.upper() != "PSMODULEPATH"}
    environment["DCSD_FILE"] = str(path)
    powershell = Path(os.environ.get("SystemRoot", r"C:\Windows")) / r"System32\WindowsPowerShell\v1.0\powershell.exe"
    try:
        output = subprocess.run([str(powershell), "-NoProfile", "-NonInteractive", "-Command", script],
                                env=environment, capture_output=True, text=True, errors="replace", check=True,
                                timeout=60, creationflags=subprocess.CREATE_NO_WINDOW).stdout
    except (OSError, subprocess.SubprocessError) as error:
        raise UpdateError(f"The signature could not be checked: {error}")
    lines = [line.strip() for line in output.splitlines()] + ["", ""]
    if not lines[0]:
        raise UpdateError("The signature could not be checked.")
    return lines[0], lines[1]


def check_signature(setup):
    """A signed app only installs a setup signed by the same signer."""
    signer = signature(sys.executable)[1]
    if not signer:
        return  # this build is not signed, so there is nothing to compare with
    status, new_signer = signature(setup)
    if status != "Valid" or new_signer != signer:
        raise UpdateError("The new setup is not signed like this app, so it was not run.")


def run_setup(path):
    """Start the setup, which asks for administrator rights, then closes this app and starts the new one."""
    # or the app that setup starts would take itself for a part of this one
    os.environ["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    try:
        os.startfile(path, "open", SETUP_ARGUMENTS)
    except OSError as error:
        raise UpdateError(f"Setup could not be started: {error}")
