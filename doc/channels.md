# Voice channels

[Back to the README](../README.md)

## Switching from DCS

Bind **Voice channel: next** and **Voice channel: previous** under
**Options > Controls > DCS-Discord**. No keys are bound by default.

The keys step through the voice channels of the server you are in, wrapping around. A channel that
refuses you is passed over until one lets you in. It is remembered, and tried last until the app
reconnects to Discord.

For 3 seconds after a change the overlay shows the new channel's name, even if **Show channel name**
is off, and under it where the keys would take you next: `< previous  |  next >`.

Channels are ordered by Discord's position number. Categories are not visible to the app, so on some
servers the order may differ from the sidebar.

## Channel list

The overlay can show the server's voice channels, to pick one directly:

| Default key | Action |
|---|---|
| Left Windows + Right Alt + ` | Show or hide the list |
| Left Windows + Right Alt + Page Up / Page Down | Move the selection up or down |
| Left Windows + Right Alt + Home | Join the selected channel |

Change the keys, or add joystick buttons, under **Options > Controls > DCS-Discord**.

The selected channel starts with `>`. The list opens on your current channel, shows up to 15 channels
at a time and scrolls with the selection. It closes when you join a channel. A channel that refuses you
is marked "(locked)" and the list stays open.

The number after a name is how many people are in that channel. It is read again about every second
while the list is open, as Discord sends no events for channels you are not in. A channel whose count
Discord won't give has no number.

The list also works while you are not in a voice channel. It then shows the channels of the server you
were last in voice on, also after a restart, with the first one selected. Before the app has seen you in
a server's voice channel, join one in Discord once. The next and previous keys only work from a voice
channel.

If the list does not open, the log window says why. It is not shown while **Show who is speaking** is
off.

## Choosing which channels are visited

The next and previous keys and the channel list use the same filters. The list also always shows the
channel you are in.

By default every voice channel counts, including AFK and "join to create" channels, which may move you
elsewhere. To filter them, add a block per server to [`settings.ini`](settings.md):

```ini
[Your Server Name]
# applied first; leave out to allow everything
allow_channels =
    IL-2.*
    DCS.*
# applied next
skip_channels =
    IL-2.*
    AFK
```

This leaves only the DCS channels.

- Use the server's name as Discord shows it. The log window prints it.
- `allow_channels` is applied first, then `skip_channels`.
- Put one entry per line, indented. An entry is a channel name or a regular expression that must cover
  the whole name. Upper and lower case don't matter.
- `#` or `;` starts a comment at the start of a line or after a space. For a channel whose name begins
  with `#`, write `\#`.
- Servers not listed are not filtered.

Edits apply at the next key press (an open list is read again when you join). If the file has a
mistake, the log window says so and the app does not switch.
