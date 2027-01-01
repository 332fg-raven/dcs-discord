# Installation

[Back to the README](../README.md)

## Requirements

Windows, DCS World and the Discord desktop app. The browser version of Discord has no local RPC.

## Installing

1. Run `DCS-Discord-Setup-<version>.exe`. It installs into `Program Files\DCS-Discord`, so Windows
   asks for administrator rights. Windows SmartScreen may warn you, always for an unsigned release
   and at first for a [signed](code-signing.md) one: choose **More info > Run anyway**.
2. Check the DCS folders under Saved Games that should get the overlay. Setup can also start the app
   with Windows.
   If setup finds no DCS folder, it asks for the path, for example `D:\Saved Games\DCS`.
3. DCS-Discord starts in the tray (the icons by the clock). The first time, click **Authorize** in the
   Discord window.
4. Restart DCS. In a mission, names appear at the left of the screen while people speak.

## The tray app

The app starts in the tray, without a window, and the icon's tooltip shows the connection state.

- **Left-click** shows or hides the log window. Closing or minimizing the window also hides it.
- **Right-click** offers **Settings** (opens [`settings.ini`](settings.md)) and **Exit**.

If login fails, the window opens by itself with a **Retry login** button.

## Starting with DCS

When DCS starts and the app is not running, the DCS module starts it after about 8 seconds. It tries
once per DCS session, so an app you exit stays closed. To stop this, untick **Start the DCS-Discord
app with DCS** under **Options > Special**.

## Updating

Run the newer setup and choose one of:

- **Update in place:** overwrites the program files.
- **Clean install:** removes the old program files and DCS module first. For a silent clean install,
  add `/VERYSILENT /CLEAN=yes`.

Both keep your settings and login. If the app is running, setup offers to close it for you.

## Removing

Uninstall DCS-Discord from Windows' installed apps. This removes the app and the DCS module, and offers
to close the app if it is running.

## Your files

`%APPDATA%\DCS-Discord` holds `settings.ini`, the login token and `bridge.log`. Updating and
uninstalling leave that folder.
