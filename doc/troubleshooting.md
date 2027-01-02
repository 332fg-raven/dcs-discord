# Troubleshooting

[Back to the README](../README.md)

## Nothing shows in DCS

1. Open the log window from the tray icon and have someone speak. If their name appears there but not
   in DCS, the fault is on the DCS side.
2. Check that **Show who is speaking** is checked under **Options > Special**, and restart DCS after
   installing.
3. Search `Saved Games\<DCS>\Logs\dcs.log` for `DCS-Discord`.

To test the overlay without Discord, run `dev-tools\start-bridge.bat --demo`
[from source](development.md).

## Login fails

Check that the Discord desktop app is running, then press **Retry login** in the log window. To start
the login over, delete `%APPDATA%\DCS-Discord\token.json`.

## Channel keys don't switch

The log window says why. Common reasons are that you are not in a server voice channel (the next and
previous keys need one), that the app has not yet seen you in one (the channel list needs that once), or
that `settings.ini` has a mistake or filters out every other channel. See [voice channels](channels.md).

## An update fails

The log window says why, and the [releases page](https://github.com/332fg-raven/dcs-discord/releases)
always has the setup to run yourself. If you refused the permission Windows asked for, choose
**Install version X** again.

## More detail

Set [`debug_discord_events = 1`](settings.md#debug-log) to see the messages exchanged with Discord.
