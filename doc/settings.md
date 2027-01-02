# Settings

[Back to the README](../README.md)

## The file

Choose **Settings** in the tray menu. The installed app keeps the file at
`%APPDATA%\DCS-Discord\settings.ini`. When [run from source](development.md), it is `settings.ini` in
the current folder, if there is one there. Otherwise it is the one in the project folder, copied from
`settings.example.ini`.

The default file has everything commented out. To use a line, remove the `;` in front of it. Changes
apply without restarting.

## Editor

**Settings** opens the file in Notepad. To use another editor, give the command, where `%f` stands for
the file:

```ini
settings_editor = "C:\Program Files\Notepad++\notepad++.exe" %f
```

Put quotes around a program path that has spaces. Do not indent the line. If the command cannot be
started, Notepad is used and the log window says why.

## Updates

Whether the app [asks GitHub for a newer version](installation.md#updating) when it starts: `1` or
`0`. Without the line, the choice made in setup applies. **Check for updates at start** in the tray
menu changes it. Do not indent the line.

```ini
check_for_updates = 0
```

## Colors

As `#RRGGBB`. These are the defaults:

```ini
[colors]
current_channel_color   = #ffff80    # your voice channel and the selected one in the list
speaker_color           = #ffff00    # who is speaking
channel_list_color      = #bfbf00    # other channels in the channel list
```

There are two sets: `[colors]` is the primary one, and `[colors_secondary]`, with the same three lines,
the secondary one. Its defaults are greens: `#80e080`, `#00c000` and `#009000`.
[In DCS](overlay.md#day-and-night) a key switches between the two, and you can pick each one's color.

A color picked in DCS replaces the three lines of its section. Lines you had typed in yourself are kept
there as comments.

## Text shadow

The overlay's text has a thin black shadow. To turn it off, here or with **Text shadow** on the
[Options page](overlay.md#options) in DCS, which changes this line. Do not indent it.

```ini
text_shadow = 0
```

## Brightness step

How much one press of the [brighter or dimmer key](overlay.md#day-and-night) changes the overlay, in
percent, from 1 to 75. The default is 5. Do not indent the line.

```ini
brightness_step = 5
```

## Channel filters

A block per server chooses which channels the channel list shows. See
[voice channels](channels.md#choosing-which-channels-are-visited).

## Server list

A `[server_list]` block chooses which servers the channel list offers. See
[voice channels](channels.md#choosing-which-servers-are-listed).

## Debug log

```ini
debug_discord_events = 1
```

Logs every message sent to and received from Discord. It is off (`0`) by default. Do not indent the
line. See [what gets logged](discord.md#logging).
