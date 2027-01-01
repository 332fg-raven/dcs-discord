# DCS-Discord

An in-game DCS World overlay that shows who is speaking in your Discord voice channel, and lets you
switch channels from the cockpit.

```
Discord desktop app --local RPC pipe--> bridge (Python) --UDP 127.0.0.1:7788--> DCS overlay (Lua)
```

No bot, app registration or server permissions are needed.

## Quick start

You need Windows, DCS World and the Discord desktop app.

1. Download `DCS-Discord-Setup-<version>.exe` from the
   [releases page](https://github.com/332fg-raven/dcs-discord/releases), run it and tick your DCS folders.
2. Click **Authorize** in the Discord window the first time.
3. Restart DCS and join a voice channel. Names appear while people speak.

## Documentation

| Document | What it says |
|---|---|
| [Installation](doc/installation.md) | Installing, the tray app, starting with DCS, updating and removing |
| [Overlay](doc/overlay.md) | What the overlay shows, its in-game options and how to move it |
| [Voice channels](doc/channels.md) | Next and previous keys, the channel list, and which channels they include |
| [Settings](doc/settings.md) | `settings.ini`: editor, colours, channel filters and the debug log |
| [Discord connection](doc/discord.md) | How it logs in, where the token is and what gets logged |
| [Troubleshooting](doc/troubleshooting.md) | What to check when something doesn't work |
| [Development](doc/development.md) | Running from source and building the installer |
| [Code signing policy](doc/code-signing.md) | Who signs releases, and what the program sends over the network |

## Code signing policy

Free code signing provided by [SignPath.io](https://about.signpath.io), certificate by
[SignPath Foundation](https://signpath.org). See the [code signing policy](doc/code-signing.md) for
the team roles and the privacy statement.

## Licence

[GPL-3.0](LICENSE). The key binding reader is adapted from, and the overlay modelled on,
[DCS-SimpleRadio Standalone](https://github.com/ciribob/DCS-SimpleRadioStandalone) by Ciribob - a huge thank you!
