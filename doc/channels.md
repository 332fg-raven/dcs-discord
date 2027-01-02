# Voice channels

[Back to the README](../README.md)

## Channel list

The overlay can show a server's voice channels, to pick one directly, on your server or another:

| Default key | Action |
|---|---|
| Left Windows + Right Alt + Home | Open the list; then join the selected channel, or open the selected row |
| Left Windows + Right Alt + Page Up / Page Down | Move the selection up or down |
| Left Windows + Right Alt + End | Disconnect from your voice channel, while the list is shown |
| Left Windows + Right Alt + Backspace | Back to the servers, while the list is shown |

Change the keys, or add joystick buttons, under **Options > Controls > DCS-Discord**.

The selected row starts with `>`. The list opens on your current channel, shows up to 15 rows at a time
and scrolls with the selection.

The list closes as soon as you choose a channel, and after 10 seconds without a list key. To close it
without switching, select your own channel or just wait. A channel that refuses you is marked "(locked)"
the next time the list is shown.

The number after a name is how many people are in that channel. It is read again about every second
while the list is open, as Discord sends no events for channels you are not in. A channel whose count
Discord won't give has no number.

### Other servers

To pick another server, select the first row, `< Servers (name)`, and press the select key. The row names
the server whose channels you are looking at. Select a server and press the key again to see its
channels, then join one as usual.

The server list has your own server selected. It shows no people counts. A server that has no channel to
offer is marked "(unavailable)", and the log window says why.

The list also works while you are not in a voice channel. It then opens on the channels of the server you
were last in voice on, also after a restart, with `< Servers` selected. If there is no such server, or you are in a direct call, it
opens on the server list.

If the list does not open, the log window says why. It is not shown while **Show who is speaking** is
off.

## Choosing which servers are listed

The server list shows every server you are in. To shorten it, add this block to
[`settings.ini`](settings.md):

```ini
[server_list]
# applied first; leave out to allow everything
allow_servers =
    332.*
    Training
# applied next
skip_servers =
    .*test.*
```

Entries are written like those for channels, below. Your own server is always listed.

## Choosing which channels are visited

The list always shows the channel you are in.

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

Edits apply at the next key press (an open list is read again about every second). If the file has a
mistake, the log window says so and the app does not switch.
