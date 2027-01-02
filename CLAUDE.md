# DCS-Discord: notes for agents

An in-game DCS World overlay that shows who is speaking in your Discord voice channel and switches
channels from the cockpit. Windows only. GPL-3.0.

```
Discord desktop app <--named pipe (RPC)--> bridge (Python) <--UDP 127.0.0.1:7788--> DCS overlay (Lua)
```

The two halves share nothing but the UDP protocol and a few files written at install time.

## Rules

- **Never change `VERSION`.** The user sets it to match their commit messages. Build with what it
  says. A new number merged into `main` also drafts a release.
- After changing shipped code, rebuild the installer (`build.bat`) and say which version it is.
- **Privacy:** who speaks, joins or leaves is never written to disk (`show(..., keep=False)`,
  `PRIVATE_EVENTS`). The login token is never logged; `trace()` picks out only names and ids.
- **SHA-256 repository:** object ids are 64 characters, and `actions/checkout` must stay at v6.0.3 or
  later.
- **Secrets:** never commit one. CI runs pull request code with no secrets and a read-only token;
  see [doc/development.md](doc/development.md#secrets) before touching the workflows.
- **Dependencies:** the bridge is standard library only (Win32 through `ctypes` and `_winapi`).
  PyInstaller is a build-time tool, installed into `.build\venv`.
- **License:** parts are adapted from DCS-SimpleRadio Standalone (GPL-3.0). Keep the attribution
  comments.

## Commands

| Task | Command |
|---|---|
| Tests (Python 3.9+, on Windows) | `py -m unittest discover` |
| Console bridge from source | `dev-tools\start-bridge.bat` |
| Overlay without Discord | `dev-tools\start-bridge.bat --demo` |
| Tray app from source | `py bridge\app.py` |
| Install the module into DCS | `py install.py` (`--dcs <folder>`, `--uninstall`) |
| Build the installer into `dist\` | `build.bat` (needs Inno Setup 6) |

DCS runs a *copy* of `dcs/` from Saved Games: reinstall and restart DCS to see a change. Only one tray
app can run at a time. CI checks Lua syntax with `luac5.1 -p` on `.lua` and `.dlg` files; DCS runs
Lua 5.1. Lua behavior has no tests, so say when a change has not been tried in DCS.

## Where things are

| File | Does |
|---|---|
| `bridge/dcs_discord.py` | Core: login, voice channel state, UDP link, channel switching, main loop, `--demo` |
| `bridge/discord_rpc.py` | Discord pipe client, overlapped I/O |
| `bridge/app.py` | Tray app and log window; `--install-dcs` / `--uninstall-dcs` for the installer |
| `bridge/tray.py` | Notification area icon (raw Win32) |
| `bridge/update.py` | Finds a newer GitHub release, downloads, checks and runs its setup |
| `bridge/channel_filter.py` | All of `settings.ini`: filters, colors, program options |
| `bridge/dcs_module.py` | Finds DCS folders, copies or removes the module |
| `bridge/log.py`, `bridge/version.py` | Log buffer and file; version string |
| `dcs/Scripts/Hooks/DCS-Discord-hook.lua` | Loads the overlay into DCS's GUI environment |
| `dcs/Mods/Services/DCS-Discord/` | `Scripts/` overlay and key bindings, `UI/`, `Options/`, `Input/`, `entry.lua` |
| `installer/` | `build.ps1` (PyInstaller, then Inno Setup) and the `.iss` script |
| `.signpath/` | SignPath artifact configurations; copies of what is entered on signpath.io |
| `dev-tools/` | Batch files for running from source; `uninstall.py` removes the module from DCS |
| `.github/` | CI, release workflow, release notes script, PR template |

## How it works

**Bridge.** `run_bridge` reconnects forever and stops only when login fails, so the permission dialog
is not repeated. `run_session` subscribes to the current channel's events, keeps a `VoiceChannel`
model and sends the whole status after every change. It is event driven: it sleeps on the Discord
pipe and the DCS socket together, waking otherwise only for the 0.5 s heartbeat. Do not add polling;
the one exception is the channel list's people counts (`refresh_list`), read only while it is shown.
The tray app runs this on a worker thread; only the Tk thread touches the window (`App.requests`).

**UDP protocol.** JSON, one object per datagram.
- Bridge to DCS: `speaking`, `self`, `notices`, `channel`, `members`, `list`, `colors`,
  `secondaryColors`, `brightnessStep`, `textShadow`.
- DCS to bridge: `{"command": "listPrev" | "listNext" | "listJoin" | "listBack" | "listLeave"}`, sent
  to the address the status came from.
- DCS to bridge: `{"command": "colors", "primary", "secondary", "textShadow"}`, colors picked in DCS
  as `rrggbb` and the shadow checkbox, sent until the bridge reports them. `DcsLink.commands` handles
  it, writing settings.ini.

A protocol change touches `DcsLink.send`, `run_demo`, `receive()` in the GameGUI script and
`tests/test_bridge.py`. The installed module can be older or newer than the app, so check types and
tolerate missing fields, as `receive()` does.

**Overlay.** `onSimulationFrame` runs controls, receive, auto-start and paint inside one `pcall`; the
first error disables the overlay and is logged once to `dcs.log`. It repaints only when the content
changes. DCS destroys hidden windows, so hiding means sizing to zero.

**Colors.** settings.ini holds both sets. The overlay picks the active one and dims it; the Options page
(`DCS-Discord-Options.lua`) shows and picks the main colors. DCS gives it a Lua environment of its own, so it
shares them with the overlay through `DCS-Discord-Colors.lua` and `Config/DCSDiscordColors.lua`, and talks to
the bridge itself when no mission is running.

**Key bindings.** DCS does not tell Lua when a plugin command fires, so `DCS-Discord-Controls.lua`
builds its own input layer from the player's bindings.

**Channel switching.** Order is Discord's position number. Refused channels are marked `(locked)`. A join is
confirmed by asking where we are, as a refusal may not be an error. If `settings.ini` is broken, do
not switch at all.

**Channel list.** The bridge owns it and sends only the rows that fit, as LuaSocket reads at most 8192
bytes. The overlay just draws them. It has two levels: `ChannelPicker` (a server's channels, with a back row)
and `ServerPicker` (`[server_list]` in settings.ini filters it). It opens on your server, or outside voice
the last one you were in (`last_server.txt` beside the login token). A picker with `browsing` set was chosen
from the server list and stays open when you are moved. `listJoin` also opens a hidden list, choosing a
channel closes it before joining, and it closes itself after `LIST_IDLE` seconds without a key.

**Settings.** `settings.ini` is in `%APPDATA%\DCS-Discord` for the installed app. From source it is the
one in the current folder, else in the repository root (ignored by git). It is reread when used, so no restart. The shipped default,
`settings.example.ini`, is entirely commented out, and an existing user file is not overwritten.

**Updates.** The installed app checks at start (setup's task, overridden by `check_for_updates`) and on
request; nothing installs without a click. It runs the new setup with `/SILENT /UPDATE=yes`, which
closes the app, keeps to the folders in `dcs_folders.txt` and starts the app with `--updated`. Release
asset names and `SHA256SUMS.txt` are read by installed apps, so don't rename them.

**Saved bindings.** DCS saves only the player's changes, by command number, and merges them with the
module's defaults, so adding or removing a command needs nothing. Raise `BINDINGS_VERSION` in
`dcs_module.py` only when saved bindings would be wrong (a number reused, or a default that now clashes):
installing then moves `Config/Input/DCS-Discord` to a `.bak` folder once.

**Version.** `VERSION` is the only source. Installing writes `version.lua` into the module;
`build.ps1` writes `version.txt` (number and commit) into the app; the `.iss` script reads `VERSION`.
`version.lua` and `app_path.lua` are generated, not in the repository.

**Auto-start.** After 8 s without the bridge, the overlay opens the `dcs-discord:` link registered by
setup, then falls back to the path in `app_path.lua`. An install from source has no `app_path.lua`.

## Values that must match

| Value | Places |
|---|---|
| Port 7788 | `ADDRESS` in `dcs_discord.py`, `PORT` in `DCS-Discord-Colors.lua` |
| Command numbers -9301 to -9312 (no -9302 to -9304) | `Input/*/default.lua`, `COMMANDS` in `DCS-Discord-Controls.lua` |
| An in-game option | `optionsDb.lua`, `options.dlg` (`<name>Checkbox`), `optionsData.lua` (label), `option("<name>")` |
| Default colors | `default_colors` in `channel_filter.py`, `DEFAULTS` in `DCS-Discord-Colors.lua` |
| Default brightness step | `DEFAULT_BRIGHTNESS_STEP` in `channel_filter.py`, `brightnessStep` in the GameGUI script |
| Notice limit | `MAX_NOTICES` in `dcs_discord.py` and the GameGUI script |
| Channel list rows | `MAX_LIST_ROWS` in `dcs_discord.py` and the GameGUI script |
| Mutex name, AppUserModelID | `MUTEX`, `APP_ID` in `app.py`; `installer/DCS-Discord.iss` |
| Files bundled into the app | `--add-data` in `build.ps1`, and the code reading them from `sys._MEIPASS` |
| Update check choice | `HKLM\Software\DCS-Discord` in `update.py` and the `.iss` script |
| Release file names | `update.py`, the `.iss` script's `OutputBaseFilename`, `release.yml` |
| DCS folder detection | `find_profiles` in `dcs_module.py`, `FindDcsFolders` in the `.iss` script |

## Conventions

- Match the surrounding code: small functions, few comments that say *why*, lines up to about 110
  characters, no frameworks.
- Messages to the user go through `log.show`, in plain sentences that say what to do.
- Tests use `TempDirTest` (`tests/support.py`) so they never read the developer's own `settings.ini`.
- Behavior a user can see is documented: update `doc/` (and `settings.example.ini`) with it. Keep the
  README short.
- Pull requests have a "Release note" section for players; labels `enhancement`, `bug` and
  `skip-changelog` sort or hide it. `CHANGES.md` is generated by the release, not committed.
- Commit titles have been `DCS-Discord version X.Y.Z` with a bullet list.
