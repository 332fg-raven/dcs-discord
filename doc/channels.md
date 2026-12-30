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

## Choosing which channels are visited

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

Edits apply at the next key press. If the file has a mistake, the log window says so and the app does
not switch.
