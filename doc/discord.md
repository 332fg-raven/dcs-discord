# Discord connection

[Back to the README](../README.md)

## Login

The app talks to the Discord desktop app over its local RPC pipe. It uses the client id of Discord's
own StreamKit overlay, the same route [discord-vr](https://github.com/designeerlabs/discord-vr) takes,
so the permission dialog names StreamKit. Discord doesn't document this for third-party tools and
could block it.

The token is stored in `%APPDATA%\DCS-Discord\token.json`. Delete that file to log out.

## Logging

Every line in the log window starts with the local date, time and offset from UTC. By default it shows
what users do (who speaks, joins and leaves) and any problems.

With [`debug_discord_events = 1`](settings.md#debug-log), messages sent to Discord are also shown,
marked `->`, and messages received, marked `<-`, with the command or event name and the ids involved.

The installed app also writes `%APPDATA%\DCS-Discord\bridge.log`, which starts afresh each time the app
starts. Who speaks, joins and leaves, and Discord's voice and speaking events, are never written to it.
